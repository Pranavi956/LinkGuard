"""LinkGuard API.

A small web server that classifies the TEXT of a link as Safe, Phishing or Malware
domain. The link is NEVER opened or visited. Checks, in order (the first that applies answers):
  1. Redirect to another website (?url=https://...)              -> check the destination instead
  2. Trusted website (one of the most popular websites)          -> Safe
  3. Raw IP address instead of a name                             -> Phishing
  4. Foreign look-alike letters (раypal.com in Cyrillic)          -> Phishing
  5. Look-alike of a famous website (paypa1.com)                  -> Phishing
  6. Famous address in front of another website
     (mail.google.com.session-verify.ru, paypal.com@evil.ru)      -> Phishing
  7. Brand name in someone else's website (hdfc-netbanking.web.app) -> Phishing
  8. Link shortener (bit.ly)                                      -> Not sure (destination hidden)
  9. Otherwise the trained CNN+LSTM model (plus the CNN as a second opinion)

It also serves the React website (web/dist) once it has been built, so one command
runs everything:

    python api/server.py      ->  open http://localhost:8000
"""
import ipaddress
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import parse_qsl

import numpy as np

import tldextract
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


# ---------------------------------------------------------------- trusted websites and look-alikes
# The model can't know from the text that amazon.in is real, so it often calls famous
# sites phishing. Like real browsers and DNS filters, we first check a list of well-known
# websites (made by api/build_trusted_list.py) and only ask the model about unknown links.
with open(MODELS / "trusted_sites.json") as f:
    trusted_file = json.load(f)
TRUSTED = trusted_file["trusted"]                 # most popular first
TRUSTED_SET = set(TRUSTED)
OPEN_HOSTS = set(trusted_file["open_hosts"])      # e.g. docs.google.com: anyone can publish there

# include_psl_private_domains: a user site like "x.web.app" counts as its own website, not web.app
extractor = tldextract.TLDExtract(suffix_list_urls=(), include_psl_private_domains=True)

# Look-alikes: scammers swap letters for similar-looking characters (paypa1, g00gle, arnazon).
# We undo those swaps and compare with the names of the 1,000 most popular websites.
LOOKALIKE_SWAPS = str.maketrans("013457", "oleast")  # 0->o, 1->l, 3->e, 4->a, 5->s, 7->t
BRANDS = {}  # "amazon" -> "amazon.com"
for website in TRUSTED[:1000]:
    name = extractor(website).domain
    if len(name) >= 5:  # short names (bbc, x) would match too many real websites
        BRANDS.setdefault(name, website)


def host_of(text):
    """'paypal.com@evil.ru/x' -> 'evil.ru' (the browser goes to the part after @)."""
    host = re.split(r"[/?#\\]", text, maxsplit=1)[0]
    return host.rsplit("@", 1)[-1].split(":")[0].strip(".")


def website_of(host):
    """'mail.google.com' -> 'google.com'. '' if there is no known ending (e.g. an IP address)."""
    parts = extractor(host)
    return f"{parts.domain}.{parts.suffix}" if parts.domain and parts.suffix else ""


def undo_swaps(name):
    return name.translate(LOOKALIKE_SWAPS).replace("rn", "m").replace("vv", "w")


def find_lookalike(host):
    """Return the famous website this host imitates ('paypa1.com' -> 'paypal.com'), or ''.
    Checks the whole name and each part between hyphens (secure-0utlook-login)."""
    name = extractor(host).domain
    for word in [name] + name.split("-"):
        real = undo_swaps(word)
        if real != word and real in BRANDS:
            return BRANDS[real]
    return ""


TOP_WEBSITES = {w for w in TRUSTED[:1000] if len(w.split(".")[0]) >= 4}  # skip short names like x.com


def find_impersonation(text, host, website):
    """Return the famous website this link pretends to be, or ''. Catches the trick of
    putting a real address IN FRONT of the actual website:
        mail.google.com.session-verify.ru   (the website is session-verify.ru)
        paypal.com-account-verify.secure-signin.top
        paypal.com@evil-login.ru            (the browser ignores everything before @)"""
    real_name = extractor(host).domain
    # Everything before an @ is ignored by the browser, so a famous name there is a trick
    address = re.split(r"[/?#\\]", text, maxsplit=1)[0]
    if "@" in address:
        before_at = address.rsplit("@", 1)[0]
        for famous in TOP_WEBSITES:
            if famous in before_at:
                return famous
    # A famous address followed by more of the name ("google.com." or "paypal.com-")
    words = list(re.finditer(r"[^.\-]+", host))
    for i in range(len(words)):
        for n in (2, 3):  # "google.com", "amazon.co.jp"
            if i + n > len(words):
                continue
            famous = ".".join(w.group() for w in words[i:i + n])
            more_follows = words[i + n - 1].end() < len(host)
            if famous in TOP_WEBSITES and more_follows and famous != website \
                    and famous.split(".")[0] != real_name:  # ancestry.com.au is not a fake ancestry.com
                return famous
    return ""


