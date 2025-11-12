import os
import subprocess
import re
from pathlib import Path
from typing import List, Dict, Set, Optional
from collections import defaultdict
import logging
from app.services.github_client import github_client
from app.db.models import User, Repository
from datetime import datetime

logger = logging.getLogger(__name__)

class LocalGitScanner:
    """Service for scanning local git repositories and extracting GitHub information."""
    
    def __init__(self):
        self.github = github_client
    
    def _load_user_mapping(self, base_path: str) -> Dict[str, str]:
        """Load user to GitHub profile mapping from file."""
        mapping = {}
        mapping_file = Path(base_path) / "user_github_mapping.txt"
        
        if mapping_file.exists():
            try:
                with open(mapping_file, 'r') as f:
                    for line in f:
                        line = line.strip()
                        # Skip comments and empty lines
                        if not line or line.startswith('#'):
                            continue
                        # Parse format: folder_name=github_url
                        if '=' in line:
                            folder, url = line.split('=', 1)
                            folder = folder.strip()
                            url = url.strip()
                            # Extract username from URL
                            match = re.search(r'github\.com/([\w\-\.]+)/?$', url)
                            if match:
                                github_username = match.group(1)
                                mapping[folder] = github_username
                                logger.info(f"Loaded mapping: {folder} -> {github_username}")
            except Exception as e:
                logger.warning(f"Error loading user mapping: {e}")
        
        return mapping
    
    def scan_codebase_directory(self, base_path: str) -> Dict:
        """Scan codebase directory for git repos and extract GitHub info."""
        base = Path(base_path)
        if not base.exists():
            logger.error(f"Codebase directory not found: {base_path}")
            return {}
        
        # Load user mapping file
        user_mapping = self._load_user_mapping(base_path)
        
        results = {
            "users": {},
            "repositories": [],
            "github_usernames": set()
        }
        
        # Walk through user directories
        for user_dir in base.iterdir():
            if not user_dir.is_dir() or user_dir.name.startswith('.'):
                continue
            
            username = user_dir.name
            logger.info(f"Scanning user directory: {username}")
            
            # Check if we have a mapping for this user
            if username in user_mapping:
                mapped_username = user_mapping[username]
                logger.info(f"Using mapped GitHub username for {username}: {mapped_username}")
                results["github_usernames"].add(mapped_username)
            
            # Find all git repos in user's directory
            git_repos = self._find_git_repos(user_dir)
            
            user_github_info = {
                "local_username": username,
                "repositories": [],
                "github_usernames": set(),
                "commit_emails": set()
            }
            
            # Use ONLY the mapped username (no git extraction)
            primary_github_username = None
            if username in user_mapping:
                primary_github_username = user_mapping[username]
                user_github_info["github_usernames"].add(primary_github_username)
                results["github_usernames"].add(primary_github_username)
                logger.info(f"Using mapped GitHub username for {username}: {primary_github_username}")
            else:
                logger.warning(f"No GitHub mapping found for {username} - skipping git extraction")
            
            # Still scan repos for repository info (but don't extract usernames from them)
            for repo_path in git_repos:
                repo_info = self._scan_git_repo(repo_path, username, extract_username=False)
                if repo_info:
                    user_github_info["repositories"].append(repo_info)
                    if repo_info.get("commit_emails"):
                        user_github_info["commit_emails"].update(repo_info["commit_emails"])
            
            # Set primary username in user info
            if primary_github_username:
                user_github_info["primary_github_username"] = primary_github_username
            
            results["users"][username] = user_github_info
            results["repositories"].extend(user_github_info["repositories"])
        
        return results
    
    def _find_git_repos(self, directory: Path) -> List[Path]:
        """Find all git repositories in directory tree."""
        git_repos = []
        
        for root, dirs, files in os.walk(directory):
            if '.git' in dirs:
                git_repos.append(Path(root))
                # Don't search inside .git directories
                dirs.remove('.git')
        
        return git_repos
    
    def _scan_git_repo(self, repo_path: Path, owner_username: str, extract_username: bool = False) -> Optional[Dict]:
        """Scan a single git repository and extract commit history.
        
        Args:
            repo_path: Path to git repository
            owner_username: Local username (folder name)
            extract_username: If False, skip all username extraction from git
        """
        try:
            repo_name = repo_path.name
            git_dir = repo_path / '.git'
            
            if not git_dir.exists():
                return None
            
            # Get remote URLs (for repo URL, not username extraction)
            remotes = self._get_git_remotes(repo_path)
            github_url = self._extract_github_url(remotes)
            
            # Get commit history (for repo metadata only)
            commits = self._get_commit_history(repo_path)
            
            # Extract GitHub usernames ONLY if explicitly requested
            github_usernames = set()
            commit_emails = set()
            commit_authors = []
            
            if extract_username:
                # PRIORITY 1: Extract from remote URL
                if github_url:
                    match = re.search(r'github\.com[:/]([\w\-\.]+)/', github_url)
                    if match:
                        owner = match.group(1)
                        if not owner.isdigit() and owner not in ['github', 'git']:
                            github_usernames.add(owner)
                
                # PRIORITY 2: Try to get from git config
                config_username = self._get_github_username_from_git_config(repo_path)
                if config_username:
                    github_usernames.add(config_username)
                
                # PRIORITY 3: Extract from commits
                for commit in commits:
                    email = commit.get("email", "")
                    name = commit.get("name", "")
                    commit_emails.add(email)
                    
                    gh_username = self._extract_github_username(email, name)
                    if gh_username:
                        github_usernames.add(gh_username)
                    
                    commit_authors.append({
                        "name": name,
                        "email": email,
                        "date": commit.get("date"),
                        "github_username": gh_username
                    })
            else:
                # Just collect commit emails for metadata
                for commit in commits:
                    commit_emails.add(commit.get("email", ""))
                    commit_authors.append({
                        "name": commit.get("name", ""),
                        "email": commit.get("email", ""),
                        "date": commit.get("date"),
                        "github_username": None
                    })
            
            # Get README content if exists
            readme_content = self._get_readme_content(repo_path)
            
            primary_username = list(github_usernames)[0] if github_usernames else None
            
            return {
                "path": str(repo_path),
                "name": repo_name,
                "owner": owner_username,
                "github_url": github_url,
                "github_username": primary_username,
                "github_usernames": github_usernames,
                "commit_emails": list(commit_emails),
                "commit_authors": commit_authors,
                "readme_content": readme_content,
                "total_commits": len(commits)
            }
            
        except Exception as e:
            logger.error(f"Error scanning git repo {repo_path}: {e}")
            return None
    
    def _get_git_remotes(self, repo_path: Path) -> Dict[str, str]:
        """Get git remote URLs."""
        try:
            result = subprocess.run(
                ["git", "remote", "-v"],
                cwd=repo_path,
                capture_output=True,
                text=True,
                timeout=10
            )
            
            remotes = {}
            for line in result.stdout.split('\n'):
                if line.strip():
                    parts = line.split()
                    if len(parts) >= 2:
                        remote_name = parts[0]
                        remote_url = parts[1]
                        remotes[remote_name] = remote_url
            
            return remotes
        except Exception as e:
            logger.warning(f"Error getting git remotes: {e}")
            return {}
    
    def _extract_github_url(self, remotes: Dict[str, str]) -> Optional[str]:
        """Extract GitHub URL from remotes. Returns full URL."""
        for remote_url in remotes.values():
            # Match patterns like:
            # https://github.com/owner/repo.git
            # git@github.com:owner/repo.git
            # https://github.com/owner/repo
            if 'github.com' in remote_url:
                # Return the full URL for better extraction
                return remote_url
        return None
    
    def _get_commit_history(self, repo_path: Path, limit: int = 1000) -> List[Dict]:
        """Get commit history from git repository."""
        try:
            result = subprocess.run(
                ["git", "log", "--pretty=format:%H|%an|%ae|%ad", "--date=iso", f"-{limit}"],
                cwd=repo_path,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            commits = []
            for line in result.stdout.split('\n'):
                if not line.strip():
                    continue
                
                parts = line.split('|')
                if len(parts) >= 4:
                    commits.append({
                        "sha": parts[0],
                        "name": parts[1],
                        "email": parts[2],
                        "date": parts[3]
                    })
            
            return commits
        except Exception as e:
            logger.warning(f"Error getting commit history: {e}")
            return []
    
    def _extract_github_username(self, email: str, name: str) -> Optional[str]:
        """Extract GitHub username from email or name.
        
        Returns actual GitHub username (login), not numeric ID.
        """
        # Pattern 1: Email like username@users.noreply.github.com
        noreply_match = re.search(r'(\w+)\+?(\w+)?@users\.noreply\.github\.com', email)
        if noreply_match:
            username = noreply_match.group(1)
            # Skip if it's just a numeric ID
            if not username.isdigit():
                return username
        
        # Pattern 2: Check if name looks like a GitHub username (not numeric ID)
        if name:
            # Skip if it's just numbers (likely a numeric ID, not a username)
            if name.isdigit():
                return None
            
            # Remove common prefixes/suffixes
            clean_name = name.lower().strip()
            # Skip common names that aren't usernames
            if clean_name not in ['user', 'admin', 'developer', 'author', 'committer']:
                # Check if it matches GitHub username pattern (alphanumeric + hyphens)
                if re.match(r'^[a-zA-Z0-9]([a-zA-Z0-9]|-(?![.-])){0,38}$', name):
                    return name
        
        return None
    
    def _get_github_username_from_git_config(self, repo_path: Path) -> Optional[str]:
        """Try to extract GitHub username from git config."""
        try:
            result = subprocess.run(
                ["git", "config", "user.name"],
                cwd=repo_path,
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                username = result.stdout.strip()
                # Validate it looks like a GitHub username
                if re.match(r'^[a-zA-Z0-9]([a-zA-Z0-9]|-(?![.-])){0,38}$', username):
                    return username
        except Exception:
            pass
        return None
    
    def _get_readme_content(self, repo_path: Path) -> Optional[str]:
        """Get README content from repository."""
        readme_files = ["README.md", "readme.md", "README.txt", "README.rst"]
        
        for readme_file in readme_files:
            readme_path = repo_path / readme_file
            if readme_path.exists():
                try:
                    with open(readme_path, 'r', encoding='utf-8', errors='ignore') as f:
                        return f.read()
                except Exception as e:
                    logger.warning(f"Error reading README {readme_path}: {e}")
        
        return None
    
    def fetch_github_profiles(self, github_usernames: Set[str]) -> Dict[str, Dict]:
        """Fetch GitHub profiles for usernames."""
        profiles = {}
        
        for username in github_usernames:
            if not username:
                continue
            
            try:
                logger.info(f"Fetching GitHub profile for: {username}")
                user_data = self.github.get_user(username)
                
                if user_data:
                    # Get user's repositories to fetch READMEs
                    repos = self.github.get_user_repositories(username, limit=20)
                    
                    # Extract READMEs from repos
                    readmes = []
                    for repo in repos:
                        readme = self._fetch_repo_readme(repo.get("full_name"))
                        if readme:
                            readmes.append({
                                "repo": repo.get("full_name"),
                                "content": readme
                            })
                    
                    profiles[username] = {
                        "profile": user_data,
                        "readmes": readmes,
                        "interests": self._extract_interests_from_readmes(readmes, user_data.get("bio", ""))
                    }
                
                # Rate limiting delay
                import time
                time.sleep(0.5)
                
            except Exception as e:
                logger.error(f"Error fetching profile for {username}: {e}")
                continue
        
        return profiles
    
    def _fetch_repo_readme(self, full_name: str) -> Optional[str]:
        """Fetch README content from GitHub repository."""
        try:
            return self.github.get_repository_readme(full_name)
        except Exception as e:
            logger.warning(f"Error fetching README for {full_name}: {e}")
            return None
    
    def _extract_interests_from_readmes(self, readmes: List[Dict], bio: str) -> List[str]:
        """Extract interests/keywords from READMEs and bio."""
        interests = set()
        text = bio.lower()
        
        # Add all README content
        for readme_data in readmes:
            text += " " + readme_data.get("content", "").lower()
        
        # Common interest keywords
        interest_keywords = {
            "machine learning", "ml", "ai", "artificial intelligence",
            "web development", "frontend", "backend", "fullstack",
            "mobile development", "android", "ios", "flutter",
            "data science", "data analysis", "python", "javascript",
            "react", "vue", "angular", "node.js", "django", "flask",
            "healthcare", "health", "medical", "fitness",
            "agriculture", "farming", "iot", "blockchain",
            "cybersecurity", "devops", "cloud", "aws", "azure",
            "open source", "contributor", "developer"
        }
        
        # Extract interests
        for keyword in interest_keywords:
            if keyword in text:
                interests.add(keyword)
        
        # Extract technologies (languages, frameworks)
        tech_patterns = [
            r'\b(python|javascript|typescript|java|kotlin|swift|dart|go|rust|cpp|c\+\+)\b',
            r'\b(react|vue|angular|next\.js|django|flask|fastapi|spring)\b',
            r'\b(flutter|android|ios|react-native)\b',
            r'\b(tensorflow|pytorch|scikit-learn|pandas|numpy)\b'
        ]
        
        for pattern in tech_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            interests.update(matches)
        
        return list(interests)

# Global instance
local_git_scanner = LocalGitScanner()

