"""
GitHub API client for fetching language statistics
"""

import requests
from typing import Dict, List, Optional
from ..domain import LanguageStat, StatsCollection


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
    ):
        """
        Initialize GitHub client.
        
        Args:
            token: GitHub personal access token (optional but recommended)
            username: GitHub username for fetching user repos
            include_private: When the token belongs to ``username``, also count
                private repositories the token can see. Ignored otherwise.
        """
        self.token = token
        self.username = username
        self.include_private = include_private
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
        
        repos = self._fetch_user_repos(username)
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
    
    def _token_owner_matches(self, username: str) -> bool:
        """Return True if the configured token authenticates as ``username``."""
        if not self.token:
            return False
        try:
            response = self._session.get(f"{self.API_BASE_URL}/user")
            response.raise_for_status()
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
            response.raise_for_status()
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
                response.raise_for_status()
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

