"""見出し画像（1600×580）が、サイトでどう見えるかを並べた確認用の画像を作る：python stock/tools/site_view.py 出力.jpg 絵.jpg ...

左：パソコン（枠は 16:5。上下の端が切れる）。右：スマホ（枠は 16:8。右側だけが見える）。
切り方は site/assets/style.css の .banner img（object-fit: cover、object-position: right center）と同じ。"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

out, files = sys.argv[1], sys.argv[2:]
font = ImageFont.load_default(size=16)


def cover(im, bw, bh):
    s = max(bw / im.width, bh / im.height)
    cw, ch = bw / s, bh / s
    x0, y0 = im.width - cw, (im.height - ch) / 2          # object-position: right center
    return im.resize((bw, bh), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))


rows = []
for f in files:
    im = Image.open(f).convert("RGB")
    pc, sp = cover(im, 800, 250), cover(im, 360, 180)
    row = Image.new("RGB", (800 + 12 + 360, 250 + 22), (60, 60, 60))
    row.paste(pc, (0, 22)); row.paste(sp, (812, 22))
    ImageDraw.Draw(row).text((4, 2), Path(f).name + "   (PC | phone)", fill=(255, 255, 255), font=font)
    rows.append(row)
sheet = Image.new("RGB", (rows[0].width, sum(r.height for r in rows) + 6 * (len(rows) - 1)), (60, 60, 60))
y = 0
for r in rows:
    sheet.paste(r, (0, y)); y += r.height + 6
sheet.save(out, quality=82)
print(out, sheet.size)
