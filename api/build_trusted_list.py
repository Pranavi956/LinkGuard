"""Build models/trusted_sites.json: the list of well-known websites LinkGuard trusts.

Why: from the text alone the model can't tell that amazon.in or github.com are real,
so it often calls them phishing. Real tools (browsers, DNS filters) check a list of
known websites first and only guess about unknown links. We do the same.

How the list is made:
  1. Take the 10,000 most popular websites from the Tranco list.
  2. Remove "open platforms": websites where ANYONE can make a page or a short link
     (website builders, link shorteners, cloud storage, free DNS...). Scammers put
     phishing pages there, so being on weebly.com or bit.ly says nothing about safety.
     They come from a hand-written list below, plus every popular website that hosts
     a phishing or malware link in our train or validation data.
  3. Big brands that also host user pages (Google Docs, Google Sites...) stay trusted,
     but only those user-page hosts are removed (docs.google.com, sites.google.com...).

Run once (uses data/raw/tranco/top-1m.csv, downloaded by Notebook 1):
    python api/build_trusted_list.py
"""
import json
import re
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd
import tldextract

ROOT = Path(__file__).resolve().parent.parent
TRANCO_CSV = ROOT / "data" / "raw" / "tranco" / "top-1m.csv"
TRANCO_URL = "https://tranco-list.eu/top-1m.csv.zip"
PROCESSED = ROOT / "data" / "processed"
OUTPUT = ROOT / "models" / "trusted_sites.json"

N_TRUSTED = 10_000

# Websites where anyone can publish a page, a file, a form or a short link.
# Grouped by kind; the whole website is NOT trusted.
OPEN_PLATFORMS = [
    # link shorteners and link pages
    "bit.ly", "bitly.com", "tinyurl.com", "t.co", "goo.gl", "is.gd", "v.gd", "ow.ly", "buff.ly",
    "cutt.ly", "rebrand.ly", "shorturl.at", "t.ly", "tiny.cc", "rb.gy", "s.id", "clck.ru",
    "lnkd.in", "qrco.de", "bl.ink", "adf.ly", "linktr.ee", "page.link", "app.link", "forms.gle",
    "1drv.ms",
    # website builders and free blogs
    "weebly.com", "weeblysite.com", "wixsite.com", "godaddysites.com", "myportfolio.com",
    "jimdosite.com", "jimdofree.com", "mystrikingly.com", "strikingly.com", "webnode.page",
    "webs.com", "tripod.com", "site123.me", "squarespace.com", "business.site", "wordpress.com",
    "tumblr.com", "wikidot.com", "gitbook.io", "notion.site", "webflow.io", "carrd.co",
    "at.ua", "ucoz.ru", "narod.ru", "free.fr", "beacons.ai",
    # web hosting and cloud storage
    "000webhostapp.com", "myftpupload.com", "secureserver.net", "wpengine.com",
    "cloudwaysapps.com", "tw1.ru", "tmweb.ru", "timeweb.ru", "beget.tech", "mybluehost.me",
    "webhostbox.net", "appdomain.cloud", "aliyuncs.com", "myqcloud.com", "myhuaweicloud.com",
    "oraclecloud.com", "windows.net", "azurewebsites.net", "amazonaws.com", "backblazeb2.com",
    "wasabisys.com", "b-cdn.net", "rackcdn.com", "kxcdn.com", "ipfs.io", "pinata.cloud",
    "dweb.link", "dropboxusercontent.com", "box.com", "sharepoint.com",
    # free DNS names and tunnels (also used by malware)
    "mooo.com", "afraid.org", "duckdns.org", "dynu.com", "ddns.net", "hopto.org", "zapto.org",
    "sytes.net", "no-ip.org", "dyndns.org", "sslip.io", "nip.io", "ngrok.io", "ngrok-free.app",
    "trycloudflare.com",
    # e-mail marketing and click-tracking redirects
    "doubleclick.net", "awstrack.me", "sendgrid.net", "mjt.lu", "getresponse.com",
    "cleverreach.com", "soundestlink.com", "list-manage.com", "hsforms.com", "sibforms.com",
    "pphosted.com",
    # online forms
    "jotform.com", "typeform.com", "formstack.com", "airtable.com", "zendesk.com",
    # domain parking
    "dynadot.com", "bodis.com",
]

