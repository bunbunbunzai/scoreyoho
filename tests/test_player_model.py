"""3D の選手モデル（Codex で作る player.glb）が、3D の表示に要るものを持っているか。"""
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def glb_json(path: Path) -> dict:
    """GLB（バイナリの glTF）の最初のチャンク（JSON）を読む。"""
    b = path.read_bytes()
    magic, version, _ = struct.unpack_from("<4sII", b, 0)
    assert magic == b"glTF" and version == 2
    length, kind = struct.unpack_from("<I4s", b, 12)
    assert kind == b"JSON"
    return json.loads(b[20:20 + length].decode("utf-8"))


def test_player_model_has_what_the_3d_view_needs():
    glb = ROOT / "site/assets/3d/player.glb"
    assert glb.stat().st_size <= 3_000_000
    j = glb_json(glb)
    assert {a["name"] for a in j["animations"]} >= {"idle", "run", "dribble", "shoot", "pass"}
    assert j.get("skins") and "Uniform" in {m.get("name") for m in j["materials"]}
