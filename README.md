# 楽天ROOM自動投稿アシスタント（デモ版）

楽天市場APIで対象カテゴリの商品を自動取得し、スコアリング・炎上リスク判定・アレルゲン検出を経て投稿用の下書きを生成、Slackに通知するシステムです。投稿前に人間が確認・編集して楽天ROOMに手動投稿する運用を想定しています。

---

## 使用技術スタック

| カテゴリ | 技術 |
|---|---|
| 言語 | Python 3.10+ |
| 商品データ取得 | 楽天ウェブサービスAPI（ランキング・検索） |
| 紹介文生成 | Claude API / Anthropic（本番版のみ） |
| 通知 | Slack Incoming Webhook + Block Kit |
| Web情報収集 | requests + BeautifulSoup4 + DuckDuckGo HTML検索 |
| 依存管理 | python-dotenv |

---

## セットアップ手順

### 1. Python 仮想環境の作成・有効化

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 2. 依存パッケージのインストール

```bash
pip install -r requirements.txt
```

### 3. 環境変数の設定

```bash
cp .env.example .env
```

`.env` を開き、各項目を設定します。

| 変数名 | 説明 | 必須 |
|---|---|---|
| `RAKUTEN_APP_ID` | 楽天ウェブサービスのアプリID（UUID形式） | ✅ |
| `RAKUTEN_ACCESS_KEY` | 楽天アクセスキー（pk_...形式） | ✅ |
| `RAKUTEN_AFFILIATE_ID` | 楽天アフィリエイトID | 任意 |
| `ANTHROPIC_API_KEY` | Claude APIキー（本番版で必要） | 本番のみ |
| `SLACK_WEBHOOK_URL` | Slack Incoming Webhook URL | ✅ |

楽天ウェブサービスのAPIキーは [https://webservice.rakuten.co.jp/](https://webservice.rakuten.co.jp/) で取得できます。

### 4. 実行

```bash
python main.py draft
```

---

## 動作イメージ

- 楽天APIで指定カテゴリ（スキンケア・コスメ・ダイエットなど）の人気商品をランキング順に取得
- ポイント還元率・ランキング順位・レビュー評価・新発売フラグを組み合わせてスコアリング
- 薬機法違反表現・炎上リスクワードを `blacklist.json` で自動チェックし除外
- 投稿済み商品を `data/posted_history.json` で管理し、重複通知を防止
- 商品のキャプションからメーカー名・全成分・JANコードを抽出
- DuckDuckGo検索でメーカー公式HP・PRTIMESプレスリリース・@cosme掲載情報を補完
- 成分情報から食物28品目アレルゲン・化粧品旧指定成分を検出して注意喚起文を生成
- 生成した下書きを Slack Block Kit 形式で通知（商品名・カテゴリ・価格・スコア・商品URLリンク付き）

---

## ディレクトリ構成

```
rakuten-room-demo/
├── main.py              # エントリーポイント
├── pipeline.py          # 下書き生成パイプライン
├── scorer.py            # 楽天API取得・スコアリング
├── risk_check.py        # 炎上リスクチェック
├── collector.py         # Web情報収集（メーカーHP / PRTIMES / @cosme）
├── allergy_checker.py   # アレルゲン検出
├── generator.py         # 紹介文生成（デモ版: 簡略テキスト）
├── notifier.py          # Slack通知
├── logger.py            # ログ設定
├── blacklist.json       # NGワード定義
├── .env.example         # 環境変数サンプル
├── requirements.txt     # 依存パッケージ
└── data/                # 実行時に自動生成
    └── posted_history.json  # 投稿済み商品の履歴
```

---

## デモ版による制限事項

### 機能制限

| 機能 | デモ版 | 本番版 |
|---|---|---|
| 紹介文 | `[商品略称]、これはオススメ！` のみ | Claude APIで薬機法準拠の180〜220字を生成 |
| 価格比較 | なし | 価格.comと楽天価格をリアルタイム比較 |
| セット商品判定 | なし | バラ売り vs セット価格を比較 |
| 口コミ収集 | なし | DuckDuckGo経由で口コミを補完 |
| 楽天ROOMランキング収集 | なし | Playwrightで自動スクレイピング |
| 週次レポート | なし | Claude APIで傾向分析・フィードバック生成 |

### 設定値について

- `.env.example` の全ての値はダミーです
- 実際に動作させるには楽天ウェブサービスAPIキーと Slack Incoming Webhook URL が必要です
- 楽天APIの新エンドポイント（`openapi.rakuten.co.jp`）に対応しています（2026年5月以降）

---

## ライセンス

MIT License
