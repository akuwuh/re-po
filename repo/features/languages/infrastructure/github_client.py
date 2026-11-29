"""
GitHub API client for fetching language statistics
"""

import requests
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence, Tuple
from ..domain import LanguageStat, StatsCollection
from .language_map import language_for_path

SOURCE_REPOS = "repos"
SOURCE_CONTRIBUTIONS = "contributions"

_CONTRIBUTED_REPOS_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      commitContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner isFork defaultBranchRef { name } }
      }
    }
  }
}
"""

# Per-repo/commit errors that mean "nothing to count here" rather than
# "the run is unreliable": not found, empty repo, unavailable for legal reasons,
# unprocessable (e.g. diff too large).
_SKIPPABLE_STATUSES = frozenset({404, 409, 422, 451})


def _status_of(error: Exception) -> Optional[int]:
    response = getattr(error, "response", None)
    return getattr(response, "status_code", None)


def _raise_for_status(response) -> None:
    """
    Like ``response.raise_for_status()`` but turns rate limiting into a
    ``GitHubAPIError`` that callers don't swallow, so a throttled run fails
    instead of rendering a card from partial data.
    """
    status = getattr(response, "status_code", 200)
    headers = getattr(response, "headers", None) or {}
    if status in (403, 429) and (
        headers.get("x-ratelimit-remaining") == "0" or "retry-after" in {k.lower() for k in headers}
    ):
        reset = headers.get("x-ratelimit-reset", "unknown")
        raise GitHubAPIError(f"GitHub API rate limit hit (HTTP {status}, resets at {reset})")
    response.raise_for_status()


_USER_CREATED_QUERY = "query($login: String!) { user(login: $login) { createdAt } }"


class GitHubAPIError(Exception):
    """Raised when GitHub API request fails"""
    pass


class GitHubClient:
    """
    Client for interacting with GitHub API.
    
    Handles authentication, rate limiting, and data fetching.
    """
    
    API_BASE_URL = "https://api.github.com"
    
    def __init__(
        self,
        token: Optional[str] = None,
        username: Optional[str] = None,
        include_private: bool = True,
        include_orgs: Sequence[str] = (),
        source: str = SOURCE_REPOS,
        max_workers: int = 6,
    ):
        """
        Initialize GitHub client.
        
        Args:
            token: GitHub personal access token (optional but recommended)
            username: GitHub username for fetching user repos
            include_private: When the token belongs to ``username``, also count
                private repositories the token can see. Ignored otherwise.
            include_orgs: Organization logins whose repos should also count,
                limited to repos where ``username`` is a contributor.
                Only used when ``source`` is ``"repos"``.
            source: ``"repos"`` sums GitHub's per-repo language bytes for the
                user's repos. ``"contributions"`` sums lines the user added in
                their own non-merge commits on each repo's default branch,
                across every repo GitHub counts contributions for (incl. orgs).
            max_workers: Concurrent requests when fetching commit details.
        """
        self.token = token
        self.username = username
        self.include_private = include_private
        self.include_orgs = tuple(o.strip() for o in include_orgs if o and o.strip())
        source = (source or SOURCE_REPOS).strip().lower()
        if source not in (SOURCE_REPOS, SOURCE_CONTRIBUTIONS):
            raise ValueError(f"source must be '{SOURCE_REPOS}' or '{SOURCE_CONTRIBUTIONS}', got {source!r}")
        self.source = source
        self.max_workers = max(1, max_workers)
        self._session = self._create_session()
    
    def _create_session(self) -> requests.Session:
        """Create configured requests session"""
        session = requests.Session()
        session.headers.update({
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'Lang-Stats-Generator'
        })
        if self.token:
            session.headers['Authorization'] = f'token {self.token}'
        return session
    
    def fetch_language_stats(self, username: Optional[str] = None) -> StatsCollection:
        """
        Fetch language statistics for a GitHub user.
        
        Args:
            username: GitHub username (uses self.username if not provided)
            
        Returns:
            StatsCollection with language statistics
            
        Raises:
            GitHubAPIError: If API request fails
            ValueError: If no username provided
        """
        username = username or self.username
        if not username:
            raise ValueError("Username must be provided")
        
        if self.source == SOURCE_CONTRIBUTIONS:
            return StatsCollection(
                self._calculate_percentages(self._aggregate_contribution_lines(username))
            )
        
        repos = self._fetch_user_repos(username)
        seen = {r.get('full_name') for r in repos if isinstance(r, dict)}
        for org in self.include_orgs:
            for repo in self._fetch_org_contributed_repos(org, username):
                if repo.get('full_name') not in seen:
                    seen.add(repo.get('full_name'))
                    repos.append(repo)
        language_bytes = self._aggregate_language_bytes(repos)
        stats = self._calculate_percentages(language_bytes)
        
        return StatsCollection(stats)
    
    def _fetch_user_repos(self, username: str) -> List[Dict]:
        """
        Fetch all repositories owned by a user (following pagination).
        
        If ``include_private`` is set and the token belongs to ``username``,
        the authenticated ``/user/repos`` endpoint is used so private repos
        are counted too. Otherwise only public repos are returned.
        
        Args:
            username: GitHub username
            
        Returns:
            List of repository data dictionaries
            
        Raises:
            GitHubAPIError: If request fails
        """
        authenticated = self.include_private and self._token_owner_matches(username)
        if authenticated:
            url = f"{self.API_BASE_URL}/user/repos"
            params = {'per_page': 100, 'affiliation': 'owner', 'visibility': 'all'}
        else:
            url = f"{self.API_BASE_URL}/users/{username}/repos"
            params = {'per_page': 100, 'type': 'owner'}

        try:
            repos = self._get_paginated(url, params)
        except requests.RequestException as e:
            raise GitHubAPIError(f"Failed to fetch repos for {username}: {e}")

        private_count = sum(1 for r in repos if isinstance(r, dict) and r.get('private'))
        if authenticated:
            print(f"Repos: {len(repos)} owned ({private_count} private) via token owner")
            if private_count == 0:
                print("  note: no private repos visible; token may lack repo read access")
        elif self.include_private:
            print(f"Repos: {len(repos)} public only (token is not for '{username}' or can't read /user)")
        else:
            print(f"Repos: {len(repos)} public only (include_private disabled)")
        return repos
    
    # ------------------------------------------------------------------
    # contributions mode
    # ------------------------------------------------------------------
    
    def _aggregate_contribution_lines(self, username: str) -> Dict[str, int]:
        """Sum lines added per language across the user's default-branch commits."""
        candidates = self._fetch_contributed_repos(username)
        if self.include_private and self._token_owner_matches(username):
            # GitHub's contribution data leaves out private repos, so also scan
            # every repo the token can reach (own, collaborator, org member).
            for name_with_owner, branch in self._fetch_accessible_repos():
                candidates.setdefault(name_with_owner, branch)
        else:
            print("Contributions: token is not for this user; public repos only")
        
        targets: List[Tuple[str, str]] = []
        repos_with_commits = 0
        for name_with_owner, branch in sorted(candidates.items()):
            try:
                shas = self._list_authored_commits(name_with_owner, branch, username)
            except requests.RequestException as e:
                status = _status_of(e)
                if status not in _SKIPPABLE_STATUSES:
                    # rate limits, auth failures, outages: fail rather than
                    # publish a card built from partial data
                    raise GitHubAPIError(f"Failed to list commits for {name_with_owner}: {e}")
                if status != 409:  # 409 = empty repository
                    print(f"  Warning: skipping {name_with_owner}: {e}")
                continue
            if shas:
                repos_with_commits += 1
                targets.extend((name_with_owner, sha) for sha in shas)
        print(
            f"Contributions: {len(targets)} non-merge commits across "
            f"{repos_with_commits} repos (scanned {len(candidates)})"
        )
        
        totals: Dict[str, int] = {}
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            for files in pool.map(lambda t: self._commit_files(*t), targets):
                for path, additions in files:
                    language = language_for_path(path)
                    if language and additions > 0:
                        totals[language] = totals.get(language, 0) + additions
        return totals
    
    def _fetch_accessible_repos(self) -> List[Tuple[str, str]]:
        """Non-fork repos the authenticated user can access, with default branch."""
        try:
            repos = self._get_paginated(
                f"{self.API_BASE_URL}/user/repos",
                {
                    "per_page": 100,
                    "affiliation": "owner,collaborator,organization_member",
                    "visibility": "all",
                },
            )
        except requests.RequestException as e:
            raise GitHubAPIError(f"Could not list accessible repos: {e}")
        return [
            (r["full_name"], r["default_branch"])
            for r in repos
            if isinstance(r, dict) and not r.get("fork")
            and r.get("full_name") and r.get("default_branch")
        ]
    
    def _fetch_contributed_repos(self, username: str) -> Dict[str, str]:
        """
        Map ``nameWithOwner -> default_branch`` for every non-fork repo GitHub's
        contribution graph credits the user with commits in, across all years.
        This catches public repos owned by others (e.g. merged open-source PRs).
        """
        created = self._graphql(_USER_CREATED_QUERY, {"login": username})
        user = (created.get("user") or {}) if isinstance(created, dict) else {}
        if not user.get("createdAt"):
            raise GitHubAPIError(f"User {username} not found")
        start_year = int(user["createdAt"][:4])
        now = datetime.now(timezone.utc)
        
        repos: Dict[str, str] = {}
        for year in range(start_year, now.year + 1):
            data = self._graphql(_CONTRIBUTED_REPOS_QUERY, {
                "login": username,
                "from": f"{year}-01-01T00:00:00Z",
                "to": f"{year}-12-31T23:59:59Z" if year < now.year else now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
            entries = (
                data.get("user", {})
                .get("contributionsCollection", {})
                .get("commitContributionsByRepository", [])
            )
            for entry in entries:
                repo = entry.get("repository") or {}
                branch = (repo.get("defaultBranchRef") or {}).get("name")
                if repo.get("isFork") or not branch:
                    continue
                repos[repo["nameWithOwner"]] = branch
        return repos
    
    def _list_authored_commits(self, name_with_owner: str, branch: str, username: str) -> List[str]:
        """SHAs of non-merge commits authored by ``username`` on ``branch``."""
        commits = self._get_paginated(
            f"{self.API_BASE_URL}/repos/{name_with_owner}/commits",
            {"author": username, "sha": branch, "per_page": 100},
        )
        return [
            c["sha"] for c in commits
            if isinstance(c, dict) and c.get("sha") and len(c.get("parents") or []) <= 1
        ]
    
    def _commit_files(self, name_with_owner: str, sha: str) -> List[Tuple[str, int]]:
        """``(filename, additions)`` for each file touched by a commit."""
        try:
            response = self._session.get(f"{self.API_BASE_URL}/repos/{name_with_owner}/commits/{sha}")
            _raise_for_status(response)
            files = response.json().get("files") or []
        except requests.RequestException as e:
            if _status_of(e) in _SKIPPABLE_STATUSES:
                return []
            raise GitHubAPIError(f"Failed to fetch commit {name_with_owner}@{sha[:7]}: {e}")
        except (ValueError, AttributeError):
            return []
        return [
            (f.get("filename", ""), int(f.get("additions") or 0))
            for f in files if isinstance(f, dict)
        ]
    
    def _graphql(self, query: str, variables: Dict) -> Dict:
        """Run a GraphQL query and return its ``data`` payload."""
        try:
            response = self._session.post(
                f"{self.API_BASE_URL}/graphql",
                json={"query": query, "variables": variables},
            )
            _raise_for_status(response)
            payload = response.json()
        except (requests.RequestException, ValueError) as e:
            raise GitHubAPIError(f"GraphQL request failed: {e}")
        if payload.get("errors"):
            raise GitHubAPIError(f"GraphQL error: {payload['errors'][0].get('message')}")
        return payload.get("data") or {}
    
    # ------------------------------------------------------------------
    # repos mode helpers
    # ------------------------------------------------------------------
    
    def _fetch_org_contributed_repos(self, org: str, username: str) -> List[Dict]:
        """
        Fetch an org's non-fork repos where ``username`` is a contributor.
        
        Errors for a single org (no access, SSO not authorized, ...) are
        logged and skipped so they don't break the whole card.
        """
        try:
            org_repos = self._get_paginated(
                f"{self.API_BASE_URL}/orgs/{org}/repos",
                {'per_page': 100, 'type': 'all'},
            )
        except requests.RequestException as e:
            print(f"Warning: could not list repos for org '{org}': {e}")
            return []
        
        matched = [
            repo for repo in org_repos
            if isinstance(repo, dict)
            and not repo.get('fork')
            and self._is_contributor(repo.get('full_name', ''), username)
        ]
        print(f"Org {org}: {len(matched)} of {len(org_repos)} repos contributed to")
        return matched
    
    def _is_contributor(self, full_name: str, username: str) -> bool:
        """Return True if ``username`` appears in the repo's contributor list."""
        if not full_name:
            return False
        try:
            contributors = self._get_paginated(
                f"{self.API_BASE_URL}/repos/{full_name}/contributors",
                {'per_page': 100},
            )
        except requests.RequestException:
            return False  # e.g. empty repo (204) or no access
        target = username.lower()
        return any(
            isinstance(c, dict) and str(c.get('login', '')).lower() == target
            for c in contributors
        )
    
    def _token_owner_matches(self, username: str) -> bool:
        """Return True if the configured token authenticates as ``username``."""
        if not self.token:
            return False
        try:
            response = self._session.get(f"{self.API_BASE_URL}/user")
            _raise_for_status(response)
            login = response.json().get('login', '')
        except (requests.RequestException, ValueError, AttributeError):
            # e.g. the Actions GITHUB_TOKEN can't call /user; fall back to public
            return False
        return isinstance(login, str) and login.lower() == username.lower()
    
    def _get_paginated(self, url: str, params: Dict) -> List[Dict]:
        """GET a list endpoint and follow ``Link: rel=next`` headers."""
        results: List[Dict] = []
        next_url: Optional[str] = url
        next_params: Optional[Dict] = params
        while next_url:
            response = self._session.get(next_url, params=next_params)
            _raise_for_status(response)
            if response.status_code != 200:
                break  # 202 (stats still computing) / 204 (empty repo)
            page = response.json()
            if not isinstance(page, list):
                break
            results.extend(page)
            next_url = response.links.get('next', {}).get('url')
            next_params = None  # the next URL already carries the query string
        return results
    
    def _aggregate_language_bytes(self, repos: List[Dict]) -> Dict[str, int]:
        """
        Aggregate language bytes across all repositories.
        
        Args:
            repos: List of repository data
            
        Returns:
            Dictionary mapping language names to total bytes
        """
        language_totals = {}
        
        for repo in repos:
            if repo.get('fork'):
                continue  # Skip forked repos
            
            languages_url = repo.get('languages_url')
            if not languages_url:
                continue
            
            try:
                response = self._session.get(languages_url)
                _raise_for_status(response)
                languages = response.json()
                
                for lang, bytes_count in languages.items():
                    language_totals[lang] = language_totals.get(lang, 0) + bytes_count
            except requests.RequestException:
                continue  # Skip repos with errors
        
        return language_totals
    
    def _calculate_percentages(self, language_bytes: Dict[str, int]) -> List[LanguageStat]:
        """
        Calculate percentages from byte counts.
        
        Args:
            language_bytes: Dictionary of language bytes
            
        Returns:
            List of LanguageStat objects
            
        Raises:
            ValueError: If no languages found
        """
        if not language_bytes:
            raise ValueError("No language data found")
        
        total_bytes = sum(language_bytes.values())
        stats = []
        
        for lang, bytes_count in language_bytes.items():
            percentage = (bytes_count / total_bytes) * 100
            stats.append(LanguageStat(name=lang, percentage=percentage, bytes=bytes_count))
        
        return stats
    
    def close(self):
        """Close the session"""
        self._session.close()
    
    def __enter__(self):
        """Context manager entry"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.close()

