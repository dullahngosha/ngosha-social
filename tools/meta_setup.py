#!/usr/bin/env python3
"""Sanidi Meta (Facebook Page + Instagram Business) kwa hatua moja.

Unachohitaji:
  - App ID na App Secret (developers.facebook.com -> App settings -> Basic)
  - Token fupi ya mtumiaji kutoka Graph API Explorer, ukiwa na ruhusa:
    pages_show_list, pages_read_engagement, pages_manage_posts,
    instagram_basic, instagram_content_publish, business_management

Script hii inabadilisha token kuwa ya siku ~60, inachukua Page token,
inathibitisha IG Business, na kuweka GitHub secrets/variables.

  py -3.13 tools/meta_setup.py --repo dullahngosha/ngosha-social
  py -3.13 tools/meta_setup.py --dry-run    # kuona tu, bila kuandika

Hakuna token inayoandikwa disk wala kuchapishwa kwenye screen.
"""

import argparse
import datetime as dt
import getpass
import subprocess
import sys

import requests

GRAPH = "https://graph.facebook.com"
REQUIRED_SCOPES = [
    "pages_show_list",
    "pages_read_engagement",
    "pages_manage_posts",
    "instagram_basic",
    "instagram_content_publish",
    "business_management",
]


def gh(args, value=None):
    result = subprocess.run(["gh", *args], input=value, text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def get(path, params, version):
    url = f"{GRAPH}/{version}/{path}" if version else f"{GRAPH}/{path}"
    try:
        response = requests.get(url, params=params, timeout=60)
    except requests.RequestException as exc:
        raise RuntimeError(f"Mtandao umeshindikana: {exc}") from exc
    try:
        data = response.json()
    except ValueError:
        raise RuntimeError(f"Jibu si JSON (HTTP {response.status_code})") from None
    if "error" in data:
        error = data["error"]
        message = error.get("message", "kosa la Graph API")
        code = error.get("code")
        if version and (code in (100, 2635) or "Unsupported" in message):
            return get(path, params, None)
        raise RuntimeError(f"{message} (code {code})")
    return data


def expiry_text(epoch):
    if not epoch:
        return "haina tarehe ya kuisha"
    return dt.datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default="dullahngosha/ngosha-social")
    parser.add_argument("--graph-version", default="v21.0")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    try:
        gh(["auth", "status"])
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"gh haiko tayari: {exc}")
        return 1

    print(f"Repo: {args.repo}\n")
    app_id = input("App ID (App settings -> Basic) [Enter=ruka]: ").strip()
    if not app_id:
        print("Umekatisha.")
        return 1
    app_secret = getpass.getpass("App Secret (haionekani) [Enter=ruka]: ").strip()
    short_token = getpass.getpass("Token fupi ya Graph API Explorer (haionekani) [Enter=ruka]: ").strip()
    if not app_secret or not short_token:
        print("Umekatisha: App Secret na token vinahitajika.")
        return 1

    print("\n1) Naboresha token kuwa ya muda mrefu...")
    try:
        exchanged = get(
            "oauth/access_token",
            {
                "grant_type": "fb_exchange_token",
                "client_id": app_id,
                "client_secret": app_secret,
                "fb_exchange_token": short_token,
            },
            args.graph_version,
        )
    except RuntimeError as exc:
        print(f"Imeshindikana: {exc}")
        print("Hakikisha App ID/Secret ni sahihi na token fupi haijaisha muda.")
        return 1
    long_token = exchanged.get("access_token")
    user_expiry = exchanged.get("expires_in", 0)

    print("2) Nakagua ruhusa za token...")
    try:
        debug = get(
            "debug_token",
            {"input_token": long_token, "access_token": f"{app_id}|{app_secret}"},
            args.graph_version,
        )
    except RuntimeError as exc:
        print(f"Imeshindikana kukagua token: {exc}")
        return 1
    data = debug.get("data", {})
    if not data.get("is_valid", True):
        print("Token si sahihi au imeisha muda. Toa token mpya kwenye Graph API Explorer.")
        return 1
    scopes = set(data.get("scopes") or [])
    missing = [scope for scope in REQUIRED_SCOPES if scope not in scopes]
    if missing:
        print("Onyo: ruhusa hizi hazipo kwenye token: " + ", ".join(missing))
        print("Rudia Graph API Explorer, ongeza ruhusa, kisha toa token mpya.\n")

    print("3) Natafuta Facebook Page zako...")
    try:
        accounts = get(
            "me/accounts",
            {
                "fields": "id,name,instagram_business_account{id,username},access_token",
                "limit": 100,
                "access_token": long_token,
            },
            args.graph_version,
        )
    except RuntimeError as exc:
        print(f"Imeshindikana: {exc}")
        return 1
    pages = [page for page in accounts.get("data", []) if page.get("access_token")]
    if not pages:
        print("Hakuna Page iliyopatikana.")
        print("Hakikisha: (a) wewe ni admin wa Page, (b) ruhusa za pages_* zipo kwenye token.")
        return 1
    if len(pages) == 1:
        page = pages[0]
    else:
        print("Page zilizopatikana:")
        for index, item in enumerate(pages, start=1):
            print(f"  {index}. {item.get('name')} (id {item.get('id')})")
        choice = input(f"Chagua namba 1-{len(pages)}: ").strip()
        if not choice.isdigit() or not 1 <= int(choice) <= len(pages):
            print("Chaguo si sahihi.")
            return 1
        page = pages[int(choice) - 1]

    page_id = page["id"]
    page_token = page["access_token"]
    ig = page.get("instagram_business_account") or {}
    ig_id = ig.get("id")
    ig_username = ig.get("username")

    print(f"\nPage: {page.get('name')} (id {page_id})")
    if ig_id:
        print(f"Instagram Business: @{ig_username or '?'} (id {ig_id})")
    else:
        print("Onyo: Page hii haina Instagram Business iliyounganishwa.")
        print("Unganisha: Page -> Settings -> Linked accounts -> Instagram, kisha rudia.")

    try:
        page_debug = get(
            "debug_token",
            {"input_token": page_token, "access_token": f"{app_id}|{app_secret}"},
            args.graph_version,
        )
        page_expiry = page_debug.get("data", {}).get("expires_at")
    except RuntimeError:
        page_expiry = 0

    user_expiry_at = int(dt.datetime.now().timestamp()) + int(user_expiry) if user_expiry else 0
    print(f"\nMuda wa token ya mtumiaji: {expiry_text(user_expiry_at)}")
    print(f"Muda wa Page token: {expiry_text(page_expiry)}")

    if args.dry_run:
        print("\nDry-run: hakuna kilichowekwa GitHub.")
        return 0

    print("\n4) Naweka GitHub secrets/variables...")
    try:
        gh(["secret", "set", "META_PAGE_TOKEN", "--repo", args.repo], page_token + "\n")
        print("  META_PAGE_TOKEN: imewekwa")
        gh(["variable", "set", "META_PAGE_ID", "--repo", args.repo, "--body", page_id])
        print(f"  META_PAGE_ID: {page_id}")
        if ig_id:
            gh(["variable", "set", "META_IG_USER_ID", "--repo", args.repo, "--body", ig_id])
            print(f"  META_IG_USER_ID: {ig_id}")
        gh(
            [
                "variable",
                "set",
                "META_GRAPH_VERSION",
                "--repo",
                args.repo,
                "--body",
                args.graph_version,
            ]
        )
        print(f"  META_GRAPH_VERSION: {args.graph_version}")
    except RuntimeError as exc:
        print(f"Imeshindikana kuweka: {exc}")
        return 1

    print("\nMeta imekamilika. Andika tarehe ya kuisha ya Page token mahali salama.")
    print("Hatua inayofuata: YouTube (sehemu 2 ya mwongozo), kisha TikTok.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
