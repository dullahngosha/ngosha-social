#!/usr/bin/env python3
"""Badilisha PNG za carousel kuwa JPEG (IG inakubali JPEG pekee).

Inatumika kwa kila siku mpya kabla ya git push:
  python tools/prepare_ig.py
"""

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
CONTENT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "content"
MAX_SIDE = 1440
MAX_BYTES = 8 * 1024 * 1024
QUALITY = 88


def convert(png):
    jpg = png.with_suffix(".jpg")
    if jpg.exists() and jpg.stat().st_mtime >= png.stat().st_mtime:
        return False
    with Image.open(png) as img:
        img = img.convert("RGB")
        if max(img.size) > MAX_SIDE:
            ratio = MAX_SIDE / max(img.size)
            img = img.resize((round(img.width * ratio), round(img.height * ratio)), Image.LANCZOS)
        quality = QUALITY
        while True:
            img.save(jpg, "JPEG", quality=quality, optimize=True, progressive=True)
            if jpg.stat().st_size <= MAX_BYTES or quality <= 60:
                break
            quality -= 6
    print(f"JPEG: {jpg.relative_to(ROOT).as_posix()} ({jpg.stat().st_size // 1024} KB)")
    return True


def main():
    count = 0
    for png in sorted(CONTENT.rglob("*.png")):
        if convert(png):
            count += 1
    print(f"Imebadilishwa: {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
