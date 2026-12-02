#!/usr/bin/env python3
"""Pata YouTube refresh token (mara moja kwenye PC).

Kabla ya kuendesha:
  1) Google Cloud Console → APIs & Services → Enable "YouTube Data API v3".
  2) OAuth consent screen → External → In production.
  3) Credentials → Create OAuth client ID → Desktop app (au Web app wenye
     redirect URI: http://localhost:8765/).

  set YT_CLIENT_ID=...
  set YT_CLIENT_SECRET=...
  python tools/yt_auth.py
"""

import getpass
import json
import os
import secrets
import sys
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import requests

PORT = 8765
REDIRECT = f"http://localhost:{PORT}/"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"
OUT = Path(__file__).resolve().parent.parent / "yt_refresh_token.txt"
result = {}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if "code" in params:
            result["code"] = params["code"][0]
        elif "error" in params:
            result["error"] = params["error"][0]
        body = "<h1>Inaweza kufungwa. Rudi kwenye terminal.</h1>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def main():
    client_id = os.environ.get("YT_CLIENT_ID") or input("YT_CLIENT_ID: ").strip()
    client_secret = os.environ.get("YT_CLIENT_SECRET") or getpass.getpass("YT_CLIENT_SECRET: ").strip()
    if not client_id or not client_secret:
        print("Client ID/Secret haipo.")
        return 1

    state = secrets.token_urlsafe(16)
    query = urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    })
    url = f"https://accounts.google.com/o/oauth2/v2/auth?{query}"
    print("Fungua kiungo hiki na ukubali ruhusa:")
    print(url)
    webbrowser.open(url)

    server = HTTPServer(("127.0.0.1", PORT), Handler)
    server.handle_request()

    if result.get("error"):
        print(f"Kosa: {result['error']}")
        return 1
    if not result.get("code"):
        print("Hakuna code iliyopatikana.")
        return 1

    resp = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": client_id,
        "client_secret": client_secret,
        "code": result["code"],
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT,
    }, timeout=60)
    data = resp.json()
    if resp.status_code >= 400:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 1

    refresh = data.get("refresh_token")
    if not refresh:
        print("Hakuna refresh_token. Ongeza prompt=consent au ondoa ruhusa ya zamani kisha jaribu tena.")
        return 1
    OUT.write_text(refresh, "utf-8")
    print(f"Refresh token imehifadhiwa: {OUT}")
    print("Weka kama GitHub secret: gh secret set YT_REFRESH_TOKEN < yt_refresh_token.txt")
    print("USI-commit faili hili.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
