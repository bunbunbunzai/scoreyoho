"""画面の部品（絵文字ではなく線の絵）：アイコン、ロゴの天気マーク、試合カードのユニフォーム。

どれも飾りなので aria-hidden を付け、意味はそばの文字で伝える。色は style.css の変数を使う（明るい画面・暗い画面の両方で読める）。
ユニフォームはクラブの色ではなく、サイトの決まりの色（ホーム＝青、アウェイ＝橙）で塗る。形は競技で変える（バスケは袖なし、サッカーは半袖）。
"""
from __future__ import annotations

import html

ICONS = {
    "home": '<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-8H9v8H4a1 1 0 0 1-1-1z"/>',
    "chart": '<path d="M4 20V9m8 11V4m8 16v-7"/>',
    "check": ('<path d="M9 5H6a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3"/>'
              '<rect x="8" y="2" width="8" height="5" rx="1.5"/><path d="m8 14 3 3 5-6"/>'),
    "teams": ('<circle cx="9" cy="7" r="4"/><path d="M2 21v-3a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v3m0-18a4 4 0 0 1 0 8m2 3a5 5 0 0 1 4 5v2"/>'),
    "play": '<path d="M5 20h14m-7-6v6M7 3h10v6a5 5 0 1 1-10 0zM7 5H2c0 4 2 6 5 6m10-6h5c0 4-2 6-5 6"/>',
    "guide": '<path d="M12 6C9 3 5 3 2 4v15c4-1 6-1 10 1 4-2 6-2 10-1V4c-3-1-7-1-10 2v14"/>',
    "star": '<path d="m12 2 3.1 6.35 7 .98-5.05 4.92 1.2 7L12 18l-6.25 3.25 1.2-7L1.9 9.33l7-.98z"/>',
    "search": '<circle cx="10.5" cy="10.5" r="7.5"/><path d="M16 16l5 5"/>',
    "sun": ('<circle cx="12" cy="12" r="4.5"/><path d="M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4"/>'),
    "moon": '<path d="M20.8 14.1A9.3 9.3 0 0 1 9.9 3.2a9.2 9.2 0 1 0 10.9 10.9Z"/>',
    "cal": ('<rect x="3" y="5" width="18" height="16" rx="2.5"/>'
            '<path d="M7 3v4m10-4v4M3 10h18M7.7 14h.4m3.7 0h.4m3.7 0h.4M7.7 17h.4m3.7 0h.4"/>'),
    "list": '<path d="M8 5h13M8 12h13M8 19h13M3 5h.6M3 12h.6M3 19h.6"/>',
    "grid": ('<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/>'
             '<rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>'),
    "sort": '<path d="M3 6h18M3 12h13M3 18h8"/>',
    "down": '<path d="m6 9 6 6 6-6"/>',
    "right": '<path d="m9 6 6 6-6 6"/>',
    "close": '<path d="M5 5l14 14M19 5 5 19"/>',
    "ball": ('<circle cx="12" cy="12" r="10" fill="#ff8632" stroke="#bd5312"/>'
             '<path d="M3.5 17C7 14 16 12 20.3 6.3M7 3c4 4 7 12 10 18M2.3 10.2c5 .6 11-4.5 11.1-8M10.6 21.8c.1-4.5 6.1-8.6 11.1-8.3" '
             'stroke="#883e0e" stroke-width="1.35"/>'),
    "football": ('<circle cx="12" cy="12" r="10" fill="#fff" stroke="#183452"/><g stroke="#183452" stroke-width=".8" fill="#183452">'
                 '<path d="m12 7.5 4.4 3.2-1.7 5.1H9.3l-1.7-5.1ZM9 3l3 2 3-2-3-1ZM2 10l3-1 1-4-3 2ZM22 10l-3-1-1-4 3 2Z'
                 'M3.5 17l4.5 1.4.7 3-3-1.4ZM20.5 17 16 18.4l-.7 3 3-1.4Z"/>'
                 '<path d="M12 4v4m-8 1 4 2m8 0 4-2M7.5 19l2.2-4m4.6 0 2.2 4"/></g>'),
}


def ic(key: str, size: int = 20) -> str:
    """線のアイコン（飾り）。"""
    return (f'<svg class="ico i-{key}" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-linecap="round" stroke-linejoin="round" stroke-width="1.9" aria-hidden="true" focusable="false">{ICONS[key]}</svg>')


def logo_mark(size: int = 40) -> str:
    """ロゴの天気マーク（晴れときどきくもり）。"""
    return (f'<svg class="brand-mark" width="{size}" height="{size}" viewBox="0 0 36 36" fill="none" stroke-width="2.3" '
            'stroke-linecap="round" aria-hidden="true" focusable="false">'
            '<g stroke="#ff901a"><circle cx="14" cy="14" r="6.7" fill="#ffae23"/>'
            '<path d="M14 1v3M14 24v3M1 14h3m20 0h3M4.8 4.8l2 2m14.4 14.4 2 2M4.8 23.2l2-2M21.2 6.8l2-2"/></g>'
            '<path d="M13 30a5.5 5.5 0 1 1 .8-11 8 8 0 0 1 15.4 1 5 5 0 0 1-.2 10Z" stroke="#408fe1" stroke-width="2.2" fill="#edf8ff"/></svg>')


_TANK = "M20 4 12 7Q15 21 7 24l2 30h42l2-30q-8-3-5-17l-8-3Q30 21 20 4Z"            # バスケ（袖なし）
_SHIRT = "M20 5 11 9 1 22l10 7 4-4v28h30V25l4 4 10-7L49 9 40 5Q30 14 20 5Z"        # サッカー（半袖）


def jersey(side: str, soccer: bool, size: int = 54) -> str:
    """ユニフォームの絵（飾り）。side は "h"（ホーム＝青）か "a"（アウェイ＝橙）。"""
    shape = _SHIRT if soccer else _TANK
    trim = ('<path class="j-trim" d="m4 19 9 6m34 0 9-6M20 5Q30 18 40 5M15 49h30" fill="none" stroke-width="3"/>' if soccer else
            '<path class="j-trim" d="M21 4Q30 20 39 4M9 51h42" fill="none" stroke-width="3"/>'
            '<path class="j-trim" d="M11 7Q15 19 7 23m42-16Q45 19 53 23" fill="none" stroke-width="2.6"/>')
    return (f'<svg class="jersey j-{side}" width="{size}" height="{size}" viewBox="0 0 60 60" stroke-linejoin="round" '
            f'aria-hidden="true" focusable="false"><path class="j-body" d="{shape}" stroke-width="1.4"/>{trim}</svg>')


def fav_btn(kind: str, key: str, title: str, href: str, sub: str = "") -> str:
    """お気に入りの星のボタン。kind は "game" か "team"。押すと、この端末（ブラウザ）にだけ覚える（app.js）。
    スクリプトが動くまでは隠しておく（動かない環境では、押せないボタンを見せない）。"""
    e = lambda x: html.escape(str(x), quote=True)   # noqa: E731
    word = "応援するチームに登録" if kind == "team" else "お気に入りに追加"        # チームは「応援するチーム」、試合は「お気に入り」と呼ぶ
    return (f'<button type="button" class="icon-btn fav" hidden data-fav="{e(kind)}:{e(key)}" data-fav-title="{e(title)}" '
            f'data-fav-href="{e(href)}" data-fav-sub="{e(sub)}" aria-pressed="false" title="{word}" '
            f'aria-label="{e(title)}を{word}">{ic("star", 21)}</button>')
