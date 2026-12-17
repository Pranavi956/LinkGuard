# LinkGuard: Detecting Phishing URLs and Malware Domains with Deep Learning

> **Instructions for Claude Code:** read this whole file, then build the project exactly as described. Keep it **simple**: no extra features beyond what's listed here. Work step by step. After each step, show me a short summary and wait for me to say "continue".

---

## 1. Problem statement

Based on two real hackathon problems:
- **SIH 2025, PS 25159:** Real-Time AI/ML-Based Phishing Detection and Prevention System
- **Hackathon problem on DNS filtering:** blocking malicious domains so malware can't connect to its attacker's server

**The problem:**
1. **Phishing:** fake links (for example a fake SBI KYC page) trick people into giving passwords and OTPs.
2. **Malware domains:** infected computers secretly connect to attackers using random, machine-made website names (for example `xk2j9qpl3vbn.com`). These come from a Domain Generation Algorithm (DGA) and change daily, so blocklists can't keep up.

**Goal:** build **one deep learning model** that reads a link or domain **character by character** and classifies it as one of 3 classes:

| Class | Meaning | Example |
|---|---|---|
| 0: Safe | Normal website | `google.com`, `https://www.amazon.in/deals` |
| 1: Phishing | Fake website stealing data | `sbi-kyc-update.in-verify.xyz/login` |
| 2: Malware domain | Infected computer calling its attacker | `xk2j9qpl3vbn.com` |

