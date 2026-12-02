"""Sharing clue packs and checking for updates through the game's GitHub repository.

* Community clue packs are the ``.json`` files in the repository's ``packs/``
  folder. Their git blob hashes tell the game which packs are new or changed,
  so no index file has to be maintained.
* Sharing a pack opens a pull request that adds (or updates) a file in
  ``packs/``. The player signs in with GitHub's device flow: the game shows a
  short code, the browser opens github.com/login/device, and nothing else needs
  typing. The token is kept in the user's data folder for the next share.
* Game updates are GitHub releases. A release's tag is the version, such as
  ``v1.3.6+u2``, and its assets are the zipped macOS and Windows builds.

Only the standard library is used, plus certifi for TLS certificates, which
packaged Python builds can't always find on their own.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from . import __version__
from .data import save_dir

REPO = "Flameborn/CleverClues"
BRANCH = "main"
PACKS_DIR = "packs"
# The client id of the GitHub OAuth app used for signing in to share packs
# (Settings > Developer settings > OAuth Apps, with "Enable Device Flow" on).
# Empty: sharing opens the GitHub web editor instead.
CLIENT_ID = "Ov23liJlU0HSnKkpIjkH"
SCOPE = "public_repo"

API = "https://api.github.com"
TIMEOUT = 20


class OnlineError(Exception):
    """A network or GitHub problem, with a message suitable for speaking."""


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------


def parse_version(text: str) -> tuple[int, ...] | None:
    """``1.3.6`` -> (1, 3, 6, 0); ``v1.3.6+u2`` or ``1.3.6-u2`` -> (1, 3, 6, 2)."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:[+.-]u(\d+))?", text.strip())
    if not m:
        return None
    return tuple(int(g or 0) for g in m.groups())


def is_newer(remote: str, local: str = __version__) -> bool:
    r, ours = parse_version(remote), parse_version(local)
    return r is not None and ours is not None and r > ours


def display_version(text: str) -> str:
    return text.strip().lstrip("v")


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


def _context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def request(url: str, data=None, token: str | None = None, method: str | None = None,
            accept: str = "application/vnd.github+json", form: bool = False):
    """Make a request and return the decoded JSON (or bytes for non-JSON)."""
    headers = {"User-Agent": f"CleverClues/{__version__}", "Accept": accept}
    body = None
    if data is not None:
        if form:
            body = urllib.parse.urlencode(data).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, body, headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_context()) as resp:
            payload = resp.read()
            kind = resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read().decode()).get("message", "")
        except Exception:
            pass
        if e.code == 403 and "rate limit" in detail.lower():
            raise OnlineError("GitHub is busy. Try again in an hour.") from e
        if e.code == 401:
            raise OnlineError("GitHub sign-in has expired. Share again to sign in.") from e
        if e.code == 404:
            raise OnlineError("Not found on GitHub.") from e
        raise OnlineError(f"GitHub said: {detail or e.reason}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise OnlineError("Could not connect to GitHub. Check your internet connection.") from e
    if "json" in kind:
        return json.loads(payload.decode("utf-8"))
    return payload


def git_blob_sha(content: bytes) -> str:
    """Git's hash of a file, as the GitHub API reports it."""
    return hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()


# ---------------------------------------------------------------------------
# Community packs
# ---------------------------------------------------------------------------


@dataclass
class RemotePack:
    path: str  # e.g. packs/Birds.json
    sha: str
    size: int
    summary: str = ""

    @property
    def filename(self) -> str:
        return self.path.rsplit("/", 1)[-1]

    @property
    def name(self) -> str:
        return self.filename.rsplit(".", 1)[0]


def list_packs() -> list[RemotePack]:
    tree = request(f"{API}/repos/{REPO}/git/trees/{BRANCH}?recursive=1")
    packs = []
    for item in tree.get("tree", []):
        path = item.get("path", "")
        if (item.get("type") == "blob" and path.startswith(f"{PACKS_DIR}/")
                and path.count("/") == 1 and path.lower().endswith(".json")):
            packs.append(RemotePack(path, item["sha"], int(item.get("size", 0))))
    return sorted(packs, key=lambda p: p.name.casefold())


def fetch_blob(sha: str) -> bytes:
    blob = request(f"{API}/repos/{REPO}/git/blobs/{sha}")
    content = base64.b64decode(blob.get("content", ""))
    if git_blob_sha(content) != sha:
        raise OnlineError("The download was damaged. Try again.")
    return content


# ---------------------------------------------------------------------------
# Releases
# ---------------------------------------------------------------------------


@dataclass
class Release:
    version: str
    url: str  # the release page
    notes: str = ""
    assets: dict = field(default_factory=dict)  # file name -> download url

    def asset_for(self, platform: str) -> str | None:
        suffix = {"darwin": "-macos-arm64.zip", "win32": "-windows-x64.zip"}.get(platform)
        if suffix is None:
            return None
        for name, url in self.assets.items():
            if name.lower().endswith(suffix):
                return url
        return None


def latest_release() -> Release | None:
    try:
        raw = request(f"{API}/repos/{REPO}/releases/latest")
    except OnlineError as e:
        if "Not found" in str(e):
            return None
        raise
    return Release(
        display_version(raw.get("tag_name", "")), raw.get("html_url", ""),
        raw.get("body") or "",
        {a["name"]: a["browser_download_url"] for a in raw.get("assets", [])})


# ---------------------------------------------------------------------------
# Signing in (device flow)
# ---------------------------------------------------------------------------


def _token_path():
    return save_dir() / "github.json"


def saved_token() -> str | None:
    try:
        return json.loads(_token_path().read_text("utf-8")).get("token")
    except (OSError, ValueError, AttributeError):
        return None


def save_token(token: str | None) -> None:
    path = _token_path()
    if token is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"token": token}), "utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


