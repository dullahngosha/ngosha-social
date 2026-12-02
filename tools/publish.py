#!/usr/bin/env python3
"""Uchapishaji wa Ngosha Multimedia: Instagram, Facebook Page, TikTok, YouTube.

Inasoma posts.json halisi (schema ya roboti):
  content/siku-NN/posts.json
  { "date": "YYYY-MM-DD",
    "posts": [ { "id", "type": "video|carousel", "file"|"files",
                 "caption", "title"?, "times": {"instagram":"HH:MM", ...} } ] }

Muda wote ni EAT (UTC+3). Hakuna siri ndani ya faili hii; kila kitu hutoka env.
"""

import argparse
import json
import math
import os
import re
import sys
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

EAT = timezone(timedelta(hours=3))
ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = Path(os.environ.get("CONTENT_DIR", ROOT / "content"))
STATE_PATH = Path(os.environ.get("STATE_PATH", ROOT / "state" / "posted.json"))
LOG_DIR = Path(os.environ.get("LOG_DIR", ROOT / "logs"))
REPORT_DIR = Path(os.environ.get("REPORT_DIR", ROOT / "reports"))
TIKTOK_REFRESH_OUT = Path(os.environ.get("TIKTOK_REFRESH_OUT", ROOT / ".tiktok_refresh"))

SLOTS = {"asubuhi": (7, 30), "mchana": (13, 0), "jioni": (20, 0)}
SLOT_EARLY_MIN = 30
SLOT_LATE_MIN = 180
STALE_MIN = 150
PLATFORM_ALIASES = {
    "instagram": "ig", "ig": "ig",
    "facebook": "fb", "fb": "fb",
    "tiktok": "tiktok", "tt": "tiktok",
    "youtube": "yt", "yt": "yt",
}
ALL_PLATFORMS = ("ig", "fb", "tiktok", "yt")


def env(name, required=True):
    value = os.environ.get(name, "").strip()
    if required and not value:
        raise RuntimeError(f"Env {name} haijawekwa")
    return value


def now_eat():
    return datetime.now(EAT)


def load_state():
    if not STATE_PATH.exists():
        return {}
    try:
        return json.loads(STATE_PATH.read_text("utf-8")) or {}
    except json.JSONDecodeError:
        return {}


def save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", "utf-8")
    tmp.replace(STATE_PATH)


def log_event(entry):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = LOG_DIR / f"{entry['date']}.jsonl"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def iter_day_docs():
    single = CONTENT_DIR / "posts.json"
    if single.exists():
        doc = json.loads(single.read_text("utf-8"))
        if isinstance(doc, dict) and "days" in doc:
            for day in doc["days"]:
                yield CONTENT_DIR, day
        else:
            yield CONTENT_DIR, doc
    for folder in sorted(CONTENT_DIR.glob("siku-*")):
        path = folder / "posts.json"
        if path.exists():
            yield folder, json.loads(path.read_text("utf-8"))


def find_day(target_date):
    for folder, doc in iter_day_docs():
        if str(doc.get("date", "")) == target_date:
            return folder, doc
    return None, None


def media_files(post):
    if post.get("type") == "carousel":
        return list(post.get("files") or [])
    one = post.get("file")
    return [one] if one else []


def parse_hhmm(text):
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", str(text or "").strip())
    if not match:
        raise ValueError(f"Muda si sahihi: {text!r}")
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError(f"Muda si sahihi: {text!r}")
    return hour, minute


def slot_start(day, slot):
    hour, minute = SLOTS[slot]
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=EAT)


def slot_bounds(day, slot):
    start = slot_start(day, slot)
    return start - timedelta(minutes=SLOT_EARLY_MIN), start + timedelta(minutes=SLOT_LATE_MIN)


def schedule_dt(day, hhmm):
    hour, minute = parse_hhmm(hhmm)
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=EAT)


def nearest_slot(when):
    day = when.date()
    return min(SLOTS, key=lambda s: abs((when - slot_start(day, s)).total_seconds()))


