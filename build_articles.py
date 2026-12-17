#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audioguys.jp — static article builder (SEO)

What it does on every run:
  1. Reads ARTICLES data from index.html (the single source of truth for articles).
  2. Copies the site CSS from index.html into assets/site.css so article pages match exactly.
  3. Writes /articles/{slug}/index.html for every article (title/description/canonical/
     hreflang/OGP/Twitter/Article+BreadcrumbList JSON-LD, related links, CTA links).
  4. Writes /articles/index.html (article archive).
  5. Generates 1200x630 OGP PNGs into assets/og/ (one per article + og-default.png).
  6. Rewrites sitemap.xml with every article URL.
  7. Rewrites the article list section of llms.txt (between the llms:articles markers).
  8. Rewires the index.html read/article CTAs into crawlable <a href="/articles/{slug}/">,
     and keeps an ItemList JSON-LD block (between the SEO:ARTICLES markers) up to date.

Safe to run repeatedly: transformations are idempotent and article data is never rewritten.

Article fields it understands inside ARTICLES (all optional):
    slug: 'kebab-case-english-slug'   -> default: META below, then the article key
    desc: 'meta description (Japanese)' -> default: META below, then the lead paragraph
    date: '2026-12-06'                -> default: META below, then the date in `meta:`, then today
"""
import datetime
import html
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "index.html"
SITE = "https://audioguys.jp"
TODAY = datetime.date.today().isoformat()

GA_SNIPPET = """  <!-- Google Analytics 4 · audioguys.jp · AUDIOGUY Web Network -->
  <script async src="https://www.googletagmanager.com/gtag/js?id=G-X14PWFDMR8"></script>
  <script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','G-X14PWFDMR8');</script>
"""

SECTIONS = {
    "news": ("#news", "AI音楽ニュース"),
    "platform": ("#news", "プラットフォーム政策"),
    "copyright": ("#news", "著作権・収益"),
    "tools": ("#news", "AIツール / モデル"),
    "mastering": ("#sound", "AIマスタリング"),
    "atmos": ("#sound", "Dolby Atmos / 空間音響"),
    "plugins": ("#plugins", "Plugins"),
    "books": ("#books", "Books"),
    "column": ("#column", "音響コラム"),
}

# アーカイブ / ホームの「すべて見る →」用、3つの大グループ
SECTION_MEMBERS = {
    "news": ["news", "platform", "copyright", "tools"],
    "sound": ["mastering", "atmos", "plugins", "books"],
    "column": ["column"],
}
CAT_TO_GROUP = {cat: gid for gid, cats in SECTION_MEMBERS.items() for cat in cats}
GROUP_LABELS = {"news": "AI音楽ニュース", "sound": "Sound & Creation", "column": "音響コラム"}

# ── AUDIOGUYS Plugins 6種（色番号は audioguysplugins.com と共通） ──
PLUGIN_URL = "https://audioguysplugins.com/?lang=jp"
PLUGINS = [
    dict(no="01", name="Spatial Leveler", color="#9D4F39", anchor="p01"),
    dict(no="02", name="Spatial Reverb", color="#2E4A62", anchor="p02"),
    dict(no="03", name="De-Artifact Mastering", color="#C8A049", anchor="p03"),
    dict(no="04", name="Mastering Comp Limiter", color="#5A7564", anchor="p04"),
    dict(no="05", name="Spatial Delay", color="#6B5B75", anchor="p05"),
    dict(no="06", name="Spatial Upmix", color="#3F7273", anchor="p06"),
]

META = {
    "news6": dict(
        slug="youtube-ai-music-demonetization",
        date="2026-12-05",
        desc="米YouTubeが完全AI生成曲をPremium/YouTube Musicの購読ロイヤルティプールから外す方針（12月4日報道）を、購読者1.5億人、SpotifyのAI除外5,000万曲、TIDALの全面禁止、Sonilo×Symphonicの同意型ライセンスと並べて整理します。",
    ),
    "news5": dict(
        slug="prs-koda-suno-lawsuit-udio-logs",
        date="2026-12-04",
        desc="英PRS for MusicがデンマークKodaのSuno訴訟に参加し、米ニューヨーク南部地区地裁はUdioにプロンプトと出力ログの提出を命じました。欧州と米国で同時に進むAI音楽訴訟の手続きと、制作側への影響を整理します。",
    ),
    "news1": dict(
        slug="tidal-deezer-spotify-ai-music-policy",
        date="2026-12-03",
        desc="TIDALは完全AI生成曲を削除、Deezerは検索から隠す選択肢を用意、Spotifyは表示してリスナーに委ねる。同じAI音源でもプラットフォームごとに分かれた基準を、数字と条件で比較します。",
    ),
    "news2": dict(
        slug="deezer-ai-music-detection-switch",
        date="2026-12-03",
        desc="Deezerが導入した「検索からAI音楽を隠す」スイッチと、それを支える検出技術（精度99.8%の主張）を整理。AI音源を出すクリエイターが知っておくべき表示とタグの仕組みを解説します。",
    ),
    "news3": dict(
        slug="ai-music-credits-revenue-platforms",
        date="2026-12-03",
        desc="AI音楽への対応は「排除」「非表示」「表示」の3つに分かれました。クレジット表示と収益分配の設計が、制作側の収入と権利にどう影響するかを整理します。",
    ),
    "news4": dict(
        slug="ai-music-weekly-digest-2026-12-03",
        date="2026-12-03",
        desc="2026年12月3日週のAI音楽ニュースを1ページにまとめました。プラットフォーム政策、訴訟、検出技術、ライセンスの動きを、出典リンク付きでダイジェストします。",
    ),
    "art1": dict(
        slug="ai-generated-audio-commercial-mastering",
        date="2026-12-03",
        desc="Sunoなどで生成した音源を商業配信の品質に引き上げる実務。金属的な高域のアーチファクト、位相の曖昧さ、トランジェントの揃いすぎを、マスタリングの各工程でどう扱うかを解説します。",
    ),
    "art2": dict(
        slug="onkyo-haus-dolby-atmos-showcase",
        date="2026-11-30",
        desc="東京・銀座の音響ハウス（ONKIO HAUS）7stで行ったDolby Atmosリスニング・ショーケースの記録。桜井エンジニアとの音づくりの対話と、7.1.4環境で確かめた定位・奥行きの違いを報告します。",
    ),
    "art3": dict(
        slug="tomori-haiku-ai-music-label-notes",
        date="2026-12-01",
        desc="俳句を軸にした日本語AI音楽レーベル『灯（Tomori）』『夜凪（Yonagi）』『間（Ma）』の制作ノート。日本語の響き、母音の長さ、余韻をAIボーカルでどう扱うかをまとめます。",
    ),
    "art4": dict(
        slug="balance-engineers-notebook-series",
        date="2026-12-03",
        desc="『バランス・エンジニアの手帖』全5巻のエッセンス解説。機材の使い方より前に必要な「どう聴くか」という土台を、録音・ミックス・マスタリングの現場からまとめた日本語Kindleシリーズです。",
    ),
    "art5": dict(
        slug="audioguys-6-plugins-design-philosophy",
        date="2026-12-03",
        desc="AUDIOGUYSのVST3/AUプラグイン6種（Leveler・Reverb・De-Artifact・Comp Limiter・Delay・Upmix）の開発哲学。毎日使う工程だけを道具にした理由と、30日間無料体験を案内します。",
    ),
    "art6": dict(
        slug="apple-spatial-audio-qc-7-1-4",
        date="2026-12-03",
        desc="ステレオ素材を7.1.4へ展開するときのApple Spatial Audio QC実務。スピーカー環境とバイノーラルの落差、ΔLUの測り方、納品前チェックの手順をまとめます。",
    ),
    "col1": dict(
        slug="column-01-gain-staging-headroom",
        date="2026-12-04",
        desc="音量を上げる前に決めるべきゲイン・ステージングとヘッドルームの本質。録音からマスタリングまでの3段で、0 dBFSまでの余白をどう残すかを著書『バランス・エンジニアの手帖』から解説します。",
    ),
    "col2": dict(
        slug="column-02-distance-reverb-depth",
        date="2026-12-04",
        desc="距離感は音量ではなく、直接音と反射音の比率と音色でつくられます。リバーブと7.1.4のハイトを使い、奥行きを設計する手順を著書『バランス・エンジニアの手帖』から抜粋して解説します。",
    ),
    "col3": dict(
        slug="column-03-room-reflections-monitoring",
        date="2026-12-04",
        desc="初期反射と残響がモニタリングの判断を決めます。部屋の響きを読み、直接音・初期反射・後期残響の時間軸からミックスの定位と明瞭度を整える方法を解説します。",
    ),
    "col4": dict(
        slug="column-04-true-peak-headroom",
        date="2026-12-05",
        desc="サンプルピークが0 dBFS以下でも、復元波形は点と点の間で膨らみます。トゥルーピークとインターサンプルピークの理由、−1.0 dBTPの天井とヘッドルームの設計を解説します。",
    ),
}

ARTICLE_CSS = """
/* ── 個別記事ページ ───────────────────────────── */
.article-wrap { max-width: 860px; }
.article-shell { max-width: 1160px; }
.crumb { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; font-size: 12.5px; color: var(--muted); margin: 22px 0 18px; }
.crumb a { color: var(--c2); }
.crumb a:hover { text-decoration: underline; }
.article-page { background: var(--surface); border: 1px solid var(--line); border-radius: 16px; padding: 40px 44px 34px; box-shadow: var(--card-shadow); }
.article-page h1 { font-size: 30px; line-height: 1.45; font-weight: 900; margin: 12px 0 14px; letter-spacing: -0.01em; }
.article-page .byline { font-size: 13px; color: var(--muted); margin: 0 0 20px; }
.article-page .fig { margin: 4px 0 24px; }
.article-body h2, .article-body h3, .article-body h4 { scroll-margin-top: calc(var(--header-h) + 20px); }

