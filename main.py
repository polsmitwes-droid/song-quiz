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
CF_ACCOUNT_ID = os.environ["CF_ACCOUNT_ID"].strip()
CF_API_TOKEN = os.environ["CF_API_TOKEN"].strip()
CF_IMG_MODEL = "@cf/black-forest-labs/flux-1-schnell"
CF_LLM_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"

with open("tracks.json", "r", encoding="utf-8") as f:
    FALLBACK_TRACKS = json.load(f)

RECENT_TRACKS = deque(maxlen=25)

GENRE_HINTS = [
    "классический русский рок 1980-х и 1990-х",
    "русский рок 2000-х",
    "культовый русский панк, готик-рок или альтернатива",
    "хитовая русская поп-музыка 1990-х и 2000-х",
    "легендарный зарубежный рок или металл (название и исполнитель на английском)",
    "мировой поп-хит 1980-х - 2010-х (название и исполнитель на английском)",
    "культовый советский или российский кинохит",
]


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


def generate_track_via_llm() -> dict:
    genre = random.choice(GENRE_HINTS)
    avoid = ", ".join(RECENT_TRACKS) if RECENT_TRACKS else "нет"

    system_msg = (
        "Ты генератор раундов для музыкальной викторины. "
        "Отвечай СТРОГО валидным JSON-объектом без пояснений и лишнего текста."
    )
    user_msg = f"""Придумай один реально существующий, очень известный трек в категории: {genre}.
Не повторяй эти треки: {avoid}.

Верни JSON строго такой структуры:
{{
  "artist": "Исполнитель",
  "title": "Название песни",
  "decoys": [
    "Другой Исполнитель 1 - Другая Песня 1",
    "Другой Исполнитель 2 - Другая Песня 2",
    "Другой Исполнитель 3 - Другая Песня 3"
  ],
  "style": "visual art style in English (e.g. gritty 1990s cinema still, gothic oil painting)",
  "anchors": "concrete visual scene in English illustrating the lyrics or title of the song as a clear clue, no text or letters"
}}

Правила:
- Песня должна быть реально существующей и популярной, с ярким визуальным образом в тексте или названии.
- В decoys ровно 3 реальные песни того же жанра и эпохи, НЕ совпадающие с правильным ответом.
- Поля style и anchors строго на английском языке, конкретные и кинематографичные."""

    _, raw = cf_request(
        CF_LLM_MODEL,
        {
            "messages": [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            "temperature": 0.9,
            "max_tokens": 400,
        },
        timeout=25,
    )
    body = json.loads(raw.decode("utf-8"))
    content = body["result"]["response"]

    if isinstance(content, dict):
        track = content
    else:
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            raise ValueError("No JSON object in LLM response")
        track = json.loads(match.group(0))

    artist = str(track["artist"]).strip()
    title = str(track["title"]).strip()
    correct_label = f"{artist} - {title}"
    decoys = [
        str(d).strip()
        for d in track.get("decoys", [])
        if str(d).strip() and str(d).strip().lower() != correct_label.lower()
    ]
    if len(decoys) < 3 or not track.get("anchors") or not track.get("style"):
        raise ValueError("Incomplete track data")

    return {
        "artist": artist,
        "title": title,
        "decoys": decoys[:3],
        "style": str(track["style"]).strip(),
        "anchors": str(track["anchors"]).strip(),
    }


class CheckRequest(BaseModel):
    choice: str
    token: str


@app.post("/round")
async def create_round():
    try:
        track = generate_track_via_llm()
    except Exception:
        track = random.choice(FALLBACK_TRACKS)

    correct_label = f"{track['artist']} - {track['title']}"
    RECENT_TRACKS.append(correct_label)

    options = random.sample(track["decoys"], 3) + [correct_label]
    random.shuffle(options)

    prompt = (
        f"Cinematic scene illustrating a song. "
        f"Art style: {track['style']}. "
        f"Scene details: {track['anchors']}. "
        f"No text, letters, logos, or watermarks."
    )

    try:
        ctype, raw = cf_request(CF_IMG_MODEL, {"prompt": prompt, "steps": 4}, timeout=45)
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
