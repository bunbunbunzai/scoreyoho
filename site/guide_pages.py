"""はじめての人向けの読みもの：くじのある時期（/calendar/）と用語集（/glossary/）。

シーズンの合間に「WINNER いつから」「次はいつ買える」と探す人と、確率・◎〇▲などの言葉を知りたい人のためのページ。
日付は、出どころで確かめたものだけを書く（CALENDAR_CHECKED の日に確かめた）。分からない日付は書かず、公式で確かめるよう案内する。
ここは中身を作って返すだけ。ページの枠と書き出しは build.py がする。
"""
from __future__ import annotations

import html

import config
import sitekit

CALENDAR_CHECKED = "2026年12月21日"
J1_LAST = ("20270606", "https://web.gekisaka.jp/news/jleague/detail/464953-464953-fl")      # J1 最終節（2026/27）
J_SEASON_NEWS = "https://www.jleague.jp/news/article/32304/"                                  # 2026/27 の開催期間の発表
J_BREAK_NEWS = "https://www.jleague.jp/corporate/pressrelease/article/16102"                  # 冬の中断と2027年分の日程


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def calendar_page(data: dict) -> dict:
    nxt = sitekit.next_day({d: list(gs.values()) for d, gs in data["games"].items()}, data["now"])
    first, last, resume = config.SOCCER_BREAK
    nxt_html = (f'<p class="callout">次にくじの対象の試合がある日：<a href="/day/{nxt}/">{esc(sitekit.fmt_md(nxt))}</a>'
                '（その日の全試合の予報へ）</p>' if nxt else
                '<p class="callout">いま発表されている、くじの対象の試合はない。対象の試合は、販売の数日前に決まる。</p>')
    j1_last, j1_src = J1_LAST
    rows = [
        ("Jリーグ（J1・J2・J3）", f"2026/27シーズンは2026年8月に開幕。{sitekit.fmt_md(first)}から冬の中断に入り、"
                                 f"{sitekit.fmt_ymd(resume)}に再開。J1の最終節は{sitekit.fmt_ymd(j1_last)}。",
         [("Jリーグの発表（開催期間）", J_SEASON_NEWS), ("Jリーグの発表（2027年分の日程）", J_BREAK_NEWS), ("J1の最終節の報道", j1_src)]),
        ("天皇杯", "中断のあいだも続き、決勝は2027年1月1日。Jリーグのチームどうしの試合が、くじの対象になる。", []),
        ("Bリーグ（B.PREMIER・B.ONE）", "2026-27シーズンは2026年9月に開幕し、春まで毎週試合がある。オールスターなどで試合の無い週がある。"
                                       "シーズンのあとのポストシーズン（チャンピオンシップ）も、くじの対象になる。", []),
        ("試合がほぼ無い時期", "Jリーグの最終節（6月上旬）から次のシーズンの開幕まで、Bリーグのシーズンが終わってから秋の開幕までは、"
                             "くじの対象の試合がほぼ無い。次のシーズンの日程は、発表されたらこのページに書く。", []),
    ]
    trs = ""
    for name, text, srcs in rows:
        links = "".join(f'<li>{sitekit.out_link(u, t, "src", "calendar")}</li>' for t, u in srcs)
        trs += f'<section class="sec"><h2>{esc(name)}</h2><p>{esc(text)}</p>' + (f'<ul class="note">{links}</ul>' if links else "") + "</section>"
    body = ('<h1>くじ（WINNER）の対象の試合がある時期</h1>'
            '<p class="lead">1試合予想くじ（WINNER）の対象は、Jリーグ（J1〜J3・ルヴァンカップ・天皇杯など）とBリーグの試合。'
            f'いつ試合があって、いつ買えるのかを、リーグごとにまとめた（{esc(CALENDAR_CHECKED)}に確かめた）。</p>'
            f'{nxt_html}{trs}'
            '<section class="sec"><h2>試合の無い時期にできること</h2><ul>'
            '<li><a href="/season/">順位予報</a>：残りの試合をくり返して出した、最終順位の確率。毎日更新。</li>'
            '<li><a href="/review/">シーズンの振り返り</a>：番狂わせや、予報の式で読みやすかったチーム。</li>'
            '<li><a href="/dream/">夢の対戦</a>：実際には組まれていない対戦を、予報の式でシミュレーション。</li>'
            '<li><a href="/data/">点差とスコアの出方</a>・<a href="/data/payout/">払戻の傾向</a>：くじの選択肢ごとの数字。</li><li><a href="/data/votes/">みんなの投票とAI</a>：勝敗をよく当てているのはどちらか。</li></ul></section>'
            '<p class="note">日程は変わることがある。正式な日程は、各リーグの公式サイトと、くじの公式サイトで確かめてほしい。</p>'
            '<p class="more"><a href="/guide/">はじめての方へ</a><a href="/howto/">買い方</a><a href="/glossary/">用語集</a></p>')
    return {"path": "/calendar/", "title": f"WINNERはいつ買える？対象の試合がある時期（Jリーグ・Bリーグ・天皇杯）｜{config.SITE_NAME}",
            "desc": f"1試合予想くじWINNERの対象の試合がある時期。Jリーグは{sitekit.fmt_md_plain(resume)}に再開、J1の最終節は2027年6月6日。Bリーグ・天皇杯の時期と、試合の無い時期の楽しみ方。",
            "body": body, "crumbs": [("はじめての方へ", "/guide/"), ("くじのある時期", "/calendar/")], "banner": "guide", "ld": []}