The model is trained **from scratch** (it's small and trains quickly). No pretrained model is needed.

---

## 2. Datasets

| Purpose | Dataset | How to get it |
|---|---|---|
| Phishing + safe URLs | **PhiUSIIL Phishing URL Dataset** (UCI, ID 967) | `pip install ucimlrepo` → `fetch_ucirepo(id=967)`, or download the CSV from the UCI site. Use only the `URL` and `label` columns. **In this dataset label 1 = legitimate, 0 = phishing.** |
| Malware (DGA) domains | **UMUDGA** (University of Murcia, Mendeley Data) | Download the domain-list files. If it can't be downloaded automatically, **stop and tell me**, and I'll download it manually into `data/raw/umudga/`. |
| Safe domains | **Tranco top 1M list** | Download from tranco-list.eu. If it can't be downloaded automatically, **stop and tell me**. |
| Safe URLs **with paths** | **Malicious URLs dataset** (Kaggle, `sid321axn/malicious-urls-dataset`; benign URLs from ISCX-URL2016) | Download `malicious_phish.csv` from Kaggle into `data/raw/benign_urls/`. Use only rows with `type == "benign"` whose URL has a path. Added because PhiUSIIL's legitimate URLs and Tranco are all bare domains, which taught the model that "has a path = phishing". |

**Sampling (keeps training fast):**
- Safe: 30,000 total (7,500 legitimate URLs from PhiUSIIL + 7,500 domains from Tranco + 15,000 benign URLs: 12,000 with a subdomain and 3,000 with an ID-style path, at most 3 per website)
- Phishing: 30,000 URLs from PhiUSIIL
- Malware: 30,000 domains from UMUDGA, sampled evenly across families

**Safety rule:** never open, visit, fetch or look up any URL or domain. Treat everything as **plain text only**.

---

## 3. Steps

### Step 1: Setup
- Create the folder structure (section 5), `requirements.txt` and `.gitignore`.
- Libraries: `pandas`, `numpy`, `scikit-learn`, `tensorflow`, `matplotlib`, `seaborn`, `ucimlrepo`, `tldextract`, `fastapi`, `uvicorn`. The website uses Node.js 18+ (React, Vite, Tailwind).

### Step 2: Load and prepare data (`notebooks/01_prepare_data.ipynb`)
1. Load the 3 sources and assign labels: 0 = safe, 1 = phishing, 2 = malware.
2. Clean the text: lowercase, strip whitespace, remove `http://`, `https://` and `www.` (so the model can't cheat using these).
3. Remove duplicates.
4. Split into train / validation / test = 70 / 15 / 15, stratified by class.
   - Keep each website (registered domain, using `tldextract`) in **only one** split, so the model is tested on websites it has never seen.
5. Save to `data/processed/train.csv`, `val.csv` and `test.csv`.
6. Print the class counts for each split.

### Step 3: Baseline model (`notebooks/02_baseline.ipynb`)
- Extract simple features from each text: length, number of digits, number of dots, number of hyphens, number of special characters, digit ratio, vowel ratio, character entropy, and whether it contains words like `login`, `verify`, `secure`, `account`, `update`, `kyc`, `bank`.
- Train a **Random Forest** classifier.
- Save the results (section 4).

### Step 4: Deep learning models (`notebooks/03_train_dl.ipynb`)
**Preprocessing:**
- Character-level tokenisation: each character becomes an integer (Keras `Tokenizer(char_level=True)` or a simple dictionary).
- Pad or cut every sequence to **max length = 150**.

**Train 3 models** (TensorFlow/Keras), all ending in `Dense(3, activation="softmax")`:

| Model | Layers |
|---|---|
| **CNN** | Embedding(vocab, 32) → Conv1D(128, kernel 3, relu) → GlobalMaxPooling1D → Dense(64, relu) → Dropout(0.3) → Dense(3, softmax) |
| **LSTM** | Embedding(vocab, 32) → Bidirectional(LSTM(64)) → Dense(64, relu) → Dropout(0.3) → Dense(3, softmax) |
| **CNN + LSTM (main model)** | Embedding(vocab, 32) → Conv1D(128, kernel 3, relu) → MaxPooling1D(2) → Bidirectional(LSTM(64)) → Dense(64, relu) → Dropout(0.3) → Dense(3, softmax) |

**Training settings:**
- Loss: `sparse_categorical_crossentropy`; optimiser: Adam; batch size 128; up to 10 epochs.
- `EarlyStopping` on validation loss (patience 2, restore best weights).
- Fixed random seed (42).
- Save each trained model to `models/` and the tokeniser to `models/tokenizer.json`.
- Save training curves (accuracy and loss per epoch) to `results/`.

### Step 5: Evaluation (`notebooks/04_evaluate.ipynb`)
For all 4 models (Random Forest, CNN, LSTM, CNN+LSTM), on the **test set**:
- Accuracy, plus precision, recall and F1 **per class**
- Confusion matrix (saved as an image)
- One comparison table saved to `results/model_comparison.csv`
- A bar chart comparing the F1 scores of all models

Also print **10 examples the best model got wrong**, to discuss in the report.

### Step 6: Demo website (`api/server.py` + `web/`)
A React website (light UI, gradient background) talking to a small Python API that runs the model:
- A text box: "Paste a URL or domain"
- A "Check" button
- Shows: the predicted class (✅ Safe / 🚨 Phishing / 🚨 Malware domain), with the probability for each class as a bar chart
- Uses the best saved model (CNN+LSTM)
- Before the model, checks a **trusted-website list** (top 10,000 Tranco websites minus "open platforms" where anyone can publish, such as weebly.com or bit.ly) a **look-alike check** (`paypa1.com`, `g00gle.com`) and a **fake-address check** (`mail.google.com.session-verify.ru`, `paypal.com@evil.ru`). Also checks raw IP addresses, foreign look-alike letters (`раypal.com` in Cyrillic), brand names in someone else's website (`hdfc-netbanking-update.web.app`), hidden redirects (`?url=https://...`) and link shorteners. Trusted websites are Safe, look-alikes, fake addresses, IP addresses and copied brand names are Phishing, shorteners are Not sure, everything else goes to the model. The list is made by `api/build_trusted_list.py`.
- **Never opens the URL**; it only analyses the text
- Include 5 example buttons (2 safe, 2 phishing, 1 malware) so the demo is easy
- A **History** page (switch at the top): every checked link with its answer and time, filters by answer, click a row to see its full result again, delete one or clear all. Saved only in the browser (`localStorage`), newest 100 kept.

Run with: `python api/server.py`, then open http://localhost:8000 (after building the website once, see section 6).

### Step 7: Write a summary (`results/summary.md`)
- Dataset sizes
- The model comparison table
- The best model, and why
- 3–4 lines on limitations (for example: the model only sees the link text and not the page; new attack styles may need retraining)

---

## 4. Outputs expected in `results/`
- `model_comparison.csv`
- `f1_comparison.png`
- `confusion_matrix_<model>.png` (one per model)
- `training_curves_<model>.png` (for the 3 deep learning models)
- `summary.md`

---

## 5. Folder structure

```
linkguard/
├── README.md
├── requirements.txt
├── data/
│   ├── raw/            # downloaded datasets (not committed)
│   └── processed/      # train.csv, val.csv, test.csv
├── notebooks/
│   ├── 01_prepare_data.ipynb   # Step 2: load, clean, split
│   ├── 02_baseline.ipynb       # Step 3: Random Forest
│   ├── 03_train_dl.ipynb       # Step 4: CNN, LSTM, CNN+LSTM
│   └── 04_evaluate.ipynb       # Step 5: test-set comparison
├── models/             # saved models + tokenizer
├── results/            # charts, tables, summary
├── api/
│   ├── server.py       # Python API: runs the model, serves the website
│   └── build_trusted_list.py  # makes models/trusted_sites.json
└── web/                # React website (Vite + Tailwind)
    └── src/App.tsx     # Check page (+ HistoryPage.tsx, history.ts, labels.ts)
```

---

## 6. How to run (final)

```bash
pip install -r requirements.txt
```

**UMUDGA has to be downloaded by hand** (Mendeley Data blocks automated downloads). From https://data.mendeley.com/datasets/y8ph45msv8/1, download `Fully Qualified Domain Names/<family>/list/1000.txt` for each malware family and save it as `data/raw/umudga/<family>.txt`. An identical copy is on Kaggle (`saurabhshahane/domain-generation`). PhiUSIIL and Tranco are downloaded automatically by Notebook 1.

**The safe-URLs-with-paths file also has to be downloaded by hand** (free Kaggle login): from https://www.kaggle.com/datasets/sid321axn/malicious-urls-dataset, download and unzip `malicious_phish.csv` into `data/raw/benign_urls/`.

Then open Jupyter from the `notebooks/` folder and run the notebooks in order (Run All):

```bash
cd notebooks
jupyter notebook
```

1. `01_prepare_data.ipynb`
2. `02_baseline.ipynb`
3. `03_train_dl.ipynb` (about 12 minutes on a 4-core CPU)
4. `04_evaluate.ipynb`

Finally, the demo website. Build it once (needs Node.js 18+), from the `linkguard/` folder:

```bash
cd web
npm install
npm run build
cd ..
```

The trusted-website list (`models/trusted_sites.json`) is already included. To rebuild it (for example with a newer Tranco list), run:

```bash
python api/build_trusted_list.py
```

Then start the server, which runs the model and serves the website:

```bash
python api/server.py
```

Open http://localhost:8000.

**Changing the website?** Run the API in one terminal (`python api/server.py`) and `npm run dev` inside `web/` in a second terminal, then open http://localhost:5173. The page reloads as you edit `web/src/App.tsx`.

---

## 7. Rules for Claude Code
- Keep the code **simple and readable**, with comments explaining each step (this is a student project that will be presented).
- Don't add features that aren't in this README.
- If a dataset needs a manual download or login, **stop and tell me exactly what to do**.
- Training must run on a normal laptop CPU within about 30 minutes in total. Reduce sample sizes if needed, and tell me.
- Start with Step 1 and Step 2, then stop and report.