/* 記事 2段レイアウト：左＝本文 / 右＝スティッキー・サイドバー（1024px 以上） */
.article-layout { display: grid; grid-template-columns: minmax(0, 1fr); gap: 22px; align-items: stretch; }
.article-main { min-width: 0; }
.article-side { min-width: 0; }
.article-side-inner { display: flex; flex-direction: column; gap: 16px; }
.article-side .side-card { display: block; gap: 0; font-size: 13px; font-weight: 400; }
.article-side .side-card a { white-space: normal; }
.side-card { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 18px 18px 16px; box-shadow: var(--card-shadow); }
.side-card-label { display: block; font-family: var(--font-latin); font-size: 10.5px; font-weight: 700; letter-spacing: 0.12em; color: var(--c3); margin: 0 0 10px; }
.toc-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
.toc-list li { min-width: 0; }
.toc-list a { display: flex; gap: 8px; align-items: flex-start; font-size: 12.5px; line-height: 1.55; color: var(--ink); padding: 6px 8px 6px 6px; border-left: 2px solid transparent; border-radius: 0 7px 7px 0; transition: background .15s ease, color .15s ease, border-color .15s ease; }
.toc-list a::before { content: ""; width: 5px; height: 5px; border-radius: 999px; background: var(--c3); flex-shrink: 0; margin-top: 0.6em; }
.toc-list a:hover { background: var(--tint-strong); color: var(--c1); }
.toc-list a.is-active { border-left-color: var(--c3); background: var(--tint-strong); color: var(--c1); font-weight: 700; }
.side-rel-list { list-style: none; margin: 0 0 10px; padding: 0; display: grid; gap: 8px; }
.side-rel-list a { display: block; padding: 9px 10px; border: 1px solid var(--line); border-radius: 10px; background: var(--tint); transition: background .15s ease, border-color .15s ease; }
.side-rel-list a:hover { background: var(--tint-strong); border-color: var(--c2); }
.side-rel-list .r-cat { display: block; font-family: var(--font-latin); font-size: 10px; letter-spacing: 0.08em; font-weight: 700; color: var(--c3); margin-bottom: 2px; }
.side-rel-list .r-title { display: block; font-size: 12.5px; font-weight: 700; line-height: 1.5; color: var(--ink); }
.side-more { display: inline-block; font-size: 12px; font-weight: 700; color: var(--c2); }
.side-more:hover { color: var(--c1); text-decoration: underline; }
.side-yt { display: block; background: var(--ink); border-color: var(--ink); color: var(--bg); padding: 18px 18px 16px; transition: transform .15s ease, box-shadow .15s ease; }
.side-yt:hover { transform: translateY(-2px); box-shadow: 0 8px 22px rgba(47,93,80,0.22); }
.side-yt .side-card-label { color: var(--gold-ink); margin-bottom: 8px; }
.side-yt strong { display: block; font-size: 14px; font-weight: 900; line-height: 1.45; margin-bottom: 2px; }
.side-yt .yt-handle { display: block; font-family: var(--font-latin); font-size: 11.5px; color: var(--hero-mut); letter-spacing: 0.04em; margin-bottom: 8px; }
.side-yt p { margin: 0 0 12px; font-size: 12px; line-height: 1.65; color: var(--hero-soft); }
.side-yt .yt-cta { display: inline-flex; align-items: center; gap: 7px; font-size: 12px; font-weight: 700; color: var(--btn-ink); background: var(--c3); border-radius: 999px; padding: 5px 12px; }
.side-yt .yt-cta::before { content: ""; width: 0; height: 0; border-left: 7px solid var(--btn-ink); border-top: 4.5px solid transparent; border-bottom: 4.5px solid transparent; }
.toc-inline { display: none; }

@media (min-width: 1024px) {
  .article-layout { grid-template-columns: minmax(0, 1fr) 290px; gap: 32px; }
  .article-side-inner { position: sticky; top: calc(var(--header-h) + 20px); max-height: calc(100vh - var(--header-h) - 40px); overflow-y: auto; overscroll-behavior: contain; padding-right: 4px; scrollbar-width: thin; }
  .article-side-inner::-webkit-scrollbar { width: 5px; }
  .article-side-inner::-webkit-scrollbar-thumb { background: var(--line); border-radius: 999px; }
}

.article-share { display: flex; gap: 10px; flex-wrap: wrap; margin: 26px 0 0; padding-top: 18px; border-top: 1px solid var(--line); }
.article-share a { font-size: 13px; font-weight: 700; color: var(--c2); border: 1px solid var(--line); border-radius: 999px; padding: 7px 14px; }
.article-share a:hover { background: var(--tint-strong); }
.related { margin: 34px 0 0; }
.related h2 { font-size: 18px; font-weight: 900; color: var(--c1); margin: 0 0 12px; }
.related ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 10px; }
.related li a { display: block; border: 1px solid var(--line); border-radius: 12px; padding: 13px 16px; background: var(--tint); }
.related li a:hover { background: var(--tint-strong); }
.related .r-cat { display: block; font-family: 'Space Grotesk', sans-serif; font-size: 11px; letter-spacing: 0.08em; color: var(--c3); font-weight: 700; margin-bottom: 4px; }
.related .r-title { font-size: 14.5px; font-weight: 700; line-height: 1.55; color: var(--ink); }
.article-cta { margin: 30px 0 0; border: 1px solid var(--line); border-radius: 14px; padding: 20px 22px; background: var(--tint); }
.article-cta h2 { font-size: 15px; font-weight: 900; color: var(--c2); margin: 0 0 10px; }
.article-cta ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; font-size: 13.5px; }
.article-cta a { color: var(--c2); font-weight: 700; }
.article-cta a:hover { text-decoration: underline; }
.article-back { margin: 26px 0 0; font-size: 13.5px; }
.article-back a { color: var(--muted); }
.article-back a:hover { color: var(--c2); }
.archive { background: var(--surface); border: 1px solid var(--line); border-radius: 16px; padding: 34px 40px; box-shadow: var(--card-shadow); margin-bottom: 40px; }
.archive h1 { font-size: 27px; font-weight: 900; margin: 0 0 6px; }
.archive p.lede { color: var(--muted); font-size: 13.5px; margin: 0 0 18px; }
.archive-filter { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 6px; }
.archive .group { margin-top: 26px; }
.archive .group[id] { scroll-margin-top: calc(var(--header-h) + 16px); }
.archive .group[hidden] { display: none !important; }
.archive .group h2 { font-size: 15px; letter-spacing: 0.06em; color: var(--c3); font-weight: 700; margin: 0 0 10px; font-family: 'Space Grotesk', sans-serif; }
.archive ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 12px; }
.archive li a { display: block; border-left: 3px solid var(--c2); padding: 2px 0 2px 14px; }
.archive li a:hover .a-title { color: var(--c2); }
.archive .a-title { font-size: 15px; font-weight: 700; line-height: 1.55; display: block; }
.archive .a-meta { font-size: 12px; color: var(--muted); display: block; margin-top: 4px; }

