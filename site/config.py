"""サイトの設定（ここ以外に同じ値を書かない）。"""
import os
import re

SITE_NAME = "スコア予報"
HEADER_SUB = "Bリーグの全試合をAIが予報"            # 名前・ロゴのそばに商品名を入れない
DESC = ("WINNER対象のBリーグ（B.PREMIER・B.ONE）全試合をAIが予報し、外れも含めた的中率と回収率を公開しています。"
        "サッカー（Jリーグ・天皇杯）は、次の試合から予報します。")      # サッカーの予報が出たら build.main が sitekit.site_texts の文に替える
DOMAIN = "www.scoreyoho.com"; BASE_URL = f"https://{DOMAIN}"; REPO = "https://github.com/bunbunbunzai/scoreyoho"
X_URL = "https://x.com/scoreyoho"; IG_URL = "https://www.instagram.com/scoreyoho/"
SISTER = ("競馬全頭ログ", "https://www.ai-keiba-log.com/")
OFFICIAL_URL = "https://www.toto-dream.com/"
# 広告（アフィリエイト）のリンク。置くところには必ず「PR」と書く（sitekit.pr_link）。「AI vs あなた」の画面には置かない。
AD_ASP = "TGアフィリエイト（リンクシェア・ジャパン株式会社）"
TOTO_AFF_URL = "https://ad2.trafficgate.net/t/r/10/4564/319633_400204"   # 楽天toto（無料の利用登録）。TGのスコア予報（サイト400204）用のテキストリンク
HELP_URL = "https://www.ncasa-japan.jp/you-do/treatment/treatment-map/"
# Jリーグの冬の中断（2026-27季）：中断の初日・最終日・再開の日。J1 第20節（12/19）のあと、2027年分の試合は 2/13（土）から
# （Jリーグの発表 https://www.jleague.jp/corporate/pressrelease/article/16102 ）。天皇杯は中断のあいだも続く（決勝は 2027/1/1）。
SOCCER_BREAK = ("20261220", "20270212", "20270213")
JLEAGUE_SCHEDULE_URL = "https://www.jleague.jp/match/"      # Jリーグ公式の「今週の日程・結果」
# アクセス解析のタグの番号。"GTM-…" は Googleタグマネージャー、"G-…" は Googleアナリティクスを直接。空ならタグを入れない。
# 環境変数 GA_ID があればそれを使う（"off" で止める）。番号はページに出るもので、秘密ではない。
GA_ID = os.environ.get("GA_ID") or "GTM-NXS48XS9"
GA_ID = "" if GA_ID == "off" else GA_ID
# Google AdSense の番号（"ca-pub-…"）。中身のあるページの head に AdSense のコードを入れ、ads.txt を置く。空なら入れない。
# 環境変数 ADSENSE_CLIENT があればそれを使う（"off" で止める）。番号はページに出るもので、秘密ではない。
ADSENSE_CLIENT = os.environ.get("ADSENSE_CLIENT") or "ca-pub-2715397557499691"
ADSENSE_CLIENT = "" if ADSENSE_CLIENT == "off" else ADSENSE_CLIENT
ADSENSE_MIN_TEXT = 600     # 本文がこの字数に満たないページには、AdSense のコードを入れない（トップは除く）
# お問い合わせのページに載せるメールアドレス（公開するもの）。環境変数 CONTACT_MAIL があればそれを使う。
CONTACT_MAIL = os.environ.get("CONTACT_MAIL") or "scoreyoho@gmail.com"


def clean_vs_api(raw: str) -> str:
    """「AI vs あなた」のサーバーの URL。https:// のものと、手元の確認用の http://localhost・http://127.0.0.1 だけを使う。
    ほかの値は使わない（空にして知らせる）。空のときは、サイトにゲームを一切出さない。"""
    v = (raw or "").strip().rstrip("/")
    if not v:
        return ""
    if re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._~/-]*)?", v) or re.fullmatch(r"http://(localhost|127\.0\.0\.1)(:\d+)?", v):
        return v
    print(f"VS_API が使えない形なので、ゲームを出さない: {v[:40]}")
    return ""


VS_API = clean_vs_api(os.environ.get("VS_API", ""))
STATS_FROM = "20261204"   # 成績を数え始める日（最初に予報を公開した試合日）
OG_DAYS = 30
BRAND = "#0b5cad"; ACCENT = "#f26b1d"      # ホーム勝ちの帯は BRAND、アウェイ勝ちの帯は ACCENT
FOOT_DISCLAIMER = "予報は情報提供を目的としたもので、的中や利益を保証するものではありません。くじの購入はご自身の判断と責任で行ってください。"
FOOT_AGE = "19歳未満の方はスポーツくじを購入できません。"
FOOT_TM = "WINNERは独立行政法人日本スポーツ振興センターの商標です。当サイトはJSC・各リーグ・各クラブとは関係ありません。"
