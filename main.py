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
from huggingface_hub import InferenceClient

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

client = InferenceClient(api_key=os.environ["HF_TOKEN"])
SECRET = os.environ.get("ROUND_SECRET", "change-me-in-prod").encode()
HF_MODEL = os.environ.get("HF_MODEL", "black-forest-labs/FLUX.1-Kontext-dev")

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
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        img_bytes = buf.getvalue()
    except Exception:
        raise HTTPException(status_code=400, detail="Битая картинка")

    track = random.choice(TRACKS)
    correct_label = f"{track['artist']} - {track['title']}"
    options = random.sample(track["decoys"], 3) + [correct_label]
    random.shuffle(options)

    prompt = (
        f"Transform the person from the photo into the main character of a scene. "
        f"Keep their facial features clearly recognizable. "
        f"Art style: {track['style']}. "
        f"Scene details: {track['anchors']}. "
        f"No text, letters, logos, or watermarks."
    )

    try:
        result_img = client.image_to_image(
            image=img_bytes,
            prompt=prompt,
            model=HF_MODEL,
        )
        out = io.BytesIO()
        result_img.save(out, format="PNG")
        image_b64 = base64.b64encode(out.getvalue()).decode("utf-8")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка генерации: {e}")

    return {
        "image": f"data:image/png;base64,{image_b64}",
        "options": options,
        "token": make_token(correct_label),
    }


@app.post("/check")
async def check_answer(req: CheckRequest):
    is_correct = hmac.compare_digest(make_token(req.choice), req.token)
    return {"correct": is_correct}
