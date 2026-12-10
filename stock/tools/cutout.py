"""キャラクターの絵の背景を透明にして、正方形にそろえる：python stock/tools/cutout.py 元.png 出力.png [大きさ] [余白] [白いふち]

- 元の絵がもう透明なら、そのまま使う。透明でなければ、絵の外側からつながっている地色（紙の白）を透明にする。
  キャラクターの中の白（手・ボールの白い面・旗）は、紺の線で囲まれているので残る。
- ふちは、地色との混ざり具合から半透明にして、地色のにじみを取る（色のついた場所に置いても白いふちが出ない）。
- 絵のある部分だけを切り出し、まわりに余白（既定は一辺の5%）を付けて正方形（既定は 1024）にする。
- 白いふち（ピクセル数。既定は 0＝付けない）を渡すと、絵のまわりに白いふちを焼き込む。紺の線は、夜の画面や色のついた場所では
  背景に溶けるので、そういう場所に画像として置くとき用（サイトのページでは、CSS の drop-shadow で同じことができる）。
- 保存は 256色の PNG（平らな塗りの絵なので見た目は変わらず、重さは約9分の1になる）。
numpy を使う（requirements.txt には入っていない。無ければ pip install numpy）。"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FILL = (255, 0, 255)          # 塗りつぶしの目印（絵には出てこない色）
THRESH = 54                   # 地色とみなす差（赤・緑・青の差の合計）。紙の質感や薄いむらは地色に入る
SOFT = 80                     # ふちで、地色との差（いちばん大きい色の差）がこれ以上なら不透明


def grow(mask: np.ndarray, n: int) -> np.ndarray:
    """mask を n ピクセル太らせる。"""
    out = mask.copy()
    for _ in range(n):
        m = out.copy()
        m[1:, :] |= out[:-1, :]; m[:-1, :] |= out[1:, :]; m[:, 1:] |= out[:, :-1]; m[:, :-1] |= out[:, 1:]
        out = m
    return out


def cutout(im: Image.Image) -> Image.Image:
    im = im.convert("RGBA")
    a = np.asarray(im).copy()
    if (a[..., 3] < 250).mean() > 0.05:                      # もう透明の背景がある
        a[..., 3] = np.where(a[..., 3] >= 245, 255, a[..., 3])   # 絵の中がわずかに透けていることがあるので、不透明にそろえる
        return Image.fromarray(a, "RGBA")
    rgb = im.convert("RGB")
    w, h = rgb.size
    work = rgb.copy()
    step = max(8, w // 40)
    seeds = [(x, y) for x in range(0, w, step) for y in (0, h - 1)] + [(x, y) for y in range(0, h, step) for x in (0, w - 1)]
    bg = np.median(np.array([rgb.getpixel(s) for s in seeds]), axis=0)
    for s in seeds:                                          # 外側のふちから、地色を塗りつぶす
        p = work.getpixel(s)
        if p != FILL and sum(abs(p[i] - bg[i]) for i in range(3)) <= THRESH:
            ImageDraw.floodfill(work, s, FILL, thresh=THRESH)
    back = (np.asarray(work) == FILL).all(axis=2)
    src = a[..., :3].astype(np.float32)
    alpha = np.where(back, 0.0, 1.0).astype(np.float32)
    band = grow(back, 2) & ~back                             # 絵のふち（外側の2ピクセル）
    d = np.abs(src - bg).max(axis=2)
    alpha[band] = np.clip(d[band] / SOFT, 0.0, 1.0)
    part = (alpha > 0) & (alpha < 1)
    src[part] = (src[part] - (1 - alpha[part, None]) * bg) / alpha[part, None]      # 地色のにじみを取る
    out = np.dstack([np.clip(src, 0, 255), alpha * 255]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def square(im: Image.Image, size: int, margin: float) -> Image.Image:
    box = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    im = im.crop(box)
    side = round(max(im.size) / (1 - 2 * margin))
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    return canvas.convert("RGBa").resize((size, size), Image.LANCZOS).convert("RGBA")    # ふちが黒ずまないよう、透明度を掛けた色で縮める


def rim(im: Image.Image, px: int) -> Image.Image:
    """絵のまわりに、px ピクセルの白いふちを付ける。"""
    edge = im.getchannel("A").filter(ImageFilter.MaxFilter(px * 2 + 1)).filter(ImageFilter.GaussianBlur(0.8))
    out = Image.new("RGBA", im.size, (255, 255, 255, 0))
    out.putalpha(edge)
    out.alpha_composite(im)
    return out


if __name__ == "__main__":
    src_path, out_path = sys.argv[1], sys.argv[2]
    size = int(sys.argv[3]) if len(sys.argv) > 3 else 1024
    margin = float(sys.argv[4]) if len(sys.argv) > 4 else 0.05
    rim_px = int(sys.argv[5]) if len(sys.argv) > 5 else 0
    res = square(cutout(Image.open(src_path)), size, margin)
    if rim_px:
        res = rim(res, rim_px)
    q = res.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    # 色を減らすと、不透明な所が 253〜254 になる（ほぼ見えないが、暗い背景でわずかに透ける）。245 以上は不透明に戻す
    pal = q.getpalette(rawmode="RGBA")
    pal[3::4] = [255 if v >= 245 else v for v in pal[3::4]]
    q.putpalette(pal, rawmode="RGBA")
    q.save(out_path, "PNG", optimize=True)
    al = np.asarray(res)[..., 3]
    print(f"{out_path.split('/')[-1]} {res.size} 透明 {round((al == 0).mean() * 100)}% 半透明 {round(((al > 0) & (al < 255)).mean() * 100, 1)}%")
