"""Publish readings.json to the repository's `data` branch.

The `data` branch always holds exactly ONE commit containing readings.json; each publish
amends it and force-pushes. This keeps the repository small even though the file is
pushed hundreds of times a day. The webpage reads the file straight from:
  https://raw.githubusercontent.com/<user>/<repo>/data/readings.json

Uses a separate scratch git repo in collector/.publish/ so the main working tree is never
touched. Authentication is whatever `git push` already uses on this machine (SSH key or
a stored HTTPS token).
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLISH_DIR = Path(__file__).resolve().parent / ".publish"
BRANCH = "data"


class PublishError(RuntimeError):
    pass


def _git(*args: str, cwd: Path = PUBLISH_DIR, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=120
    )
    if check and result.returncode != 0:
        raise PublishError(f"git {' '.join(args)} failed: {(result.stderr or result.stdout).strip()}")
    return result


def remote_url(remote: str = "origin") -> str:
    """The URL of the main repository's remote (where the site is hosted)."""
    result = _git("remote", "get-url", remote, cwd=ROOT, check=False)
    if result.returncode != 0:
        raise PublishError(f"The repository has no '{remote}' remote. Add one with: git remote add origin <url>")
    return result.stdout.strip()


def _ensure_repo(url: str) -> None:
    if not (PUBLISH_DIR / ".git").exists():
        PUBLISH_DIR.mkdir(parents=True, exist_ok=True)
        _git("init", "-q")
        _git("checkout", "-q", "--orphan", BRANCH)
        _git("config", "user.name", "voltage-collector")
        _git("config", "user.email", "voltage-collector@users.noreply.github.com")
        _git("remote", "add", "origin", url)
    elif _git("remote", "get-url", "origin", check=False).stdout.strip() != url:
        _git("remote", "set-url", "origin", url)


def publish(readings_file: Path, remote: str = "origin") -> None:
    """Commit readings_file as the only commit on `data` and force-push it."""
    _ensure_repo(remote_url(remote))
    shutil.copyfile(readings_file, PUBLISH_DIR / "readings.json")
    _git("add", "readings.json")
    has_head = _git("rev-parse", "--verify", "-q", "HEAD", check=False).returncode == 0
    if has_head:
        _git("commit", "-q", "--amend", "-m", "Latest readings", "--allow-empty")
    else:
        _git("commit", "-q", "-m", "Latest readings")
    _git("push", "-q", "--force", "origin", f"HEAD:refs/heads/{BRANCH}")
