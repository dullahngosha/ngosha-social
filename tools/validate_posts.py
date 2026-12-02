#!/usr/bin/env python3
"""Kagua posts.json za Ngosha Multimedia (schema halisi ya roboti).

  python tools/validate_posts.py            # content/ yote
  python tools/validate_posts.py --json     # matokeo kwa JSON
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
PLATFORMS = {"instagram", "facebook", "tiktok", "youtube"}
VIDEO_EXT = {".mp4", ".mov"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
CATEGORY_MAX = {"instagram": 2200, "tiktok": 2200, "facebook": 63206, "youtube": 5000}


def check_day(folder, doc):
    errors, warnings = [], []

    def err(msg):
        errors.append(f"{folder.name}: {msg}")

    def warn(msg):
        warnings.append(f"{folder.name}: {msg}")

    date = str(doc.get("date") or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        err(f"date si sahihi: {date!r}")
    posts = doc.get("posts")
    if not isinstance(posts, list) or not posts:
        err("posts haipo au ni tupu")
        return errors, warnings

    seen_ids = set()
    platform_times = {}
    for i, post in enumerate(posts):
        pid = str(post.get("id") or f"#{i}")
        if pid in seen_ids:
            err(f"id imerudiwa: {pid}")
        seen_ids.add(pid)
        ptype = post.get("type")
        if ptype not in ("video", "carousel"):
            err(f"{pid}: type si sahihi: {ptype!r}")
            continue
        caption = str(post.get("caption") or "")
        if not caption.strip():
            err(f"{pid}: caption haipo")
        for platform, limit in CATEGORY_MAX.items():
            if len(caption) > limit:
                err(f"{pid}: caption {len(caption)} > {limit} ({platform})")
        times = post.get("times") or {}
        if not times:
            err(f"{pid}: times haipo")
        for platform, hhmm in times.items():
            if platform not in PLATFORMS:
                err(f"{pid}: jukwaa lisilojulikana: {platform}")
                continue
            if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", str(hhmm)):
                err(f"{pid}: muda si sahihi kwa {platform}: {hhmm!r}")
            else:
                platform_times.setdefault(platform, []).append((str(hhmm), pid))

        files = post.get("files") if ptype == "carousel" else ([post["file"]] if post.get("file") else [])
        if ptype == "carousel":
            if not 2 <= len(files) <= 10:
                err(f"{pid}: carousel inahitaji picha 2–10 (iko {len(files)})")
        elif not files:
            err(f"{pid}: file haipo")
        for name in files:
            path = folder / name
            if not path.is_file():
                err(f"{pid}: media haipo: {name}")
            elif ptype == "video" and path.suffix.lower() not in VIDEO_EXT:
                err(f"{pid}: video si .mp4/.mov: {name}")
            elif ptype == "carousel" and path.suffix.lower() not in IMG_EXT:
                err(f"{pid}: picha si .png/.jpg/.webp: {name}")
            elif ptype == "carousel" and path.suffix.lower() != ".jpg" and not path.with_suffix(".jpg").is_file():
                warn(f"{pid}: JPEG ya IG haipo kwa {name} (endesha tools/prepare_ig.py)")
        if ptype == "video" and not str(post.get("title") or "").strip():
            warn(f"{pid}: title ya YouTube haipo (itachukua mstari wa kwanza wa caption)")

    for platform, pairs in platform_times.items():
        vals = [t for t, _ in pairs]
        dupes = {v for v in vals if vals.count(v) > 1}
        if dupes:
            warn(f"muda umerudiwa kwa {platform}: {sorted(dupes)}")
    return errors, warnings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    folders = sorted(p for p in CONTENT.glob("siku-*") if (p / "posts.json").is_file())
    if not folders:
        print(f"Hakuna siku ndani ya {CONTENT}")
        return 1

    report = []
    total_errors = 0
    for folder in folders:
        doc = json.loads((folder / "posts.json").read_text("utf-8"))
        errors, warnings = check_day(folder, doc)
        total_errors += len(errors)
        report.append({"folder": folder.name, "errors": errors, "warnings": warnings})

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for item in report:
            mark = "OK" if not item["errors"] else "KOSA"
            print(f"{item['folder']}: {mark} (makosa {len(item['errors'])}, tahadhari {len(item['warnings'])})")
            for line in item["errors"]:
                print(f"  KOSA  {line}")
            for line in item["warnings"]:
                print(f"  TAHADHARI  {line}")
        print(f"Jumla ya makosa: {total_errors}")
    return 1 if total_errors else 0


if __name__ == "__main__":
    sys.exit(main())
