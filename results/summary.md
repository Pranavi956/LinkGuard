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

## Limitations

- The model only sees the **text of the link**, not the page. A phishing site on a normal-looking domain looks safe. Phishing → Safe is the most common error (1,497 of the 2,980 test mistakes for the CNN).
- **Look-alike subdomains fool it.** `mail.google.com.session-verify.ru` (a fake Gmail page on a Russian website) is called Safe, because the text starts with a real Google address. This is a common scammer trick.
- **Random codes look suspicious.** Real links with long random IDs (YouTube videos, Instagram posts, Claude sessions) are often flagged as phishing, because phishing links carry random tokens too.
- **Brand names scammers copy** (for example "amazon") look suspicious even on the real site.
- **Training was unstable** for CNN+LSTM: its validation loss started rising after epoch 2, so early stopping ended it at epoch 4. Re-running training can give somewhat different results.
- New phishing styles and new DGA families may need retraining.
