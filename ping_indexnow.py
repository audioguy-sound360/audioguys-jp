#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ping IndexNow (Bing / Yandex / Seznam and partners) with every URL in sitemap.xml.

Usage:
    python3 ping_indexnow.py            # submit all sitemap URLs
    python3 ping_indexnow.py URL [URL]  # submit only these URLs
    python3 ping_indexnow.py --dry-run  # print what would be sent

Reads the key from indexnow.key and expects <key>.txt at the site root.
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = "https://audioguys.jp"
ENDPOINT = "https://api.indexnow.org/indexnow"


def sitemap_urls():
    xml = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    return re.findall(r"<loc>(.*?)</loc>", xml)


def main():
    args = [a for a in sys.argv[1:]]
    dry = "--dry-run" in args
    args = [a for a in args if not a.startswith("--")]
    key = (ROOT / "indexnow.key").read_text(encoding="utf-8").strip()
    urls = args or sitemap_urls()
    payload = {
        "host": "audioguys.jp",
        "key": key,
        "keyLocation": f"{SITE}/{key}.txt",
        "urlList": urls,
    }
    print(f"IndexNow: {len(urls)} URL(s), key {key}")
    if dry:
        print(json.dumps(payload, ensure_ascii=False, indent=2)[:2000])
        return
    req = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8",
                 "User-Agent": "audioguys.jp IndexNow client"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode("utf-8", "replace")
            print("status:", r.status, body[:500])
    except urllib.error.HTTPError as e:
        print("status:", e.code, e.read().decode("utf-8", "replace")[:800])
        sys.exit(1)


if __name__ == "__main__":
    main()
