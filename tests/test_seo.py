"""SEO・AI検索：ページの構造化データ・OGP・llms.txt の成績。"""
from test_site import _ld, _ld_of, site  # noqa: F401（site は fixture）



def test_every_indexed_page_says_what_it_is_and_who_publishes_it(site):
    page_types = {"WebPage", "AboutPage", "ContactPage", "CollectionPage", "FAQPage", "WebSite"}
    for f in site.rglob("*.html"):
        t = f.read_text(encoding="utf-8")
        if 'content="noindex"' in t:
            continue
        assert 'content="max-image-preview:large"' in t, f
        assert '<meta property="og:locale" content="ja_JP">' in t, f
        rel = "/" + str(f.relative_to(site)).replace("index.html", "")
        types = {d.get("@type") for d in _ld(site, rel)}
        assert types & page_types, f
    assert _ld_of(site, "/operator/", "AboutPage")[0]["publisher"] == {"@id": "https://www.scoreyoho.com/#org"}
    assert _ld_of(site, "/contact/", "ContactPage")
    assert _ld_of(site, "/days/", "CollectionPage")[0]["dateModified"]


def test_game_page_is_an_article_with_event_details(site):
    t = (site / "game/0440-51/index.html").read_text(encoding="utf-8")
    assert '<meta property="og:type" content="article">' in t
    wp = _ld_of(site, "/game/0440-51/", "WebPage")[0]
    assert wp["datePublished"] <= wp["dateModified"]
    ev = _ld_of(site, "/game/0440-51/", "SportsEvent")[0]
    assert ev["organizer"]["name"] == "B.LEAGUE"
    assert ev["image"].startswith("https://www.scoreyoho.com/og/")


def test_llms_txt_has_current_record(site):
    t = (site / "llms.txt").read_text(encoding="utf-8")
    assert "## いまの成績" in t and "回収率" in t and "/operator/" in t
