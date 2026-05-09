import datetime
import os
import sys
import zoneinfo

from anthropic import Anthropic

PROMPT = """直近1〜2ヶ月以内に新規オープンした、話題のラーメン店を紹介してください。
東京を中心に7〜8軒、神奈川・千葉・埼玉から合計2〜3軒程度。

各店について以下を箇条書きでまとめてください:
- 店名
- 所在地（最寄り駅・徒歩何分）
- オープン日
- ジャンル（家系/二郎系/煮干し/担々麺/塩/醤油/つけ麺など）
- 看板メニューと価格
- 話題になっているポイント（店主の経歴、復活劇、有名人プロデュース等）
- 出典URL（食べログ、ラーメンデータベース、ブログ、ニュース記事）

# 重要なルール
- 店名・所在地・オープン日まで一次情報で確認できる店だけを掲載すること。
- 「店名不明」「詳細未確認」のような曖昧な店は絶対に出さないこと。情報がなければ件数を減らしてよい。
- 既に有名な老舗の話ではなく、本当に最近オープンした新店を扱うこと。
- 出力形式は GitHub Issue 本文として読みやすい Markdown。
  - 見出し `## 東京` `## 神奈川・千葉・埼玉` を使う。
  - 各店は `### 店名` の見出し + 箇条書きで構成する。
- 最後に `## 出典一覧` セクションを設け、参照したURLを箇条書きで列挙すること。
"""


def main() -> int:
    client = Anthropic()

    response = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=8192,
        thinking={"type": "adaptive"},
        output_config={"effort": "high"},
        tools=[
            {
                "type": "web_search_20260209",
                "name": "web_search",
                "max_uses": 12,
            }
        ],
        messages=[{"role": "user", "content": PROMPT}],
    )

    parts: list[str] = []
    for block in response.content:
        if block.type == "text":
            parts.append(block.text)
    body = "\n".join(p for p in parts if p.strip())

    if not body.strip():
        print("ERROR: model returned no text content", file=sys.stderr)
        return 1

    jst = zoneinfo.ZoneInfo("Asia/Tokyo")
    today = datetime.datetime.now(jst).strftime("%Y-%m-%d")
    header = f"# 🍜 ラーメン新店ピックアップ ({today})\n\n"
    footer = (
        "\n\n---\n"
        "_このIssueは GitHub Actions により毎週月曜09:00 JSTに自動生成されています "
        "(`.github/workflows/ramen-weekly.yml`)。_\n"
    )

    out_path = os.environ.get("GITHUB_OUTPUT_FILE", "body.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(header + body + footer)

    title = f"🍜 ラーメン新店ピックアップ ({today})"
    title_path = os.environ.get("GITHUB_TITLE_FILE", "title.txt")
    with open(title_path, "w", encoding="utf-8") as f:
        f.write(title)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
