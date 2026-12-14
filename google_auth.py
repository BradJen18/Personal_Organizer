"""Google OAuth authentication shared by Google service tools."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/tasks",
]

BASE_DIR = Path(__file__).resolve().parent
CREDENTIALS_FILE = BASE_DIR / "credentials.json"
TOKEN_FILE = BASE_DIR / "token.json"


def _active_token_scopes(access_token: str) -> set[str] | None:
    """Return scopes on the active token, or None if metadata is unavailable."""
    if not access_token:
        return None
    url = "https://oauth2.googleapis.com/tokeninfo?" + urlencode(
        {"access_token": access_token}
    )
    try:
        with urlopen(url, timeout=10) as response:
            token_info = json.loads(response.read().decode("utf-8"))
    except Exception:
        # A temporary tokeninfo failure should not prevent a valid local token
        # from being used. The API call will still report a useful error.
        return None
    return set(token_info.get("scope", "").split())


def get_google_credentials() -> Credentials:
    """Load, refresh, or create the user's Google OAuth credentials."""
    credentials = None

    if TOKEN_FILE.exists():
        token_info = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
        granted_scopes = set(token_info.get("scopes", []))

        # Do not pass SCOPES into this loader: doing so can make an old token
        # appear to have newly requested permissions in memory.
        credentials = Credentials.from_authorized_user_file(
            TOKEN_FILE,
            None,
        )

        # A token created before a scope was added can still be valid. Force
        # the OAuth flow again so the new permissions are actually granted.
        if not set(SCOPES).issubset(granted_scopes):
            credentials = None
        else:
            active_scopes = _active_token_scopes(credentials.token)
            if active_scopes is not None and not set(SCOPES).issubset(active_scopes):
                credentials = None

    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    elif not credentials or not credentials.valid:
        if not CREDENTIALS_FILE.exists():
            raise FileNotFoundError(
                f"Missing Google OAuth client file: {CREDENTIALS_FILE}"
            )

        flow = InstalledAppFlow.from_client_secrets_file(
            CREDENTIALS_FILE,
            SCOPES,
        )
        credentials = flow.run_local_server(
            port=0,
            access_type="offline",
            prompt="consent",
        )

    TOKEN_FILE.write_text(credentials.to_json(), encoding="utf-8")
    return credentials