/* ── 編集方針・執筆陣 ───────────────────────────── */
.article-page.ed h2 { font-size: 19px; font-weight: 900; margin: 30px 0 10px; color: var(--c1); }
.article-page.ed ul { margin: 0; padding-left: 1.2em; }
.article-page.ed li { font-size: 14.5px; line-height: 1.8; margin: 4px 0; }
.article-page.ed a { color: var(--c2); font-weight: 700; }
.article-page.ed a:hover { text-decoration: underline; }
.article-page.ed .ed-lead { font-size: 15.5px; color: var(--ink); border-left: 3px solid var(--c3); padding-left: 14px; margin: 0 0 8px; }
.ed-author { border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; background: var(--tint); margin: 0 0 12px; }
.ed-author h3 { font-size: 15.5px; margin: 0 0 2px; }
.ed-author .ed-role { font-family: var(--font-latin); font-size: 11.5px; color: var(--c3); font-weight: 700; letter-spacing: .06em; margin: 0 0 8px; }
.ed-author p { font-size: 14px; margin: 0; }

@media (max-width: 1023px) {
  .article-side { padding: 0; }
  .article-side .side-card.toc { display: none; }
  .article-side-inner { gap: 12px; }
  .toc-inline { display: block; margin: 0 0 22px; border: 1px solid var(--line); border-radius: 12px; background: var(--tint); padding: 0 14px; }
  .toc-inline summary { cursor: pointer; font-size: 12.5px; font-weight: 700; color: var(--c2); padding: 11px 2px; list-style: none; display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .toc-inline summary::-webkit-details-marker { display: none; }
  .toc-inline summary::after { content: "＋"; color: var(--c3); font-family: var(--font-latin); }
  .toc-inline[open] summary::after { content: "−"; }
  .toc-inline .toc-list { border-top: 1px solid var(--line); padding: 8px 0 10px; }
  .toc-inline .toc-list a { padding: 4px 0; font-size: 13px; }
  .toc-inline .toc-list a:hover { background: transparent; }
}

@media (max-width: 720px) {
  .article-wrap, .article-shell { padding: 0; }
  .article-page { padding: 24px 18px 24px; border-radius: 0; border-left: 0; border-right: 0; }
  .article-page h1 { font-size: 21.5px; }
  .article-layout { gap: 18px; }
  .article-side { padding: 0 14px 30px; }
  .archive { padding: 22px 18px; margin: 0 14px 30px; }
  .archive h1 { font-size: 21px; }
  .crumb { padding: 0 18px; }
}
"""


# ───────────────────────────── parsing ─────────────────────────────

def read_index() -> str:
    return INDEX.read_text(encoding="utf-8")


def extract_css(src: str) -> str:
    m = re.search(r"<style>(.*?)</style>", src, re.S)
    if not m:
        raise SystemExit("index.html: <style> block not found")
    return m.group(1).strip()


def extract_articles(src: str):
    start = src.index("const ARTICLES = {")
    end = src.index("function openArticle", start)
    segment = src[start:end]
    keys = [(m.group(1), m.start()) for m in re.finditer(r"^      ([A-Za-z0-9_]+): \{", segment, re.M)]
    articles = []
    for i, (key, pos) in enumerate(keys):
        chunk = segment[pos: keys[i + 1][1] if i + 1 < len(keys) else len(segment)]

        def field(name):
            m = re.search(name + r":\s*'((?:[^'\\]|\\.)*)'", chunk)
            return m.group(1).replace("\\'", "'") if m else ""

        bm = re.search(r"body:\s*`([^`]*)`", chunk)
        articles.append({
            "key": key,
            "cat": field("cat"),
            "tag": field("tag"),
            "title": field("title"),
            "meta": field("meta"),
            "figId": field("figId"),
            "figCaption": field("figCaption"),
            "slug": field("slug"),
            "desc": field("desc"),
            "date": field("date"),
            "body": bm.group(1) if bm else "",
        })
    return articles


def extract_figures(src: str):
    figs = {}
    for m in re.finditer(r'<template id="([^"]+)">(.*?)</template>', src, re.S):
        figs[m.group(1)] = m.group(2).strip()
    return figs


def strip_tags(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


HEADING_TAG_RE = re.compile(r"<(h[234])((?:\s[^>]*)?)>(.*?)</\1>", re.S | re.I)


def inject_heading_ids(body: str):
    """本文の見出し(h2/h3/h4)に一意の id を付与し、目次用の (id, text) 一覧を返す。"""
    seen = set(re.findall(r'\bid="([^"]+)"', body))
    toc = []
    counter = 0

    def repl(m):
        nonlocal counter
        tag, attrs, inner = m.group(1).lower(), m.group(2) or "", m.group(3)
        existing = re.search(r'id="([^"]+)"', attrs)
        if existing:
            hid = existing.group(1)
        else:
            counter += 1
            hid = f"sec-{counter}"
            while hid in seen:
                counter += 1
                hid = f"sec-{counter}"
            seen.add(hid)
            attrs = attrs + f' id="{hid}"'
        text = strip_tags(inner)
        if text:
            toc.append((hid, text))
        return f"<{tag}{attrs}>{inner}</{tag}>"

    new_body = HEADING_TAG_RE.sub(repl, body)
    return new_body, toc


def resolve(a):
    m = META.get(a["key"], {})
    slug = a["slug"] or m.get("slug") or a["key"]
    date = a["date"] or m.get("date") or ""
    if not date:
        dm = re.search(r"(20\d\d)\.(\d\d)\.(\d\d)", a["meta"])
        date = f"{dm.group(1)}-{dm.group(2)}-{dm.group(3)}" if dm else TODAY
        if not dm:
            ym = re.search(r"(20\d\d)\.(\d\d)", a["meta"])
            if ym:
                date = f"{ym.group(1)}-{ym.group(2)}-01"
    desc = a["desc"] or m.get("desc") or ""
    if not desc:
        lead = re.search(r'<p class="modal-lead">(.*?)</p>', a["body"], re.S)
        desc = strip_tags(lead.group(1) if lead else a["body"])[:115]
        desc = desc.rstrip("、。 ") + "…"
    read = re.search(r"読了\s*(\d+)分", a["meta"])
    anchor, label = SECTIONS.get(a["cat"], ("#news", a["cat"].upper() or "AI音楽ニュース"))
    return dict(slug=slug, date=date, desc=desc, section_anchor=anchor, cat_label=label,
                read=(read.group(1) if read else ""))


# ───────────────────────────── pages ─────────────────────────────

def esc(s: str) -> str:
    return html.escape(s, quote=True)


def head_common(title, desc, url, og_image, kind="website", extra=""):
    return f"""  <meta charset="utf-8" />
  <meta name="google-site-verification" content="EeGuLXc4Cuxl7Qyl1s_DZWfX3VeFVj3-WhyyfrcwP2g" />
{GA_SNIPPET}  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}" />
  <link rel="canonical" href="{url}" />
  <link rel="alternate" hreflang="ja" href="{url}" />
  <link rel="alternate" hreflang="x-default" href="{url}" />
  <link rel="alternate" type="application/rss+xml" title="AUDIOGUYS.JP RSS" href="{SITE}/rss.xml" />
  <meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1" />
  <meta name="googlebot" content="index,follow" />
  <meta name="author" content="チェ・ジョンフン（AUDIOGUY INC. / SOUND360）" />
  <meta name="theme-color" content="#F7F9F7" />
  <meta property="og:type" content="{kind}" />
  <meta property="og:site_name" content="AUDIOGUYS.JP" />
  <meta property="og:locale" content="ja_JP" />
  <meta property="og:url" content="{url}" />
  <meta property="og:title" content="{esc(title)}" />
  <meta property="og:description" content="{esc(desc)}" />
  <meta property="og:image" content="{og_image}" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta property="og:image:alt" content="{esc(title)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:site" content="@audioguy_jp" />
  <meta name="twitter:title" content="{esc(title)}" />
  <meta name="twitter:description" content="{esc(desc)}" />
  <meta name="twitter:image" content="{og_image}" />
{extra}  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;700;900&family=Noto+Serif+JP:wght@500;700&family=Space+Grotesk:wght@500;700&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="/assets/site.css">
  <link rel="stylesheet" href="/assets/article.css" />
