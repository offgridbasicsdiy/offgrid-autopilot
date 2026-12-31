#!/usr/bin/env python3
"""One-time helper: get a YouTube OAuth REFRESH TOKEN for the Off-Grid Basics channel.

Run it on any computer with Python 3 (no extra packages needed):
    python3 get_token.py
It opens your browser, you sign in as offgridbasicsdiy@gmail.com, pick the Off-Grid Basics channel,
click Allow, and it prints three values to paste into GitHub Secrets:
    YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
If a file named client_secret*.json (downloaded from Google Cloud) is in the same folder it is used
automatically; otherwise you are asked to paste the Client ID and Client secret.
"""
import base64
import glob
import hashlib
import http.server
import json
import secrets
import socket
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser

SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl"
WANT_CHANNEL = "UCRMm5SUW7e9lhPBwBRumJAg"


def client_creds():
    for p in sorted(glob.glob("client_secret*.json")):
        j = json.load(open(p)); c = j.get("installed") or j.get("web") or {}
        if c.get("client_id"):
            print(f"Using {p}")
            return c["client_id"], c["client_secret"]
    cid = input("Paste your OAuth Client ID: ").strip()
    sec = input("Paste your OAuth Client secret: ").strip()
    return cid, sec


def main():
    cid, sec = client_creds()
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    redirect = f"http://127.0.0.1:{port}/"
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(dict(
        client_id=cid, redirect_uri=redirect, response_type="code", scope=SCOPES, access_type="offline",
        prompt="consent", state=state, code_challenge=challenge, code_challenge_method="S256"))
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers()
            self.wfile.write(b"<h2>Done! You can close this tab and go back to the terminal.</h2>")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    th = threading.Thread(target=srv.handle_request); th.start()
    print("\nOpening your browser. If it doesn't open, copy this link into it:\n\n" + url + "\n")
    print("Sign in as offgridbasicsdiy@gmail.com, choose the Off-Grid Basics channel if asked,")
    print("then 'Advanced' -> 'Go to ... (unsafe)' (that warning is normal for your own unverified app) -> Allow.\n")
    webbrowser.open(url)
    th.join()
    if got.get("state") != state or "code" not in got:
        sys.exit(f"Authorization failed: {got.get('error', got)}")
    data = urllib.parse.urlencode(dict(code=got["code"], client_id=cid, client_secret=sec, redirect_uri=redirect,
                                       grant_type="authorization_code", code_verifier=verifier)).encode()
    tok = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data))
    if "refresh_token" not in tok:
        sys.exit("No refresh token returned. Remove the app's access at myaccount.google.com/permissions and run again.")
    req = urllib.request.Request("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                                 headers={"Authorization": "Bearer " + tok["access_token"]})
    try:
        items = json.load(urllib.request.urlopen(req)).get("items", [])
    except Exception as e:  # noqa
        items = []; print("(Could not check the channel:", e, ")")
    if items:
        ch = items[0]; print(f"Authorized channel: {ch['snippet']['title']} ({ch['id']})")
        if ch["id"] != WANT_CHANNEL:
            print(f"WARNING: this is NOT Off-Grid Basics ({WANT_CHANNEL}). Run again and pick the right channel.")
    print("\n=== Paste these into GitHub -> Settings -> Secrets and variables -> Actions -> New repository secret ===\n")
    print("YT_CLIENT_ID     =", cid)
    print("YT_CLIENT_SECRET =", sec)
    print("YT_REFRESH_TOKEN =", tok["refresh_token"])
    print("\nKeep these private. Never paste them into an issue, a commit or a chat.")


if __name__ == "__main__":
    main()
