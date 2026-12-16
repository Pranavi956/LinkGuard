# LinkGuard: Results summary

## Dataset sizes

| Class | Source | Rows |
|---|---|---|
| 0: Safe | 7,500 legitimate URLs from PhiUSIIL + 7,500 domains from Tranco top 1M + 15,000 benign URLs (Kaggle Malicious URLs dataset: 12,000 with a subdomain, 3,000 with an ID-style path, at most 3 per website) | 29,999 |
| 1: Phishing | PhiUSIIL phishing URLs | 29,999 |
| 2: Malware domain | UMUDGA: 600 domains from each of 50 DGA families | 30,000 |
| **Total** | after cleaning and removing duplicates | **89,998** |

One text appeared with two different labels and was removed.

| Split | Safe | Phishing | Malware | Total |
|---|---|---|---|---|
| Train (70%) | 20,999 | 21,155 | 21,000 | 63,154 |
| Validation (15%) | 4,500 | 4,422 | 4,500 | 13,422 |
| Test (15%) | 4,500 | 4,422 | 4,500 | 13,422 |

Each website (registered domain) is in only one split, so the test set contains only websites the models never saw.

### Why the Safe class is built this way

PhiUSIIL's legitimate URLs and Tranco are all bare domains (`site.com`). With only those, the model learned shortcuts:

- **"has a path → phishing"**: `amazon.in/deals` was flagged.
- **"has a subdomain → phishing"**: before this change, only 5% of safe training links had a subdomain, against 53% of phishing links. `mail.google.com` and `in.pinterest.com` were flagged.
- **"has an ID → phishing"**: links like `/pin/705165254201439234` were flagged.

Adding real safe URLs with paths, subdomains and IDs removes these shortcuts, so the model has to learn what actually makes a link dangerous.

## Model comparison (test set)

| Model | Accuracy | Safe F1 | Phishing F1 | Malware F1 | Macro F1 |
|:--|--:|--:|--:|--:|--:|
| Random Forest (baseline) | 0.666 | 0.634 | 0.574 | 0.757 | 0.655 |
| **CNN** | **0.778** | **0.759** | **0.686** | **0.880** | **0.775** |
| LSTM | 0.749 | 0.732 | 0.634 | 0.859 | 0.742 |
| CNN+LSTM | 0.744 | 0.715 | 0.657 | 0.843 | 0.739 |

Precision and recall for every class are in `model_comparison.csv`.

**Share of safe test links correctly called Safe (CNN+LSTM):** bare domains 0.695, with a path 0.908, with a subdomain 0.841, with an ID in the path 0.932.

## Real-world check (26 well-known links, never used for training)

Notebook 4 also tests a short list of real links people use every day (Gmail, Google Docs, Pinterest, YouTube, GitHub, IRCTC, SBI…) plus made-up phishing and malware examples.

| | Previous version (CNN+LSTM) | This version: CNN | **This version: CNN+LSTM** |
|---|--:|--:|--:|
| Total correct | 14 / 26 | 15 / 26 | **18 / 26** |
| Real safe sites called Safe | 7 / 18 | 8 / 18 | **11 / 18** |
| Threats caught | 7 / 8 | 7 / 8 | 7 / 8 |

## Which model, and why

- **On the test set, the CNN is best** (accuracy 77.8%, macro F1 0.775). It is also the fastest to train (about 1 minute).
- **The demo website uses CNN+LSTM**, because it handles real everyday links best: 18 of 26 correct, including Gmail, Google Docs, Google Drive, Pinterest, IRCTC, LinkedIn, Outlook and SBI.
- All three deep learning models beat the hand-made-feature Random Forest by 9 to 12 points of macro F1.

**Why the test score is lower than the previous version (80.7%):** the previous version could use the subdomain, path and ID shortcuts above, which happened to work on this dataset but failed on real links. Removing them made the test harder and the score lower, but the model is more useful on links people actually paste.

## "Not sure" answers and highlights on the website

The website does not always pick a class. It says **Not sure** when:
- the CNN (used as a second opinion) disagrees with the CNN+LSTM, or
- no class reaches 50%.

On the test set this marks 24% of links as Not sure. The links it does answer are right **85%** of the time (74% without the rule). False phishing alarms on safe links drop from 484 to 162. For example, `nodejs.org/en/download`, `amazon.in/deals` and `github.com/nodejs/node` are now Not sure instead of Phishing. The fake PayPal and SBI links are still called Phishing.

The cost: some real phishing links are now Not sure instead of Phishing (2,023 of 4,422 phishing test links are still caught as Phishing; 2,494 were before).

