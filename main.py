import base64
from collections import deque
import hashlib
import hmac
import json
import os
import random
import re
import urllib.error
import urllib.request
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

SECRET = os.environ.get("ROUND_SECRET", "change-me-in-prod").encode()
CF_ACCOUNT_ID = os.environ.get("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.environ.get("CF_API_TOKEN", "").strip()
CF_IMG_MODEL = "@cf/black-forest-labs/flux-1-schnell"
CF_LLM_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"

with open("tracks.json", "r", encoding="utf-8") as f:
    TRACKS = json.load(f)

RECENT_TRACKS = deque(maxlen=40)


def make_token(answer: str) -> str:
    return hmac.new(SECRET, answer.encode(), hashlib.sha256).hexdigest()


def cf_request(model: str, payload: dict, timeout: int = 45):
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{model}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {CF_API_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.headers.get("Content-Type", ""), resp.read()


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


def generate_visual_prompt(artist: str, title: str) -> str:
    system_msg = (
        "You are an art director for a music guessing quiz. "
        "Given a song artist and title, create a vivid, concrete visual scene in English "
        "that illustrates the literal title, famous lyrics, or iconic imagery of the song as a clear clue. "
        "Never include any text, letters, numbers, or song titles in the scene. "
        "Reply with ONLY a single concise image prompt in English (2-3 sentences), no intro."
    )
    user_msg = f"Song: {artist} - {title}"

    try:
        _, raw = cf_request(
            CF_LLM_MODEL,
            {
                "messages": [
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": user_msg},
                ],
                "temperature": 0.85,
                "max_tokens": 180,
            },
            timeout=20,
        )
        body = json.loads(raw.decode("utf-8"))
        scene = str(body["result"]["response"]).strip()
        if scene:
            return f"{scene}. Cinematic lighting, highly detailed, no text, no letters, no watermarks."
    except Exception:
        pass

    return f"Cinematic artistic scene symbolizing the song {title} by {artist}, dramatic lighting, no text, no letters."


class CheckRequest(BaseModel):
    choice: str
    token: str


import traceback

@app.post("/round")
async def create_round():
    try:
        track, correct_label, options = pick_track_and_decoys()
        prompt = generate_visual_prompt(track["artist"], track["title"])

        try:
            ctype, raw = cf_request(CF_IMG_MODEL, {"prompt": prompt, "steps": 4}, timeout=45)
            if "application/json" in ctype:
                body = json.loads(raw.decode("utf-8"))
                image_b64 = body["result"]["image"]
            else:
                image_b64 = base64.b64encode(raw).decode("utf-8")
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            print(f"=== CLOUDFLARE HTTP ERROR ===\n{err_body}")
            raise HTTPException(status_code=500, detail=f"Cloudflare {e.code}: {err_body}")
        except Exception as e:
            print(f"=== IMAGE GEN ERROR ===\n{e}")
            raise HTTPException(status_code=500, detail=f"Ошибка генерации: {e}")

        return {
            "image": f"data:image/jpeg;base64,{image_b64}",
            "options": options,
            "token": make_token(correct_label),
        }
    except Exception as e:
        tb = traceback.format_exc()
        print("=== DETAILED BACKEND TRACEBACK ===")
        print(tb)
        raise HTTPException(status_code=500, detail="Internal Server Error")
@app.post("/check")
async def check_answer(req: CheckRequest):
    is_correct = hmac.compare_digest(make_token(req.choice), req.token)
    return {"correct": is_correct}
