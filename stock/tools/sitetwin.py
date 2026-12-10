"""サイト用のふたごの絵を作る：python stock/tools/sitetwin.py 元.png 出力.png [長い辺]

元は、Codex の元の絵（PNG）か stock/twins/ の絵。背景を透明にし（stock/tools/cutout.py と同じやり方）、
絵のある部分だけに切りつめ、長い辺を 640px（既定）に縮めて、256色の PNG で保存する。
出力は site/assets/img/ に置く（site/twins.py が、そこから webp を作ってページに出す）。

余白を落とすのは、ページで絵のまわりに空きができないようにするため（2人並んだ絵は横長になる）。
numpy を使う（cutout.py と同じ。無ければ pip install numpy）。"""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cutout import cutout  # noqa: E402


def trim(im: Image.Image, long_side: int) -> Image.Image:
    box = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    im = im.crop(box)
    k = long_side / max(im.size)
    size = (max(1, round(im.width * k)), max(1, round(im.height * k)))
    return im.convert("RGBa").resize(size, Image.LANCZOS).convert("RGBA")    # ふちが黒ずまないよう、透明度を掛けた色で縮める


if __name__ == "__main__":
    src_path, out_path = sys.argv[1], sys.argv[2]
    long_side = int(sys.argv[3]) if len(sys.argv) > 3 else 640
    with Image.open(src_path) as src:
        res = trim(cutout(src), long_side)
    res.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(out_path, "PNG", optimize=True)
    print(f"{Path(out_path).name} {res.size} {Path(out_path).stat().st_size // 1024}KB")