**Highlights:** for each word of the link, the website removes that word and runs the model again. If the model then leans clearly less towards Phishing or Malware (a log-odds drop of at least 0.3), the word is highlighted. Example: in `nodejs.org/en/download` the word `download` is what made it look like phishing.

## Experiment: retraining with different data (not kept)

We tried to fix three problems by changing the data and retraining. **The original models were kept**, because neither retrain was clearly better on everyday links.

**What we found in the data:**
- `apple.com`, `google.com` and `paypal.com` were **not in the data at all**. The Tranco websites were picked at random from 1 million, so the most famous sites were almost never chosen.
- About **1 in 16 "benign" URLs from the Kaggle/ISCX list were really phishing**, for example `paypal.com.us.cgi-bin.webscr.cmd.login.submit...` and `ebaylogin.phpnet.us/ebay.html`. This teaches the model that look-alike links are safe.
- Phishing pages hidden on **hacked websites** (`phlebolog.com.ua/libraries/joomla/results.php`) were missing. The word "joomla" only appeared in safe links.

**What we changed:**
- **Retrain 1:**
  - always include the 3,000 most popular Tranco websites,
  - drop safe URLs that mention a copied brand (PayPal, Apple, SBI…) without being on that brand's website (11,189 removed),
  - add 10,000 phishing URLs from the Kaggle file, mostly on hacked websites.
- **Retrain 2:** the same, plus 6,000 safe URLs shaped like `site.com/normal/path`.

**Results, as shown on the website (with the Not-sure rule):**

| Link | Original (kept) | Retrain 1 | Retrain 2 |
|---|---|---|---|
| `apple.com` | Safe 65% | Safe 75% | Not sure |
| `nodejs.org/en/download` | Not sure | Phishing 99% (wrong) | Not sure |
| `amazon.in/deals` | Not sure | Phishing 100% (wrong) | Not sure |
| `github.com/nodejs/node` | Not sure | Phishing 94% (wrong) | Not sure |
| `paypa1.com` (fake) | Safe (wrong) | Safe (wrong) | Not sure |
| `phlebolog.com.ua/libraries/joomla/results.php` (fake) | Safe (wrong) | Not sure | Safe (wrong) |
| `mail.google.com.session-verify.ru/auth/signin` (fake) | Not sure | **Phishing 99%** | Safe (wrong) |
| **26 real-world links: right / Not sure / wrong** | 11 / 11 / **4** | 13 / 5 / 8 | 13 / 6 / 7 |

**What happened:**
- **Retrain 1** learned to catch look-alikes and hacked websites, but it also learned a new shortcut: the hacked-site phishing links look like `site.com/some/path`, so "normal website + path = phishing". It flagged nodejs, amazon and github with high confidence.
- **Retrain 2** added safe links of that same shape. The classes then overlapped so much that the validation loss started rising after 1–2 epochs, and early stopping ended training at epoch 3. The model became unsure about almost everything.

**Lesson:** from the text alone, `nodejs.org/en/download` and a phishing page at `hacked-shop.com.ua/libraries/joomla/results.php` look almost the same. Changing the data moved the mistakes around more than it removed them. Catching phishing on hacked websites needs information the text doesn't have, such as the page content or the domain's age and reputation.

## Limitations

- The model only sees the **text of the link**, not the page. A phishing site on a normal-looking domain looks safe. Phishing → Safe is the most common error (1,497 of the 2,980 test mistakes for the CNN).
- **Look-alike subdomains fool it.** `mail.google.com.session-verify.ru` (a fake Gmail page on a Russian website) is called Safe by the CNN+LSTM, because the text starts with a real Google address. (The website now shows Not sure for it, because the CNN disagrees.) This is a common scammer trick.
- **Random codes look suspicious.** Real links with long random IDs (YouTube videos, Instagram posts, Claude sessions) are often flagged as phishing, because phishing links carry random tokens too.
- **Brand names scammers copy** (for example "amazon") look suspicious even on the real site.
- **One-character look-alikes** like `paypa1.com` (a 1 instead of an l) or `g00gle.com` are called Safe: the text is almost identical to the real site.
- **Phishing on hacked websites** looks safe, for example `phlebolog.com.ua/libraries/joomla/results.php` (Safe 92%): the training data has almost no phishing of this kind, and "joomla" only appears in safe links.
- **The public data has wrong labels:** about 1 in 16 "benign" URLs from the ISCX list are really phishing (see the experiment above).
- **Training was unstable** for CNN+LSTM: its validation loss started rising after epoch 2, so early stopping ended it at epoch 4. Re-running training can give somewhat different results.
- New phishing styles and new DGA families may need retraining.
