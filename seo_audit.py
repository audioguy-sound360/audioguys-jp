#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audioguys.jp — SEO audit for every static article page.

Checks, per /articles/{slug}/index.html:
  1. unique <title> (+ " | AUDIOGUYS.JP" suffix, sane length)
  2. unique <meta name="description"> (length window)
  3. <link rel="canonical"> == own URL, plus hreflang ja / x-default
  4. robots + googlebot, OpenGraph (type/url/title/description/image/alt/locale/site_name)
     and Twitter card (card/title/description/image/site)
  5. JSON-LD parses; Article (headline/description/image/datePublished/author/publisher/
     mainEntityOfPage) + BreadcrumbList(3) present; headline == <h1>
  6. listed in sitemap.xml (with lastmod), rss.xml, llms.txt; reachable from /articles/ archive
  7. OG image exists and is a 1200x630 PNG
  8. article body is not empty

Site-level:
  - robots.txt: Allow + Sitemap line
  - indexnow.key present, <key>.txt served from the repo root
  - sitemap has / and /articles/

Usage:  python3 seo_audit.py [--json]
Exit 0 when no problem, 1 when problems are found.
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = "https://audioguys.jp"


def read(p):
    return p.read_text(encoding="utf-8")


def strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def png_size(p):
    b = p.read_bytes()[:33]
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")


