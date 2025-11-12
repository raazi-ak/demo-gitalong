from typing import List, Dict, Optional, Set
import logging
from app.services.github_client import github_client
from app.core.logger import logger

class GitHubProfileFetcher:
    """Service for fetching GitHub profiles and extracting interests."""
    
    def __init__(self):
        self.github = github_client
    
    def fetch_user_profile(self, username: str) -> Optional[Dict]:
        """Fetch GitHub user profile with detailed analysis.
        
        Args:
            username: GitHub username (login) or numeric ID. 
                     Usernames are preferred as they're more reliable.
        
        Returns:
            Dict with profile, languages, frameworks, commit stats, stars, interests
        """
        try:
            # Skip if it's just a numeric ID (not a real username)
            if username.isdigit() and len(username) > 6:
                logger.warning(f"Skipping numeric ID (not a username): {username}")
                return None
            
            profile = self.github.get_user(username)
            if not profile:
                return None
            
            # Get actual login from profile (in case we passed an ID)
            actual_login = profile.get("login")
            if not actual_login:
                return None
            
            # Get ALL user's repositories for analysis
            repos = self.github.get_user_repositories(actual_login, limit=100)
            
            # Analyze repositories
            analysis = self._analyze_repositories(repos)
            
            # Fetch READMEs from top repos (for interests)
            readmes = []
            for repo in repos[:10]:  # Top 10 repos
                try:
                    readme = self.github.get_repository_readme(repo.get("full_name"))
                    if readme:
                        readmes.append({
                            "repo": repo.get("full_name"),
                            "content": readme
                        })
                except Exception as e:
                    logger.debug(f"Could not fetch README for {repo.get('full_name')}: {e}")
                    continue
            
            # Extract interests from profile, READMEs, and repo descriptions
            interests = self.extract_interests_from_profile({
                "profile": profile,
                "repos": repos,
                "readmes": readmes
            })
            
            return {
                "profile": profile,
                "repos": repos,
                "readmes": readmes,
                "interests": interests,
                "analysis": analysis
            }
            
        except Exception as e:
            logger.error(f"Error fetching profile for {username}: {e}")
            return None
    
    def _analyze_repositories(self, repos: List[Dict]) -> Dict:
        """Analyze repositories to extract languages, frameworks, stats."""
        from collections import Counter
        from datetime import datetime, timedelta
        
        if not repos:
            return {
                "total_repos": 0,
                "languages": {},
                "frameworks": [],
                "total_stars": 0,
                "total_forks": 0,
                "commit_consistency": 0.0,
                "commit_rate": 0.0,
                "most_active_language": None
            }
        
        # Language analysis
        language_counter = Counter()
        total_stars = 0
        total_forks = 0
        framework_keywords = set()
        
        for repo in repos:
            # Languages
            languages = repo.get("languages", {})
            if isinstance(languages, dict):
                for lang, bytes_count in languages.items():
                    language_counter[lang] += bytes_count
            elif isinstance(languages, list):
                language_counter.update(languages)
            
            # Stars and forks
            total_stars += repo.get("stars", 0) or repo.get("stargazers_count", 0) or 0
            total_forks += repo.get("forks", 0) or repo.get("forks_count", 0) or 0
            
            # Framework detection from repo name/description
            repo_name = (repo.get("name", "") or "").lower()
            description = (repo.get("description", "") or "").lower()
            text = f"{repo_name} {description}"
            
            # Common frameworks
            framework_patterns = {
                "react", "vue", "angular", "svelte", "next.js", "nuxt",
                "django", "flask", "fastapi", "express", "koa", "spring",
                "flutter", "react-native", "ionic", "xamarin",
                "tensorflow", "pytorch", "scikit-learn", "keras",
                "tailwind", "bootstrap", "material-ui", "chakra"
            }
            
            for framework in framework_patterns:
                if framework in text:
                    framework_keywords.add(framework)
        
        # Calculate commit consistency and rate (repos with recent activity)
        now = datetime.utcnow()
        active_repos_30d = 0
        active_repos_90d = 0
        total_commits_estimate = 0
        days_since_last_activity = []
        
        for repo in repos:
            # Use pushed_at for better commit activity tracking
            pushed_at = repo.get("pushed_at") or repo.get("updated_at")
            if pushed_at:
                # Handle datetime objects from PyGithub
                if isinstance(pushed_at, datetime):
                    pushed_at_dt = pushed_at
                elif isinstance(pushed_at, str):
                    try:
                        # Handle ISO format strings
                        if 'T' in pushed_at:
                            pushed_at_dt = datetime.fromisoformat(pushed_at.replace('Z', '+00:00'))
                        else:
                            pushed_at_dt = datetime.strptime(pushed_at, '%Y-%m-%d %H:%M:%S')
                    except Exception as e:
                        logger.debug(f"Could not parse date {pushed_at}: {e}")
                        continue
                else:
                    continue
                
                # Remove timezone for comparison
                if pushed_at_dt.tzinfo:
                    pushed_at_naive = pushed_at_dt.replace(tzinfo=None)
                else:
                    pushed_at_naive = pushed_at_dt
                
                days_ago = (now - pushed_at_naive).days
                days_since_last_activity.append(days_ago)
                
                # Repo active in last 30/90 days
                if days_ago <= 30:
                    active_repos_30d += 1
                if days_ago <= 90:
                    active_repos_90d += 1
                
                # Estimate commits from repo activity and size
                size = repo.get("size", 0)  # KB (from GitHub API)
                stars = repo.get("stars", 0) or repo.get("stargazers_count", 0) or 0
                
                # More active repos likely have more commits
                if days_ago <= 7:
                    activity_multiplier = 3
                elif days_ago <= 30:
                    activity_multiplier = 2
                elif days_ago <= 90:
                    activity_multiplier = 1
                else:
                    activity_multiplier = 0.5
                
                # Rough estimate: size + stars + activity
                commits_est = max(10, min((size // 5) + (stars * 2) + (activity_multiplier * 50), 5000))
                total_commits_estimate += commits_est
        
        commit_consistency = (active_repos_30d / len(repos)) * 100 if repos else 0
        commit_rate = total_commits_estimate / len(repos) if repos else 0
        avg_days_since_activity = sum(days_since_last_activity) / len(days_since_last_activity) if days_since_last_activity else 999
        
        # Most used language
        most_used_language = language_counter.most_common(1)[0][0] if language_counter else None
        
        return {
            "total_repos": len(repos),
            "languages": dict(language_counter.most_common(10)),
            "frameworks": sorted(list(framework_keywords)),
            "total_stars": total_stars,
            "total_forks": total_forks,
            "average_stars_per_repo": round(total_stars / len(repos), 2) if repos else 0,
            "commit_consistency": round(commit_consistency, 2),  # % of repos active in last 30 days
            "commit_rate": round(commit_rate, 2),  # Estimated commits per repo
            "active_repos_30d": active_repos_30d,
            "active_repos_90d": active_repos_90d,
            "avg_days_since_activity": round(avg_days_since_activity, 1),
            "most_active_language": most_used_language,
            "top_languages": [lang for lang, _ in language_counter.most_common(5)]
        }
    
    def fetch_profiles_batch(self, usernames: List[str]) -> Dict[str, Dict]:
        """Fetch multiple GitHub profiles."""
        profiles = {}
        
        for username in usernames:
            if not username:
                continue
            
            try:
                profile_data = self.fetch_user_profile(username)
                if profile_data:
                    profiles[username] = profile_data
                
                # Rate limiting delay
                import time
                time.sleep(0.5)
                
            except Exception as e:
                logger.error(f"Error fetching profile for {username}: {e}")
                continue
        
        return profiles
    
    def extract_interests_from_profile(self, profile_data: Dict) -> List[str]:
        """Extract interests from GitHub profile and READMEs."""
        interests = set()
        
        # Extract from bio
        bio = profile_data.get("profile", {}).get("bio", "")
        if bio:
            interests.update(self._extract_keywords(bio))
        
        # Extract from READMEs
        for readme_data in profile_data.get("readmes", []):
            readme_content = readme_data.get("content", "")
            if readme_content:
                interests.update(self._extract_keywords(readme_content))
        
        # Extract from repo descriptions
        for repo in profile_data.get("repos", []):
            description = repo.get("description", "")
            if description:
                interests.update(self._extract_keywords(description))
        
        return list(interests)
    
    def _extract_keywords(self, text: str) -> Set[str]:
        """Extract interest keywords from text using simple NLP."""
        if not text:
            return set()
        
        text_lower = text.lower()
        keywords = set()
        
        # Technology keywords
        tech_keywords = {
            "machine learning", "ml", "ai", "artificial intelligence", "deep learning",
            "web development", "frontend", "backend", "fullstack", "full stack",
            "mobile development", "android", "ios", "flutter", "react native",
            "data science", "data analysis", "python", "javascript", "typescript",
            "react", "vue", "angular", "next.js", "node.js", "django", "flask",
            "fastapi", "spring", "java", "kotlin", "swift", "go", "rust",
            "healthcare", "health", "medical", "fitness", "wellness",
            "agriculture", "farming", "iot", "blockchain", "cryptocurrency",
            "cybersecurity", "security", "devops", "cloud", "aws", "azure", "gcp",
            "open source", "contributor", "developer", "programming", "coding"
        }
        
        # Check for keywords
        for keyword in tech_keywords:
            if keyword in text_lower:
                keywords.add(keyword)
        
        # Extract framework/library names (common patterns)
        import re
        framework_patterns = [
            r'\b(react|vue|angular|svelte)\b',
            r'\b(django|flask|fastapi|express|koa)\b',
            r'\b(tensorflow|pytorch|scikit-learn|pandas|numpy)\b',
            r'\b(docker|kubernetes|terraform|ansible)\b'
        ]
        
        for pattern in framework_patterns:
            matches = re.findall(pattern, text_lower, re.IGNORECASE)
            keywords.update(matches)
        
        return keywords

# Global instance
github_profile_fetcher = GitHubProfileFetcher()

