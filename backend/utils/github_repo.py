"""GitHub repo parsing helpers.

The database and UI *intend* to store repos in `owner/repo` form, but in practice
we may receive full URLs (e.g. https://github.com/owner/repo) or SSH forms.

These helpers normalize to `owner/repo` and generate safe values for:
- GitHub API paths (requires owner/repo)
- HTTPS clone URLs
- Temporary work directory names (must be filesystem-safe on Windows)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse


@dataclass(frozen=True)
class ParsedGitHubRepo:
    owner: str
    name: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"


_SAFE_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _strip_git_suffix(value: str) -> str:
    value = value.strip()
    return value[:-4] if value.lower().endswith(".git") else value


def parse_github_repo(repo: str) -> Optional[ParsedGitHubRepo]:
    """Parse a GitHub repo identifier.

    Accepts:
    - owner/repo
    - https://github.com/owner/repo(.git)
    - git@github.com:owner/repo(.git)
    - github.com/owner/repo(.git)
    """
    if not repo:
        return None

    raw = repo.strip()
    if not raw:
        return None

    path = raw
    if raw.startswith("git@github.com:"):
        path = raw.split("git@github.com:", 1)[1]
    elif raw.startswith("https://") or raw.startswith("http://"):
        parsed = urlparse(raw)
        path = parsed.path

    path = path.strip().lstrip("/")
    path = _strip_git_suffix(path)

    # Handle inputs like "github.com/owner/repo" (no scheme).
    if path.startswith("github.com/"):
        path = path.split("github.com/", 1)[1]
    if path.startswith("www.github.com/"):
        path = path.split("www.github.com/", 1)[1]

    parts = [p for p in path.split("/") if p]
    if len(parts) < 2:
        return None

    owner, name = parts[0], parts[1]
    owner = owner.strip()
    name = name.strip()
    if not owner or not name:
        return None

    return ParsedGitHubRepo(owner=owner, name=name)


def normalize_github_repo(repo: str) -> str:
    """Return `owner/repo` when possible, otherwise returns the input trimmed."""
    parsed = parse_github_repo(repo)
    return parsed.full_name if parsed else (repo or "").strip()


def github_https_clone_url(repo: str, *, token: Optional[str] = None) -> str:
    """Return an HTTPS clone URL for a GitHub repo.

    If *token* is provided, embed it for authenticated access to private repos.
    """
    full_name = normalize_github_repo(repo)
    if token:
        return f"https://x-access-token:{token}@github.com/{full_name}.git"
    return f"https://github.com/{full_name}.git"


def safe_workdir_slug(value: str, *, max_len: int = 60) -> str:
    """Create a filesystem-safe slug (especially for Windows temp dirs)."""
    slug = _SAFE_SLUG_RE.sub("_", (value or "").strip())
    slug = slug.strip(" ._-")
    if not slug:
        slug = "repo"
    if len(slug) > max_len:
        slug = slug[:max_len]
    slug = slug.rstrip(" .")
    return slug