# ---------------------------------------------------------------- more checks (ideas from Second Look)
def find_ip(host):
    """'45.33.12.8' or '3232236554' -> the address, else ''. Real services use names, not numbers."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host if re.fullmatch(r"\d{8,10}|0x[0-9a-f]{6,8}", host) else ""  # an IP written as one number
    return "" if (ip.is_private or ip.is_loopback) else host  # 192.168.x.x is a home router, not a website


# International letters that look exactly like Latin ones: Cyrillic "р" and "а" make "раypal.com"
CONFUSABLES = str.maketrans({"а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i",
                             "ѕ": "s", "ј": "j", "ԁ": "d", "ɡ": "g", "һ": "h", "ӏ": "l", "ο": "o", "ν": "v",
                             "ɑ": "a", "ı": "i", "ℓ": "l"})


def latin_version(host):
    """'раypal.com' (Cyrillic) -> 'paypal.com'. '' if the host is plain English letters already."""
    if host.isascii() and "xn--" not in host:
        return ""
    if "xn--" in host:  # browsers write international names as "xn--..." (punycode)
        try:
            host = host.encode("ascii").decode("idna")
        except UnicodeError:
            return ""
    latin = unicodedata.normalize("NFKD", host.translate(CONFUSABLES))
    latin = "".join(ch for ch in latin if not unicodedata.combining(ch))  # drop accents
    return latin if latin.isascii() else ""


# Brands scammers copy most. A brand as a whole word in someone else's website name
# (hdfc-netbanking-update.web.app, facebook-backup.911mb.com) is a classic phishing sign.
PHISHED_BRANDS = {
    "paypal", "google", "gmail", "microsoft", "outlook", "office365", "onedrive", "sharepoint", "apple",
    "icloud", "appleid", "amazon", "facebook", "instagram", "whatsapp", "netflix", "linkedin", "dropbox",
    "docusign", "adobe", "coinbase", "binance", "metamask", "ebay", "chase", "wellsfargo", "bankofamerica",
    "citibank", "hsbc", "hdfc", "hdfcbank", "icici", "icicibank", "axisbank", "kotak", "sbi", "onlinesbi",
    "paytm", "phonepe", "irctc", "flipkart", "aadhaar", "uidai", "incometax", "airtel", "dhl", "fedex",
    "usps", "steam", "roblox", "yahoo", "aol", "wetransfer", "snapchat", "tiktok", "twitter",
}


def find_brand_word(host):
    """'hdfc-netbanking-update.web.app' -> 'hdfc', else ''. Whole words between dots and hyphens only,
    and not on the brand's own regional websites (google.com.uy, hsbc.com.hk, dhl.es)."""
    if extractor(host).domain in PHISHED_BRANDS:
        return ""
    for word in re.split(r"[.\-]", host):
        if word in PHISHED_BRANDS:
            return word
    return ""


# Links that pass you on to another address: google.com/url?q=https://evil.ru, ...?redirect=//evil.ru
REDIRECT_KEYS = {"url", "u", "q", "redirect", "redirect_url", "redirect_uri", "redirecturl", "continue",
                 "next", "return", "returnurl", "return_to", "dest", "destination", "target", "goto",
                 "link", "out", "r", "to", "forward"}


def find_redirect(text):
    """'google.com/url?q=https://evil.ru/x' -> 'evil.ru/x' (cleaned), else ''."""
    if "?" not in text:
        return ""
    for key, value in parse_qsl(text.split("?", 1)[1], keep_blank_values=True):
        value = value.strip().lower()
        if key.lower() in REDIRECT_KEYS and re.match(r"^(https?:)?//", value):
            return clean_text(value.split("//", 1)[1])
    return ""


