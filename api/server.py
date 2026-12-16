"""LinkGuard API.

A small web server that loads the trained CNN+LSTM model (plus the CNN as a second
opinion) and classifies the TEXT of
a link as Safe, Phishing or Malware domain. The link is NEVER opened or visited.

It also serves the React website (web/dist) once it has been built, so one command
runs everything:

    python api/server.py      ->  open http://localhost:8000
"""
import json
import re
from pathlib import Path

import numpy as np

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from tensorflow import keras
from tensorflow.keras import layers

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
WEB_DIST = ROOT / "web" / "dist"

CLASS_NAMES = ["Safe", "Phishing", "Malware domain"]

# "Not sure" rule (checked on the test set): the answer is "Not sure" when the CNN
# (second opinion) disagrees with the CNN+LSTM, or when no class reaches 50%.
# About 24% of test links become "Not sure"; the other answers are right 85% of the
# time (74% before), and false phishing alarms on safe links drop from 484 to 162.
MIN_CONFIDENCE = 0.5
# A word is highlighted when removing it lowers the log-odds of the class by at least this
HIGHLIGHT_MIN = 0.3

# ---------------------------------------------------------------- load the model once at startup
with open(MODELS / "tokenizer.json") as f:
    tokenizer = json.load(f)
CHAR_TO_INDEX = tokenizer["char_to_index"]
MAX_LEN = tokenizer["max_len"]
VOCAB_SIZE = len(CHAR_TO_INDEX) + 2  # +2 for padding (0) and unknown (1)


def build_cnn():
    """The same CNN layers as in Notebook 3 (used as a second opinion)."""
    return keras.Sequential([
        keras.Input(shape=(MAX_LEN,)),
        layers.Embedding(VOCAB_SIZE, 32),
        layers.Conv1D(128, kernel_size=3, activation="relu"),
        layers.GlobalMaxPooling1D(),
        layers.Dense(64, activation="relu"),
        layers.Dropout(0.3),
        layers.Dense(3, activation="softmax"),
    ])


def build_cnn_lstm():
    """The same CNN+LSTM layers as in Notebook 3."""
    return keras.Sequential([
        keras.Input(shape=(MAX_LEN,)),
        layers.Embedding(VOCAB_SIZE, 32),
        layers.Conv1D(128, kernel_size=3, activation="relu"),
        layers.MaxPooling1D(2),
        layers.Bidirectional(layers.LSTM(64)),
        layers.Dense(64, activation="relu"),
        layers.Dropout(0.3),
        layers.Dense(3, activation="softmax"),
    ])


# We rebuild the layers here and load only the trained weights from the file.
# This works on older Keras versions too (for example on Python 3.10, which can't
# install the Keras version the model was saved with).
model = build_cnn_lstm()
model.load_weights(MODELS / "cnn_lstm.keras")
second_opinion = build_cnn()
second_opinion.load_weights(MODELS / "cnn.keras")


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


def predict_many(texts, which=None):
    """Probabilities for several cleaned texts at once (one row per text)."""
    return (which or model).predict(np.vstack([encode(t) for t in texts]), verbose=0)


def log_odds(p):
    """How strongly the model leans towards a class. Unlike the probability, it keeps
    changing near 0% and 100%, so it still shows which words matter on a 99% link."""
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def find_suspicious_parts(text, class_index):
    """Split the link into words and separators, e.g. "nodejs" "." "org" "/" "en".
    Each word is removed in turn: if the model then leans less towards `class_index`,
    that word looked suspicious. Returns [{"text": ..., "score": ...}, ...]; score 0
    means "not highlighted"."""
    parts = re.findall(r"[a-z0-9]+|[^a-z0-9]+", text)
    result = [{"text": part, "score": 0.0} for part in parts]
    words = [i for i, part in enumerate(parts) if part[0].isalnum()]
    if not words:
        return result
    texts = [text] + ["".join(parts[:i] + parts[i + 1:]) for i in words]
    scores = log_odds(predict_many(texts)[:, class_index])
    for i, score in zip(words, scores[1:]):
        drop = float(scores[0] - score)
        if drop >= HIGHLIGHT_MIN:
            result[i]["score"] = round(drop, 2)
    return result


@app.post("/api/predict")
def predict(request: PredictRequest):
    """Classify the text of a link. Returns the verdict, one probability per class and
    the parts of the link that made it look suspicious."""
    cleaned = clean_text(request.url)
    if not cleaned:
        return {"error": "Please paste a URL or domain."}

    probabilities = predict_many([cleaned])[0]
    best = int(probabilities.argmax())
    second = int(predict_many([cleaned], second_opinion)[0].argmax())
    label = CLASS_NAMES[best]

    # Say "Not sure" instead of guessing
    reason = ""
    if probabilities[best] < MIN_CONFIDENCE:
        label, reason = "Not sure", "No answer is clearly ahead."
    elif second != best:
        label = "Not sure"
        reason = f"The two models disagree: CNN+LSTM says {CLASS_NAMES[best]}, the CNN says {CLASS_NAMES[second]}."

    # Highlight the words that pushed the model towards Phishing or Malware (none for Safe)
    parts = [{"text": cleaned, "score": 0.0}]
    if label != "Safe":
        suspicious_class = 1 if probabilities[1] >= probabilities[2] else 2
        parts = find_suspicious_parts(cleaned, suspicious_class)

    return {
        "text": cleaned,
        "label": label,
        "reason": reason,
        "confidence": float(probabilities[best]),
        "probabilities": {name: float(p) for name, p in zip(CLASS_NAMES, probabilities)},
        "parts": parts,
    }


# Serve the built React website at "/" (after: cd web && npm run build)
WEBSITE_FOUND = (WEB_DIST / "index.html").exists()
if WEBSITE_FOUND:
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
else:
    @app.get("/")
    def website_missing():
        return {"error": f"Website not built. Run 'npm install' and 'npm run build' inside {ROOT / 'web'}, then restart this server."}

if __name__ == "__main__":
    if WEBSITE_FOUND:
        print(f"Website found: {WEB_DIST}")
    else:
        print(f"WEBSITE NOT FOUND at {WEB_DIST}")
        print("Build it first: cd web, npm install, npm run build, cd .. ; then restart this server.")
    print("LinkGuard running at http://localhost:8000")
    uvicorn.run(app, host="127.0.0.1", port=8000)