def build_tasks(day, doc, platforms, slot):
    tasks = []
    for post in doc.get("posts", []):
        times = post.get("times") or {}
        files = media_files(post)
        if not files:
            continue
        for key, hhmm in times.items():
            platform = PLATFORM_ALIASES.get(str(key).strip().lower())
            if not platform or platform not in platforms:
                continue
            when = schedule_dt(day, hhmm)
            if slot:
                lo, hi = slot_bounds(day, slot)
                if not (lo <= when <= hi):
                    continue
            tasks.append({
                "post": post,
                "platform": platform,
                "when": when,
                "slot": slot or nearest_slot(when),
                "files": files,
            })
    tasks.sort(key=lambda t: t["when"])
    return tasks


def rel_to_root(path):
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def public_url(rel_path):
    base = env("MEDIA_PUBLIC_BASE")
    return base.rstrip("/") + "/" + urllib.parse.quote(rel_path)


def ig_jpeg_path(path):
    if path.suffix.lower() in (".jpg", ".jpeg"):
        return path
    return path.with_suffix(".jpg")


def response_json(resp, context):
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if resp.status_code >= 400:
        raise RuntimeError(f"{context}: HTTP {resp.status_code} {json.dumps(data, ensure_ascii=False)[:400]}")
    return data


def caption_of(post, limit):
    text = str(post.get("caption") or "").strip()
    return text[:limit]


def video_of(tasks_post, day_dir):
    files = media_files(tasks_post)
    return day_dir / files[0]


# ---------------------------------------------------------------- Instagram

def ig_publish(post, day_dir, dry):
    if dry:
        return None, None
    version = env("META_GRAPH_VERSION", required=False) or "v21.0"
    ig_user = env("META_IG_USER_ID")
    token = env("META_PAGE_TOKEN")
    caption = caption_of(post, 2200)
    base = f"https://graph.facebook.com/{version}/{ig_user}"

    if post.get("type") == "video":
        url = public_url(rel_to_root(video_of(post, day_dir)))
        resp = requests.post(f"{base}/media", data={
            "media_type": "REELS", "video_url": url, "caption": caption,
            "share_to_feed": "true", "access_token": token,
        }, timeout=90)
        container = response_json(resp, "IG container")["id"]
        wait_ig_container(version, container, token)
        media_id = ig_publish_container(base, container, token)
    else:
        item_ids = []
        for name in media_files(post):
            jpg = ig_jpeg_path(day_dir / name)
            if not jpg.exists():
                raise RuntimeError(f"IG inahitaji JPEG: {rel_to_root(jpg)} haipo (endesha tools/prepare_ig.py)")
            resp = requests.post(f"{base}/media", data={
                "image_url": public_url(rel_to_root(jpg)),
                "is_carousel_item": "true",
                "access_token": token,
            }, timeout=90)
            item_ids.append(response_json(resp, "IG item")["id"])
        resp = requests.post(f"{base}/media", data={
            "media_type": "CAROUSEL", "children": ",".join(item_ids),
            "caption": caption, "access_token": token,
        }, timeout=90)
        container = response_json(resp, "IG carousel")["id"]
        wait_ig_container(version, container, token)
        media_id = ig_publish_container(base, container, token)

    resp = requests.get(
        f"https://graph.facebook.com/{version}/{media_id}",
        params={"fields": "permalink", "access_token": token}, timeout=60,
    )
    permalink = response_json(resp, "IG permalink").get("permalink")
    return media_id, permalink or f"https://www.instagram.com/p/{media_id}"


def wait_ig_container(version, container, token, timeout=360):
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = requests.get(
            f"https://graph.facebook.com/{version}/{container}",
            params={"fields": "status_code,status", "access_token": token}, timeout=60,
        )
        data = response_json(resp, "IG status")
        code = data.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"IG container: {code} {data.get('status', '')}")
        time.sleep(8)
    raise RuntimeError("IG container haikukamilika kwa muda")


def ig_publish_container(base, container, token):
    resp = requests.post(f"{base}/media_publish", data={
        "creation_id": container, "access_token": token,
    }, timeout=90)
    return response_json(resp, "IG publish")["id"]


# ---------------------------------------------------------------- Facebook Page

