import base64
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

SECRET = os.environ.get("ROUND_SECRET", "change-me-in-prod").encode()

with open("tracks.json", "r", encoding="utf-8") as f:
    TRACKS = json.load(f)


def make_token(answer: str) -> str:
    return hmac.new(SECRET, answer.encode(), hashlib.sha256).hexdigest()


class CheckRequest(BaseModel):
    choice: str
    token: str


@app.post("/round")
async def create_round():
    track = random.choice(TRACKS)
    correct_label = f"{track['artist']} - {track['title']}"
    options = random.sample(track["decoys"], 3) + [correct_label]
    random.shuffle(options)

    prompt = (
        f"Cinematic scene illustrating a song. "
        f"Art style: {track['style']}. "
        f"Scene details: {track['anchors']}. "
        f"No text, letters, logos, or watermarks."
    )
    seed = random.randint(1, 999999)
    url = (
        f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}"
        f"?width=768&height=768&nologo=true&seed={seed}"
    )

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            img_bytes = resp.read()
        image_b64 = base64.b64encode(img_bytes).decode("utf-8")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка генерации: {e}")

    return {
        "image": f"data:image/jpeg;base64,{image_b64}",
        "options": options,
        "token": make_token(correct_label),
    }


@app.post("/check")
async def check_answer(req: CheckRequest):
    is_correct = hmac.compare_digest(make_token(req.choice), req.token)
    return {"correct": is_correct}
