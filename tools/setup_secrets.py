#!/usr/bin/env python3
"""Weka GitHub secrets/variables za Ngosha Social bila kuandika kwenye repo.

  python tools/setup_secrets.py --repo dullahngosha/ngosha-social

Kila siri inaulizwa kwa getpass; Enter = ruka. Haiandiki chochote kwenye disk.
"""

import argparse
import getpass
import subprocess
import sys


def run(args, value=None):
    result = subprocess.run(args, input=value, text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def ask_secret(name, note=""):
    value = getpass.getpass(f"{name}{(' — ' + note) if note else ''} [Enter=ruka]: ").strip()
    return value


def ask_value(name, note=""):
    value = input(f"{name}{(' — ' + note) if note else ''} [Enter=ruka]: ").strip()
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default="dullahngosha/ngosha-social")
    args = parser.parse_args()
    repo = args.repo

    try:
        run(["gh", "auth", "status"])
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"gh haiko tayari: {exc}")
        return 1

    secrets = [
        ("META_PAGE_TOKEN", "Page access token ya muda mrefu"),
        ("YT_CLIENT_ID", "Google OAuth client ID"),
        ("YT_CLIENT_SECRET", "Google OAuth client secret"),
        ("YT_REFRESH_TOKEN", "kutoka tools/yt_auth.py"),
        ("TIKTOK_CLIENT_KEY", "TikTok app client key"),
        ("TIKTOK_CLIENT_SECRET", "TikTok app client secret"),
        ("TIKTOK_REFRESH_TOKEN", "kutoka tools/tiktok_auth.py"),
        ("SECRETS_PAT", "PAT yenye secrets:write (hiari)"),
    ]
    variables = [
        ("META_PAGE_ID", "ID ya Facebook Page"),
        ("META_IG_USER_ID", "ID ya Instagram Business"),
        ("META_GRAPH_VERSION", "chaguo-msingi v21.0"),
        ("TIKTOK_USERNAME", "chaguo-msingi ngoshachatbot"),
        ("MEDIA_PUBLIC_BASE", f"https://raw.githubusercontent.com/{repo}/main"),
    ]

    print(f"Repo: {repo}\n")
    for name, note in secrets:
        value = ask_secret(name, note)
        if not value:
            print(f"  {name}: imerukwa")
            continue
        run(["gh", "secret", "set", name, "--repo", repo], value + "\n")
        print(f"  {name}: imewekwa")

    for name, note in variables:
        value = ask_value(name, note)
        if not value:
            print(f"  {name}: imerukwa")
            continue
        run(["gh", "variable", "set", name, "--repo", repo, "--body", value])
        print(f"  {name}: imewekwa")

    print("\nKagua: gh secret list --repo", repo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
