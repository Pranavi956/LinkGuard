# LinkGuard, explained

This document explains the whole project twice:

- **Part 1** is the simple version: what LinkGuard does and how, with no jargon.
- **Part 2** is the technical version: the datasets, the model architectures, training, and how the website works.

---

# Part 1: The simple version

## What problem are we solving?

There are two kinds of dangerous links:

1. **Phishing links.** A fake page that pretends to be your bank, PayPal, Gmail and so on, to steal your password or OTP.
   Example: `sbi-kyc-update.in-verify.xyz/login` looks like SBI, but it isn't.
2. **Malware domains.** When a computer is infected, the virus secretly "phones home" to its attacker. To avoid being blocked, the virus invents new, random-looking website names every day, like `xk2j9qpl3vbn.com`. This is called a **DGA** (Domain Generation Algorithm).

LinkGuard looks at a link and says one of: **Safe**, **Phishing**, **Malware domain**, or **Not sure**.

## The key idea: read the link like text

LinkGuard **never opens the link**. It only reads the letters of the link, one character at a time, the way you might glance at a link and think "hmm, that looks off".

That's possible because dangerous links have tell-tale patterns in their text:

| Pattern | Example |
|---|---|
| A brand name on someone else's website | `paypal.com-account-verify.secure-signin.top` (the real website here is `secure-signin.top`) |
| Scary words | `verify`, `login`, `kyc`, `update` |
| Cheap, odd endings | `.xyz`, `.top`, `.ru` |
| Random gibberish names | `xk2j9qpl3vbn.com` (malware) |

Nobody writes these rules by hand. We show a **neural network** about 63,000 examples of links with the right answer, and it learns the patterns by itself.

## How it learns (an analogy)

Imagine teaching a child to spot fake banknotes. You don't give them a rulebook. You show them thousands of real and fake notes and say "real" or "fake" each time. After a while they notice the small details by themselves.

LinkGuard is the same:

1. **Collect examples:** about 90,000 links, each labelled Safe, Phishing or Malware.
2. **Practise:** the model guesses, checks the right answer, and adjusts itself a little. It does this over and over (training).
3. **Exam:** we test it on links it has **never seen**, to check that it really learned and didn't just memorise.

## What happens when you paste a link on the website

```mermaid
flowchart LR
    A[You paste a link] --> B[Clean it:<br/>lowercase, remove https:// and www.]
    B --> C[Turn each character<br/>into a number]
    C --> D[Model 1: CNN+LSTM]
    C --> E[Model 2: CNN<br/>second opinion]
    D --> F{Do they agree, and<br/>is it over 50%?}
    E --> F
    F -- yes --> G[Show the answer:<br/>Safe / Phishing / Malware]
    F -- no --> H[Show Not sure]
    G --> I[Highlight the words<br/>that looked suspicious]
    H --> I
```

- **Two models check each link.** If they disagree, LinkGuard says **Not sure** instead of guessing. This avoids most false alarms on real websites.
- **Highlighting:** LinkGuard removes each word of the link one at a time and checks the score again. If removing a word makes the link look much safer, that word gets highlighted. For example, in `nodejs.org/en/download` the word `download` is what worried the model.
- **The gauges** show the model's probability for each of the three classes.

## What it can't do

It only reads the text, so:

- A phishing page hidden on a **normal-looking or hacked website** can look safe.
- A **one-letter look-alike** like `paypa1.com` (a 1 instead of an l) is very hard to spot from text alone.
- Real links with **long random IDs** (YouTube videos, Instagram posts) can look suspicious, because phishing links often contain random codes too.

So LinkGuard is an **early warning**, not a guarantee.

---

# Part 2: The technical version

## 1. Project structure

```
LinkGuard/
├── data/raw/            raw downloaded datasets (not in git)
├── data/processed/      train.csv, val.csv, test.csv  (columns: text, label)
├── notebooks/
│   ├── 01_prepare_data.ipynb   load, clean, sample, split
│   ├── 02_baseline.ipynb       hand-made features + Random Forest
│   ├── 03_train_dl.ipynb       CNN, LSTM, CNN+LSTM (Keras)
│   └── 04_evaluate.ipynb       test-set comparison, charts, real-world check
├── models/              trained models + tokenizer.json
├── results/             comparison table, charts, summary.md
├── api/server.py        FastAPI server: POST /api/predict, also serves the website
└── web/                 React + Vite + Tailwind website
```