def fb_publish(post, day_dir, dry):
    if dry:
        return None, None
    version = env("META_GRAPH_VERSION", required=False) or "v21.0"
    page_id = env("META_PAGE_ID")
    token = env("META_PAGE_TOKEN")
    caption = caption_of(post, 63206)
    base = f"https://graph.facebook.com/{version}/{page_id}"

    if post.get("type") == "video":
        path = video_of(post, day_dir)
        with path.open("rb") as fh:
            resp = requests.post(f"{base}/videos", data={
                "description": caption, "published": "true", "access_token": token,
            }, files={"source": (path.name, fh, "video/mp4")}, timeout=600)
        video_id = response_json(resp, "FB video")["id"]
        return video_id, f"https://www.facebook.com/{page_id}/videos/{video_id}"

    media_ids = []
    for name in media_files(post):
        path = day_dir / name
        mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
        with path.open("rb") as fh:
            resp = requests.post(f"{base}/photos", data={
                "published": "false", "access_token": token,
            }, files={"source": (path.name, fh, mime)}, timeout=300)
        media_ids.append(response_json(resp, "FB photo")["id"])
    attached = json.dumps([{"media_fbid": mid} for mid in media_ids])
    resp = requests.post(f"{base}/feed", data={
        "message": caption, "attached_media": attached, "access_token": token,
    }, timeout=90)
    post_id = response_json(resp, "FB feed")["id"]
    return post_id, f"https://www.facebook.com/{post_id.replace('_', '/posts/')}"


# ---------------------------------------------------------------- YouTube

def yt_access_token():
    resp = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": env("YT_CLIENT_ID"),
        "client_secret": env("YT_CLIENT_SECRET"),
        "refresh_token": env("YT_REFRESH_TOKEN"),
        "grant_type": "refresh_token",
    }, timeout=60)
    return response_json(resp, "YouTube token")["access_token"]


def yt_title(post):
    title = str(post.get("title") or "").strip()
    if not title:
        title = caption_of(post, 100).splitlines()[0] if post.get("caption") else "Ngosha Multimedia"
    return title[:100]


def yt_tags(post):
    tags = re.findall(r"#(\w+)", str(post.get("caption") or ""))
    seen, out = set(), []
    for tag in tags:
        key = tag.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(tag[:30])
    return out[:15]


def yt_publish(post, day_dir, dry):
    if dry:
        return None, None
    token = yt_access_token()
    path = video_of(post, day_dir)
    metadata = {
        "snippet": {
            "title": yt_title(post),
            "description": caption_of(post, 5000),
            "categoryId": "22",
            "tags": yt_tags(post),
            "defaultLanguage": "sw",
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    init = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos",
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(path.stat().st_size),
            "X-Upload-Content-Type": "video/mp4",
        },
        data=json.dumps(metadata), timeout=60,
    )
    if init.status_code >= 400:
        raise RuntimeError(f"YouTube init: HTTP {init.status_code} {init.text[:400]}")
    upload_url = init.headers.get("Location")
    if not upload_url:
        raise RuntimeError("YouTube init: Location haipo")
    with path.open("rb") as fh:
        resp = requests.put(
            upload_url,
            headers={"Content-Type": "video/mp4", "Content-Length": str(path.stat().st_size)},
            data=fh, timeout=900,
        )
    video_id = response_json(resp, "YouTube upload")["id"]
    return video_id, f"https://youtu.be/{video_id}"


# ---------------------------------------------------------------- TikTok

def tiktok_access_token():
    resp = requests.post("https://open.tiktokapis.com/v2/oauth/token/", data={
        "client_key": env("TIKTOK_CLIENT_KEY"),
        "client_secret": env("TIKTOK_CLIENT_SECRET"),
        "grant_type": "refresh_token",
        "refresh_token": env("TIKTOK_REFRESH_TOKEN"),
    }, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=60)
    data = response_json(resp, "TikTok token")
    new_refresh = data.get("refresh_token")
    if new_refresh:
        TIKTOK_REFRESH_OUT.write_text(new_refresh, "utf-8")
    return data["access_token"]


