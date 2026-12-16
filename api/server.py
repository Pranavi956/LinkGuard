"""LinkGuard API.

A small web server that loads the trained CNN+LSTM model and classifies the TEXT of
a link as Safe, Phishing or Malware domain. The link is NEVER opened or visited.

It also serves the React website (web/dist) once it has been built, so one command
runs everything:

    python api/server.py      ->  open http://localhost:8000
"""
import json
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from tensorflow import keras

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
WEB_DIST = ROOT / "web" / "dist"

CLASS_NAMES = ["Safe", "Phishing", "Malware domain"]

# ---------------------------------------------------------------- load the model once at startup
model = keras.models.load_model(MODELS / "cnn_lstm.keras")
with open(MODELS / "tokenizer.json") as f:
    tokenizer = json.load(f)
CHAR_TO_INDEX = tokenizer["char_to_index"]
MAX_LEN = tokenizer["max_len"]


def clean_text(text):
    """Same cleaning as in training: lowercase, strip, remove http(s)://, www. and a trailing /."""
    text = str(text).strip().lower()
    for prefix in ("https://", "http://"):
        if text.startswith(prefix):
            text = text[len(prefix):]
    if text.startswith("www."):
        text = text[len("www."):]
    if text.endswith("/"):
        text = text[:-1]
    return text


def encode(text):
    """Characters -> integers (1 = unknown), padded with zeros to MAX_LEN."""
    sequence = [CHAR_TO_INDEX.get(ch, 1) for ch in text]
    return keras.utils.pad_sequences([sequence], maxlen=MAX_LEN, padding="post", truncating="post")


# ---------------------------------------------------------------- API
app = FastAPI(title="LinkGuard API")


class PredictRequest(BaseModel):
    url: str = Field(..., max_length=5000)


@app.post("/api/predict")
def predict(request: PredictRequest):
    """Classify the text of a link. Returns the cleaned text and one probability per class."""
    cleaned = clean_text(request.url)
    if not cleaned:
        return {"error": "Please paste a URL or domain."}
    probabilities = model.predict(encode(cleaned), verbose=0)[0]
    best = int(probabilities.argmax())
    return {
        "text": cleaned,
        "label": CLASS_NAMES[best],
        "confidence": float(probabilities[best]),
        "probabilities": {name: float(p) for name, p in zip(CLASS_NAMES, probabilities)},
    }


# Serve the built React website at "/" (after: cd web && npm run build)
if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")

if __name__ == "__main__":
    print("LinkGuard running at http://localhost:8000")
    uvicorn.run(app, host="127.0.0.1", port=8000)