Labels: **0 = Safe, 1 = Phishing, 2 = Malware domain.**

## 2. The dataset (Notebook 1)

### 2.1 Sources

| Class | Source | What it gives us | Rows used |
|---|---|---|--:|
| Safe | **PhiUSIIL** (UCI dataset 967), legitimate URLs | real homepages, `site.com` style | 7,500 |
| Safe | **Tranco top 1M** (website popularity ranking) | random domains from the list (`site.com` style) | 7,500 |
| Safe | **Kaggle "Malicious URLs"** (`malicious_phish.csv`, type `benign`, from ISCX-URL2016) | safe URLs **with paths, subdomains and IDs**: 12,000 with a subdomain (`en.wikipedia.org/...`), 3,000 with an ID-style path (`/pin/7051652...`) | 15,000 |
| Phishing | **PhiUSIIL**, phishing URLs | phishing links | 30,000 |
| Malware | **UMUDGA** (University of Murcia) | domains from **50 DGA malware families**, 600 per family | 30,000 |

**Note on PhiUSIIL:** in this dataset `1 = legitimate` and `0 = phishing`, the opposite of ours, so it is remapped.

### 2.2 Why the data is built this way

Each choice fixes a "shortcut" the model would otherwise learn:

| Problem we saw | Fix |
|---|---|
| All safe examples were bare domains (`site.com`), so the model learned "has a path = phishing" and flagged Gmail, Pinterest, `amazon.in/deals` | Add 15,000 safe URLs **with paths, subdomains and IDs** |
| Big sites (Wikipedia, YouTube) could fill the safe set | **At most 3 URLs per website** |
| One malware family could dominate | **600 domains from each** of 50 families |

We also **tried** more data changes (adding the most popular websites, removing mislabelled links, adding phishing on hacked websites). They didn't make the model better on everyday links, so they were **not kept**. See section 7.

### 2.3 Cleaning

Every link goes through the same cleaning, in training **and** on the website:

1. lowercase and strip spaces
2. remove `http://` or `https://`
3. remove `www.`
4. remove one trailing `/`

`https://www.Amazon.in/deals/` becomes `amazon.in/deals`.

**Why:** in PhiUSIIL every safe URL starts with `https://www.` and many phishing URLs don't. Without cleaning, the model would just learn the prefix, not the link.

Then: duplicates are removed. If the same text appears with two different labels, all its copies are dropped, because we can't trust either label.

### 2.4 Splitting: train / validation / test

| Split | Purpose | Rows |
|---|---|--:|
| Train (70%) | the model learns from these | 63,154 |
| Validation (15%) | checked after every epoch, to decide when to stop training | 13,422 |
| Test (15%) | the final exam, used **once** at the end | 13,422 |
| **Total** | | **89,998** |

**Splitting by website:** we find each link's registered domain (`login.paypal.co.uk/abc` → `paypal.co.uk`) with `tldextract`, in offline mode so nothing is looked up online. Then `StratifiedGroupKFold` (20 folds: 14 train / 3 val / 3 test) keeps **every link of a website in the same split**, while keeping the three classes balanced.

**Why:** if `paypal-login.example.com` were in training and `paypal-verify.example.com` in the test set, the model could "recognise" the website instead of really detecting phishing, and the test score would be too optimistic.

## 3. Turning text into numbers (character tokenizer)

Neural networks only understand numbers, so each **character** gets a number:

- Every character seen in the training data gets its own number (for example `a`, `b`, `.`, `/`, `-`). There are **68** different characters, so with padding and unknown the vocabulary has **70** entries.
- `0` = padding (empty), `1` = unknown character (never seen in training).
- Every link is cut or padded to exactly **150 characters**.

```
"sbi.in"  ->  [s, b, i, ., i, n]  ->  [n_s, n_b, n_i, n_., n_i, n_n, 0, 0, 0, ... 0]   (150 numbers)
```