def tiktok_publish(post, day_dir, dry):
    if dry:
        return None, None
    token = tiktok_access_token()
    path = video_of(post, day_dir)
    size = path.stat().st_size
    chunk = size if size <= 64 * 1024 * 1024 else 10 * 1024 * 1024
    count = max(1, math.ceil(size / chunk))
    init = requests.post(
        "https://open.tiktokapis.com/v2/post/publish/video/init/",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
        json={
            "post_info": {
                "title": caption_of(post, 2200),
                "privacy_level": "PUBLIC_TO_EVERYONE",
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
                "video_cover_timestamp_ms": 1000,
            },
            "source_info": {
                "source": "FILE_UPLOAD", "video_size": size,
                "chunk_size": chunk, "total_chunk_count": count,
            },
        }, timeout=90,
    )
    data = response_json(init, "TikTok init").get("data") or {}
    upload_url = data.get("upload_url")
    publish_id = data.get("publish_id")
    if not upload_url or not publish_id:
        raise RuntimeError(f"TikTok init: jibu lisilo kamili {json.dumps(data)[:300]}")

    with path.open("rb") as fh:
        start = 0
        while start < size:
            end = min(start + chunk, size) - 1
            fh.seek(start)
            part = fh.read(end - start + 1)
            resp = requests.put(upload_url, data=part, headers={
                "Content-Type": "video/mp4",
                "Content-Length": str(len(part)),
                "Content-Range": f"bytes {start}-{end}/{size}",
            }, timeout=600)
            if resp.status_code >= 400:
                raise RuntimeError(f"TikTok upload: HTTP {resp.status_code} {resp.text[:300]}")
            start = end + 1

    post_ids = []
    deadline = time.time() + 180
    while time.time() < deadline:
        resp = requests.post(
            "https://open.tiktokapis.com/v2/post/publish/status/fetch/",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
            json={"publish_id": publish_id}, timeout=60,
        )
        data = response_json(resp, "TikTok status").get("data") or {}
        status = data.get("status")
        post_ids = data.get("publicaly_available_post_id") or post_ids
        if status in ("PUBLISH_COMPLETE", "SUCCESS"):
            break
        if status in ("FAILED", "PUBLISH_FAILED"):
            raise RuntimeError(f"TikTok publish: {data.get('fail_reason', status)}")
        time.sleep(6)

    username = env("TIKTOK_USERNAME", required=False) or "ngoshachatbot"
    url = f"https://www.tiktok.com/@{username}/video/{post_ids[0]}" if post_ids else None
    return publish_id, url


PUBLISHERS = {"ig": ig_publish, "fb": fb_publish, "yt": yt_publish, "tiktok": tiktok_publish}

REQUIRED_ENV = {
    "ig": ("META_IG_USER_ID", "META_PAGE_TOKEN", "MEDIA_PUBLIC_BASE"),
    "fb": ("META_PAGE_ID", "META_PAGE_TOKEN"),
    "yt": ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"),
    "tiktok": ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"),
}


# ---------------------------------------------------------------- run

def parse_platforms(value):
    if not value or value.strip().lower() == "all":
        return set(ALL_PLATFORMS)
    out = set()
    for raw in value.split(","):
        key = PLATFORM_ALIASES.get(raw.strip().lower())
        if not key:
            raise SystemExit(f"Jukwaa si sahihi: {raw!r} (tumia ig,fb,tiktok,yt au all)")
        out.add(key)
    return out


def describe_task(task, day_dir):
    post = task["post"]
    file_name = media_files(post)[0]
    path = day_dir / file_name
    notes = []
    if not path.exists():
        notes.append("MEDIA HAIPO")
    if task["platform"] == "ig":
        if post.get("type") == "carousel":
            missing = [n for n in media_files(post) if not ig_jpeg_path(day_dir / n).exists()]
            if missing:
                notes.append(f"JPEG {len(missing)} haipo")
        if not os.environ.get("MEDIA_PUBLIC_BASE"):
            notes.append("MEDIA_PUBLIC_BASE haipo")
    return path, notes


def dry_run(tasks, day_dir, date_str):
    print(f"DRY-RUN {date_str}: kazi {len(tasks)}")
    for task in tasks:
        path, notes = describe_task(task, day_dir)
        flag = f"  ! {'; '.join(notes)}" if notes else ""
        print(f"  {task['when'].strftime('%H:%M')}  {task['platform']:<6}  "
              f"{task['post'].get('id', '?'):<18}  {rel_to_root(path)}{flag}")
    problems = sum(1 for t in tasks if describe_task(t, day_dir)[1])
    print(f"Kazi {len(tasks)}, zenye tahadhari: {problems}")
    return 0


def wait_until(when):
    delta = (when - now_eat()).total_seconds()
    if delta > 0:
        print(f"  Inasubiri {int(delta)}s hadi {when.strftime('%H:%M')}")
        time.sleep(delta)


