from github import Github
from github.GithubException import RateLimitExceededException, UnknownObjectException
from typing import List, Dict, Optional
import time
import logging
from app.core.config import settings

logger = logging.getLogger(__name__)

class GitHubClient:
    """GitHub API client for fetching repository and user data."""
    
    def __init__(self, token: Optional[str] = None):
        """Initialize GitHub client with optional token."""
        self.token = token or settings.GITHUB_TOKEN
        if not self.token:
            logger.warning("No GitHub token provided. Rate limits will be very restrictive.")
        self.github = Github(self.token) if self.token else Github()
        self.rate_limit_delay = 60  # seconds to wait on rate limit
    
    def _handle_rate_limit(self):
        """Handle rate limit by waiting."""
        try:
            rate_limit = self.github.get_rate_limit()
            # Try different API versions
            if hasattr(rate_limit, 'core'):
                remaining = rate_limit.core.remaining
                reset_time = rate_limit.core.reset
            elif hasattr(rate_limit, 'remaining'):
                remaining = rate_limit.remaining
                reset_time = rate_limit.reset
            else:
                # Skip rate limit check if API changed
                return
            
            if remaining == 0:
                wait_time = reset_time - time.time() + 10  # Add 10s buffer
                if wait_time > 0:
                    logger.warning(f"Rate limit reached. Waiting {wait_time:.0f} seconds...")
                    time.sleep(wait_time)
        except Exception as e:
            logger.warning(f"Could not check rate limit: {e}")
            # Continue anyway
    
    def get_user(self, username: str) -> Optional[Dict]:
        """Fetch GitHub user information."""
        try:
            self._handle_rate_limit()
            user = self.github.get_user(username)
            return {
                "login": user.login,
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "bio": user.bio,
                "avatar_url": user.avatar_url,
                "public_repos": user.public_repos,
                "followers": user.followers,
                "following": user.following,
                "created_at": user.created_at,
                "updated_at": user.updated_at,
            }
        except UnknownObjectException:
            logger.error(f"User {username} not found")
            return None
        except RateLimitExceededException:
            self._handle_rate_limit()
            return self.get_user(username)
        except Exception as e:
            logger.error(f"Error fetching user {username}: {e}")
            return None
    
    def get_user_repositories(self, username: str, limit: int = 100) -> List[Dict]:
        """Fetch repositories for a user."""
        try:
            self._handle_rate_limit()
            user = self.github.get_user(username)
            repos = []
            for repo in user.get_repos()[:limit]:
                try:
                    repo_data = self.get_repository(repo.full_name)
                    if repo_data:
                        repos.append(repo_data)
                except Exception as e:
                    logger.warning(f"Error fetching repo {repo.full_name}: {e}")
                    continue
            return repos
        except UnknownObjectException:
            logger.error(f"User {username} not found")
            return []
        except RateLimitExceededException:
            self._handle_rate_limit()
            return self.get_user_repositories(username, limit)
        except Exception as e:
            logger.error(f"Error fetching repos for {username}: {e}")
            return []
    
    def get_repository(self, full_name: str) -> Optional[Dict]:
        """Fetch repository information."""
        try:
            self._handle_rate_limit()
            repo = self.github.get_repo(full_name)
            
            # Get languages
            try:
                languages = repo.get_languages()
            except Exception:
                languages = {}
            
            # Get default branch
            try:
                default_branch = repo.default_branch
            except Exception:
                default_branch = "main"
            
            return {
                "id": repo.id,
                "name": repo.name,
                "full_name": repo.full_name,
                "description": repo.description,
                "url": repo.html_url,
                "clone_url": repo.clone_url,
                "language": repo.language,
                "languages": languages,
                "stars": repo.stargazers_count,
                "forks": repo.forks_count,
                "watchers": repo.watchers_count,
                "open_issues": repo.open_issues_count,
                "default_branch": default_branch,
                "created_at": repo.created_at,
                "updated_at": repo.updated_at,
                "pushed_at": repo.pushed_at,
                "private": repo.private,
                "archived": repo.archived,
            }
        except UnknownObjectException:
            logger.error(f"Repository {full_name} not found")
            return None
        except RateLimitExceededException:
            self._handle_rate_limit()
            return self.get_repository(full_name)
        except Exception as e:
            logger.error(f"Error fetching repository {full_name}: {e}")
            return None
    
    def get_commits(self, full_name: str, limit: int = 100) -> List[Dict]:
        """Fetch commits for a repository."""
        try:
            self._handle_rate_limit()
            repo = self.github.get_repo(full_name)
            commits = []
            
            for commit in repo.get_commits()[:limit]:
                try:
                    commit_data = {
                        "sha": commit.sha,
                        "message": commit.commit.message,
                        "author": {
                            "name": commit.commit.author.name,
                            "email": commit.commit.author.email,
                            "login": commit.author.login if commit.author else None,
                        },
                        "committer": {
                            "name": commit.commit.committer.name,
                            "email": commit.commit.committer.email,
                        },
                        "date": commit.commit.author.date,
                        "url": commit.html_url,
                    }
                    
                    # Get commit stats and diff
                    try:
                        commit_obj = repo.get_commit(commit.sha)
                        commit_data["stats"] = {
                            "additions": commit_obj.stats.additions,
                            "deletions": commit_obj.stats.deletions,
                            "total": commit_obj.stats.total,
                        }
                        commit_data["files"] = []
                        for file in commit_obj.files:
                            commit_data["files"].append({
                                "filename": file.filename,
                                "status": file.status,
                                "additions": file.additions,
                                "deletions": file.deletions,
                                "changes": file.changes,
                                "patch": file.patch[:5000] if file.patch else None,  # Limit patch size
                            })
                    except Exception as e:
                        logger.warning(f"Error fetching commit details for {commit.sha}: {e}")
                        commit_data["stats"] = {"additions": 0, "deletions": 0, "total": 0}
                        commit_data["files"] = []
                    
                    commits.append(commit_data)
                except Exception as e:
                    logger.warning(f"Error processing commit {commit.sha}: {e}")
                    continue
                
                # Small delay to avoid rate limits
                time.sleep(0.1)
            
            return commits
        except UnknownObjectException:
            logger.error(f"Repository {full_name} not found")
            return []
        except RateLimitExceededException:
            self._handle_rate_limit()
            return self.get_commits(full_name, limit)
        except Exception as e:
            logger.error(f"Error fetching commits for {full_name}: {e}")
            return []
    
    def get_repository_files(self, full_name: str, path: str = "", limit: int = 1000) -> List[Dict]:
        """Fetch files from a repository."""
        try:
            self._handle_rate_limit()
            repo = self.github.get_repo(full_name)
            files = []
            
            try:
                contents = repo.get_contents(path)
                if not isinstance(contents, list):
                    contents = [contents]
                
                for content in contents[:limit]:
                    if content.type == "file":
                        try:
                            file_data = {
                                "path": content.path,
                                "name": content.name,
                                "size": content.size,
                                "sha": content.sha,
                                "url": content.html_url,
                                "download_url": content.download_url,
                            }
                            
                            # Get file content if size is reasonable (< 1MB)
                            if content.size < 1024 * 1024:
                                try:
                                    file_content = content.decoded_content.decode('utf-8', errors='ignore')
                                    file_data["content"] = file_content
                                    file_data["lines"] = len(file_content.split('\n'))
                                except Exception as e:
                                    logger.warning(f"Error reading file {content.path}: {e}")
                                    file_data["content"] = None
                                    file_data["lines"] = 0
                            else:
                                file_data["content"] = None
                                file_data["lines"] = 0
                            
                            files.append(file_data)
                        except Exception as e:
                            logger.warning(f"Error processing file {content.path}: {e}")
                            continue
                    elif content.type == "dir":
                        # Recursively get files from subdirectories
                        sub_files = self.get_repository_files(full_name, content.path, limit - len(files))
                        files.extend(sub_files)
                        if len(files) >= limit:
                            break
                
                return files[:limit]
            except Exception as e:
                logger.error(f"Error fetching files from {full_name}/{path}: {e}")
                return []
        except UnknownObjectException:
            logger.error(f"Repository {full_name} not found")
            return []
        except RateLimitExceededException:
            self._handle_rate_limit()
            return self.get_repository_files(full_name, path, limit)
        except Exception as e:
            logger.error(f"Error fetching files for {full_name}: {e}")
            return []
    
    def get_repository_readme(self, full_name: str) -> Optional[str]:
        """Fetch README content from a repository."""
        try:
            self._handle_rate_limit()
            repo = self.github.get_repo(full_name)
            
            try:
                readme = repo.get_readme()
                return readme.decoded_content.decode('utf-8', errors='ignore')
            except Exception:
                # README might not exist or be in different format
                return None
                
        except UnknownObjectException:
            logger.error(f"Repository {full_name} not found")
            return None
        except RateLimitExceededException:
            self._handle_rate_limit()
            return self.get_repository_readme(full_name)
        except Exception as e:
            logger.error(f"Error fetching README for {full_name}: {e}")
            return None

# Global instance
github_client = GitHubClient()