def main():
    problems, notes = [], []
    sitemap = read(ROOT / "sitemap.xml")
    rss = read(ROOT / "rss.xml")
    llms = read(ROOT / "llms.txt")
    robots = read(ROOT / "robots.txt")
    archive = read(ROOT / "articles" / "index.html")

    sm_locs = dict()
    for m in re.finditer(r"<url>\s*<loc>(.*?)</loc>\s*<lastmod>(.*?)</lastmod>", sitemap, re.S):
        sm_locs[m.group(1)] = m.group(2)

    # ── site level
    if "Sitemap: https://audioguys.jp/sitemap.xml" not in robots:
        problems.append("robots.txt: Sitemap 行がありません")
    if not re.search(r"User-agent: \*\s*\nAllow: /", robots):
        problems.append("robots.txt: 全体 Allow がありません")
    key = (ROOT / "indexnow.key").read_text(encoding="utf-8").strip()
    if not (ROOT / f"{key}.txt").exists():
        problems.append(f"IndexNow: {key}.txt がリポジトリ直下にありません")
    for u in (f"{SITE}/", f"{SITE}/articles/"):
        if u not in sm_locs:
            problems.append(f"sitemap.xml: {u} がありません")

    slugs = sorted(p.parent.name for p in (ROOT / "articles").glob("*/index.html"))
    titles, descs = {}, {}
    for slug in slugs:
        page_path = ROOT / "articles" / slug / "index.html"
        src = read(page_path)
        url = f"{SITE}/articles/{slug}/"
        p = lambda msg: problems.append(f"[{slug}] {msg}")

        # 1. title
        tm = re.search(r"<title>(.*?)</title>", src, re.S)
        if not tm:
            p("title がありません")
        else:
            t = html.unescape(tm.group(1)).strip()
            if not t.endswith("| AUDIOGUYS.JP"):
                p(f"title の接尾辞が不統一: {t}")
            if len(t) > 130:
                p(f"title が長すぎる ({len(t)}字)")
            if t in titles:
                p(f"title が重複: {titles[t]}")
            titles[t] = slug

        # 2. description
        dm = re.search(r'<meta name="description" content="(.*?)" />', src, re.S)
        if not dm:
            p("meta description がありません")
        else:
            d = html.unescape(dm.group(1)).strip()
            if not (50 <= len(d) <= 160):
                p(f"description の長さが範囲外 ({len(d)}字)")
            if d in descs:
                p(f"description が重複: {descs[d]}")
            descs[d] = slug

        # 3. canonical + hreflang
        cm = re.search(r'<link rel="canonical" href="(.*?)" />', src)
        if not cm or cm.group(1) != url:
            p(f"canonical 不一致: {cm.group(1) if cm else 'なし'}")
        for hl in ("ja", "x-default"):
            if f'<link rel="alternate" hreflang="{hl}" href="{url}" />' not in src:
                p(f"hreflang {hl} がありません")
        if '<link rel="alternate" type="application/rss+xml"' not in src:
            p("RSS alternate リンクがありません")

        # 4. robots / OGP / Twitter
        if 'content="index,follow,max-image-preview:large,max-snippet:-1"' not in src:
            p("robots meta がありません")
        og = {
            "og:type": "article", "og:site_name": "AUDIOGUYS.JP", "og:locale": "ja_JP",
            "og:url": url, "og:image": f"{SITE}/assets/og/{slug}.png",
        }
        for prop, want in og.items():
            m = re.search(rf'<meta property="{prop}" content="(.*?)" />', src)
            if not m:
                p(f"{prop} がありません")
            elif m.group(1) != want and prop in ("og:type", "og:url", "og:image", "og:site_name", "og:locale"):
                p(f"{prop} 不一致: {m.group(1)}")
        for prop in ("og:title", "og:description", "og:image:alt", "og:image:width", "og:image:height"):
            if f'property="{prop}"' not in src:
                p(f"{prop} がありません")
        for name, want in (("twitter:card", "summary_large_image"), ("twitter:site", "@audioguy_jp")):
            m = re.search(rf'<meta name="{name}" content="(.*?)" />', src)
            if not m:
                p(f"{name} がありません")
            elif m.group(1) != want:
                p(f"{name} 不一致: {m.group(1)}")
        for name in ("twitter:title", "twitter:description", "twitter:image"):
            if f'name="{name}"' not in src:
                p(f"{name} がありません")
        pm = re.search(r'<meta property="article:published_time" content="(.*?)" />', src)
        if not pm or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", pm.group(1)):
            p("article:published_time が不正")
        if 'property="article:section"' not in src:
            p("article:section がありません")

        # 5. JSON-LD
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', src, re.S)
        if not blocks:
            p("JSON-LD がありません")
        article_node = None
        crumb_ok = False
        for b in blocks:
            try:
                data = json.loads(b)
            except Exception as e:
                p(f"JSON-LD が解析できません: {e}")
                continue
            graph = data.get("@graph", [data]) if isinstance(data, dict) else []
            for node in graph:
                if node.get("@type") == "Article":
                    article_node = node
                if node.get("@type") == "BreadcrumbList":
                    crumb_ok = len(node.get("itemListElement", [])) == 3
        if not article_node:
            p("JSON-LD に Article ノードがありません")
        else:
            h1m = re.search(r"<h1>(.*?)</h1>", src, re.S)
            h1 = strip_tags(h1m.group(1)) if h1m else ""
            if not h1:
                p("h1 がありません")
            elif html.unescape(article_node.get("headline", "")).strip() != h1:
                p("JSON-LD headline と h1 が不一致")
            for k in ("description", "image", "datePublished", "author", "publisher", "mainEntityOfPage"):
                if not article_node.get(k):
                    p(f"JSON-LD Article に {k} がありません")
            if article_node.get("inLanguage") != "ja":
                p("JSON-LD inLanguage が ja でない")
        if not crumb_ok:
            p("JSON-LD BreadcrumbList(3項目) がありません")

        # 6. sitemap / rss / llms / archive
        if url not in sm_locs:
            p("sitemap.xml にありません")
        if f"<link>{url}</link>" not in rss:
            p("rss.xml にありません")
        if f"]({url})" not in llms:
            p("llms.txt にありません")
        if f'href="/articles/{slug}/"' not in archive:
            p("/articles/ アーカイブにリンクがありません")

        # 7. OG image
        ogp = ROOT / "assets" / "og" / f"{slug}.png"
        if not ogp.exists():
            p("OGP PNG がありません")
        else:
            size = png_size(ogp)
            if size != (1200, 630):
                p(f"OGP PNG の寸法が 1200x630 でない: {size}")

        # 8. body
        i = src.find('<div class="modal-body article-body">')
        j = src.find('<div class="article-share">')
        body = src[i:j] if (i != -1 and j > i) else ""
        if len(strip_tags(body)) < 200:
            p("本文が空、または短すぎます")
        elif len(strip_tags(body)) < 1200:
            notes.append(f"[{slug}] 本文が短めです ({len(strip_tags(body))}字) — 内容の追記を検討")

    # related links inside article pages point to built pages
    built = set(slugs)
    for slug in slugs:
        src = read(ROOT / "articles" / slug / "index.html")
        for m in re.finditer(r'href="/articles/([^/"]+)/"', src):
            if m.group(1) not in built:
                problems.append(f"[{slug}] 内部リンク切れ: /articles/{m.group(1)}/")

    report = {
        "articles": len(slugs),
        "titles_unique": len(titles) == len(slugs),
        "descriptions_unique": len(descs) == len(slugs),
        "sitemap_urls": len(sm_locs),
        "problems": problems,
    }
    if "--json" in sys.argv:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"記事 {len(slugs)} ページ / sitemap {len(sm_locs)} URL を点検しました")
        print(f"  title 一意: {report['titles_unique']} · description 一意: {report['descriptions_unique']}")
        if problems:
            print(f"  問題 {len(problems)} 件:")
            for x in problems:
                print("   -", x)
        else:
            print("  問題 0 件 — title / description / canonical / OGP / Twitter / JSON-LD / sitemap / RSS / llms / OGP PNG すべて揃っています")
        for x in notes:
            print("   ·", x)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