def write_report(date_str, state):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for key, entry in sorted(state.items()):
        if not key.startswith(date_str + "|"):
            continue
        _, slot, platform = key.split("|", 2)
        status = entry.get("status", "?")
        url = entry.get("url") or ""
        error = (entry.get("error") or "").replace("\n", " ")[:160]
        rows.append(f"| {slot} | {platform} | {status} | {url} | {error} |")
    body = "\n".join(rows) if rows else "| - | - | hakuna | - | - |"
    text = (
        f"# Ripoti ya kuchapisha — {date_str}\n\n"
        f"| Kipindi | Jukwaa | Hali | Kiungo | Kosa |\n"
        f"|---|---|---|---|---|\n{body}\n"
    )
    path = REPORT_DIR / f"{date_str}.md"
    path.write_text(text, "utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description="Chapisha maudhui ya Ngosha Multimedia")
    parser.add_argument("--date", default="", help="YYYY-MM-DD (EAT); chaguo-msingi leo")
    parser.add_argument("--slot", default="auto", choices=["auto", *SLOTS])
    parser.add_argument("--platforms", default="all")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-wait", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()

    date_str = args.date.strip() or now_eat().strftime("%Y-%m-%d")
    try:
        day = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        raise SystemExit(f"Tarehe si sahihi: {date_str} (YYYY-MM-DD)")

    if args.report_only:
        print(f"Ripoti: {write_report(date_str, load_state())}")
        return 0

    folder, doc = find_day(date_str)
    if not doc:
        print(f"Hakuna posts.json ya {date_str} ndani ya {CONTENT_DIR}")
        return 1

    platforms = parse_platforms(args.platforms)
    slot = None if args.slot == "auto" else args.slot
    tasks = build_tasks(day, doc, platforms, slot)
    if not tasks:
        print(f"Hakuna kazi kwa {date_str} slot={args.slot} platforms={sorted(platforms)}")
        return 0

    if args.dry_run:
        return dry_run(tasks, folder, date_str)

    missing = sorted({
        name
        for task in tasks
        for name in REQUIRED_ENV[task["platform"]]
        if not os.environ.get(name, "").strip()
    })
    if missing:
        print("Siri/variables hazijawekwa: " + ", ".join(missing))
        print("Weka kwa tools/setup_secrets.py kisha uendeshe tena.")
        return 1

    state = load_state()
    failures = 0
    for task in tasks:
        key = f"{date_str}|{task['slot']}|{task['platform']}"
        post = task["post"]
        if state.get(key, {}).get("status") == "success" and not args.force:
            print(f"  Rukwa (tayari): {key}")
            continue
        if now_eat() > task["when"] + timedelta(minutes=STALE_MIN):
            print(f"  Rukwa (muda umepita): {key}")
            log_event({
                "ts": now_eat().isoformat(), "date": date_str, "slot": task["slot"],
                "platform": task["platform"], "post": post.get("id"),
                "status": "skipped_stale", "url": "", "error": "",
            })
            continue
        if not args.no_wait:
            wait_until(task["when"])

        started = time.time()
        for attempt in (1, 2):
            try:
                pid, url = PUBLISHERS[task["platform"]](post, folder, False)
                state[key] = {
                    "status": "success", "post_id": pid, "url": url,
                    "ts": now_eat().isoformat(),
                }
                save_state(state)
                log_event({
                    "ts": now_eat().isoformat(), "date": date_str, "slot": task["slot"],
                    "platform": task["platform"], "post": post.get("id"),
                    "status": "success", "post_id": pid, "url": url,
                    "duration_s": round(time.time() - started, 1),
                })
                print(f"  OK {key} -> {url}")
                break
            except Exception as exc:  # noqa: BLE001
                error = f"{type(exc).__name__}: {exc}"
                state[key] = {
                    "status": "failed", "error": error[:600],
                    "ts": now_eat().isoformat(),
                }
                save_state(state)
                log_event({
                    "ts": now_eat().isoformat(), "date": date_str, "slot": task["slot"],
                    "platform": task["platform"], "post": post.get("id"),
                    "status": "failed", "attempt": attempt, "error": error[:600],
                })
                print(f"  KOSA {key} (jaribio {attempt}): {error}")
                if attempt == 1:
                    time.sleep(60)
                else:
                    failures += 1

    report = write_report(date_str, state)
    print(f"Ripoti: {report}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
