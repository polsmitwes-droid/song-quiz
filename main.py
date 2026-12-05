import base64
from collections import deque
import hashlib
import hmac
import json
import os
import random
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
    if not pool:
        pool = TRACKS
    track = random.choice(pool)
    correct_label = f"{track['artist']} - {track['title']}"
    RECENT_TRACKS.append(correct_label)

    genre = track.get("genre")
    same_genre = [
        f"{t['artist']} - {t['title']}"
        for t in TRACKS
        if t.get("genre") == genre and f"{t['artist']} - {t['title']}" != correct_label
    ]
    if len(same_genre) < 3:
        same_genre = [
            f"{t['artist']} - {t['title']}"
            for t in TRACKS
            if f"{t['artist']} - {t['title']}" != correct_label
        ]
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
    seed = random.randint(1, 999999)
    image_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(scene)}?width=512&height=512&seed={seed}&nologo=true"

    try:
        req = urllib.request.Request(
            image_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            ctype = resp.headers.get("Content-Type", "image/jpeg")
            raw = resp.read()
            print(f"POLLINATIONS OK: status={resp.status}, ctype={ctype}, bytes={len(raw)}")
            if not ctype.startswith("image/") or len(raw) < 1000:
                raise RuntimeError(f"Not an image: {ctype}, body={raw[:200]!r}")
            image_b64 = base64.b64encode(raw).decode("utf-8")
    except Exception as e:
        print(f"POLLINATIONS FAIL: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail=f"Image gen failed: {e}")

    return {
        "image": f"data:{ctype};base64,{image_b64}",
        "options": options,
        "token": make_token(correct_label),
    }

@app.post("/check")
async def check_answer(req: CheckRequest):
    return {"correct": hmac.compare_digest(make_token(req.choice), req.token)}
