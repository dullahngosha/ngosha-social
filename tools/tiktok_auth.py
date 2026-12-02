#!/usr/bin/env python3
"""Pata TikTok refresh token (mara moja kwenye PC).

Kabla ya kuendesha:
  1) developers.tiktok.com → app yako → Login Kit / Content Posting API.
  2) Sajili redirect URI: http://localhost:8765/ (au ile uliyoweka).
  3) Weka scopes: user.info.basic, video.publish, video.upload.

  set TIKTOK_CLIENT_KEY=...
  set TIKTOK_CLIENT_SECRET=...
  python tools/tiktok_auth.py
"""

import base64
import getpass
import hashlib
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
SCOPES = "user.info.basic,video.publish,video.upload"
OUT = Path(__file__).resolve().parent.parent / "tiktok_tokens.json"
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
    client_key = os.environ.get("TIKTOK_CLIENT_KEY") or input("TIKTOK_CLIENT_KEY: ").strip()
    client_secret = os.environ.get("TIKTOK_CLIENT_SECRET") or getpass.getpass("TIKTOK_CLIENT_SECRET: ").strip()
    if not client_key or not client_secret:
        print("Client key/secret haipo.")
        return 1

    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).decode().rstrip("=")
    state = secrets.token_urlsafe(16)

    query = urllib.parse.urlencode({
        "client_key": client_key,
        "scope": SCOPES,
        "response_type": "code",
        "redirect_uri": REDIRECT,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    url = f"https://www.tiktok.com/v2/auth/authorize/?{query}"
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

    resp = requests.post("https://open.tiktokapis.com/v2/oauth/token/", data={
        "client_key": client_key,
        "client_secret": client_secret,
        "code": result["code"],
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT,
        "code_verifier": verifier,
    }, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=60)
    data = resp.json()
    if resp.status_code >= 400 or data.get("error"):
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 1

    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    print(f"Token zimehifadhiwa: {OUT}")
    refresh = data.get("refresh_token")
    if refresh:
        print("Weka kama GitHub secret: gh secret set TIKTOK_REFRESH_TOKEN --body \"" + refresh + "\"")
    print("USI-commit faili hili.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