The mapping is saved in `models/tokenizer.json` (`char_to_index`, `max_len`), so the website encodes links exactly like training did.

**Why characters and not words?** Links don't have normal words. `xk2j9qpl3vbn`, `paypa1` and `amaz0n` are all "unknown words", but their **characters** carry the signal.

## 4. The models (Notebooks 2 and 3)

### 4.1 Baseline: Random Forest (Notebook 2)

A classic machine-learning model, to have something to beat. It can't read raw text, so we compute **15 hand-made features** per link:

- length, number of digits, dots, hyphens and special characters
- share of digits, share of vowels
- **entropy** (how random the characters are; DGA names score high)
- whether it contains `login`, `verify`, `secure`, `account`, `update`, `kyc`, `bank`

Random Forest: 100 decision trees, `min_samples_leaf=2`.

### 4.2 The shared first layer: Embedding

All three deep-learning models start with an **Embedding layer** (`Embedding(vocab_size, 32)`). It turns each character number into a list of 32 learned numbers. Characters that behave alike (for example digits) end up with similar lists.

```
150 character numbers  ->  Embedding  ->  150 x 32 matrix
```

### 4.3 Model 1: CNN

```
Input (150)
-> Embedding (150 x 32)
-> Conv1D: 128 filters, width 3, ReLU     (148 x 128)
-> GlobalMaxPooling1D                     (128)
-> Dense 64, ReLU
-> Dropout 0.3
-> Dense 3, softmax                       (Safe, Phishing, Malware)
```

- **Conv1D** slides 128 small "detectors" along the link, each looking at **3 characters at a time**. Each detector learns one pattern, such as `.xy`, `-ve`, `log` or a digit next to letters.
- **GlobalMaxPooling** keeps, for each detector, only its **strongest match anywhere** in the link ("was this pattern present at all?").
- **Dense + softmax** combines the 128 answers into 3 probabilities that add up to 100%.
- **Dropout 0.3** randomly switches off 30% of the neurons during training, so the model can't rely on just a few of them. This reduces memorising.

Good at: spotting **short local patterns**, wherever they are. It's also fast.

### 4.4 Model 2: LSTM (bidirectional)

```
Input (150) -> Embedding (150 x 32) -> Bidirectional LSTM (64 each way = 128)
-> Dense 64, ReLU -> Dropout 0.3 -> Dense 3, softmax
```

- An **LSTM** reads the link **one character at a time** and keeps a memory of what it has seen so far. It can learn **order and context**, such as "a brand name appears, and then a different website name after it".
- **Bidirectional** means one LSTM reads left to right and another right to left, and their outputs are joined.

Good at: **long-range structure**. Slowest to train.

### 4.5 Model 3: CNN + LSTM (used by the website)

```
Input (150)
-> Embedding (150 x 32)
-> Conv1D: 128 filters, width 3, ReLU     (148 x 128)
-> MaxPooling1D(2)                        (74 x 128)
-> Bidirectional LSTM (64 each way)       (128)
-> Dense 64, ReLU -> Dropout 0.3 -> Dense 3, softmax
```

It combines both ideas: the **CNN finds small patterns**, and the **LSTM then reads the sequence of those patterns** in order. MaxPooling(2) halves the length first, so the LSTM has less to read and trains faster.

### 4.6 Model sizes

| Model | Main layers | Trainable parameters |
|---|---|--:|
| CNN | Embedding + Conv1D + Dense | 23,107 |
| LSTM | Embedding + BiLSTM + Dense | 60,355 |
| CNN+LSTM | Embedding + Conv1D + BiLSTM + Dense | 121,923 |

The embedding is 70 x 32 = 2,240 of these. All three are tiny next to modern AI models, so they train in minutes on a normal laptop CPU.

### 4.7 Training settings (the same for all three)

