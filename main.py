import base64
import hashlib
import hmac
import json
import os
import random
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
CF_ACCOUNT_ID = os.environ["CF_ACCOUNT_ID"].strip()
CF_API_TOKEN = os.environ["CF_API_TOKEN"].strip()
CF_MODEL = "@cf/black-forest-labs/flux-1-schnell"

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

    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{CF_MODEL}"
    payload = json.dumps({"prompt": prompt, "steps": 4}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Bearer {CF_API_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read()
            if "application/json" in ctype:
                body = json.loads(raw.decode("utf-8"))
                image_b64 = body["result"]["image"]
            else:
                image_b64 = base64.b64encode(raw).decode("utf-8")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        raise HTTPException(status_code=500, detail=f"Cloudflare {e.code}: {err_body}")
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
