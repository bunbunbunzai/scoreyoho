"""記事の絵を、主題のまわりに余白を残して切り出す：python stock/tools/autoframe.py 元.png 出力.jpg 幅 高さ [いちばん小さい切り方]

紙の地色とはっきり違う部分（線や塗り）を主題とみなし、主題が幅の8割・高さの76%に収まる、いちばん小さい枠で切る。
枠は元の画像の 0.72 倍より小さくしない（拡大でぼやけないように。3つ目の数で変えられる）。JPG・品質85 で保存。
numpy を使う（requirements.txt には入っていない。無ければ pip install numpy）。"""
import sys
import numpy as np
from PIL import Image

src, out, W, H = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
min_scale = float(sys.argv[5]) if len(sys.argv) > 5 else 0.72
im = Image.open(src).convert("RGB")
a = np.asarray(im).astype(np.int16)
bg = np.median(np.concatenate([a[:12].reshape(-1, 3), a[-12:].reshape(-1, 3), a[:, :12].reshape(-1, 3), a[:, -12:].reshape(-1, 3)]), axis=0)
diff = np.abs(a - bg).max(axis=2)
mask = diff > 60                                   # はっきりした線や塗りだけ（淡い雲や紙の質感は数えない）
ys, xs = np.where(mask)
x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
bw, bh = x1 - x0, y1 - y0
ratio = W / H
full_w = min(im.width, im.height * ratio); full_h = full_w / ratio          # 取れるいちばん大きい枠
need_w = max(bw / 0.80, (bh / 0.76) * ratio)                              # 主題を幅の8割・高さの76%に収める
cw = min(full_w, max(need_w, full_w * min_scale)); ch = cw / ratio
cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
left = min(max(cx - cw / 2, 0), im.width - cw); top = min(max(cy - ch / 2, 0), im.height - ch)
res = im.resize((W, H), Image.LANCZOS, box=(left, top, left + cw, top + ch))
res.save(out, "JPEG", quality=85, optimize=True, progressive=True)
print(f"{out.split('/')[-1]} subject=({x0},{y0})-({x1},{y1}) crop=({left:.0f},{top:.0f},{cw:.0f}x{ch:.0f}) scale={cw/full_w:.2f}")