"""


ARTICLE_JS = """<script>
(function () {
  var links = Array.prototype.slice.call(document.querySelectorAll('.side-card.toc a[href^="#"]'));
  if (!links.length) return;
  var heads = links.map(function (a) { return document.getElementById(a.getAttribute('href').slice(1)); });
  var ticking = false;
  function update() {
    ticking = false;
    var y = window.scrollY || window.pageYOffset || 0;
    var line = y + 120;
    var current = -1;
    for (var i = 0; i < heads.length; i++) {
      if (heads[i] && heads[i].getBoundingClientRect().top + y <= line) current = i;
    }
    links.forEach(function (a, i) { a.classList.toggle('is-active', i === current); });
  }
  function onScroll() {
    if (!ticking) { ticking = true; requestAnimationFrame(update); }
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);
  update();
})();
</script>
"""

ARCHIVE_JS = """<script>
(function () {
  var GROUPS = ['news', 'sound', 'column'];
  var groups = Array.prototype.slice.call(document.querySelectorAll('.archive .group[id]'));
  var btns = Array.prototype.slice.call(document.querySelectorAll('.archive-filter .pill[data-group]'));
  if (!groups.length || !btns.length) return;
  function setActive(g) {
    btns.forEach(function (b) {
      var on = b.getAttribute('data-group') === g;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  function apply(g, scroll) {
    setActive(g);
    groups.forEach(function (el) { el.hidden = !(g === 'all' || el.id === g); });
    if (g === 'all') {
      if (history.replaceState) history.replaceState(null, '', location.pathname + location.search);
      if (scroll) window.scrollTo({ top: 0, behavior: 'smooth' });
    } else {
      if (history.replaceState) history.replaceState(null, '', '#' + g);
      if (scroll) {
        var el = document.getElementById(g);
        if (el) {
          var top = el.getBoundingClientRect().top + window.scrollY - 84;
          window.scrollTo({ top: Math.max(top, 0), behavior: 'smooth' });
        }
      }
    }
  }
  function fromHash() {
    var h = (location.hash || '').replace('#', '');
    if (GROUPS.indexOf(h) !== -1) {
      apply(h, false);
      window.scrollTo(0, 0);
      setTimeout(function () { window.scrollTo(0, 0); }, 0);
      setTimeout(function () { window.scrollTo(0, 0); }, 120);
    } else {
      apply('all', false);
    }
  }
  btns.forEach(function (b) {
    b.addEventListener('click', function () { apply(b.getAttribute('data-group'), false); });
  });
  fromHash();
  window.addEventListener('hashchange', fromHash);
  window.addEventListener('load', function () {
    var h = (location.hash || '').replace('#', '');
    if (GROUPS.indexOf(h) !== -1) {
      window.scrollTo(0, 0);
      setTimeout(function () { window.scrollTo(0, 0); }, 60);
    }
  });
})();
</script>
"""

HEADER = """  <header>
    <div class="wrap nav-bar">
      <a class="brand" href="/" aria-label="AUDIOGUYS トップへ戻る">
        <span class="brand-logo">AUDIOGUYS</span>
        <span class="brand-sub">AI MUSIC &amp; SOUND CREATION MAGAZINE</span>
      </a>
      <nav>
        <a href="/#news">AI Music News</a>
        <a href="/#sound">Sound &amp; Creation</a>
        <a href="/#column">音響コラム</a>
        <a href="/articles/">全記事</a>
        <a href="/editorial/">編集方針</a>
        <a href="/#company">About</a>
      </nav>
      <div class="nav-right">
        <a class="nav-cta" href="https://audioguysplugins.com/?lang=jp" target="_blank" rel="noopener">30日間無料体験</a>
      </div>
    </div>
  </header>
"""

FOOTER = """  <footer id="company">
    <div class="wrap foot-grid">
      <div>
        <h4>AUDIOGUY INC. / SOUND360</h4>
        <p>ソウル（瑞草区・通義洞）を拠点に、東京・日本のパートナーとDolby Atmos制作、自社プラグイン開発、AI音楽レーベル運営を行っています。</p>
        <p style="margin-top:10px;">代表：チェ・ジョンフン（CEO &amp; Sound Engineer）</p>
        <p style="margin-top:4px;letter-spacing:.08em;">SEOUL · SINCE 2000</p>
      </div>
      <div>
        <h4>Navigation</h4>
        <ul>
          <li><a href="/">Magazine (AI &amp; Sound)</a></li>
          <li><a href="/articles/">記事アーカイブ</a></li>
          <li><a href="/#column">音響コラム（著書連載）</a></li>
          <li><a href="/editorial/">編集方針・執筆陣</a></li>
          <li><a href="https://www.amazon.co.jp/dp/B0HSKG2RS7" target="_blank" rel="noopener">バランス・エンジニアの手帖</a></li>
        </ul>
      </div>
      <div>
        <h4>Family Sites</h4>
        <ul class="foot-family">
          <li><a href="https://audioguys.jp/"><span class="fs-name">audioguys.jp</span> ↗</a></li>
          <li><a href="https://audioguysplugins.com/?lang=jp" target="_blank" rel="noopener"><span class="fs-name">audioguysplugins.com</span> ↗</a></li>
          <li><a href="https://www.sound360studio.com/" target="_blank" rel="noopener"><span class="fs-name">sound360studio.com</span> ↗</a></li>
          <li><a href="https://audioguyrecords.com/" target="_blank" rel="noopener"><span class="fs-name">audioguyrecords.com</span> ↗</a></li>
          <li><a href="https://audioguy.co.kr/" target="_blank" rel="noopener"><span class="fs-name">audioguy.co.kr</span> ↗</a></li>
        </ul>
      </div>
      <div>
        <h4>Official / Follow</h4>
        <ul class="foot-social">
          <li><a href="https://x.com/audioguy_jp" target="_blank" rel="noopener">X — @audioguy_jp ↗</a></li>
          <li><a href="https://www.youtube.com/@audioguy_jp" target="_blank" rel="noopener">YouTube — @audioguy_jp ↗</a></li>
          <li><a href="https://www.threads.com/@audioguyrecords" target="_blank" rel="noopener">Threads — @audioguyrecords ↗</a></li>
          <li><a href="https://www.instagram.com/audioguyrecords/" target="_blank" rel="noopener">Instagram — @audioguyrecords ↗</a></li>
          <li><a href="https://audioguysplugins.com/?lang=jp" target="_blank" rel="noopener">AUDIOGUYS Plugins ↗</a></li>
          <li><a href="https://www.sound360studio.com/" target="_blank" rel="noopener">SOUND360 Studio ↗</a></li>
        </ul>
      </div>
      <div>
        <h4>Contact (日本語対応)</h4>
        <p>ビジネス・取材・制作のご相談：</p>
        <p><strong>audioguy@audioguyrecords.com</strong></p>
      </div>
    </div>
    <div class="wrap foot-bottom">© 2026 AUDIOGUY INC. All rights reserved.</div>
  </footer>
"""


def author_node(a, r):
    if "編集部" in a["meta"] or "Editorial" in a["meta"]:
        return '{"@type":"Organization","name":"AUDIOGUYS.JP 編集部","url":"https://audioguys.jp/"}'
    return ('{"@type":"Person","name":"チェ・ジョンフン","alternateName":"Junghoon Choi",'
            '"jobTitle":"CEO & Sound Engineer","url":"https://audioguys.jp/"}')


def related_pick(article, all_arts, resolved, n=3):
    others = [x for x in all_arts if x["key"] != article["key"]]
    same = [x for x in others if x["cat"] == article["cat"]]
    rest = [x for x in others if x["cat"] != article["cat"]]
    return (same + rest)[:n]


def related_plugin_nos(a):
    """記事の分野・主題から、関連するプラグイン番号（01〜06）を選ぶ。"""
    cat = a["cat"]
    text = (a["title"] or "") + " " + (a["desc"] or "")
    if cat == "plugins":
        return [p["no"] for p in PLUGINS]
    if cat == "mastering":
        return ["03", "04"]
    if cat == "atmos":
        return ["06", "02"]
    if cat == "books":
        return ["01", "04"]
    if cat == "column":
        if any(k in text for k in ("リバーブ", "残響", "初期反射", "距離感", "部屋の響き")):
            return ["02"]
        if any(k in text for k in ("パンニング", "ステレオ", "M/S", "広がり", "音像")):
            return ["06", "01"]
        if any(k in text for k in ("EQ", "マスキング", "コンプ", "トランジェント", "サイドチェイン", "サチュレーション", "倍音")):
            return ["04", "03"]
        if any(k in text for k in ("ゲイン", "ヘッドルーム", "ラウドネス", "トゥルーピーク", "モニター音量")):
            return ["01"]
        return ["01", "04"]
    return []


def chips_html(nos, small=True):
    cls = "chip chip--sm" if small else "chip"
    items = []
    for p in PLUGINS:
        if p["no"] not in nos:
            continue
        items.append(
            f'<a class="{cls}" style="--pc:{p["color"]}" href="{PLUGIN_URL}#{p["anchor"]}"'
            f' target="_blank" rel="noopener"><i></i><span class="no">{p["no"]}</span> {p["name"]}</a>')
    return "\n          ".join(items)


def article_page(a, r, all_arts, resolved, figs, modified):
    url = f"{SITE}/articles/{r['slug']}/"
    og = f"{SITE}/assets/og/{r['slug']}.png"
    fig_html = ""
    if a["figId"] and a["figId"] in figs:
        fig_html = (f'          <figure class="fig">{figs[a["figId"]]}'
                    f'<figcaption>{a["figCaption"]}</figcaption></figure>\n')

    body_html, toc = inject_heading_ids(a["body"])
    toc_items = "".join(
        f'            <li><a href="#{hid}">{esc(text)}</a></li>\n'
        for hid, text in toc)
    toc_card = ""
    toc_inline = ""
    if toc:
        toc_card = f"""        <nav class="side-card toc" aria-label="目次">
          <span class="side-card-label">目次 · CONTENTS</span>
          <ol class="toc-list">
{toc_items}          </ol>
        </nav>

"""
        toc_inline = f"""          <details class="toc-inline">
            <summary>目次（全{len(toc)}項目）</summary>
            <ol class="toc-list">
{toc_items}            </ol>
          </details>
"""

    # サイドバー用：同じ大セクション（ニュース / サウンド / コラム）の最新記事 3件
    sec_group = CAT_TO_GROUP.get(a["cat"], "news")
    peers = [x for x in all_arts
             if x["key"] != a["key"] and CAT_TO_GROUP.get(x["cat"], "news") == sec_group]
    peers.sort(key=lambda x: (resolved[x["key"]]["date"], x["key"]), reverse=True)
    peers = peers[:3] or related_pick(a, all_arts, resolved)
    side_rel = "".join(
        f'              <li><a href="/articles/{resolved[x["key"]]["slug"]}/">'
        f'<span class="r-cat">{esc(resolved[x["key"]]["cat_label"])}</span>'
        f'<span class="r-title">{esc(x["title"])}</span></a></li>\n'
        for x in peers)

    rel_html = "".join(
        f'                <li><a href="/articles/{resolved[x["key"]]["slug"]}/">'
        f'<span class="r-cat">{esc(resolved[x["key"]]["cat_label"])}</span>'
        f'<span class="r-title">{esc(x["title"])}</span></a></li>\n'
        for x in related_pick(a, all_arts, resolved))

    share_text = a["title"].replace("#", "").replace("&", "と")[:90]
    share_url = ("https://twitter.com/intent/tweet?text=" + esc(share_text)
                 + "&url=" + esc(url))
    read = f" · 読了 {r['read']}分" if (r['read'] and '読了' not in a['meta']) else ""

    nos = related_plugin_nos(a)
    plugin_html = ""
    if nos:
        plugin_html = f"""        <section class="plugin-chips">
          <p class="chips-label">RELATED TOOLS · AUDIOGUYS PLUGINS</p>
          <h2>この記事の工程で使うプラグイン</h2>
          <div class="chips">
          {chips_html(nos)}
          </div>
          <p class="chips-note">AUDIOGUYS Plugins 6種 — 30日間無料体験。
            <a href="{PLUGIN_URL}" target="_blank" rel="noopener">製品ページを見る ↗</a></p>
        </section>

"""

    jsonld = f"""  <script type="application/ld+json">
  {{
    "@context": "https://schema.org",
    "@graph": [
      {{
        "@type": "Article",
        "@id": "{url}#article",
        "headline": "{a['title'].replace('"', '\\"')}",
        "description": "{r['desc'].replace('"', '\\"')}",
        "image": ["{og}"],
        "datePublished": "{r['date']}",
        "dateModified": "{modified}",
        "inLanguage": "ja",
        "articleSection": "{r['cat_label']}",
        "isAccessibleForFree": true,
        "author": {author_node(a, r)},
        "publisher": {{
          "@type": "Organization",
          "@id": "https://audioguys.jp/#organization",
          "name": "AUDIOGUY INC.",
          "url": "https://audioguys.jp/",
          "logo": {{"@type": "ImageObject", "url": "{SITE}/assets/og/og-default.png", "width": 1200, "height": 630}}
        }},
        "mainEntityOfPage": {{"@type": "WebPage", "@id": "{url}"}}
      }},
      {{
        "@type": "BreadcrumbList",
        "itemListElement": [
          {{"@type": "ListItem", "position": 1, "name": "ホーム", "item": "{SITE}/"}},
          {{"@type": "ListItem", "position": 2, "name": "{r['cat_label']}", "item": "{SITE}/{r['section_anchor']}"}},
          {{"@type": "ListItem", "position": 3, "name": "{a['title'].replace('"', '\\"')}", "item": "{url}"}}
        ]
      }}
    ]
  }}
  </script>
"""

    page = f"""<!doctype html>
<html lang="ja">
<head>
{head_common(a['title'] + ' | AUDIOGUYS.JP', r['desc'], url, og, 'article', chat_extra(r))}{jsonld}</head>
<body>
{HEADER}
  <main class="wrap article-shell">
    <nav class="crumb" aria-label="パンくず">
      <a href="/">ホーム</a><span>›</span>
      <a href="/{r['section_anchor']}">{esc(r['cat_label'])}</a><span>›</span>
      <span aria-current="page">{esc(a['tag'])}</span>
    </nav>

    <div class="article-layout">
      <div class="article-main">
        <article class="article-page">
          <span class="cat" style="color: var(--c2);">{esc(a['tag'])}</span>
          <h1>{a['title']}</h1>
          <p class="byline">{a['meta']}{read}</p>
{toc_inline}{fig_html}          <div class="modal-body article-body">
{body_html}
          </div>

          <div class="article-share">
            <a href="https://b.hatena.ne.jp/entry/panel/{url}" target="_blank" rel="noopener">はてなブックマーク</a>
            <a href="{share_url}" target="_blank" rel="noopener">Xで共有 ↗</a>
            <a href="/articles/">記事アーカイブ</a>
            <a href="/">トップへ</a>
          </div>
        </article>

{plugin_html}        <section class="related">
          <h2>関連記事</h2>
          <ul>
{rel_html}          </ul>
        </section>

        <section class="article-cta">
          <h2>AUDIOGUYS の制作ツール・サービス</h2>
          <ul>
            <li><a href="https://audioguysplugins.com/?lang=jp" target="_blank" rel="noopener">AUDIOGUYS プラグイン6種 — 30日間無料体験 ↗</a>（Spatial Leveler / Reverb / De-Artifact Mastering / Comp Limiter / Delay / Upmix）</li>
            <li><a href="https://www.sound360studio.com/" target="_blank" rel="noopener">SOUND360 Studio — Dolby Atmos ミキシング / マスタリング受託 ↗</a></li>
            <li><a href="https://www.amazon.co.jp/dp/B0HSKG2RS7" target="_blank" rel="noopener">著書『バランス・エンジニアの手帖』全5巻（Amazon Kindle）↗</a></li>
          </ul>
        </section>

        <p class="article-back"><a href="/">← AUDIOGUYS.JP トップ（最新記事一覧）へ戻る</a></p>
      </div>

      <aside class="article-side" aria-label="記事サイドメニュー">
        <div class="article-side-inner">
{toc_card}          <nav class="side-card side-related" aria-label="関連記事">
            <span class="side-card-label">関連記事 · RELATED</span>
            <ul class="side-rel-list">
{side_rel}            </ul>
            <a class="side-more" href="/articles/">全記事一覧 →</a>
          </nav>

          <a class="side-card side-yt" href="https://www.youtube.com/@audioguy_jp" target="_blank" rel="noopener">
            <span class="side-card-label">OFFICIAL YOUTUBE</span>
            <strong>AUDIOGUYS 公式チャンネル</strong>
            <span class="yt-handle">@audioguy_jp</span>
            <p>AI音源のBefore / Afterを同じ音量で聴き比べる実音源検証を配信中。</p>
            <span class="yt-cta">YouTubeで見る ↗</span>
          </a>
        </div>
      </aside>
    </div>
  </main>
{FOOTER}
{ARTICLE_JS}</body>
</html>
"""
    return page


def chat_extra(r):
    return (f'  <meta property="article:published_time" content="{r["date"]}" />\n'
            f'  <meta property="article:section" content="{esc(r["cat_label"])}" />\n')


def archive_page(by_section, resolved, modified):
    url = f"{SITE}/articles/"
    desc = "AUDIOGUYS.JP の全記事アーカイブ。AI音楽のプラットフォーム政策・著作権、AI音源のマスタリング、Dolby Atmos / 空間音響、プラグイン、著書『バランス・エンジニアの手帖』の音響コラムを一覧できます。"
    og = f"{SITE}/assets/og/og-default.png"
    groups = ""
    for gid, label, items in by_section:
        lis = "".join(
            f'            <li><a href="/articles/{resolved[x["key"]]["slug"]}/">'
            f'<span class="a-title">{x["title"]}</span>'
            f'<span class="a-meta">{resolved[x["key"]]["date"]}'
            f'{(chr(32) + chr(183) + chr(32) + "読了 " + resolved[x["key"]]["read"] + "分") if resolved[x["key"]]["read"] else ""}</span></a></li>\n'
            for x in items)
        groups += (f'        <div class="group" id="{gid}">\n'
                   f'          <h2>{esc(label)}</h2>\n'
                   f'          <ul>\n{lis}          </ul>\n'
                   f'        </div>\n')

    filter_html = """        <div class="archive-filter" role="group" aria-label="カテゴリで絞り込む">
          <button class="pill active" type="button" data-group="all" aria-pressed="true">すべて</button>
          <button class="pill" type="button" data-group="news" aria-pressed="false">ニュース</button>
          <button class="pill" type="button" data-group="sound" aria-pressed="false">サウンド</button>
          <button class="pill" type="button" data-group="column" aria-pressed="false">音響コラム</button>
        </div>
"""

    jsonld = f"""  <script type="application/ld+json">
  {{
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    "name": "記事アーカイブ | AUDIOGUYS.JP",
    "url": "{url}",
    "inLanguage": "ja",
    "isPartOf": {{"@type": "WebSite", "@id": "https://audioguys.jp/#website"}},
    "description": "{desc}"
  }}
  </script>
"""
    return f"""<!doctype html>
<html lang="ja">
<head>
{head_common('記事アーカイブ | AUDIOGUYS.JP', desc, url, og, 'website')}{jsonld}</head>
<body>
{HEADER}
  <main class="wrap article-wrap">
    <nav class="crumb" aria-label="パンくず"><a href="/">ホーム</a><span>›</span><span aria-current="page">全記事</span></nav>
    <div class="archive">
      <h1>記事アーカイブ</h1>
      <p class="lede">AI音楽ニュース、AI音源のマスタリング、Dolby Atmos / 空間音響、プラグイン、著書『バランス・エンジニアの手帖』の音響コラム。すべての記事を個別ページで読めます。</p>
{filter_html}{groups}    </div>
  </main>
{FOOTER}
{ARCHIVE_JS}</body>
</html>
"""


# ───────────────────────────── editorial ─────────────────────────────

def editorial_page(modified):
    url = f"{SITE}/editorial/"
    desc = ("AUDIOGUYS.JP の編集方針と執筆陣。AI音楽のプラットフォーム政策・著作権・収益、"
            "AI音源の仕上げ、Dolby Atmos の実務を、一次資料と数値の出典を明示して扱います。")
    og = f"{SITE}/assets/og/og-default.png"
    jsonld = f"""  <script type="application/ld+json">
  {{
    "@context": "https://schema.org",
    "@type": "AboutPage",
    "name": "編集方針・執筆陣 | AUDIOGUYS.JP",
    "url": "{url}",
    "inLanguage": "ja",
    "isPartOf": {{"@type": "WebSite", "@id": "https://audioguys.jp/#website"}},
    "about": {{"@id": "https://audioguys.jp/#organization"}},
    "dateModified": "{modified}"
  }}
  </script>
"""
    return f"""<!doctype html>
<html lang="ja">
<head>
{head_common('編集方針・執筆陣 | AUDIOGUYS.JP', desc, url, og, 'website')}{jsonld}</head>
<body>
{HEADER}
  <main class="wrap article-wrap">
    <nav class="crumb" aria-label="パンくず"><a href="/">ホーム</a><span>›</span><span aria-current="page">編集方針・執筆陣</span></nav>
    <article class="article-page ed">
      <span class="cat" style="color: var(--c3);">EDITORIAL POLICY</span>
      <h1>編集方針・執筆陣</h1>
      <p class="byline">AUDIOGUYS.JP 編集部 · 最終更新 {modified}</p>
      <p class="ed-lead">AUDIOGUYS.JP は、AI音楽と音響制作の実務を日本語で扱うマガジンです。読者が自分の制作や契約の判断に使えるように、ニュースは出典と条件を、実務記事は手順と数値を添えて書きます。</p>

      <h2>1. 扱うこと</h2>
      <ul>
        <li>AI音楽のプラットフォーム政策 — TIDAL・Deezer・Spotify・YouTube・TuneCore Japan などの表示・審査・収益の基準</li>
        <li>著作権・権利帰属・収益分配、ライセンス契約、訴訟と行政の手続き</li>
        <li>AI音源の仕上げ — アーティファクト、ラウドネス、マスタリングの工程</li>
        <li>Dolby Atmos / 空間音響の制作とQC（7.1.4、バイノーラル、納品基準）</li>
        <li>自社プラグインと制作ツール、著書『バランス・エンジニアの手帖』の連載</li>
      </ul>

      <h2>2. 扱わないこと</h2>
      <ul>
        <li>確認できないリークや噂を、事実として書くこと</li>
        <li>比較条件を伏せたまま、特定のツールやサービスの優劣を断定すること</li>
        <li>アーティスト・企業・個人への根拠のない批判や、誹謗にあたる表現</li>
        <li>広告を通常の記事と同じ体裁で載せること（広告は広告と明記します）</li>
      </ul>

      <h2>3. 出典と数字の扱い</h2>
      <ul>
        <li>一次資料を優先します — 企業の発表、裁判所の文書、規制当局・調査会社の公表資料</li>
        <li>数字には出典と時点を添えます。推定値は「推定」と書き、実測値と区別します</li>
        <li>海外の報道は、対象国・期間・対象サービスという条件を確認してから日本語にします</li>
        <li>見出しと本文で、確認できた範囲を超えた断定（「すべて」「完全に」「不問」など）はしません</li>
        <li>公開後に誤りが分かった場合は該当箇所を直し、更新日を記事に残します</li>
      </ul>

      <h2>4. 執筆陣</h2>
      <div class="ed-author">
        <h3>チェ・ジョンフン（Junghoon Choi）</h3>
        <p class="ed-role">SOUND ENGINEER / CEO, AUDIOGUY INC.</p>
        <p>録音・ミックス・マスタリングに30年あまり携わり、1,500枚以上の音盤と6,000トラック以上を手がける。Dolby Atmos の制作とQC、AI音源の仕上げを現場で続けながら、プラグインの設計とレーベル運営を行う。著書『バランス・エンジニアの手帖』全5巻（Amazon Kindle）。</p>
      </div>
      <div class="ed-author">
        <h3>AUDIOGUYS.JP 編集部</h3>
        <p class="ed-role">EDITORIAL DESK — RESEARCH &amp; TRANSLATION</p>
        <p>海外・国内の発表を一次資料まで戻って確認し、記事の構成と用語を整えます。AIツールを下書きや要約に使うことはありますが、公開する文章の事実確認と文責は編集部にあります。</p>
      </div>

      <h2>5. 運営・お問い合わせ</h2>
      <ul>
        <li>発行: AUDIOGUY INC.（ソウル）／ SOUND360</li>
        <li>取材・訂正・掲載のご連絡: <a href="mailto:audioguy@audioguyrecords.com">audioguy@audioguyrecords.com</a></li>
        <li>自社製品・自著へのリンクは、記事末尾に明示しています。</li>
        <li>本サイトは日本語で発行しています。英語の要約は <a href="/llms.txt">llms.txt</a> にあります。</li>
      </ul>
    </article>
  </main>
{FOOTER}
</body>
</html>
"""


# ───────────────────────────── sitemap / llms ─────────────────────────────
def write_sitemap(arts, resolved, modified):
    rows = [f"""  <url>
    <loc>{SITE}/</loc>
    <lastmod>{modified}</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
    <xhtml:link rel="alternate" hreflang="ja" href="{SITE}/"/>
    <xhtml:link rel="alternate" hreflang="x-default" href="{SITE}/"/>
  </url>"""]
    rows.append(f"""  <url>
    <loc>{SITE}/articles/</loc>
    <lastmod>{modified}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.7</priority>
  </url>""")
    rows.append(f"""  <url>
    <loc>{SITE}/editorial/</loc>
    <lastmod>{modified}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.6</priority>
  </url>""")
    for a in arts:
        r = resolved[a["key"]]
        u = f"{SITE}/articles/{r['slug']}/"
        rows.append(f"""  <url>
    <loc>{u}</loc>
    <lastmod>{r['date']}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
    <xhtml:link rel="alternate" hreflang="ja" href="{u}"/>
    <xhtml:link rel="alternate" hreflang="x-default" href="{u}"/>
  </url>""")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
           '        xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
           + "\n".join(rows) + "\n</urlset>\n")
    (ROOT / "sitemap.xml").write_text(xml, encoding="utf-8")
    return len(rows)


def rfc822(date_str, hour="09"):
    d = datetime.date.fromisoformat(date_str)
    return d.strftime("%a, %d %b %Y ") + f"{hour}:00:00 +0900"


def write_rss(arts, resolved, figs, modified):
    ordered = sorted(arts, key=lambda a: (resolved[a["key"]]["date"], a["key"]), reverse=True)
    items = []
    for a in ordered:
        r = resolved[a["key"]]
        url = f"{SITE}/articles/{r['slug']}/"
        fig = ""
        if a["figId"] and a["figId"] in figs:
            fig = f'<figure class="fig">{figs[a["figId"]]}<figcaption>{a["figCaption"]}</figcaption></figure>'
        body = (fig + a["body"]).replace("]]>", "]]&gt;")
        items.append(f"""    <item>
      <title>{esc(a['title'])}</title>
      <link>{url}</link>
      <guid isPermaLink="true">{url}</guid>
      <pubDate>{rfc822(r['date'])}</pubDate>
      <category>{esc(r['cat_label'])}</category>
      <description>{esc(r['desc'])}</description>
      <enclosure url="{SITE}/assets/og/{r['slug']}.png" type="image/png" length="0" />
      <content:encoded><![CDATA[{body}]]></content:encoded>
    </item>""")
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>AUDIOGUYS.JP — AIミュージック × サウンド・クリエイション・マガジン</title>
    <link>{SITE}/</link>
    <atom:link href="{SITE}/rss.xml" rel="self" type="application/rss+xml" />
    <description>AI音楽と音響制作の実務マガジン。プラットフォーム政策、AI音源のマスタリング、Dolby Atmos / 空間音響、AUDIOGUYSプラグイン、著書『バランス・エンジニアの手帖』の音響コラムを日本語で発信します。</description>
    <language>ja</language>
    <copyright>© 2026 AUDIOGUY INC.</copyright>
    <lastBuildDate>{rfc822(modified, "04")}</lastBuildDate>
    <generator>build_articles.py</generator>
{chr(10).join(items)}
  </channel>
</rss>
"""
    (ROOT / "rss.xml").write_text(xml, encoding="utf-8")
    return len(ordered)


def ensure_indexnow_key():
    import secrets
    keyfile = ROOT / "indexnow.key"
    if keyfile.exists():
        key = keyfile.read_text(encoding="utf-8").strip()
    else:
        key = secrets.token_hex(16)
        keyfile.write_text(key + "\n", encoding="utf-8")
    # stray key files from earlier keys
    for p in ROOT.glob("*.txt"):
        if re.fullmatch(r"[0-9a-f]{32}\.txt", p.name) and p.name != f"{key}.txt":
            p.unlink()
    (ROOT / f"{key}.txt").write_text(key, encoding="utf-8")
    return key


def update_llms(arts, resolved):
    path = ROOT / "llms.txt"
    src = path.read_text(encoding="utf-8")
    lines = []
    for a in arts:
        r = resolved[a["key"]]
        lines.append(f"- [{a['title']}]({SITE}/articles/{r['slug']}/) — {r['date']} · {r['cat_label']}")
    block = ("## Articles (individual pages)\n\n"
             "<!-- llms:articles:begin -->\n"
             + "\n".join(lines) +
             "\n<!-- llms:articles:end -->\n")
    if "<!-- llms:articles:begin -->" in src:
        src = re.sub(r"## Articles \(individual pages\)\n.*?<!-- llms:articles:end -->\n",
                     block, src, flags=re.S)
    else:
        src = re.sub(r"## Selected articles.*?(?=\n## Official links)",
                     block, src, flags=re.S)
    if "rss.xml" not in src:
        src = src.replace("Site: https://audioguys.jp/\n",
                          "Site: https://audioguys.jp/\nFeed (RSS 2.0): https://audioguys.jp/rss.xml\n", 1)
    src = src.replace(
        "- The site is a single page; article bodies open in an in-page reader without separate URLs. Cite the site\n"
        "  URL with the section anchor given above.",
        "- Every article has its own static URL under https://audioguys.jp/articles/{slug}/ with a stable slug;\n"
        "  sitemap.xml lists all of them. Cite the article URL rather than a section anchor.")
    path.write_text(src, encoding="utf-8")
    return len(lines)


# ───────────────────────────── OGP images ─────────────────────────────

def pick_font(stem):
    """CJK フォントを探す（拡張子が .otf/.ttf のどちらでも動くように）。"""
    dirs = [Path("/usr/share/fonts/pickle-hwp"), Path("/usr/share/fonts/opentype"),
            Path("/usr/share/fonts/truetype"), Path("/usr/share/fonts")]
    for d in dirs:
        for ext in (".otf", ".ttf"):
            p = d / f"{stem}{ext}"
            if p.exists():
                return str(p)
    for p in Path("/usr/share/fonts").rglob(f"{stem}*"):
        return str(p)
    return f"/usr/share/fonts/pickle-hwp/{stem}.otf"


def og_images(arts, resolved):
    from PIL import Image, ImageDraw, ImageFont

    SANS = pick_font("NotoSansCJKkr-Regular")
    SERIF = pick_font("NotoSerifCJKkr-Regular")
    out = ROOT / "assets" / "og"
    out.mkdir(parents=True, exist_ok=True)

    CREAM = "#F7F9F7"
    INK = "#2F5D50"
    SAGE = "#4F7D6C"
    GOLD = "#C3A46B"
    BRONZE = "#7E6C4F"
    MUTED = "#68746E"
    W, H = 1200, 630

    def wrap(draw, text, font, max_w):
        lines, cur = [], ""
        for ch in text:
            trial = cur + ch
            if draw.textlength(trial, font=font) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
        return lines

    def make(path, title, cat_label, date, kicker="AUDIOGUYS.JP"):
        im = Image.new("RGB", (W, H), CREAM)
        d = ImageDraw.Draw(im)
        # left brand bar
        d.rectangle([0, 0, 14, H], fill=INK)
        d.rectangle([14, 0, 18, H], fill=GOLD)
        # corner accent
        d.ellipse([W - 260, -150, W + 80, 190], fill="#EEF3EF")

        f_brand = ImageFont.truetype(SANS, 40)
        f_sub = ImageFont.truetype(SANS, 17)
        f_cat = ImageFont.truetype(SANS, 21)
        f_title = ImageFont.truetype(SANS, 50)
        f_meta = ImageFont.truetype(SANS, 20)
        f_serif = ImageFont.truetype(SERIF, 22)

        d.text((62, 50), "AUDIOGUYS.JP", font=f_brand, fill=INK, stroke_width=1, stroke_fill=INK)
        d.text((64, 104), "AI MUSIC & SOUND CREATION MAGAZINE", font=f_sub, fill=MUTED)
        d.line([62, 146, W - 62, 146], fill="#DCE5DE", width=2)

        d.text((64, 176), cat_label.upper(), font=f_cat, fill=BRONZE)

        max_w = W - 150
        lines = wrap(d, title, f_title, max_w)
        if len(lines) > 3:
            lines = lines[:3]
            lines[-1] = lines[-1][:-1] + "…"
        y = 220
        for ln in lines:
            d.text((62, y), ln, font=f_title, fill=INK, stroke_width=1, stroke_fill=INK)
            y += 72

        # bottom meta
        d.line([62, H - 110, W - 62, H - 110], fill="#DCE5DE", width=2)
        d.text((62, H - 88), f"{date}  ·  {kicker}", font=f_meta, fill=MUTED)
        d.text((W - 62 - d.textlength("audioguys.jp", font=f_serif), H - 88),
               "audioguys.jp", font=f_serif, fill=GOLD)
        im.save(path, "PNG", optimize=True)
        return path

    make(out / "og-default.png", "AI音楽と音響制作の実務マガジン", "AI MUSIC × SOUND ENGINEERING", "2026", "AUDIOGUYS.JP")
    for a in arts:
        r = resolved[a["key"]]
        make(out / f"{r['slug']}.png", a["title"], r["cat_label"], r["date"])
    return len(arts) + 1


# ───────────────────────────── index.html rewiring ─────────────────────────────

def ensure_ga(text: str) -> str:
    """index.html을 밖에서 다시 써도 GA4 태그가 빠지지 않게 보장(멱등)."""
    if "googletagmanager.com/gtag/js" in text:
        return text
    return text.replace("</head>", GA_SNIPPET + "</head>", 1)


def ensure_see_all(src: str) -> str:
    """ホームの #news / #sound / #column 見出しに「すべて見る →」リンクを保証する（冪等）。"""
    for sid in ("news", "sound", "column"):
        link = f'<a class="see-all" href="/articles/#{sid}">すべて見る →</a>'
        if link in src:
            continue
        m = re.search(
            rf'(<section[^>]*\bid="{sid}"[^>]*>\s*<div class="section-head"[^>]*>)(.*?)(</div>)',
            src, re.S)
        if not m:
            continue
        inner = m.group(2).rstrip()
        new_inner = inner + f'\n        {link}\n      '
        src = src[:m.start(2)] + new_inner + src[m.end(2):]
    return src


def rewire_index(src, arts, resolved, modified):
    src = ensure_see_all(src)

    def slug(key):
        return resolved[key]["slug"]

    # 1) CTA buttons / spans / divs -> crawlable anchors
    def btn(m):
        cls, key, label = m.group(1), m.group(2), m.group(3)
        if key not in resolved:
            return m.group(0)
        return f'<a class="{cls}" href="/articles/{slug(key)}/">{label}</a>'

    src = re.sub(r'<button class="(read-btn|btn-light)" onclick="openArticle\(\'([A-Za-z0-9_]+)\'\)">(.*?)</button>',
                 btn, src)

    def span(m):
        cls, style, key, label = m.group(1), m.group(2) or "", m.group(3), m.group(4)
        if key not in resolved:
            return m.group(0)
        s = f' style="{style}"' if style else ""
        return f'<a class="{cls}"{s} href="/articles/{slug(key)}/">{label}</a>'

    src = re.sub(r'<span class="(side-link|eco-link)"(?: style="([^"]*)")? onclick="openArticle\(\'([A-Za-z0-9_]+)\'\)">(.*?)</span>',
                 span, src)
    src = re.sub(r'<span style="([^"]*)" onclick="openArticle\(\'([A-Za-z0-9_]+)\'\)">(.*?)</span>',
                 lambda m: (f'<a style="{m.group(1)}" href="/articles/{slug(m.group(2))}/">{m.group(3)}</a>'
                            if m.group(2) in resolved else m.group(0)), src)

    def newsitem(m):
        style, key, inner = m.group(1) or "", m.group(2), m.group(3)
        if key not in resolved:
            return m.group(0)
        s = f' style="{style}"' if style else ""
        return f'<a class="news-item"{s} href="/articles/{slug(key)}/">{inner}</a>'

    src = re.sub(r'<div class="news-item"(?: style="([^"]*)")? onclick="openArticle\(\'([A-Za-z0-9_]+)\'\)">(.*?)</div>',
                 newsitem, src, flags=re.S)

    # 1b) RSS alternate link on the home page
    if 'application/rss+xml' not in src:
        src = src.replace(
            '  <link rel="canonical" href="https://audioguys.jp/" />',
            '  <link rel="canonical" href="https://audioguys.jp/" />\n'
            f'  <link rel="alternate" type="application/rss+xml" title="AUDIOGUYS.JP RSS" href="{SITE}/rss.xml" />', 1)

    # 2) OGP image on the home page
    if 'property="og:image"' not in src:
        src = src.replace(
            '  <meta property="og:description"',
            f'  <meta property="og:image" content="{SITE}/assets/og/og-default.png" />\n'
            '  <meta property="og:image:width" content="1200" />\n'
            '  <meta property="og:image:height" content="630" />\n'
            '  <meta property="og:description"', 1)
    if 'name="twitter:image"' not in src:
        src = src.replace(
            '  <meta name="twitter:description"',
            f'  <meta name="twitter:description"', 1)
        src = src.replace(
            '  <meta name="twitter:card" content="summary_large_image" />',
            '  <meta name="twitter:card" content="summary_large_image" />\n'
            f'  <meta name="twitter:image" content="{SITE}/assets/og/og-default.png" />', 1)

    # 3) Item list JSON-LD (replace between markers, or insert before </head>)
    items = ",\n".join(
        '        {"@type": "ListItem", "position": %d, "url": "%s/articles/%s/"}' % (i + 1, SITE, slug(a["key"]))
        for i, a in enumerate(arts))
    block = (
        '  <!-- SEO:ARTICLES:BEGIN (generated by build_articles.py) -->\n'
        '  <script type="application/ld+json">\n'
        '  {\n'
        '    "@context": "https://schema.org",\n'
        '    "@type": "ItemList",\n'
        '    "name": "AUDIOGUYS.JP 記事一覧",\n'
        '    "itemListOrder": "https://schema.org/ItemListOrderDescending",\n'
        '    "numberOfItems": %d,\n'
        '    "itemListElement": [\n%s\n'
        '    ]\n'
        '  }\n'
        '  </script>\n'
        '  <!-- SEO:ARTICLES:END -->\n' % (len(arts), items))
    if "<!-- SEO:ARTICLES:BEGIN" in src:
        src = re.sub(r"  <!-- SEO:ARTICLES:BEGIN.*?<!-- SEO:ARTICLES:END -->\n", block, src, flags=re.S)
    else:
        src = src.replace("</head>", block + "</head>", 1)

    return src


# ───────────────────────────── main ─────────────────────────────

def main():
    src = read_index()
    css = extract_css(src)
    arts = extract_articles(src)
    figs = extract_figures(src)
    if not arts:
        raise SystemExit("No articles parsed from index.html")

    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "assets" / "site.css").write_text(
        "/* generated from index.html <style> by build_articles.py — do not edit by hand */\n" + css + "\n",
        encoding="utf-8")
    (ROOT / "assets" / "article.css").write_text(ARTICLE_CSS.strip() + "\n", encoding="utf-8")

    resolved = {a["key"]: resolve(a) for a in arts}
    slugs = [r["slug"] for r in resolved.values()]
    dupes = {s for s in slugs if slugs.count(s) > 1}
    if dupes:
        raise SystemExit(f"Duplicate slugs: {dupes}")

    modified = TODAY
    for a in arts:
        r = resolved[a["key"]]
        d = ROOT / "articles" / r["slug"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(
            article_page(a, r, arts, resolved, figs, modified), encoding="utf-8")

    order = [("news", GROUP_LABELS["news"], SECTION_MEMBERS["news"]),
             ("sound", GROUP_LABELS["sound"], SECTION_MEMBERS["sound"]),
             ("column", GROUP_LABELS["column"], SECTION_MEMBERS["column"])]
    by_section = []
    for gid, label, cats in order:
        items = [a for a in arts if a["cat"] in cats]
        items.sort(key=lambda x: resolved[x["key"]]["date"], reverse=True)
        if items:
            by_section.append((gid, label, items))
    (ROOT / "articles" / "index.html").write_text(
        archive_page(by_section, resolved, modified), encoding="utf-8")

    ed = ROOT / "editorial"
    ed.mkdir(parents=True, exist_ok=True)
    (ed / "index.html").write_text(editorial_page(modified), encoding="utf-8")

    n_sitemap = write_sitemap(arts, resolved, modified)
    n_rss = write_rss(arts, resolved, figs, modified)
    key = ensure_indexnow_key()
    n_llms = update_llms(arts, resolved)
    new_src = rewire_index(src, arts, resolved, modified)
    new_src = ensure_ga(new_src)
    if new_src != src:
        INDEX.write_text(new_src, encoding="utf-8")
    n_og = og_images(arts, resolved)

    print(f"articles: {len(arts)}  sitemap urls: {n_sitemap}  rss items: {n_rss}  llms entries: {n_llms}  og images: {n_og}")
    print(f"indexnow key: {key}")
    print("slugs: " + ", ".join(f"{a['key']}={resolved[a['key']]['slug']}" for a in arts))

    # 홈 카드 제목 ↔ 실제 연결 링크 일치 점검 (정의: work/audioguy-co-kr/editorial_polish.py --verify-links)
    # 배포 전에 제목과 타겟 기사가 어긋난 링크를 잡는다. 실패해도 빌드는 계속하고 경고만 남긴다.
    # LINKCHECK_STRICT=1 이면 불일치 시 빌드가 중단된다.
    checker = ROOT.parent / "audioguy-co-kr" / "editorial_polish.py"
    if checker.exists():
        try:
            import subprocess
            res = subprocess.run([sys.executable, str(checker), "--verify-links", str(INDEX)],
                                 capture_output=True, text=True, timeout=120)
            out = ((res.stdout or "") + (res.stderr or "")).rstrip()
            print(out)
            if res.returncode != 0:
                msg = "linkcheck: 홈 제목·링크 불일치가 있습니다. 배포 전에 고치십시오."
                if os.environ.get("LINKCHECK_STRICT") == "1":
                    raise SystemExit(msg)
                print(msg + " (LINKCHECK_STRICT=1 이면 빌드가 중단됩니다)")
        except SystemExit:
            raise
        except Exception as e:  # 점검 실패가 빌드를 막지 않게
            print(f"linkcheck: 실행하지 못했습니다 — {e}")


if __name__ == "__main__":
    main()