| Setting | Value | Meaning |
|---|---|---|
| Loss | sparse categorical cross-entropy | standard loss for "pick one of N classes" |
| Optimizer | Adam | adjusts the weights after every batch |
| Batch size | 128 | links looked at before each adjustment |
| Epochs | up to 10 | full passes over the training data |
| Early stopping | watch `val_loss`, patience 2, restore the best weights | stop when the validation score stops improving, to avoid memorising |
| Random seed | 42 | same results every run |

## 5. Evaluation (Notebook 4)

All four models are scored on the **test set** (never used during training):

- **Accuracy:** share of links classified correctly.
- **Macro F1:** the F1 score (a balance of precision and recall) averaged over the 3 classes equally, so no class can hide behind another.
- **Confusion matrix:** which class gets mistaken for which (for example Phishing → Safe).
- **Real-world check:** 26 well-known everyday links (Gmail, YouTube, IRCTC, SBI…) plus made-up phishing and malware examples. This checks how the model behaves on links people actually paste, which the test set doesn't fully capture.

### Results on the test set

| Model | Accuracy | Macro F1 | Epochs trained |
|---|--:|--:|--:|
| Random Forest (baseline) | 66.6% | 0.655 | – |
| **CNN** | **77.8%** | **0.775** | 8 |
| LSTM | 74.9% | 0.742 | 10 |
| CNN+LSTM | 74.4% | 0.739 | 4 (early stopping) |

- All three deep-learning models beat the hand-made-feature Random Forest by 9 to 12 points of macro F1, so **learning from raw characters works better than hand-made features**.
- The **CNN is best on the test set**, but the **CNN+LSTM does best on the 26 real-world links** (18 of 26 right, against 15 for the CNN), so the website uses the CNN+LSTM, with the CNN as its second opinion.

### With the "Not sure" rule (what the website shows)

| | Without the rule | With the rule |
|---|--:|--:|
| Links marked Not sure | 0% | 24% |
| Answers that are right | 74% | **85%** |
| Safe links wrongly called Phishing | 484 | **162** |
| Real phishing links caught | 2,494 | 2,023 (of 4,422) |

The rule makes the answers LinkGuard **does** give much more reliable, at the cost of saying "Not sure" for about 1 in 4 links.

## 6. How the website works

```mermaid
sequenceDiagram
    participant U as Browser (React page)
    participant S as api/server.py (FastAPI)
    participant M as Models (CNN+LSTM, CNN)
    U->>S: POST /api/predict  {"url": "..."}   (text only)
    S->>S: clean_text() + encode to 150 numbers
    S->>M: predict with CNN+LSTM and CNN
    M-->>S: probabilities
    S->>S: Not-sure rule, then highlight words
    S-->>U: {label, reason, probabilities, parts}
    U->>U: show badge, highlighted link, 3 gauges
```

### 6.1 The server (`api/server.py`)

- At startup it **rebuilds the CNN+LSTM and CNN layers in code** and loads only their trained **weights**. It doesn't use `load_model`, because the models were first saved with a newer Keras than the one Python 3.10 can install. The predictions are identical.
- `POST /api/predict` takes `{"url": "..."}` and returns:

```json
{
  "text": "nodejs.org/en/download",
  "label": "Not sure",
  "reason": "The two models disagree: CNN+LSTM says Phishing, the CNN says Safe.",
  "confidence": 0.89,
  "probabilities": {"Safe": 0.11, "Phishing": 0.89, "Malware domain": 0.00},
  "parts": [{"text": "nodejs", "score": 0}, {"text": ".", "score": 0}, "...",
            {"text": "download", "score": 1.84}]
}
```

- It also serves the built website (`web/dist`) at `/`, so one command runs everything.

### 6.2 The "Not sure" rule

The answer is **Not sure** when:

1. the **CNN (second opinion) disagrees** with the CNN+LSTM, or
2. **no class reaches 50%**.

**Why two models?** A confidence cut-off alone doesn't work: the model was 89% "phishing" on `nodejs.org/en/download` and 87% on a real fake PayPal link. But the CNN disagreed exactly on the wrong answers (nodejs, amazon, github) and agreed on the real fakes. When two differently built models disagree, that's a good sign the link is a hard case.

### 6.3 Highlighting suspicious words (occlusion)

