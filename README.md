# App

## Ticket Watcher

チケット販売ページの状態を監視し、変化があればすぐに通知する個人利用向けツールです。
詳しい使い方は [docs/TICKET_WATCHER.md](docs/TICKET_WATCHER.md) を参照してください。

```bash
pip install -r requirements.txt
playwright install chromium
cp .env.example .env  # 通知先を設定
python run.py web     # http://127.0.0.1:8000
```

## Scripts

- `scripts/generate_ramen_issue.py`: 週次のラーメンおすすめIssueを生成するスクリプト(`.github/workflows/ramen-weekly.yml` から実行)。
