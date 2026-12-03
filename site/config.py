"""サイトの設定（ここ以外に同じ値を書かない）。"""
import os

SITE_NAME = "スコア予報"
HEADER_SUB = "Bリーグの全試合をAIが予報"            # 名前・ロゴのそばに商品名を入れない
DESC = "WINNER対象のBリーグ（B.PREMIER・B.ONE）全試合をAIが予報し、外れも含めた的中率と回収率を公開しています。Jリーグは2月の再開から予報します。"
DOMAIN = "www.scoreyoho.com"; BASE_URL = f"https://{DOMAIN}"; REPO = "https://github.com/bunbunbunzai/scoreyoho"
X_URL = "https://x.com/scoreyoho"; IG_URL = "https://www.instagram.com/scoreyoho/"
SISTER = ("競馬全頭ログ", "https://www.ai-keiba-log.com/")
OFFICIAL_URL = "https://www.toto-dream.com/"
HELP_URL = "https://www.ncasa-japan.jp/you-do/treatment/treatment-map/"
GA_ID = os.environ.get("GA_ID", ""); CONTACT_MAIL = os.environ.get("CONTACT_MAIL", "")
STATS_FROM = "20261210"   # 成績を数え始める日。Task 17 で公開初日に直す
OG_DAYS = 30
BRAND = "#0b5cad"; ACCENT = "#f26b1d"      # ホーム勝ちの帯は BRAND、アウェイ勝ちの帯は ACCENT
FOOT_DISCLAIMER = "予報は情報提供を目的としたもので、的中や利益を保証するものではありません。くじの購入はご自身の判断と責任で行ってください。"
FOOT_AGE = "19歳未満の方はスポーツくじを購入できません。"
FOOT_TM = "WINNERは独立行政法人日本スポーツ振興センターの商標です。当サイトはJSC・各リーグ・各クラブとは関係ありません。"