@dataclass
class DeviceCode:
    device_code: str
    user_code: str
    verification_uri: str
    interval: int
    expires_at: float


def start_sign_in() -> DeviceCode:
    raw = request("https://github.com/login/device/code",
                  {"client_id": CLIENT_ID, "scope": SCOPE},
                  accept="application/json", form=True)
    if "device_code" not in raw:
        raise OnlineError(raw.get("error_description") or "GitHub sign-in is unavailable.")
    return DeviceCode(raw["device_code"], raw["user_code"], raw["verification_uri"],
                      int(raw.get("interval", 5)), time.time() + int(raw.get("expires_in", 900)))


def finish_sign_in(code: DeviceCode, cancelled=lambda: False) -> str:
    """Wait for the player to approve the code in the browser; returns a token."""
    interval = code.interval
    while time.time() < code.expires_at:
        for _ in range(interval * 10):
            if cancelled():
                raise OnlineError("Sign-in cancelled.")
            time.sleep(0.1)
        raw = request("https://github.com/login/oauth/access_token",
                      {"client_id": CLIENT_ID, "device_code": code.device_code,
                       "grant_type": "urn:ietf:params:oauth:grant-type:device_code"},
                      accept="application/json", form=True)
        if raw.get("access_token"):
            return raw["access_token"]
        error = raw.get("error")
        if error == "slow_down":
            interval += 5
        elif error != "authorization_pending":
            raise OnlineError(raw.get("error_description") or "GitHub sign-in failed.")
    raise OnlineError("The sign-in code expired. Share again to get a new one.")


# ---------------------------------------------------------------------------
# Sharing (pull requests)
# ---------------------------------------------------------------------------


def web_share_url(filename: str, content: str) -> str:
    """GitHub's "new file" page, prefilled. It forks and opens a pull request."""
    query = urllib.parse.urlencode({"filename": filename, "value": content})
    return f"https://github.com/{REPO}/new/{BRANCH}/{PACKS_DIR}?{query}"


def current_user(token: str) -> str:
    return request(f"{API}/user", token=token)["login"]


def pull_state(number: int) -> str:
    """"open", "merged" or "closed" for a pull request on the game's repository."""
    pr = request(f"{API}/repos/{REPO}/pulls/{number}")
    if pr.get("merged") or pr.get("merged_at"):
        return "merged"
    return pr.get("state", "closed")


def _put_file(token: str, target: str, branch: str, path: str, content: str,
              message: str) -> None:
    quoted = urllib.parse.quote(path)
    body = {"message": message, "branch": branch,
            "content": base64.b64encode(content.encode("utf-8")).decode()}
    try:
        existing = request(f"{API}/repos/{target}/contents/{quoted}"
                           f"?ref={urllib.parse.quote(branch)}", token=token)
        body["sha"] = existing["sha"]
    except OnlineError:
        pass
    request(f"{API}/repos/{target}/contents/{quoted}", body, token=token, method="PUT")


def share_pack(token: str, filename: str, content: str, title: str,
               description: str, previous: dict | None = None) -> dict:
    """Open a pull request adding ``packs/<filename>``, or update one still open.

    ``previous`` is the record returned by an earlier share of the same pack. If
    its pull request is still open, the new version is committed to it rather
    than opening another. If it was merged, the new pull request changes the
    same file. Returns the record: number, url, target, branch, path, updated.
    """
    if previous and previous.get("number") and previous.get("target"):
        try:
            pr = request(f"{API}/repos/{REPO}/pulls/{previous['number']}", token=token)
            if pr.get("state") == "open":
                _put_file(token, previous["target"], previous["branch"], previous["path"],
                          content, f"Update {title[4:] if title.startswith('Add ') else title}")
                return {**previous, "url": pr["html_url"], "updated": True}
        except OnlineError:
            pass
    upstream = request(f"{API}/repos/{REPO}", token=token)
    if upstream.get("permissions", {}).get("push", False):
        target = REPO
    else:
        fork = request(f"{API}/repos/{REPO}/forks", {"default_branch_only": True},
                       token=token, method="POST")
        target = fork["full_name"]
        for _ in range(30):  # forks are created asynchronously
            try:
                request(f"{API}/repos/{target}/branches/{BRANCH}", token=token)
                break
            except OnlineError:
                time.sleep(1)
        try:
            request(f"{API}/repos/{target}/merge-upstream", {"branch": BRANCH},
                    token=token, method="POST")
        except OnlineError:
            pass
    base = request(f"{API}/repos/{REPO}/git/ref/heads/{BRANCH}", token=token)
    stem = re.sub(r"[^a-z0-9]+", "-", filename.rsplit(".", 1)[0].lower()).strip("-")
    branch = f"pack/{stem or 'clues'}-{int(time.time())}"
    request(f"{API}/repos/{target}/git/refs",
            {"ref": f"refs/heads/{branch}", "sha": base["object"]["sha"]},
            token=token, method="POST")
    path = (previous or {}).get("path") or f"{PACKS_DIR}/{filename}"
    _put_file(token, target, branch, path, content, title)
    head = branch if target == REPO else f"{target.split('/')[0]}:{branch}"
    pr = request(f"{API}/repos/{REPO}/pulls",
                 {"title": title, "head": head, "base": BRANCH, "body": description},
                 token=token, method="POST")
    return {"number": pr["number"], "url": pr["html_url"], "target": target,
            "branch": branch, "path": path, "updated": False}
