import os
import random
import requests
import asyncio
import edge_tts
from PIL import Image

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.LANCZOS

from groq import Groq
from moviepy.editor import (
    VideoFileClip,
    AudioFileClip,
    CompositeAudioClip,
    TextClip,
    CompositeVideoClip,
    concatenate_videoclips,
)
from moviepy.audio.fx.all import audio_loop
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# 1. Pick a Rich Devotional Topic Automatically
TOPICS = [
    ("Bhagavad Gita ka ek shlok aur uska life lesson", "indian temple diya"),
    ("Mahadev Shiv ji ki ek rahasyamayi aur adbhut katha", "meditation nature mountains"),
    ("Hanuman ji ki shakti aur bhakti ka ek anokha prasang", "sunrise temple india"),
    ("Shri Krishna ki ek seekh jo har pareshani door kar de", "flute nature peace"),
    ("Ramayana ka ek prernadayak aur bhavuk prasang", "temple lamp fire"),
    ("Sanatan Dharma ke mandiron ka ek chamatkari rahasya", "ancient temple india"),
]

chosen_topic, fallback_kw = random.choice(TOPICS)
print("Chosen Devotional Topic:", chosen_topic)
# 2. Generate Emotional & Respectful Hindi Script via Groq
client = Groq(api_key=os.environ["GROQ_API_KEY"])
prompt = f"""
You are a respectful, soulful Indian spiritual storyteller. Write a 35-second YouTube Short script in pure, simple, emotional Hindi (written in clean Roman Hinglish so Indian TTS pronounces every Sanskrit/Hindi word accurately with devotion).

Topic: {chosen_topic}

Rules:
- Start with a peaceful, captivating hook in the first 3 seconds.
- Keep tone respectful, devotional, and inspiring.
- End with a devotional greeting like 'Comment mein Jai Shri Ram ya Har Har Mahadev zaroor likhein.'
- Do NOT include emojis, hashtags, or stage directions inside SCRIPT.

Output strictly in this exact format:
TITLE: <Catchy Devotional YouTube Title under 85 chars with #Shorts>
KEYWORD: <2-word English peaceful visual term e.g. temple lamp>
SCRIPT: <Only the spoken narration>
"""

CANDIDATE_MODELS = [
    "llama-3.1-8b-instant",
    "openai/gpt-oss-120b",
    "qwen/qwen3-32b",
    "meta-llama/llama-4-scout-17b-16e-instruct",
]

res = None
for m in CANDIDATE_MODELS:
    try:
        chat = client.chat.completions.create(
            model=m,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.75,
        )
        res = chat.choices[0].message.content.strip()
        print("Used Groq Model:", m)
        break
    except Exception as e:
        print(f"Model {m} skipped:", e)

if not res:
    models = [m.id for m in client.models.list().data if "whisper" not in m.id and "guard" not in m.id and "tts" not in m.id]
    chat = client.chat.completions.create(
        model=models[0],
        messages=[{"role": "user", "content": prompt}],
        temperature=0.75,
    )
    res = chat.choices[0].message.content.strip()

title = "Bhagwan ki yeh baat aapki zindagi badal degi #Shorts"
keyword = fallback_kw
script_lines = []

for line in res.split("\n"):
    line = line.strip()
    if line.startswith("TITLE:"):
        title = line.replace("TITLE:", "").strip()[:95]
    elif line.startswith("KEYWORD:"):
        keyword = line.replace("KEYWORD:", "").strip()
    elif line.startswith("SCRIPT:"):
        script_lines.append(line.replace("SCRIPT:", "").strip())
    elif line and not line.startswith(("TITLE:", "KEYWORD:")):
        script_lines.append(line)

script = " ".join(script_lines).strip()
print("Generated Title:", title)

# 3. Generate Calm, Soulful Indian Voiceover + Soft Devotional Music
async def make_audio():
    communicate = edge_tts.Communicate(script, "hi-IN-MadhurNeural", rate="-2%")
    await communicate.save("voice.mp3")

asyncio.run(make_audio())
voice_audio = AudioFileClip("voice.mp3")
duration = voice_audio.duration

