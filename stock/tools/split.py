"""1枚に並べて描いたアイコンを、1つずつに切り分ける：python stock/tools/split.py 元.png 出力フォルダー 名前1 名前2 ... [--size 256] [--gap 30]

- 背景を透明にしてから（stock/tools/cutout.py と同じやり方。もう透明ならそのまま）、何も描かれていない行と列のすき間で区切り、
  左上から右へ、上の段から下の段への順に切り出す。すき間が gap ピクセルより狭い所は、同じアイコンの中とみなして区切らない。
- それぞれを、まわりに余白（一辺の8%）を付けた正方形にして、size×size の背景の透けた PNG（256色）で保存する。
- 名前の数と、見つかったアイコンの数が違うときは、何も保存せずに止まる（見つかった枠を表示するので、gap を変えてやり直す）。
numpy を使う（cutout.py と同じ）。"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cutout import cutout, square  # noqa: E402


def runs(filled: np.ndarray, gap: int, least: int) -> list[tuple[int, int]]:
    """filled（行か列ごとに、何か描いてあるか）から、すき間が gap 以上ある所で区切った [始め, 終わり) の並び。"""
    out, start, last = [], None, None
    for i, f in enumerate(filled):
        if not f:
            continue
        if start is None:
            start = i
        elif i - last > gap:
            out.append((start, last + 1))
            start = i
        last = i
    if start is not None:
        out.append((start, last + 1))
    return [(a, b) for a, b in out if b - a >= least]


def boxes(alpha: np.ndarray, gap: int) -> list[tuple[int, int, int, int]]:
    ink = alpha > 24
    least = max(6, alpha.shape[0] // 120)          # 小さすぎるもの（ごみ）は数えない
    found = []
    for y0, y1 in runs(ink.any(axis=1), gap, least):
        band = ink[y0:y1]
        for x0, x1 in runs(band.any(axis=0), gap, least):
            ys = np.where(band[:, x0:x1].any(axis=1))[0]     # その列の中で、上下を絵のある所まで詰める
            found.append((x0, y0 + ys[0], x1, y0 + ys[-1] + 1))
    return found


def main() -> None:
    args = sys.argv[1:]
    size = int(args[args.index("--size") + 1]) if "--size" in args else 256
    gap = int(args[args.index("--gap") + 1]) if "--gap" in args else 30
    for flag in ("--size", "--gap"):
        if flag in args:
            i = args.index(flag)
            del args[i:i + 2]
    src, out_dir, names = Path(args[0]), Path(args[1]), args[2:]
    im = cutout(Image.open(src))
    alpha = np.asarray(im)[..., 3]
    found = boxes(alpha, gap)
    if len(found) != len(names):
        for b in found:
            print("枠", b)
        sys.exit(f"アイコンが {len(found)} 個見つかった（名前は {len(names)} 個）。--gap を変えてやり直す")
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, (x0, y0, x1, y1) in zip(names, found):
        res = square(im.crop((x0, y0, x1, y1)), size, 0.08)
        q = res.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        pal = q.getpalette(rawmode="RGBA")
        pal[3::4] = [255 if v >= 245 else v for v in pal[3::4]]          # 不透明な所を、きっちり不透明に
        q.putpalette(pal, rawmode="RGBA")
        path = out_dir / f"{name}.png"
        q.save(path, "PNG", optimize=True)
        print(f"{path.name} {res.size} from ({x0},{y0})-({x1},{y1}) {path.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
