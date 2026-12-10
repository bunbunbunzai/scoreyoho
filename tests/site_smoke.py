"""できたサイトの点検（公開の前に pages.yml が走らせる）。標準ライブラリだけで動く。

使い方：python tests/site_smoke.py _site
全HTMLの title・description・canonical、フッターの3つの文と相談先、ヘッダーに商品名が無いこと、公式の深いリンクが無いこと、
広告のリンクに「PR」と rel="sponsored" があり、「AI vs あなた」に広告が無いこと、
構造化データ（JSON-LD）が読めること、
sitemap.xml と feed.xml が読めること、build-stats.json があることを確かめる。問題を1行ずつ出し、1つでもあれば終了コード1。
"""
from __future__ import annotations

import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "site"))
import config  # noqa: E402  （サイトの設定。標準ライブラリだけで書かれている）

PRODUCT = re.compile("WINNER|toto|BIG|DUNK|スポーツくじ")
DEEP = re.compile(r'store\.toto-dream\.com|href="https?://www\.toto-dream\.com/[^"]')
# 広告（アフィリエイト）のリンク：前に「PR」、rel に sponsored。「AI vs あなた」の画面には置かない
AD = re.compile(r'(<span class="pr">PR</span>)?<a href="https://(?:ad2\.trafficgate\.net|px\.a8\.net|h\.accesstrade\.net)/[^"]*"'
                r'(?: rel="([^"]*)")?')
FOOT = {"免責の文": config.FOOT_DISCLAIMER, "19歳未満の文": config.FOOT_AGE, "商標の文": config.FOOT_TM}


def check_page(rel: str, t: str) -> list[str]:
    out = []
    if not re.search(r"<title>[^<]+</title>", t):
        out.append(f"{rel}: title が無い")
    if not re.search(r'<meta name="description" content="[^"]+"', t):
        out.append(f"{rel}: description が無い")
    if not re.search(r'<link rel="canonical" href="https://[^"]+"', t):
        out.append(f"{rel}: canonical が無い")
    for name, text in FOOT.items():
        if html.escape(text) not in t:
            out.append(f"{rel}: フッターに{name}が無い")
    if f'href="{html.escape(config.HELP_URL)}"' not in t:
        out.append(f"{rel}: フッターに相談先のリンクが無い")
    head = re.search(r"<header.*?</header>", t, re.S)
    if head and PRODUCT.search(head.group(0)):
        out.append(f"{rel}: ヘッダーに商品名がある（{PRODUCT.search(head.group(0)).group(0)}）")
    if DEEP.search(t):
        out.append(f"{rel}: 公式サイトの深いページへのリンクがある")
    for m in AD.finditer(t):
        if not m.group(1):
            out.append(f"{rel}: 広告のリンクに「PR」の表示が無い")
        if "sponsored" not in (m.group(2) or ""):
            out.append(f'{rel}: 広告のリンクに rel="sponsored" が無い')
    if rel.startswith("vs/") and AD.search(t):
        out.append(f"{rel}: 「AI vs あなた」に広告のリンクがある")
    for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
        try:
            json.loads(m.replace("<\\/", "</"))
        except ValueError:
            out.append(f"{rel}: JSON-LD が読めない")
    return out


def check(site: Path) -> list[str]:
    problems = []
    pages = sorted(site.rglob("*.html"))
    if not pages:
        problems.append("HTMLが1つも無い")
    for f in pages:
        problems += check_page(f.relative_to(site).as_posix(), f.read_text(encoding="utf-8"))
    for name, tag in (("sitemap.xml", "{http://www.sitemaps.org/schemas/sitemap/0.9}url"), ("feed.xml", "channel")):
        try:
            root = ET.parse(site / name).getroot()
            if root.find(f".//{tag}") is None and root.find(tag) is None:
                problems.append(f"{name}: 中身が無い")
        except (OSError, ET.ParseError) as e:
            problems.append(f"{name}: 読めない（{e}）")
    try:
        st = json.loads((site / "build-stats.json").read_text(encoding="utf-8"))
        if not {"bytes", "files", "built"} <= set(st):
            problems.append("build-stats.json: bytes・files・built がそろっていない")
    except (OSError, ValueError) as e:
        problems.append(f"build-stats.json: 読めない（{e}）")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("使い方：python tests/site_smoke.py <サイトのフォルダ>")
        return 2
    site = Path(argv[0])
    problems = check(site)
    for p in problems:
        print(p)
    if problems:
        print(f"サイトの点検：問題 {len(problems)} 件")
        return 1
    print(f"サイトの点検：問題なし（{len(list(site.rglob('*.html')))}ページ）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
