import re
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from collections import defaultdict
import logging
from app.db.models import Commit, Contribution, User, Repository

logger = logging.getLogger(__name__)

class CommitAnalyzer:
    """Analyzer for extracting patterns and metrics from commits."""
    
    def analyze_commit(self, commit: Commit) -> Dict:
        """Analyze a single commit and return metrics."""
        try:
            analysis = {
                "commit_size": commit.total_changes,
                "files_changed": len(commit.files_changed),
                "additions": commit.additions,
                "deletions": commit.deletions,
                "net_change": commit.additions - commit.deletions,
                "file_types": self._extract_file_types(commit.files_changed),
                "patterns": self._extract_commit_patterns(commit),
                "is_large": commit.total_changes > 500,
                "is_refactor": self._is_refactor(commit),
                "is_feature": self._is_feature(commit),
                "is_bugfix": self._is_bugfix(commit),
            }
            return analysis
            
        except Exception as e:
            logger.error(f"Error analyzing commit {commit.sha}: {e}")
            return {}
    
    def analyze_user_commits(self, user_id: str, days: int = 90) -> Dict:
        """Analyze all commits for a user in a time period."""
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            commits = Commit.objects(
                user_id=user_id,
                date__gte=cutoff_date
            )
            
            total_commits = commits.count()
            if total_commits == 0:
                return {
                    "total_commits": 0,
                    "total_additions": 0,
                    "total_deletions": 0,
                    "avg_commit_size": 0,
                    "most_active_day": None,
                    "file_types": {},
                    "patterns": []
                }
            
            total_additions = sum(c.additions for c in commits)
            total_deletions = sum(c.deletions for c in commits)
            
            # Analyze commit frequency by day
            commits_by_day = defaultdict(int)
            for commit in commits:
                day = commit.date.strftime("%Y-%m-%d")
                commits_by_day[day] += 1
            
            most_active_day = max(commits_by_day.items(), key=lambda x: x[1])[0] if commits_by_day else None
            
            # Aggregate file types
            file_types = defaultdict(int)
            for commit in commits:
                for file_info in commit.files_changed:
                    file_type = self._get_file_type(file_info.get("filename", ""))
                    file_types[file_type] += 1
            
            # Extract common patterns
            patterns = self._extract_user_patterns(commits)
            
            return {
                "total_commits": total_commits,
                "total_additions": total_additions,
                "total_deletions": total_deletions,
                "avg_commit_size": (total_additions + total_deletions) / total_commits,
                "most_active_day": most_active_day,
                "file_types": dict(file_types),
                "patterns": patterns
            }
            
        except Exception as e:
            logger.error(f"Error analyzing user commits: {e}")
            return {}
    
    def analyze_repository_commits(self, repo_id: str, days: int = 90) -> Dict:
        """Analyze all commits for a repository."""
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            commits = Commit.objects(
                repo_id=repo_id,
                date__gte=cutoff_date
            )
            
            total_commits = commits.count()
            if total_commits == 0:
                return {
                    "total_commits": 0,
                    "unique_contributors": 0,
                    "avg_commit_size": 0,
                    "file_types": {},
                    "patterns": []
                }
            
            # Get unique contributors
            contributors = set()
            for commit in commits:
                if commit.user_id:
                    contributors.add(str(commit.user_id))
            
            total_additions = sum(c.additions for c in commits)
            total_deletions = sum(c.deletions for c in commits)
            
            # Aggregate file types
            file_types = defaultdict(int)
            for commit in commits:
                for file_info in commit.files_changed:
                    file_type = self._get_file_type(file_info.get("filename", ""))
                    file_types[file_type] += 1
            
            # Extract patterns
            patterns = self._extract_repo_patterns(commits)
            
            return {
                "total_commits": total_commits,
                "unique_contributors": len(contributors),
                "total_additions": total_additions,
                "total_deletions": total_deletions,
                "avg_commit_size": (total_additions + total_deletions) / total_commits,
                "file_types": dict(file_types),
                "patterns": patterns
            }
            
        except Exception as e:
            logger.error(f"Error analyzing repository commits: {e}")
            return {}
    
    def find_collaboration_patterns(self, user_id: str) -> List[Dict]:
        """Find users who frequently collaborate with the given user."""
        try:
            user_commits = Commit.objects(user_id=user_id)
            repo_ids = set(c.repo_id for c in user_commits)
            
            # Find other users who contributed to same repos
            collaboration_counts = defaultdict(int)
            for repo_id in repo_ids:
                repo_commits = Commit.objects(repo_id=repo_id, user_id__ne=user_id)
                for commit in repo_commits:
                    if commit.user_id:
                        collaboration_counts[str(commit.user_id)] += 1
            
            # Sort by collaboration frequency
            collaborations = [
                {"user_id": uid, "shared_repos": count}
                for uid, count in sorted(collaboration_counts.items(), key=lambda x: x[1], reverse=True)
            ]
            
            return collaborations[:10]  # Top 10 collaborators
            
        except Exception as e:
            logger.error(f"Error finding collaboration patterns: {e}")
            return []
    
    def _extract_file_types(self, files_changed: List[Dict]) -> Dict[str, int]:
        """Extract file types from changed files."""
        file_types = defaultdict(int)
        for file_info in files_changed:
            file_type = self._get_file_type(file_info.get("filename", ""))
            file_types[file_type] += 1
        return dict(file_types)
    
    def _get_file_type(self, filename: str) -> str:
        """Get file type from filename."""
        if not filename:
            return "unknown"
        
        ext_map = {
            ".py": "Python",
            ".js": "JavaScript",
            ".ts": "TypeScript",
            ".java": "Java",
            ".go": "Go",
            ".md": "Markdown",
            ".json": "JSON",
            ".yaml": "YAML",
            ".yml": "YAML",
            ".txt": "Text",
            ".html": "HTML",
            ".css": "CSS",
            ".sql": "SQL",
        }
        
        filename_lower = filename.lower()
        for ext, file_type in ext_map.items():
            if filename_lower.endswith(ext):
                return file_type
        
        return "Other"
    
    def _extract_commit_patterns(self, commit: Commit) -> List[str]:
        """Extract patterns from commit message and changes."""
        patterns = []
        message_lower = commit.message.lower()
        
        # Message patterns
        if any(word in message_lower for word in ["fix", "bug", "error"]):
            patterns.append("bugfix")
        if any(word in message_lower for word in ["feat", "feature", "add"]):
            patterns.append("feature")
        if any(word in message_lower for word in ["refactor", "clean"]):
            patterns.append("refactor")
        if any(word in message_lower for word in ["test", "spec"]):
            patterns.append("test")
        if any(word in message_lower for word in ["doc", "readme"]):
            patterns.append("documentation")
        
        # Change patterns
        if commit.additions > commit.deletions * 2:
            patterns.append("large_addition")
        if commit.deletions > commit.additions * 2:
            patterns.append("large_deletion")
        
        return patterns
    
    def _extract_user_patterns(self, commits) -> List[str]:
        """Extract common patterns from user's commits."""
        patterns = defaultdict(int)
        for commit in commits:
            commit_patterns = self._extract_commit_patterns(commit)
            for pattern in commit_patterns:
                patterns[pattern] += 1
        
        # Return most common patterns
        return [p for p, _ in sorted(patterns.items(), key=lambda x: x[1], reverse=True)[:5]]
    
    def _extract_repo_patterns(self, commits) -> List[str]:
        """Extract common patterns from repository commits."""
        patterns = defaultdict(int)
        for commit in commits:
            commit_patterns = self._extract_commit_patterns(commit)
            for pattern in commit_patterns:
                patterns[pattern] += 1
        
        return [p for p, _ in sorted(patterns.items(), key=lambda x: x[1], reverse=True)[:5]]
    
    def _is_refactor(self, commit: Commit) -> bool:
        """Check if commit is a refactor."""
        message_lower = commit.message.lower()
        return any(word in message_lower for word in ["refactor", "refactoring", "clean", "cleanup"])
    
    def _is_feature(self, commit: Commit) -> bool:
        """Check if commit is a feature addition."""
        message_lower = commit.message.lower()
        return any(word in message_lower for word in ["feat", "feature", "add", "implement"])
    
    def _is_bugfix(self, commit: Commit) -> bool:
        """Check if commit is a bug fix."""
        message_lower = commit.message.lower()
        return any(word in message_lower for word in ["fix", "bug", "error", "issue"])

# Global instance
commit_analyzer = CommitAnalyzer()

