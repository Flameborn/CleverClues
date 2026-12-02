import shutil
import subprocess

import pytest

from cleverclues import online
from cleverclues.online import Release, RemotePack, git_blob_sha, is_newer, parse_version
from cleverclues.sharing import EDITED, INSTALLED, NEW, UPDATE, UPDATE_EDITED, Installed


def test_version_scheme():
    assert parse_version("1.3.6") == (1, 3, 6, 0)
    assert parse_version("v1.3.6+u2") == (1, 3, 6, 2)
    assert parse_version("1.3.6-u10") == (1, 3, 6, 10)
    assert parse_version("nonsense") is None
    assert is_newer("v1.3.6+u2", "1.3.6+u1")
    assert is_newer("1.3.6+u1", "1.3.6")
    assert not is_newer("1.3.6+u1", "1.3.6+u1")
    assert is_newer("1.3.7", "1.3.6+u9")


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_blob_sha_matches_git(tmp_path):
    f = tmp_path / "x.json"
    f.write_bytes(b'{"a": 1}\n')
    git = subprocess.run(["git", "hash-object", str(f)], capture_output=True, text=True)
    assert git_blob_sha(f.read_bytes()) == git.stdout.strip()


def test_release_assets_by_platform():
    r = Release("1.3.6+u2", "u", assets={
        "CleverClues-1.3.6-u2-macOS-arm64.zip": "mac", "CleverClues-1.3.6-u2-Windows-x64.zip": "win"})
    assert r.asset_for("darwin") == "mac" and r.asset_for("win32") == "win"
    assert r.asset_for("linux") is None


def test_installed_status(tmp_path):
    folder = tmp_path / "Clue Packs"
    inst = Installed(folder, tmp_path / "community.json")
    v1, v2 = b'{"name": "A", "clues": []}', b'{"name": "A2", "clues": []}'
    remote = RemotePack("packs/A.json", git_blob_sha(v1), len(v1))
    assert inst.status(remote) == NEW
    inst.install(remote, v1)
    assert inst.status(remote) == INSTALLED
    newer = RemotePack("packs/A.json", git_blob_sha(v2), len(v2))
    assert inst.status(newer) == UPDATE
    (folder / "A.json").write_bytes(b'{"name": "mine", "clues": []}')
    assert inst.status(remote) == EDITED
    assert inst.status(newer) == UPDATE_EDITED
    inst.install(newer, v2)
    assert inst.status(newer) == INSTALLED
    inst.remove(newer)
    assert inst.status(newer) == NEW and not (folder / "A.json").exists()


def test_web_share_url_is_prefilled():
    url = online.web_share_url("Birds.json", '{"name": "Birds"}')
    assert url.startswith(f"https://github.com/{online.REPO}/new/{online.BRANCH}/packs?")
    assert "filename=Birds.json" in url
