# 首都圏グルメ週刊レポート

毎週月曜朝 8:00 JST、首都圏（渋谷・銀座・港区エリア）のおしゃれな飲食店とお得情報を、Claude API がリサーチして LINE に届けるパーソナル情報エージェント。

## アーキテクチャ

```
GitHub Actions (cron: 月曜 8:00 JST)
        │
        ▼
   main.py
        │
        ├─ Anthropic API (Opus 4.7 + Web Search) でリサーチ
        │
        └─ LINE Messaging API でプッシュ通知
```

## セットアップ手順

実装ロードマップに沿って3段階で進めます。

---

### ステップA：ローカル動作確認（dry-run）

ローカルでレポートが生成できることを確認します。

#### 1. Python 仮想環境を作成

```bash
python -m venv venv
source venv/bin/activate          # Windows は venv\Scripts\activate
pip install -r requirements.txt
```

#### 2. Anthropic API キーを設定

[Anthropic Console](https://console.anthropic.com/) で API キーを取得し、環境変数に設定。

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

#### 3. ドライランで実行

```bash
python main.py --dry-run
```

レポートがコンソールに表示されれば成功です。生成には Web 検索を含めて 1〜2 分ほどかかります。

#### 困ったとき

| 症状 | 対処 |
| --- | --- |
| `web_search_20250305` ツールが認識されない | `pip install -U anthropic` で SDK を最新化 |
| API 認証エラー | API キーの先頭に空白がないか・残クレジットがあるか確認 |
| Web 検索が失敗する | `main.py` の `WEB_SEARCH_MAX_USES` を減らす、または一時的にツール指定を外す |

レポートの品質に不満があれば、`prompt.md` を編集して再実行してください。

---

### ステップB：LINE 配信

dry-run の出力を LINE に届くようにします。

#### 1. LINE Messaging API のチャネルを作成

1. [LINE Developers](https://developers.line.biz/) にログイン
2. プロバイダー作成 → Messaging API チャネル作成
3. **Channel access token (long-lived)** を発行 → 控える

#### 2. 自分の User ID を取得

最も詰まりやすい工程です。手順：

1. LINE Developers の作成したチャネルの「Messaging API 設定」タブで **QRコード** を表示
2. QRコードを LINE で読み取り、Bot を友だち追加
3. 同じ画面の「**Your user ID**」（"U" で始まる33文字）を控える
   - 表示されない場合：「LINE 公式アカウント機能 → アカウント設定」でユーザーIDを有効化

#### 3. 環境変数を追加

```bash
export LINE_CHANNEL_ACCESS_TOKEN="..."
export LINE_USER_ID="U..."
```

#### 4. 本番モードで実行

```bash
python main.py
```

LINE にレポートが届けば成功です。

---

### ステップC：GitHub Actions による自動配信

毎週月曜 8:00 JST に自動で動くようにします。

#### 1. リポジトリを GitHub に push

```bash
git init
git add .
git commit -m "Initial commit"
gh repo create weekly-gourmet-report --private --source=. --push
```

#### 2. Secrets を設定

```bash
gh secret set ANTHROPIC_API_KEY
gh secret set LINE_CHANNEL_ACCESS_TOKEN
gh secret set LINE_USER_ID
```

#### 3. ワークフローの動作確認

```bash
# 手動でトリガーして即座に配信されるか確認
gh workflow run weekly_report.yml
gh run watch
```

`.github/workflows/weekly_report.yml` の `cron: '0 23 * * 0'` は **日曜 23:00 UTC = 月曜 8:00 JST** です。

---

## ファイル構成

| ファイル | 役割 |
| --- | --- |
| `main.py` | レポート生成 → LINE 配信 |
| `prompt.md` | Claude へのプロンプト（v1.1） |
| `requirements.txt` | Python 依存関係 |
| `.github/workflows/weekly_report.yml` | 週次 cron 定義 |
| `CLAUDE.md` | Claude Code 用のプロジェクトコンテキスト |

## コスト目安

| 項目 | 月額 |
| --- | --- |
| Claude API（Opus 4.7、週1回・Web検索10回程度） | 150〜300円 |
| LINE Messaging API（無料枠 月200通） | 0円 |
| GitHub Actions（無料枠 月2000分） | 0円 |
| **合計** | **月 200〜300円** |

## カスタマイズ

- **エリアやコンテンツ構成を変えたい** → `prompt.md` を編集
- **配信時刻を変えたい** → `.github/workflows/weekly_report.yml` の cron 式を変更
- **配信頻度を増やしたい** → 同上（ただし LINE 無料枠 月200通に注意）
