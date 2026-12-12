# audioguys-jp

AUDIOGUYS.JP — AIミュージック × サウンド・エンジニアリング・マガジン（日本語）

- 公開URL: https://audioguys.jp/
- 本体: `index.html`（記事データ `ARTICLES` を内包する単一ページ）
- 記事の個別ページ: `/articles/{slug}/index.html`
- 記事アーカイブ: `/articles/`
- 編集方針・執筆陣: `/editorial/`（`build_articles.py` が生成。内容は同スクリプトの `editorial_page()` を編集）
- フィード: `/rss.xml`（RSS 2.0）／ `/sitemap.xml` ／ `/llms.txt`
- IndexNow キーファイル: `{key}.txt`（キーは `indexnow.key`）

## 記事を追加・更新するとき

```bash
# 1) index.html の ARTICLES に記事データを追加（必要なら slug: / desc: / date: も）
# 2) 生成・再配信
python3 build_articles.py     # /articles/**, sitemap.xml, rss.xml, llms.txt, OGP PNG, index CTA を再生成
python3 ping_indexnow.py      # Bing / Yandex などへ即時 ping（デプロイ後）
git add -A && git commit -m "..." && git push
```

`build_articles.py` は冪等。`ARTICLES` の各記事に任意で次を書ける:

- `slug: 'kebab-case-english-slug'` — URL スラッグ（未指定なら `build_articles.py` 内 `META`、それも無ければキー名）
- `desc: 'メタディスクリプション'` — 未指定なら先頭リード文から自動生成
- `date: '2026-12-06'` — 未指定なら `meta:` の日付、無ければ当日

## 構成
1. Cover story: AI音楽のプラットフォーム別基準
2. AIミュージック・ニュース: プラットフォーム政策・検出技術・著作権と収益・週間ダイジェスト
3. サウンド & エンジニアリング: AIマスタリング・Dolby Atmos QC・プラグイン・著書・レポート
4. 音響コラム連載: 著書『バランス・エンジニアの手帖』抜粋
5. AUDIOGUY Ecosystem: Plugins / Studio / AI Label / Books

© 2026 AUDIOGUY Inc.

## ブランド表記・チップ（2026-12-12 確定）
- 法人・著作権表記は `AUDIOGUY INC.`、対外ブランドと編集部は `AUDIOGUYS` / `AUDIOGUYS.JP 編集部`。
- 日本サイトに「audioguy.co.kr 由来」の文言は入れない（`SEOUL · SINCE 2000` のみ）。Family Sites には5ドメインを記載。
- 記事末尾の関連プラグイン・チップは `PLUGINS`（01 `#9D4F39` 〜 06 `#3F7273`）と `related_plugin_nos()` から自動生成。リンクは `https://audioguysplugins.com/?lang=jp#p01`〜`#p06`。
- 外部リンクの正規形: プラグイン `?lang=jp`（`/jp/` はリダイレクト）、スタジオ `https://www.sound360studio.com/`（日本語ルート）、Threads `threads.com`。
