"""
Service to extract collaborators from git repositories and build relationships.
"""
from typing import List, Dict, Set, Optional
import logging
import subprocess
import re
from pathlib import Path
from datetime import datetime
from bson import ObjectId
from app.db.models import User, Repository, Commit, Contribution
from app.services.github_client import github_client

logger = logging.getLogger(__name__)

class CollaboratorExtractor:
    """Extract collaborators from git repositories and build contribution relationships."""
    
    def __init__(self):
        self.github = github_client
    
    def extract_collaborators_from_repo(self, repo_path: Path, repo_id: ObjectId) -> Dict:
        """
        Extract all collaborators from a git repository.
        
        Returns:
            Dict with:
            - unique_authors: Set of (name, email) tuples
            - commits_by_author: Dict mapping author to commit count
            - commit_details: List of commit info
        """
        try:
            # Get all commits (limit to last 1000 commits for performance)
            result = subprocess.run(
                ["git", "log", "--pretty=format:%H|%an|%ae|%ad|%s", "--date=iso", "-n", "1000"],
                cwd=repo_path,
                capture_output=True,
                text=True,
                timeout=15  # Reduced timeout
            )
            
            if result.returncode != 0:
                logger.warning(f"Could not get commits from {repo_path}")
                return {
                    "unique_authors": set(),
                    "commits_by_author": {},
                    "commit_details": []
                }
            
            unique_authors = set()
            commits_by_author = {}
            commit_details = []
            
            for line in result.stdout.strip().split('\n'):
                if not line:
                    continue
                
                parts = line.split('|', 4)
                if len(parts) < 5:
                    continue
                
                sha, name, email, date_str, message = parts
                
                # Normalize email
                email = email.lower().strip()
                name = name.strip()
                
                unique_authors.add((name, email))
                
                # Count commits by author
                author_key = f"{name}|{email}"
                commits_by_author[author_key] = commits_by_author.get(author_key, 0) + 1
                
                # Store commit details
                try:
                    commit_date = datetime.fromisoformat(date_str.replace(' +', '+'))
                except:
                    commit_date = datetime.utcnow()
                
                commit_details.append({
                    "sha": sha,
                    "author_name": name,
                    "author_email": email,
                    "date": commit_date,
                    "message": message[:200]  # Truncate long messages
                })
            
            return {
                "unique_authors": unique_authors,
                "commits_by_author": commits_by_author,
                "commit_details": commit_details
            }
            
        except Exception as e:
            logger.error(f"Error extracting collaborators from {repo_path}: {e}")
            return {
                "unique_authors": set(),
                "commits_by_author": {},
                "commit_details": []
            }
    
    def link_commits_to_users(self, repo_id: ObjectId, commit_details: List[Dict]) -> int:
        """
        Link commits to users in database.
        Creates Commit documents and updates Contribution records.
        """
        try:
            repo = Repository.objects(id=repo_id).first()
            if not repo:
                return 0
            
            commits_created = 0
            
            for commit_info in commit_details:
                # Try to find user by email
                author_email = commit_info.get("author_email", "").lower()
                author_name = commit_info.get("author_name", "")
                
                # Try to find user by email (common pattern: email matches GitHub username)
                user = None
                
                # Method 1: Direct email match
                # (Users might have email in their profile, but we don't store it)
                # So we'll try to match by GitHub username extracted from email
                
                # Method 2: Try to extract GitHub username from email
                github_username = self._extract_github_username_from_email(author_email, author_name)
                
                if github_username:
                    user = User.objects(github_username=github_username).first()
                
                # If no user found, we'll still store the commit but without user_id
                # This allows us to build relationships later
                
                # Check if commit already exists
                existing_commit = Commit.objects(repo_id=repo_id, sha=commit_info["sha"]).first()
                if existing_commit:
                    continue
                
                # Create commit document
                commit_doc = Commit(
                    repo_id=repo_id,
                    sha=commit_info["sha"],
                    message=commit_info.get("message", ""),
                    author_name=author_name,
                    author_email=author_email,
                    author_login=github_username,
                    date=commit_info.get("date", datetime.utcnow()),
                    user_id=user.id if user else None
                )
                commit_doc.save()
                commits_created += 1
                
                # Update or create contribution record
                if user:
                    contribution = Contribution.objects(
                        user_id=user.id,
                        repo_id=repo_id
                    ).first()
                    
                    if contribution:
                        contribution.commits += 1
                        contribution.last_active = commit_info.get("date", datetime.utcnow())
                        contribution.save()
                    else:
                        contribution = Contribution(
                            user_id=user.id,
                            repo_id=repo_id,
                            commits=1,
                            role="contributor",
                            last_active=commit_info.get("date", datetime.utcnow())
                        )
                        contribution.save()
            
            return commits_created
            
        except Exception as e:
            logger.error(f"Error linking commits to users: {e}")
            return 0
    
    def build_collaborator_relationships(self, repo_id: ObjectId) -> Dict:
        """
        Build collaborator relationships for a repository.
        
        Returns:
            Dict with:
            - collaborators: List of user IDs who contributed
            - collaboration_strength: Dict mapping user pairs to collaboration score
        """
        try:
            # Get all commits for this repo
            commits = Commit.objects(repo_id=repo_id)
            
            # Get unique contributors
            contributors = set()
            commits_by_user = {}
            
            for commit in commits:
                if commit.user_id:
                    contributors.add(str(commit.user_id))
                    commits_by_user[str(commit.user_id)] = commits_by_user.get(str(commit.user_id), 0) + 1
            
            # Build collaboration pairs (users who worked on same repo)
            collaboration_pairs = {}
            
            contributor_list = list(contributors)
            for i, user1_id in enumerate(contributor_list):
                for user2_id in contributor_list[i+1:]:
                    # Create pair key (sorted for consistency)
                    pair_key = tuple(sorted([user1_id, user2_id]))
                    collaboration_pairs[pair_key] = collaboration_pairs.get(pair_key, 0) + 1
            
            return {
                "collaborators": list(contributors),
                "collaboration_pairs": collaboration_pairs,
                "commits_by_user": commits_by_user
            }
            
        except Exception as e:
            logger.error(f"Error building collaborator relationships: {e}")
            return {
                "collaborators": [],
                "collaboration_pairs": {},
                "commits_by_user": {}
            }
    
    def get_repo_collaborators(self, repo_id: ObjectId) -> List[Dict]:
        """
        Get all collaborators for a repository with their contribution stats.
        """
        try:
            contributions = Contribution.objects(repo_id=repo_id)
            
            collaborators = []
            for contrib in contributions:
                user = User.objects(id=contrib.user_id).first()
                if user:
                    collaborators.append({
                        "user_id": str(user.id),
                        "username": user.username,
                        "github_username": user.github_username,
                        "commits": contrib.commits,
                        "role": contrib.role,
                        "last_active": contrib.last_active
                    })
            
            # Sort by commits (descending)
            collaborators.sort(key=lambda x: x["commits"], reverse=True)
            return collaborators
            
        except Exception as e:
            logger.error(f"Error getting repo collaborators: {e}")
            return []
    
    def get_user_collaborators(self, user_id: str) -> List[Dict]:
        """
        Get all users who have collaborated with this user (worked on same repos).
        """
        try:
            # Get all repos user contributed to
            user_contribs = Contribution.objects(user_id=ObjectId(user_id))
            user_repo_ids = [str(c.repo_id) for c in user_contribs]
            
            if not user_repo_ids:
                return []
            
            # Find other users who contributed to same repos
            other_contribs = Contribution.objects(
                repo_id__in=[ObjectId(rid) for rid in user_repo_ids],
                user_id__ne=ObjectId(user_id)
            )
            
            # Count collaborations
            collaborator_counts = {}
            for contrib in other_contribs:
                other_user_id = str(contrib.user_id)
                if other_user_id not in collaborator_counts:
                    collaborator_counts[other_user_id] = {
                        "user_id": other_user_id,
                        "shared_repos": 0,
                        "total_commits": 0
                    }
                
                collaborator_counts[other_user_id]["shared_repos"] += 1
                collaborator_counts[other_user_id]["total_commits"] += contrib.commits
            
            # Convert to list and add user info
            collaborators = []
            for other_user_id, stats in collaborator_counts.items():
                user = User.objects(id=ObjectId(other_user_id)).first()
                if user:
                    collaborators.append({
                        "user_id": other_user_id,
                        "username": user.username,
                        "github_username": user.github_username,
                        "shared_repos": stats["shared_repos"],
                        "total_commits": stats["total_commits"],
                        "collaboration_strength": stats["shared_repos"] + (stats["total_commits"] / 10.0)
                    })
            
            # Sort by collaboration strength
            collaborators.sort(key=lambda x: x["collaboration_strength"], reverse=True)
            return collaborators
            
        except Exception as e:
            logger.error(f"Error getting user collaborators: {e}")
            return []
    
    def _extract_github_username_from_email(self, email: str, name: str) -> Optional[str]:
        """Try to extract GitHub username from email or name."""
        # Pattern: username@users.noreply.github.com
        match = re.search(r'^(\d+\+)?([\w\-\.]+)@users\.noreply\.github\.com$', email)
        if match:
            return match.group(2)
        
        # Pattern: username@github.com or similar
        match = re.search(r'^([\w\-\.]+)@.*github', email)
        if match:
            return match.group(1)
        
        # Try to extract from name (less reliable)
        # Remove common prefixes/suffixes
        clean_name = re.sub(r'^(user|admin|developer|author|committer)[\s\-_]?', '', name.lower())
        clean_name = re.sub(r'[\s\-_](user|admin|developer|author|committer)$', '', clean_name)
        
        # If name looks like a username (no spaces, alphanumeric + dashes)
        if re.match(r'^[\w\-\.]+$', clean_name) and len(clean_name) > 2:
            # Check if this matches a GitHub username in our database
            user = User.objects(github_username=clean_name).first()
            if user:
                return clean_name
        
        return None

# Global instance
collaborator_extractor = CollaboratorExtractor()

