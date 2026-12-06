"""元の画像から、決まった大きさの絵を切り出す：python stock/tools/cut.py 元.png 出力.jpg 幅 高さ [左右の寄せ 上下の寄せ]

幅×高さを覆う大きさに縮めてから切る。寄せは 0〜1（0＝左・上、0.5＝真ん中、1＝右・下。省くと真ん中）。JPG・品質85 で保存。"""
import sys
from PIL import Image

src, out, W, H = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
ax = float(sys.argv[5]) if len(sys.argv) > 5 else 0.5
ay = float(sys.argv[6]) if len(sys.argv) > 6 else 0.5
im = Image.open(src).convert("RGB")
s = max(W / im.width, H / im.height)
cw, ch = W / s, H / s
x0, y0 = (im.width - cw) * ax, (im.height - ch) * ay
im = im.resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))
im.save(out, "JPEG", quality=85, optimize=True, progressive=True)
print(f"{out} {im.size} from {src.split('/')[-1]} crop=({x0:.0f},{y0:.0f},{cw:.0f}x{ch:.0f})")
