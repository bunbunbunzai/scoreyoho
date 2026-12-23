"""一時的な調べ（あとで消す）：bschedule.py を動かし、未来の試合の断片の見本を1つ出す。"""
import json, sys
sys.path.insert(0, "scraper")
import bschedule, common
url = bschedule.URL.format(year=2026, event=7, tab=2, index=0)
d = common.PoliteSession(10.0).get(url).json()
print("SAMPLE_TOPIC_START"); print(json.dumps((d.get("topics") or [""])[:2], ensure_ascii=False)); print("SAMPLE_TOPIC_END")
sys.exit(bschedule.main([]))
