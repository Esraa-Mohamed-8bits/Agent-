"""Get a Gmail API refresh token (scope: gmail.send) for GMAIL_REFRESH_TOKEN.

Run this on YOUR OWN computer (it opens a browser for Google sign-in):

    python scripts/gmail_oauth.py CLIENT_ID CLIENT_SECRET

It uses the OAuth "installed app" loopback flow with PKCE and only the Python
standard library. The printed refresh token is a secret: put it in `.env` or
your environment settings, never in git or chat.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import secrets
import sys
import urllib.parse
import urllib.request
import webbrowser

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/gmail.send"


def main(client_id: str, client_secret: str) -> None:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).rstrip(b"=")
    state = secrets.token_urlsafe(16)
    result: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result.update({k: v[0] for k, v in query.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Done - you can close this tab.")

        def log_message(self, *args: object) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect_uri = f"http://127.0.0.1:{server.server_port}"
    url = (
        AUTH_URL
        + "?"
        + urllib.parse.urlencode(
            {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": SCOPE,
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
                "code_challenge": challenge.decode(),
                "code_challenge_method": "S256",
            }
        )
    )
    print("Opening the browser for Google sign-in. If it does not open, visit:\n" + url)
    webbrowser.open(url)
    server.handle_request()

    if result.get("state") != state or "code" not in result:
        sys.exit(
            f"Authorization failed: {result.get('error', 'missing code or state mismatch')}"
        )
    body = urllib.parse.urlencode(
        {
            "code": result["code"],
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        }
    ).encode()
    with urllib.request.urlopen(
        urllib.request.Request(TOKEN_URL, data=body)
    ) as response:
        tokens = json.load(response)
    if "refresh_token" not in tokens:
        sys.exit(
            "No refresh token returned. Remove the app's access at "
            "myaccount.google.com/permissions and run again."
        )
    print("\nGMAIL_REFRESH_TOKEN=" + tokens["refresh_token"])


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