# Short links hide where they lead, and the model can't read a random code like "3abcde"
SHORTENERS = {"bit.ly", "bitly.com", "tinyurl.com", "t.co", "goo.gl", "is.gd", "v.gd", "ow.ly", "buff.ly",
              "cutt.ly", "rebrand.ly", "shorturl.at", "t.ly", "tiny.cc", "rb.gy", "s.id", "clck.ru",
              "lnkd.in", "qrco.de", "bl.ink", "adf.ly", "amzn.to", "urlz.fr", "soo.gd"}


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


def rule_answer(cleaned, label, source, reason, marked=""):
    """An answer from one of the checks (not the model). `marked` is highlighted in the link."""
    parts = [{"text": cleaned, "score": 0.0}]
    if marked and marked in cleaned:
        start = cleaned.find(marked)
        parts = [{"text": cleaned[:start], "score": 0.0},
                 {"text": marked, "score": 1.0},
                 {"text": cleaned[start + len(marked):], "score": 0.0}]
    return {"text": cleaned, "label": label, "source": source, "reason": reason,
            "parts": [p for p in parts if p["text"]]}


def analyse(cleaned, follow_redirect=True):
    """Run the checks in order; the first one that applies gives the answer."""
    host = host_of(cleaned)
    website = website_of(host)
    trusted = website in TRUSTED_SET and host not in OPEN_HOSTS

    # 1. Sends you on to a different website? If that destination looks dangerous, say so.
    #    A safe-looking destination proves nothing: fake login pages often add
    #    "?continue=https://accounts.google.com" to look real, so then we check this link as usual.
    destination = find_redirect(cleaned) if follow_redirect else ""
    if destination:
        dest_website = website_of(host_of(destination)) or host_of(destination)
        if dest_website != website:
            answer = analyse(destination, follow_redirect=False)
            if answer["label"] != "Safe":
                answer["text"] = cleaned
                answer["reason"] = f"This link sends you on to {dest_website}, so that was checked too. " + answer["reason"]
                answer["parts"] = rule_answer(cleaned, "", "", "", destination)["parts"]
                return answer

    # 2. Well-known website? Then it's Safe, and the model isn't asked.
    if trusted:
        return rule_answer(cleaned, "Safe", "trusted",
                           f"{website} is one of the {len(TRUSTED):,} most popular websites (Tranco list).")

    # 3. A raw IP address instead of a name? Real services almost never do this.
    ip = find_ip(host)
    if ip:
        return rule_answer(cleaned, "Phishing", "rule",
                           "The address is a raw IP number instead of a website name.", ip)

    # 4. International look-alike letters (раypal.com written with Cyrillic letters)?
    latin = latin_version(host)
    if latin:
        latin_website = website_of(latin)
        if (latin_website in TRUSTED_SET and latin_website != website) or find_brand_word(latin):
            return rule_answer(cleaned, "Phishing", "lookalike",
                               f"It is written with look-alike foreign letters to read as {latin}. It is a different website.", host)

    # 5. Imitates a well-known website (paypa1.com)?
    real = find_lookalike(host)
    if real:
        name = extractor(host).domain
        return rule_answer(cleaned, "Phishing", "lookalike",
                           f"\"{name}\" imitates {real} by swapping look-alike characters.", name)

    # 6. Puts a famous address in front of a different website (mail.google.com.session-verify.ru)?
    famous = find_impersonation(cleaned, host, website)
    if famous:
        return rule_answer(cleaned, "Phishing", "lookalike",
                           f"It starts like {famous}, but the real website is {website or host}.", famous)

    # 7. A brand name inside someone else's website name (hdfc-netbanking-update.web.app)?
    brand = find_brand_word(host)
    if brand:
        return rule_answer(cleaned, "Phishing", "lookalike",
                           f"It uses the name \"{brand}\", but the website is {website or host}, not {brand}'s.", brand)

    # 8. A link shortener hides the real destination, and we never open links to find it
    if website in SHORTENERS:
        return rule_answer(cleaned, "Not sure", "rule",
                           f"{website} is a link shortener: the real destination is hidden. Only open it if you trust the sender.",
                           website)

    # 9. Unknown website: ask the model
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
        "source": "model",
        "reason": reason,
        "confidence": float(probabilities[best]),
        "probabilities": {name: float(p) for name, p in zip(CLASS_NAMES, probabilities)},
        "parts": parts,
    }


@app.post("/api/predict")
def predict(request: PredictRequest):
    """Classify the text of a link. Returns the verdict, why, and (when the model answered)
    one probability per class and the parts of the link that made it look suspicious."""
    cleaned = clean_text(request.url)
    if not cleaned:
        return {"error": "Please paste a URL or domain."}
    return analyse(cleaned)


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
