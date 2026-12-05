import base64
from collections import deque
import hashlib
import hmac
import json
import os
import random
import time
import urllib.parse
import urllib.request
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SECRET = os.environ.get("ROUND_SECRET", "change-me-in-prod").encode()
with open("tracks.json", "r", encoding="utf-8") as f:
    TRACKS = json.load(f)

RECENT_TRACKS = deque(maxlen=40)

def make_token(answer: str) -> str:
    return hmac.new(SECRET, answer.encode(), hashlib.sha256).hexdigest()

def pick_track_and_decoys():
    pool = [t for t in TRACKS if f"{t['artist']} - {t['title']}" not in RECENT_TRACKS]
    if not pool: pool = TRACKS
    track = random.choice(pool)
    correct_label = f"{track['artist']} - {track['title']}"
    RECENT_TRACKS.append(correct_label)
    
    genre = track.get("genre")
    same_genre = [f"{t['artist']} - {t['title']}" for t in TRACKS if t.get("genre") == genre and f"{t['artist']} - {t['title']}" != correct_label]
    if len(same_genre) < 3:
        same_genre = [f"{t['artist']} - {t['title']}" for t in TRACKS if f"{t['artist']} - {t['title']}" != correct_label]
    decoys = random.sample(same_genre, 3)
    options = decoys + [correct_label]
    random.shuffle(options)
    return track, correct_label, options

class CheckRequest(BaseModel):
    choice: str
    token: str

@app.post("/round")
async def create_round():
    track, correct_label, options = pick_track_and_decoys()
    scene = f"Cinematic artistic scene symbolizing the song {track['title']} by {track['artist']}, dramatic lighting, highly detailed, no text, no letters"
    image_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(scene)}?nologo=true"

    image_b64 = ""
    for attempt in range(3):
        try:
            req = urllib.request.Request(image_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                image_b64 = base64.b64encode(resp.read()).decode("utf-8")
                break
        except Exception:
            if attempt == 2:
                # Если все 3 попытки сдохли, отдаем пустую картинку-заглушку вместо падения 500
                image_b64 = ""
            time.sleep(1)

    return {
        "image": f"data:image/jpeg;base64,{image_b64}" if image_b64 else "",
        "options": options,
        "token": make_token(correct_label),
    }

@app.post("/check")
async def check_answer(req: CheckRequest):
    return {"correct": hmac.compare_digest(make_token(req.choice), req.token)}
