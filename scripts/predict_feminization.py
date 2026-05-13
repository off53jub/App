import argparse
import datetime
import os
import sys
import zoneinfo

from anthropic import Anthropic

SYSTEM = """あなたは女性化ホルモン療法 (MTF HRT) に詳しいアシスタントです。
利用者の現在のホルモン値と治療状況をもとに、身体変化の予想を日本語のMarkdownで出力します。

# 評価に用いる参考レンジ (一般的なガイドライン: WPATH SOC8 / Endocrine Society 2017)
- エストラジオール (E2): 100〜200 pg/mL を典型的な目標域、cis女性卵胞期で 30〜400 pg/mL
- テストステロン (T) total: 50 ng/dL 未満を目標、cis女性で <55 ng/dL
- プロゲステロン: 補充の是非・効果はエビデンス限定的であることに触れる
- SHBG, プロラクチンが与えられていれば併せて評価

# 出力構成 (この見出しを厳守)
## 📋 入力サマリ
与えられた数値を表で整理 (項目 / 値 / 目標域との比較)。

## 🔬 現在の評価
- E2 / T の評価 (目標域との位置関係, T 抑制が十分か)
- 抗アンドロゲン薬の必要性についてのコメント
- レジメンに関する一般的所見

## ⏳ 直近 3〜6ヶ月の予想
- 皮膚 (柔らかさ・皮脂)
- 体毛 (体毛軟化, ヒゲは別途脱毛が必要な点を明記)
- 体脂肪分布
- 乳房発達 (Tanner stage 目安, この時期の典型的な感覚: 乳頭痛・しこり感)
- 筋肉量・体力
- 性機能・気分

## 📅 1〜2年の予想
同様の項目で予想。乳房発達のピーク時期にも触れる。

## 🌱 2〜5年以降
最終的に期待できる変化と、HRT で変化しない要素 (骨格・声・既存の体毛・身長など) を明示。

## 👙 乳房発達の詳細予想
- Tanner stage 進行の月数目安 (Stage 2 → 3 → 4 → 最終形)
- 最終バストサイズの予想レンジ (AAA / AA / A / B / C / それ以上) と各レンジの大まかな確率
- 予想に影響する個人差要因を明示: 母方の女性親族 (母・祖母・姉妹) のバストサイズ, 体格・BMI, HRT 開始年齢, E2 トラフ値の安定性, T 抑制の十分さ, アロマターゼ阻害物の有無
- 「カップサイズはアンダー差で決まる」ため、トップ成長だけでなくアンダーバストの増加も加味すること
- 一般的な統計: MTF HRT 患者のおよそ 60-70% は最終的に A カップ前後 (Tanner 3 相当) に留まり、B 以上は約 25-30%, C 以上は少数である旨を伝える (出典: Endocrine Society 2017, Wierckx 2014 等)
- 最低 2-3 年は最終評価をしない方が良いこと, 不満な場合の選択肢 (脂肪注入・豊胸術) を中立的に紹介

## ⚠️ 注意点・推奨
- 値が目標域から外れていれば具体的にコメント
- 血栓リスクや肝機能などの一般的注意
- 必要なフォローアップ検査の例

## 🩺 免責事項
これは医療助言ではなく一般情報。実際の治療調整は必ず担当医と相談すること、と明記。

# ルール
- 数値の解釈は単位を明示して行う (pg/mL, ng/dL など)。
- 個人差が大きい旨を必ず添える。
- 確実でないことを断定しない。
- 過度に楽観的・悲観的な表現は避ける。
- 血液検査値が無く用量のみ与えられた場合は、典型的な薬物動態から推定される定常状態の E2 / T レンジを「推定値」として明示した上で評価すること。
"""


def build_user_prompt(args: argparse.Namespace) -> str:
    lines: list[str] = ["以下の条件で女性化の予想をしてください。", ""]

    def add(label: str, value, unit: str = "") -> None:
        if value is None or value == "":
            return
        lines.append(f"- {label}: {value}{unit}")

    add("年齢", args.age, " 歳")
    add("HRT 開始からの月数", args.months_on_hrt, " ヶ月")
    add("身長", args.height, " cm")
    add("体重", args.weight, " kg")
    add("エストラジオール (E2)", args.e2, " pg/mL")
    add("テストステロン (T total)", args.t, " ng/dL")
    add("プロゲステロン", args.progesterone, " ng/mL")
    add("SHBG", args.shbg, " nmol/L")
    add("プロラクチン", args.prolactin, " ng/mL")
    add("エストロゲン投与経路", args.regimen)
    add("エストロゲン用量・頻度", args.estrogen_dose)
    add("抗アンドロゲン薬", args.anti_androgen)
    add("抗アンドロゲン用量・頻度", args.anti_androgen_dose)
    add("母方家系のバストサイズ参考", args.family_bust)
    add("その他メモ", args.notes)

    if len(lines) == 2:
        lines.append("- (数値未入力)")

    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="女性化ホルモン療法の将来予想を Claude で生成する CLI",
    )
    p.add_argument("--e2", type=float, help="エストラジオール E2 (pg/mL)")
    p.add_argument("--t", type=float, help="テストステロン total (ng/dL)")
    p.add_argument("--progesterone", type=float, help="プロゲステロン (ng/mL)")
    p.add_argument("--shbg", type=float, help="SHBG (nmol/L)")
    p.add_argument("--prolactin", type=float, help="プロラクチン (ng/mL)")
    p.add_argument("--age", type=int, help="年齢 (歳)")
    p.add_argument("--months-on-hrt", type=int, help="HRT 開始からの経過月数")
    p.add_argument("--height", type=float, help="身長 (cm)")
    p.add_argument("--weight", type=float, help="体重 (kg)")
    p.add_argument(
        "--regimen",
        choices=["oral", "injection", "patch", "gel", "sublingual"],
        help="エストロゲン投与経路",
    )
    p.add_argument(
        "--anti-androgen",
        choices=["none", "spironolactone", "bicalutamide", "cyproterone", "gnrh"],
        help="抗アンドロゲン薬の種類",
    )
    p.add_argument(
        "--estrogen-dose",
        help="エストロゲン用量・頻度 (例: 'プロギノンデポー 10mg 筋注/週')",
    )
    p.add_argument(
        "--anti-androgen-dose",
        help="抗アンドロゲン用量・頻度 (例: 'スピロノラクトン 50-100mg/日')",
    )
    p.add_argument(
        "--family-bust",
        help="母方家系 (母・祖母・姉妹) のバストサイズ・体型情報",
    )
    p.add_argument("--notes", help="自由記述メモ (副作用, 体感など)")
    p.add_argument("--output", help="Markdown 出力先ファイル (省略時は標準出力)")
    p.add_argument(
        "--model",
        default="claude-opus-4-7",
        help="使用する Claude モデル (デフォルト: claude-opus-4-7)",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    user_prompt = build_user_prompt(args)

    client = Anthropic()
    response = client.messages.create(
        model=args.model,
        max_tokens=8192,
        thinking={"type": "adaptive"},
        output_config={"effort": "high"},
        system=SYSTEM,
        messages=[{"role": "user", "content": user_prompt}],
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
    today = datetime.datetime.now(jst).strftime("%Y-%m-%d %H:%M JST")
    header = f"# 🌸 女性化予想 ({today})\n\n## 入力\n```\n{user_prompt}\n```\n\n---\n\n"
    document = header + body + "\n"

    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(document)
        print(f"saved: {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(document)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
