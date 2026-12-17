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

## Fix: trusted-website list and look-alike check

The experiment above showed that retraining can't stop the model calling famous sites phishing: from the text alone, `amazon.in/deals` looks like a phishing page. Browsers and DNS filters solve this with a list of known websites, so the website now checks every link in this order:

1. **Trusted website → Safe.** The 10,000 most popular websites from the Tranco list, minus "open platforms" where anyone can publish a page or a short link (website builders like weebly.com, link shorteners like bit.ly, cloud storage, free DNS names like mooo.com). For Google, Microsoft and Adobe only the user-content hosts are removed (`docs.google.com`, `sites.google.com`, `forms.office.com`...), so Gmail stays trusted but Google Forms phishing does not. The list is in `models/trusted_sites.json`, made by `api/build_trusted_list.py`.
2. **Look-alike → Phishing.** The website name is compared with the 1,000 most popular websites after undoing the character swaps scammers use (0→o, 1→l, 3→e, 4→a, 5→s, 7→t, rn→m, vv→w). This catches `paypa1.com`, `g00gle.com`, `arnazon.in` and `secure-0utlook-login.web.app`. We also tried allowing any one-letter change, but it flagged 46 safe links (`hinton.ca` for hilton.com, `charge.com` for change.org), so it was not kept.
3. **Famous address in front of another website → Phishing.** `mail.google.com.session-verify.ru` is really the website `session-verify.ru`, and `paypal.com-account-verify.secure-signin.top` is `secure-signin.top`. Browsers also ignore everything before an `@`, so `paypal.com@evil.ru` goes to `evil.ru`. A famous address only counts when more of the name follows it, so `aflam-live.com` is not a fake `live.com`. A regional site with the same name (`ancestry.com.au`) is not a fake `ancestry.com` either.
4. **Anything else → the model**, as before.

**Results:**

| | Model only | With the two checks |
|---|--:|--:|
| 26 real-world links: right / Not sure / wrong | 11 / 11 / 4 | **23 / 3 / 0** |
| Test-set accuracy (CNN+LSTM, no Not-sure rule) | 0.7436 | 0.7348 (about 0.745 with the 141 wrong labels below fixed) |
| Phishing / malware test links wrongly trusted | – | 4 of 8,922 |

The test score doesn't improve because the test set is mostly small websites that aren't on any popular list. The checks matter for the links people actually paste.

**The fake-address check found wrong labels in the data.** It flags 974 links labelled Safe across train, validation and test, and every one we inspected is phishing: `paypal.com.cgi-bin.webscr.cmd.login-submit...locksnote.com`, `signin.ebay.co.uk.trinoesis.com`, `ssl.allegro.pl.crk4.com`, `mail.yahoo.com.ssza.nl`. They come from the "benign" ISCX list. Most (863) imitate PayPal. In the test set, 141 of them are labelled Safe, so the check is counted as "wrong" on them and the test accuracy drops by about 1 point. This is also why the model itself trusts fake subdomains: it was trained on hundreds of them labelled Safe. Relabelling these 974 links and retraining is the next fix to try.

**How fair is the "4 wrongly trusted" number?** The open platforms found in the data were taken only from train and validation. But a first version let **491** test phishing links through (mostly on weebly.com, tw1.ru, aliyuncs.com and myportfolio.com, which only appear in the test split). These were added to the hand-written open-platform list after seeing that, so the 4 is optimistic: a new free hosting service that isn't on the list will be trusted until it's added.

## More checks (ideas from Second Look)

We compared LinkGuard with "Second Look", a rule-based checker built on a word-count + logistic-regression model. On our test set it let 73% of phishing and 94% of malware through as safe, so we did not switch. But some of its checks fill real gaps, so we added them before the model and measured each one on the whole dataset first:

| Check | Answer | Phishing links it fires on | Safe links it fires on |
|---|---|--:|--:|
| Raw IP address instead of a name (`45.33.12.8/login`) | Phishing | 170 | 0 |
| Foreign look-alike letters (`раypal.com` with Cyrillic р and а) | Phishing | 29 | 3 (look suspicious themselves) |
| Brand name in someone else's website (`hdfc-netbanking-update.web.app`, `chase.1tt.net`) | Phishing | 955 | 1,467, nearly all mislabelled PayPal/eBay phishing (see above) |
| Redirect to a dangerous website (`?url=https://evil.ru`) | the destination's answer | 63 | 1 |
| Link shortener (`bit.ly/3abcde`) | Not sure | 257 | 0 |

Choices we made after measuring:
- **The brand check skips the brand's own regional websites** (`google.com.uy`, `hsbc.com.hk`, `dhl.es`), and "telegram" was removed from the brand list because of `blogs.star-telegram.com`.
- **A redirect can only raise suspicion.** The first version checked only the destination, and phishing pages like `129.226.211.41/interactivelogin?continue=https://accounts.google.com` were called Safe because Google is trusted. Fake login pages add real addresses on purpose, so a safe-looking destination is now ignored.
- **Shorteners give Not sure, not the model's answer.** In this dataset every shortener link is phishing, so the model learned "bit.ly = phishing", which would be wrong for most real bit.ly links. This costs 67 test phishing links that the model had caught.

**Test-set results (13,422 links):**

| | Before these checks | After |
|---|--:|--:|
| Phishing passed as Safe | 819 | 813 |
| Phishing called Phishing | 2,025 | 2,004 (67 shorteners became Not sure) |
| Safe called Phishing | 298 | 377 (the extra 79 are mislabelled phishing caught by the brand check) |
| 26 real-world links: right / Not sure / wrong | 23 / 3 / 0 | 23 / 3 / 0 |

On a test set with correct labels, the brand check would count as an improvement. On these labels it looks like more false alarms.

## Limitations

- The model only sees the **text of the link**, not the page. A phishing site on a normal-looking domain looks safe. Phishing → Safe is the most common error (1,497 of the 2,980 test mistakes for the CNN).
- **Look-alike subdomains fool the model.** `mail.google.com.session-verify.ru` (a fake Gmail page on a Russian website) is called Safe by the CNN+LSTM, because the text starts with a real Google address and the training data has hundreds of such fakes labelled Safe. The website now catches it with the fake-address check, but only for the 1,000 most popular websites.
- **Random codes look suspicious.** Real links with long random IDs (YouTube videos, Instagram posts, Claude sessions) are often flagged as phishing, because phishing links carry random tokens too.
- **Brand names scammers copy** (for example "amazon") look suspicious even on the real site.
- **One-character look-alikes** like `paypa1.com` or `g00gle.com` are called Safe by the model. The look-alike check now catches character swaps like these, but not other one-letter changes (`paypai.com`).
- **Phishing on hacked websites** looks safe, for example `phlebolog.com.ua/libraries/joomla/results.php` (Safe 92%): the training data has almost no phishing of this kind, and "joomla" only appears in safe links.
- **The public data has wrong labels:** about 1 in 16 "benign" URLs from the ISCX list are really phishing (see the experiment above).
- **Training was unstable** for CNN+LSTM: its validation loss started rising after epoch 2, so early stopping ended it at epoch 4. Re-running training can give somewhat different results.
- New phishing styles and new DGA families may need retraining.
- **The trusted list only covers popular websites.** A real but small website (or `netbanking.hdfcbank.com`, which is not in the top 10,000) still goes to the model. A phishing page on a free hosting service that isn't in the open-platform list would be trusted.
- **Brand names as subdomains of partner sites** (`aol.sportingnews.com`) are called Phishing by the brand check.
