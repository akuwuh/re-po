from __future__ import annotations

from typing import Dict, List, Optional

import pytest
import requests

from repo.features.languages.infrastructure.github_client import GitHubAPIError, GitHubClient
from repo.features.languages.infrastructure.language_map import language_for_path

BASE = "https://api.github.com"


class _Resp:
    def __init__(self, payload, status: int = 200, headers: Optional[Dict] = None) -> None:
        self._payload = payload
        self.status_code = status
        self.headers = headers or {}
        self.links = {}

    def json(self):
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"status {self.status_code}", response=self)


class _Session:
    def __init__(self, gets: Dict[str, _Resp], graphql: List[Dict]) -> None:
        self.gets = gets
        self.graphql = graphql
        self.get_calls: List[str] = []

    def get(self, url, params=None):
        self.get_calls.append(url)
        return self.gets[url]

    def post(self, url, json=None):
        query = json["query"]
        if "createdAt" in query:
            return _Resp({"data": {"user": {"createdAt": "2026-01-01T00:00:00Z"}}})
        return _Resp({"data": {"user": {"contributionsCollection": {
            "commitContributionsByRepository": self.graphql,
        }}}})

    def close(self) -> None:
        pass


def _client(session: _Session, include_private: bool = True) -> GitHubClient:
    client = GitHubClient(
        token="tok", username="octo", source="contributions",
        include_private=include_private, max_workers=2,
    )
    client._session = session
    return client


def _repo(name: str, fork: bool = False, branch: str = "main") -> Dict:
    return {"repository": {"nameWithOwner": name, "isFork": fork, "defaultBranchRef": {"name": branch}}}


@pytest.mark.parametrize("path,expected", [
    ("src/app.ts", "TypeScript"),
    ("lib/thing.PY", "Python"),
    ("include/x.h", "C"),
    ("docker/Dockerfile", "Dockerfile"),
    ("CMakeLists.txt", "CMake"),
    ("node_modules/pkg/index.js", None),
    ("web/dist/bundle.js", None),
    ("static/app.min.js", None),
    ("package-lock.json", None),
    ("README.md", None),
    ("config.yaml", None),
    ("types/api.d.ts", None),
])
def test_language_for_path(path: str, expected: Optional[str]) -> None:
    assert language_for_path(path) == expected


def test_counts_added_lines_from_own_non_merge_commits() -> None:
    session = _Session(
        gets={
            f"{BASE}/user": _Resp({"login": "someone-else"}),
            f"{BASE}/repos/octo/app/commits": _Resp([
                {"sha": "a1", "parents": [{}]},
                {"sha": "m1", "parents": [{}, {}]},  # merge commit: skipped
            ]),
            f"{BASE}/repos/acme/lib/commits": _Resp([{"sha": "b1", "parents": [{}]}]),
            f"{BASE}/repos/octo/app/commits/a1": _Resp({"files": [
                {"filename": "src/a.ts", "additions": 30},
                {"filename": "README.md", "additions": 500},
                {"filename": "package-lock.json", "additions": 9000},
            ]}),
            f"{BASE}/repos/acme/lib/commits/b1": _Resp({"files": [
                {"filename": "lib/b.py", "additions": 10},
            ]}),
        },
        graphql=[_repo("octo/app"), _repo("acme/lib"), _repo("octo/forked", fork=True)],
    )

    stats = {s.name: s for s in _client(session).fetch_language_stats("octo")}

    assert stats["TypeScript"].bytes == 30
    assert stats["Python"].bytes == 10
    assert round(stats["TypeScript"].percentage) == 75
    assert f"{BASE}/repos/octo/app/commits/m1" not in session.get_calls
    assert not any("forked" in url for url in session.get_calls)


def test_scans_accessible_private_repos_when_token_is_users() -> None:
    session = _Session(
        gets={
            f"{BASE}/user": _Resp({"login": "octo"}),
            f"{BASE}/user/repos": _Resp([
                {"full_name": "acme/private", "default_branch": "mainline"},
                {"full_name": "acme/fork", "default_branch": "main", "fork": True},
                {"full_name": "acme/empty", "default_branch": "main"},
            ]),
            f"{BASE}/repos/acme/private/commits": _Resp([{"sha": "p1", "parents": [{}]}]),
            f"{BASE}/repos/acme/empty/commits": _Resp({"message": "empty"}, status=409),
            f"{BASE}/repos/acme/private/commits/p1": _Resp({"files": [
                {"filename": "src/main.rs", "additions": 40},
            ]}),
        },
        graphql=[],
    )

    stats = {s.name: s for s in _client(session).fetch_language_stats("octo")}

    assert stats["Rust"].bytes == 40


def test_rate_limit_aborts_instead_of_publishing_partial_stats() -> None:
    session = _Session(
        gets={
            f"{BASE}/user": _Resp({"login": "nobody"}),
            f"{BASE}/repos/octo/app/commits": _Resp([{"sha": "a1", "parents": [{}]}]),
            f"{BASE}/repos/octo/app/commits/a1": _Resp(
                {"message": "API rate limit exceeded"}, status=403,
                headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "123"},
            ),
        },
        graphql=[_repo("octo/app")],
    )

    with pytest.raises(GitHubAPIError, match="rate limit"):
        _client(session).fetch_language_stats("octo")


def test_unknown_source_rejected() -> None:
    with pytest.raises(ValueError):
        GitHubClient(token="t", username="u", source="nope")
