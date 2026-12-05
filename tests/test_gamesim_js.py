"""試合シミュレーションの JavaScript（site/assets/gamesim.js）のテストを、node で走らせる。"""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node が無い")
def test_gamesim_js():
    r = subprocess.run(["node", "--test", "tests/js/*.test.mjs"], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