GLOSSARY = [
    ("WINNER（ウィナー）", "1試合の結果を当てるスポーツくじ。1口200円で、1試合から買える。サッカーは90分のスコアを18通りから、バスケは勝つチームと点差を16通りから選ぶ。"),
    ("点差の帯", "バスケの選択肢の区切り。「1～3点差」「4～6点差」「7～9点差」「10～14点差」のように、勝つチームと点差の範囲で選ぶ。延長を含めた最終スコアで決まる。"),
    ("90分の結果", "サッカーのくじは、前後半90分（とアディショナルタイム）のスコアで決まる。延長戦とPK戦は入らない。"),
    ("4得点以上", "サッカーの選択肢の1つ。そのチームが4点以上を取って勝った試合は、相手の得点に関係なくこの選択肢が当たりになる。"),
    ("3-3以上", "サッカーの引き分けの選択肢の1つ。両チームとも3点以上の引き分け。"),
    ("払戻（はらいもどし）", "当たったときに受け取るお金。売上の50%を、当たった人で分ける。みんなが選ばなかった結果ほど高くなる。"),
    ("オッズ（払戻倍率）", "当たったときに、買った金額の何倍が戻るか。売れ方で変わり、販売が終わるまで動く。このサイトには載せていない。"),
    ("不成立", "試合が中止などで行われなかったときの扱い。くじは不成立になり、代金は返される。"),
    ("特払い", "当たった人がいなかったときなどに、決められた方法で払い戻される扱い。くわしくは公式サイトの案内を見てほしい。"),
    ("締切", "ネットで買えるのは、試合開始の10分前まで。"),
    ("確率", "このサイトの予報で、選択肢ごとの起きやすさ。全部を足すと100%になる。"),
    ("◎〇▲", "このサイトの予報で、確率の高い上位3つの選択肢。◎がいちばん高い。"),
    ("読みやすさ（天気）", "◎〇▲がどのくらい当たりやすそうかの目安。晴れ・晴れときどきくもり・くもりの3つで、晴れがいちばん読みやすい。"),
    ("見送り", "くもりの試合のこと（2026年12月27日の試合から）。予報は出すが、成績は「見送りを除く」と「全試合」に分けて並べる。"),
    ("的中率", "予報した試合のうち、◎〇▲のどれかが当たった試合の割合。"),
    ("回収率", "◎〇▲を各200円で買ったとしたときの、払戻の合計÷購入の合計。100%を超えると、買った金額より多く戻ったことになる。"),
    ("データからの目安", "予報のもとになる数。バスケは両チームの強さの指標の差とホームの有利さ、サッカーは両チームの今季の得点と失点から計算する。"),
    ("強さの指標", "バスケの予報の式が毎日計算している、チームの強さ。対戦相手の強さを差し引き、新しい試合ほど重く見る。0が平均。"),
    ("ホームの有利さ", "ホームで試合をするチームが、平均してどれだけ有利か。予報の式は、リーグごとに今季の試合から計算している。"),
    ("番狂わせ", "予報の確率が低かった結果が起きた試合。このサイトでは、外れた試合も全部載せている。"),
    ("順位予報", "残りの試合を、予報の式で何千回もくり返して出した、最終順位の確率。"),
]


def glossary_page(data: dict) -> dict:
    dl = "".join(f'<dt id="g{i}">{esc(k)}</dt><dd>{esc(v)}</dd>' for i, (k, v) in enumerate(GLOSSARY))
    body = ('<h1>用語集：くじ（WINNER）と予報の言葉</h1>'
            '<p class="lead">くじの仕組みの言葉と、このサイトの予報で使う言葉をまとめた。</p>'
            f'<section class="sec"><dl class="faq">{dl}</dl></section>'
            '<p class="more"><a href="/guide/">はじめての方へ</a><a href="/howto/">買い方</a><a href="/calendar/">くじのある時期</a><a href="/about/">予報の方法</a></p>')
    return {"path": "/glossary/", "title": f"用語集：WINNERの点差の帯・90分の結果・払戻・的中率と回収率｜{config.SITE_NAME}",
            "desc": "1試合予想くじWINNERの言葉（点差の帯、90分の結果、4得点以上、払戻、不成立、特払い）と、AI予報の言葉（確率、◎〇▲、読みやすさ、回収率）の用語集。",
            "body": body, "crumbs": [("はじめての方へ", "/guide/"), ("用語集", "/glossary/")], "banner": "guide",
            "ld": [{"@type": "DefinedTermSet", "name": "くじ（WINNER）と予報の用語集",
                    "hasDefinedTerm": [{"@type": "DefinedTerm", "name": k, "description": v} for k, v in GLOSSARY]}]}


def pages(data: dict) -> list[dict]:
    return [calendar_page(data), glossary_page(data)]