if os.path.exists("bg.mp3"):
    print("Mixing devotional background music...")
    bg_raw = AudioFileClip("bg.mp3").volumex(0.15)
    if bg_raw.duration < duration:
        bg_fitted = audio_loop(bg_raw, duration=duration)
    else:
        bg_fitted = bg_raw.subclip(0, duration)
    final_audio = CompositeAudioClip([voice_audio, bg_fitted]).set_fps(44100)
else:
    final_audio = voice_audio
# 4. Download Peaceful Stock Videos from Pixabay & Convert to 1080x1920 (9:16)
pixabay_endpoint = f"https://pixabay{'.'}com/api/videos/"
p_res = requests.get(
    pixabay_endpoint,
    params={"key": os.environ["PIXABAY_API_KEY"], "q": keyword, "per_page": 8},
    timeout=20,
).json()

hits = p_res.get("hits", [])
if len(hits) < 3:
    fallback = requests.get(
        pixabay_endpoint,
        params={"key": os.environ["PIXABAY_API_KEY"], "q": fallback_kw, "per_page": 8},
        timeout=20,
    ).json()
    hits.extend(fallback.get("hits", []))

random.shuffle(hits)
raw_clips = []
total_vid_dur = 0

for vid in hits:
    if total_vid_dur >= duration + 2:
        break
    try:
        v_url = vid["videos"]["medium"]["url"]
        fname = f"clip_{len(raw_clips)}.mp4"
        with open(fname, "wb") as f:
            f.write(requests.get(v_url, timeout=30).content)

        c = VideoFileClip(fname).without_audio()
        c = c.resize(height=1920)
        if c.w < 1080:
            c = c.resize(width=1080)
        c = c.crop(x_center=c.w / 2, y_center=c.h / 2, width=1080, height=1920)
        raw_clips.append(c)
        total_vid_dur += c.duration
    except Exception as e:
        print("Skipping bad clip:", e)

if not raw_clips:
    raise RuntimeError("No valid video clips downloaded from Pixabay.")

clips = list(raw_clips)
while sum(c.duration for c in clips) < duration:
    clips.extend(raw_clips)

video = concatenate_videoclips(clips, method="compose").subclip(0, duration).set_audio(final_audio)

# 5. Burn Clean Saffron/Gold Subtitles
words = script.split()
chunks = [" ".join(words[i : i + 4]) for i in range(0, len(words), 4)]
chunk_dur = duration / max(len(chunks), 1)
txt_clips = [video]

for idx, text in enumerate(chunks):
    txt = TextClip(
        text,
        fontsize=66,
        color="gold",
        stroke_color="black",
        stroke_width=3,
        font="DejaVu-Sans-Bold",
        method="caption",
        size=(920, None),
    )
    txt = txt.set_position(("center", 1250)).set_start(idx * chunk_dur).set_duration(chunk_dur)
    txt_clips.append(txt)

final_video = CompositeVideoClip(txt_clips)
final_video.write_videofile(
    "short.mp4",
    fps=24,
    codec="libx264",
    audio_codec="aac",
    threads=2,
    logger=None,
)
print("Devotional video rendered successfully!")

# 6. Auto-Upload to YouTube
oauth_token_url = f"https://oauth2{'.'}googleapis{'.'}com/token"
creds = Credentials(
    token=None,
    refresh_token=os.environ["YT_REFRESH_TOKEN"],
    token_uri=oauth_token_url,
    client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"],
)

youtube = build("youtube", "v3", credentials=creds)
body = {
    "snippet": {
        "title": title,
        "description": f"{script}\n\n#Bhakti #SanatanDharma #Shorts #Mahadev #Krishna #Hanuman",
        "tags": ["Bhakti", "Devotional", "Sanatan Dharma", "Hindi Kahani", "Shorts", "Mahadev", "Krishna"],
        "categoryId": "22",
    },
    "status": {
        "privacyStatus": "public",
        "selfDeclaredMadeForKids": False,
    },
}

media = MediaFileUpload("short.mp4", chunksize=-1, resumable=True)
request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
response = request.execute()
print("Uploaded Successfully! Video ID:", response.get("id"))
