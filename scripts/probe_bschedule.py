"""一時的な調べ：Bリーグ公式の一覧が、これからの試合（未来の日程）を返すか。結果は probe/ に書く（保存しない）。"""
import collections, json, sys, time
from pathlib import Path
sys.path.insert(0, "scraper")
import bleague, common

OUT = Path("probe"); OUT.mkdir(exist_ok=True)
base = ("https://www.bleague.jp/schedule/?data_format=json&year=2026&mon={mon}&event=2&club=&tab=1&ha=&fb={fb}&index={index}")
s = common.PoliteSession(10.0)
rep = []
for mon, fb, day in (("01", "2", ""), ("01", "1", ""), ("01", "", ""), ("all", "1", ""), ("01", "2", "10")):
    url = base.format(mon=mon, fb=fb, index=0) + (f"&day={day}" if day else "")
    try:
        d = s.get(url).json()
        t = d.get("topics") or []
        g, _ = bleague.parse_topics(t, "B.PREMIER", None)
        rep.append({"mon": mon, "fb": fb, "day": day, "topics": len(t), "index": d.get("index"), "games": len(g),
                    "states": dict(collections.Counter(x["state"] for x in g)),
                    "dates": sorted({x["date"] for x in g})[:5], "sample": g[:3]})
        (OUT / f"premier_{mon}_{fb or 'none'}_{day or 'x'}.json").write_text(json.dumps(d, ensure_ascii=False)[:200000])
    except Exception as e:
        rep.append({"mon": mon, "fb": fb, "err": str(e)})
for key in ("507000", "507150"):
    try:
        h = s.get(bleague.DETAIL_URL.format(key=key)).text
        (OUT / f"detail_{key}.txt").write_text(common.strip_page(h)[:60000])
        rep.append({"detail": key, "date": bleague.date_from_title(h)})
    except Exception as e:
        rep.append({"detail": key, "err": str(e)})
(OUT / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
print(json.dumps(rep, ensure_ascii=False, indent=1))
