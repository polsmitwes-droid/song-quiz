import base64
import hashlib
import hmac
import io
import json
import os
import random
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from PIL import Image
from google import genai
from google.genai import types

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
SECRET = os.environ.get("ROUND_SECRET", "change-me-in-prod").encode()
IMAGE_MODEL = os.environ.get("IMAGE_MODEL", "gemini-2.5-flash-image")

with open("tracks.json", "r", encoding="utf-8") as f:
    TRACKS = json.load(f)


def make_token(answer: str) -> str:
    return hmac.new(SECRET, answer.encode(), hashlib.sha256).hexdigest()


class CheckRequest(BaseModel):
    choice: str
    token: str


@app.post("/round")
async def create_round(photo: UploadFile = File(...)):
    raw = await photo.read()
    try:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        img.thumbnail((768, 768))
    except Exception:
        raise HTTPException(status_code=400, detail="Битая картинка")

    track = random.choice(TRACKS)
    correct_label = f"{track['artist']} - {track['title']}"
    options = random.sample(track["decoys"], 3) + [correct_label]
    random.shuffle(options)

    prompt = (
        f"Transform the person from the uploaded photo into the main character of a scene. "
        f"Keep their facial features and likeness clearly recognizable. "
        f"Art style: {track['style']}. "
        f"Scene details (must include clearly): {track['anchors']}. "
        f"Do not include any text, letters, logos, or watermarks in the image."
    )

    response = client.models.generate_content(
        model=IMAGE_MODEL,
        contents=[prompt, img],
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
        ),
    )

    image_b64 = None
    for part in response.candidates[0].content.parts:
        if part.inline_data and part.inline_data.data:
            image_b64 = base64.b64encode(part.inline_data.data).decode("utf-8")
            break

    if not image_b64:
        raise HTTPException(status_code=500, detail="Модель не вернула картинку")

    return {
        "image": f"data:image/png;base64,{image_b64}",
        "options": options,
        "token": make_token(correct_label),
    }


@app.post("/check")
async def check_answer(req: CheckRequest):
    is_correct = hmac.compare_digest(make_token(req.choice), req.token)
    return {"correct": is_correct}