1. Split the cleaned link into words and separators: `nodejs` `.` `org` `/` `en` `/` `download`.
2. Remove **one word at a time** and run the model again on each shorter link.
3. Measure how much the model's leaning towards Phishing (or Malware) **drops**, using **log-odds**, `log(p / (1 - p))`. Unlike a plain percentage, log-odds still changes when the model is at 99%.
4. Words with a drop of at least **0.3** get highlighted.

This is called **occlusion**: hide a part, see what changes. It explains the model without changing it.

### 6.4 The web page (`web/`)

- **React** (UI), **Vite** (build tool), **Tailwind CSS** (styling), **motion** (animations), **lucide-react** (icons).
- **SloshGauge** (from React Bits) shows each class probability as a tank of liquid.
- The page only sends the **text** to our own server. The link is never opened, visited or looked up anywhere.

### 6.5 Running it

```powershell
cd C:\Projects\LinkGuard\LinkGuard\web
npm install
npm run build
cd ..
..\venv\Scripts\python.exe api\server.py
```

Then open http://localhost:8000.

## 7. Experiment: retraining with different data (not kept)

We tried to fix some mistakes by changing the data and retraining twice:

- **Retrain 1:** added the 3,000 most popular websites as Safe, removed about 11,000 "benign" links that were really phishing (`paypal.com.us.cgi-bin.webscr...` on someone else's website), and added 10,000 phishing links on **hacked websites**.
- **Retrain 2:** the same, plus 6,000 safe links shaped like `site.com/normal/path`.

| On the 26 real-world links (website) | Original (kept) | Retrain 1 | Retrain 2 |
|---|--:|--:|--:|
| Right | 11 | 13 | 13 |
| Not sure | 11 | 5 | 6 |
| **Wrong** | **4** | 8 | 7 |

- **Retrain 1** started catching look-alikes (`mail.google.com.session-verify.ru`) and hacked-site phishing. But it learned a new shortcut, "normal website + path = phishing", and flagged `nodejs.org/en/download`, `amazon.in/deals` and `github.com/...` at 94–100%.
- **Retrain 2** made the classes overlap so much that training stopped after 3 epochs, and the model became unsure about almost everything.

**Lesson:** from text alone, a normal link like `nodejs.org/en/download` and a phishing page on a hacked website look almost the same. Changing the data moved the mistakes around more than it removed them. So we kept the original model, which makes the fewest wrong calls. Full details are in `results/summary.md`.

## 8. Limitations

| Limitation | Example | Why |
|---|---|---|
| Phishing on normal or hacked websites can look safe | a fake login page at `some-shop.com/...` | the text alone looks innocent |
| One-character look-alikes | `paypa1.com` | almost identical text to `paypal.com` |
| Random IDs look suspicious | YouTube `?v=dQw4w9WgXcQ` | phishing links carry random tokens too |
| Brand bias | `amazon.in/deals` | "amazon" appears mostly in phishing examples |
| New attack styles | new DGA families | the model only knows the patterns it was shown; it needs retraining |
| Labels in public datasets are noisy | phishing links labelled "benign" | we filter the obvious ones, but not all |

## 9. Glossary

| Term | Meaning |
|---|---|
| **Phishing** | a fake website made to steal login details or money |
| **DGA** | Domain Generation Algorithm: malware that invents new random website names every day |
| **Registered domain** | the "real" website part of a link: in `login.paypal.co.uk/abc` it's `paypal.co.uk` |
| **Subdomain** | the part before the registered domain: `login` in `login.paypal.co.uk` |
| **Embedding** | a learned list of numbers that represents each character |
| **CNN** | Convolutional Neural Network: slides small pattern detectors over the input |
| **LSTM** | Long Short-Term Memory: reads a sequence step by step and remembers context |
| **Epoch** | one full pass over the training data |
| **Overfitting** | memorising the training examples instead of learning general patterns |
| **Early stopping** | stop training when the validation score stops improving |
| **Softmax** | turns raw scores into probabilities that add up to 1 |
| **Macro F1** | the F1 score averaged equally over all classes |
| **Occlusion** | explaining a prediction by hiding parts of the input and watching the score change |
