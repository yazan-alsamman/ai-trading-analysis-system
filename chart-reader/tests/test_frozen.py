"""The reader code served here is the frozen CV-5 code, byte for byte."""

import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
FROZEN = {  # chart-vision/cv5/FROZEN_SHA256SUMS
    "chartvision/pixels.py": "9e07d7614bc3e026830ee584c2db1da966ea9d07689ec1a208de1c7d683fcdb6",
    "chartvision/levels.py": "305ebc0d9bae6a489da75ac625616f2d6b725a2b3d04715ca7abb40fde71875a",
    "cv5_read.py": "902bcb7a4543cced0e1231657721a2f0f7d20b81d22a16efbbb4f4c211581023",
}


def test_frozen_files_unchanged():
    for name, digest in FROZEN.items():
        assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest, name


def test_same_as_chart_vision_copy():
    sums = HERE.parent / "chart-vision" / "cv5" / "FROZEN_SHA256SUMS"
    if not sums.exists():  # the image has no chart-vision/ folder
        return
    listed = dict(reversed(line.split()) for line in sums.read_text().splitlines() if line)
    assert listed["chartvision/pixels.py"] == FROZEN["chartvision/pixels.py"]
    assert listed["chartvision/levels.py"] == FROZEN["chartvision/levels.py"]
    assert listed["cv5/read.py"] == FROZEN["cv5_read.py"]
