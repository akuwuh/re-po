from __future__ import annotations

from typing import Dict, List, Optional

import requests

from repo.features.languages.infrastructure.github_client import GitHubClient


class _FakeResponse:
    def __init__(self, payload, status: int = 200, next_url: Optional[str] = None) -> None:
        self._payload = payload
        self.status_code = status
        self.links = {"next": {"url": next_url}} if next_url else {}

    def json(self):
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"status {self.status_code}")


class _FakeSession:
    def __init__(self, routes: Dict[str, _FakeResponse]) -> None:
        self.routes = routes
        self.calls: List[tuple] = []

    def get(self, url, params=None):
        self.calls.append((url, params))
        return self.routes[url]

    def close(self) -> None:
        pass


def _client(routes, token="tok", include_private=True) -> tuple[GitHubClient, _FakeSession]:
    client = GitHubClient(token=token, username="Octo", include_private=include_private)
    session = _FakeSession(routes)
    client._session = session
    return client, session


def test_uses_authenticated_endpoint_when_token_owner_matches() -> None:
    client, session = _client({
        "https://api.github.com/user": _FakeResponse({"login": "octo"}),
        "https://api.github.com/user/repos": _FakeResponse([{"name": "private-one", "private": True}]),
    })

    repos = client._fetch_user_repos("Octo")

    assert [r["name"] for r in repos] == ["private-one"]
    url, params = session.calls[-1]
    assert url == "https://api.github.com/user/repos"
    assert params == {"per_page": 100, "affiliation": "owner", "visibility": "all"}


def test_falls_back_to_public_endpoint_when_token_is_for_someone_else() -> None:
    client, session = _client({
        "https://api.github.com/user": _FakeResponse({"login": "someone-else"}),
        "https://api.github.com/users/Octo/repos": _FakeResponse([{"name": "public"}]),
    })

    assert [r["name"] for r in client._fetch_user_repos("Octo")] == ["public"]
    assert session.calls[-1][0] == "https://api.github.com/users/Octo/repos"


def test_falls_back_to_public_endpoint_when_user_lookup_fails() -> None:
    client, session = _client({
        "https://api.github.com/user": _FakeResponse({"message": "nope"}, status=403),
        "https://api.github.com/users/Octo/repos": _FakeResponse([{"name": "public"}]),
    })

    assert [r["name"] for r in client._fetch_user_repos("Octo")] == ["public"]


def test_include_private_false_skips_user_lookup() -> None:
    client, session = _client(
        {"https://api.github.com/users/Octo/repos": _FakeResponse([{"name": "public"}])},
        include_private=False,
    )

    client._fetch_user_repos("Octo")

    assert [c[0] for c in session.calls] == ["https://api.github.com/users/Octo/repos"]


def test_follows_pagination_links() -> None:
    page2 = "https://api.github.com/users/Octo/repos?page=2"
    client, session = _client(
        {
            "https://api.github.com/users/Octo/repos": _FakeResponse([{"name": "a"}], next_url=page2),
            page2: _FakeResponse([{"name": "b"}]),
        },
        include_private=False,
    )

    assert [r["name"] for r in client._fetch_user_repos("Octo")] == ["a", "b"]
    assert session.calls[1] == (page2, None)
