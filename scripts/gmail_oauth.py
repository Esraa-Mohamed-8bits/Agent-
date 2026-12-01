"""Get a Gmail API refresh token (scope: gmail.send) for GMAIL_REFRESH_TOKEN.

Run it anywhere, including a GitHub Codespaces terminal:

    python scripts/gmail_oauth.py CLIENT_ID CLIENT_SECRET

On your own computer the browser returns to the script automatically. In
Codespaces (or with --paste) the script prints a link; after signing in, the
browser shows "This site can't be reached" - that is expected: copy the whole
address from the address bar and paste it into the terminal.

It uses the OAuth "installed app" loopback flow with PKCE and only the Python
standard library. The printed refresh token is a secret: put it in `.env` or
your environment settings, never in git or chat.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/gmail.send"


# Fixed loopback port for the paste flow (Desktop app clients accept any port).
PASTE_PORT = 8765


def parse_redirect(pasted: str) -> dict[str, str]:
    """Query parameters of the address the browser was sent to after sign-in."""
    query = urllib.parse.urlparse(pasted.strip()).query
    return {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}


def check_values(client_id: str, client_secret: str) -> None:
    """Catch the usual copy mistakes before opening Google's sign-in page."""
    problems = []
    if (
        client_id.upper() in {"CLIENT_ID", "YOUR_CLIENT_ID"}
        or "YOUR_" in client_id.upper()
    ):
        problems.append("the client ID is still the example text from the guide")
    if client_id.startswith("GOCSPX-"):
        problems.append(
            "the first value is the client SECRET; the client ID goes first"
        )
    elif not client_id.endswith(".apps.googleusercontent.com"):
        problems.append(
            "the client ID must end in .apps.googleusercontent.com "
            "(the project number or project ID is not the client ID)"
        )
    if client_secret.endswith(".apps.googleusercontent.com"):
        problems.append(
            "the second value is the client ID; the client SECRET goes second"
        )
    if any(c in client_id + client_secret for c in " <>\"'"):
        problems.append("a value contains a space, quote or < > character")
    if problems:
        sys.exit("Please check the values:\n- " + "\n- ".join(problems))
    print(f"Client ID: {client_id}")


def preflight(client_id: str, client_secret: str) -> None:
    """Ask Google whether this client exists and the secret matches (no sign-in needed).

    A dummy code is exchanged: a valid client gets `invalid_grant` (bad code),
    an unknown client gets `invalid_client` "not found", a wrong secret
    `invalid_client` "Unauthorized".
    """
    body = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "code": "preflight-check",
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": f"http://127.0.0.1:{PASTE_PORT}",
        }
    ).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body), timeout=15)
        return
    except urllib.error.HTTPError as exc:
        detail = json.loads(exc.read() or b"{}")
    except OSError:
        print("(Could not reach Google to pre-check the client; continuing.)")
        return
    error, description = detail.get("error"), detail.get("error_description", "")
    if error == "invalid_client" and "not found" in description.lower():
        sys.exit(
            "Google says this OAuth client does not exist.\n"
            "- Copy the Client ID again with the copy icon (APIs & Services -> Credentials,"
            " project selected at the top).\n"
            "- Make sure the client is in the project you are looking at and was not deleted.\n"
            "- A client created in the last few minutes may not be active yet: wait 5 minutes."
        )
    if error == "invalid_client":
        sys.exit(
            "The client exists, but the client SECRET does not match it. Copy the secret"
            " again with the copy icon (or create a new secret on the client's page)."
        )
    print("Client ID and secret: OK")


def main(client_id: str, client_secret: str, paste: bool) -> None:
    check_values(client_id, client_secret)
    preflight(client_id, client_secret)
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

    server = None if paste else http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = PASTE_PORT if server is None else server.server_port
    redirect_uri = f"http://127.0.0.1:{port}"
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
    if server is None:
        print(
            "1. Open this link in your browser and sign in with your Gmail test user:\n"
        )
        print(url)
        print(
            "\n2. Google warns the app is unverified: click 'Advanced' -> 'Go to ... (unsafe)'"
            " -> tick 'Send email on your behalf' -> Continue."
        )
        print(
            "3. The browser then shows 'This site can't be reached'. That is expected."
            " Copy the WHOLE address from the address bar (it starts with"
            f" http://127.0.0.1:{PASTE_PORT}/?state=...) and paste it here."
        )
        result.update(parse_redirect(input("\nAddress: ")))
    else:
        print(
            "Opening the browser for Google sign-in. If it does not open, visit:\n"
            + url
        )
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
    try:
        with urllib.request.urlopen(
            urllib.request.Request(TOKEN_URL, data=body)
        ) as response:
            tokens = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = json.loads(exc.read() or b"{}")
        sys.exit(
            f"Google refused the token request: {detail.get('error')} - "
            f"{detail.get('error_description', '')}\n"
            "invalid_client: check the client ID and secret. invalid_grant: the pasted "
            "address was used already or is too old - run the script again."
        )
    if "refresh_token" not in tokens:
        sys.exit(
            "No refresh token returned. Remove the app's access at "
            "myaccount.google.com/permissions and run again."
        )
    print("\nGMAIL_REFRESH_TOKEN=" + tokens["refresh_token"])


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--paste"]
    if len(args) != 2:
        sys.exit(__doc__)
    # Codespaces cannot receive the browser's redirect to 127.0.0.1: use the paste flow.
    main(
        args[0],
        args[1],
        paste="--paste" in sys.argv or bool(os.environ.get("CODESPACES")),
    )