# Big brands: the website stays trusted, only the hosts where users publish are removed
BIG_BRANDS = {"google.com", "microsoft.com", "live.com", "office.com", "outlook.com", "adobe.com"}
OPEN_HOSTS = [
    "docs.google.com", "sites.google.com", "drive.google.com", "script.google.com",
    "storage.cloud.google.com", "translate.google.com", "accounts.google.com",
    "forms.office.com", "onedrive.live.com",
    "spark.adobe.com", "express.adobe.com", "indd.adobe.com", "acrobat.adobe.com",
]

# include_psl_private_domains: "att457.weebly.com"-style user sites on platforms that are
# on the Public Suffix List (web.app, github.io, blogspot.com...) count as their own website
extractor = tldextract.TLDExtract(suffix_list_urls=(), include_psl_private_domains=True)


def host_of(text):
    """'paypal.com@evil.ru/x' -> 'evil.ru' (the browser goes to the part after @)."""
    host = re.split(r"[/?#\\]", text, maxsplit=1)[0]
    return host.rsplit("@", 1)[-1].split(":")[0].strip(".")


def website_of(text):
    """'mail.google.com/mail' -> 'google.com'. '' if there is no known ending (e.g. an IP)."""
    parts = extractor(host_of(text))
    return f"{parts.domain}.{parts.suffix}" if parts.domain and parts.suffix else ""


def main():
    # 1. The most popular websites, most popular first
    if not TRANCO_CSV.exists():
        print("Downloading", TRANCO_URL)
        TRANCO_CSV.parent.mkdir(parents=True, exist_ok=True)
        zip_path = TRANCO_CSV.parent / "download.zip"
        urllib.request.urlretrieve(TRANCO_URL, zip_path)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(TRANCO_CSV.parent)
    tranco = pd.read_csv(TRANCO_CSV, header=None, names=["rank", "domain"], nrows=N_TRUSTED)
    # Entries that are themselves "endings" (github.io, blogspot.com...) give '' and are dropped
    popular = [w for w in dict.fromkeys(tranco["domain"].map(website_of)) if w]

    # 2. Popular websites that host phishing or malware in the train/validation data
    #    (not the test data, so the test set can still check the list fairly)
    seen = pd.concat([pd.read_csv(PROCESSED / f"{name}.csv", keep_default_na=False) for name in ["train", "val"]])
    bad = seen[seen["label"] > 0].copy()
    bad["website"] = bad["text"].map(website_of)
    bad["host"] = bad["text"].map(host_of)
    bad = bad[bad["website"].isin(set(popular))]
    found_platforms = set(bad.loc[~bad["website"].isin(BIG_BRANDS), "website"])
    found_hosts = set(bad.loc[bad["website"].isin(BIG_BRANDS), "host"]) - BIG_BRANDS

    open_platforms = set(OPEN_PLATFORMS) | found_platforms
    open_hosts = sorted(set(OPEN_HOSTS) | found_hosts)
    trusted = [w for w in popular if w not in open_platforms]

    print(f"Popular websites:            {len(popular):,}")
    print(f"Open platforms removed:      {len(popular) - len(trusted):,} "
          f"({len(found_platforms)} found in the train/val data)")
    print(f"Trusted websites:            {len(trusted):,}")
    print(f"Big-brand hosts not trusted: {', '.join(open_hosts)}")

    OUTPUT.write_text(json.dumps({
        "about": f"Top {N_TRUSTED:,} Tranco websites minus open platforms. Made by api/build_trusted_list.py",
        "trusted": trusted,        # most popular first
        "open_hosts": open_hosts,  # hosts on trusted websites where anyone can publish
    }, indent=0))
    print("Saved", OUTPUT)

    # 3. Check on the test set (never used to build the list)
    test = pd.read_csv(PROCESSED / "test.csv", keep_default_na=False)
    trusted_set, open_set = set(trusted), set(open_hosts)
    test["trusted"] = [website_of(t) in trusted_set and host_of(t) not in open_set for t in test["text"]]
    print("\nTest links on a trusted website, per class:")
    for label, name in enumerate(["Safe", "Phishing", "Malware"]):
        rows = test[test["label"] == label]
        print(f"  {name:8} {rows['trusted'].sum():5,} of {len(rows):,}")
    leaks = test[(test["label"] > 0) & test["trusted"]]
    if len(leaks):
        print("Phishing/malware test links that would be trusted, by website:")
        print(leaks["text"].map(website_of).value_counts().to_string())


if __name__ == "__main__":
    main()
