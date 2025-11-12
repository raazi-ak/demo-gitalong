import os
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime
import logging
from bson import ObjectId
from app.db.models import User, Repository, CodeFile, Commit, Contribution
from app.services.local_git_scanner import local_git_scanner
from app.services.github_client import github_client
from app.services.github_profile_fetcher import github_profile_fetcher
from app.services.profile_builder import profile_builder
from app.services.collaborator_extractor import collaborator_extractor
from app.core.logger import logger

class LocalFileIngestion:
    """Service for ingesting local codebase files into MongoDB."""
    
    def __init__(self):
        self.git_scanner = local_git_scanner
        self.github = github_client
    
    def ingest_codebase(self, codebase_path: str, skip_github_fetch: bool = True, 
                       skip_collaborators: bool = True, skip_code_files: bool = True) -> Dict:
        """Ingest entire codebase directory.
        
        Args:
            skip_github_fetch: Skip fetching GitHub profiles (use existing data)
            skip_collaborators: Skip extracting collaborators from git commits
            skip_code_files: Skip ingesting code files
        """
        logger.info(f"Starting codebase ingestion from: {codebase_path}")
        
        # Step 1: Scan git repos and extract GitHub info
        scan_results = self.git_scanner.scan_codebase_directory(codebase_path)
        
        # Step 2: Get existing users (don't fetch GitHub profiles again)
        users_created = {}
        if skip_github_fetch:
            # Just get existing users from database
            for local_username in scan_results["users"].keys():
                user_doc = User.objects(username=local_username).first()
                if user_doc:
                    users_created[local_username] = user_doc
                    logger.info(f"Using existing user: {local_username}")
        else:
            # Fetch GitHub profiles (slow)
            github_usernames = list(scan_results["github_usernames"])
            github_profiles = github_profile_fetcher.fetch_profiles_batch(github_usernames)
            
            # Create/update users with GitHub data
            for local_username, user_info in scan_results["users"].items():
                user_doc = self._create_or_update_user(local_username, user_info, github_profiles)
                if user_doc:
                    users_created[local_username] = user_doc
        
        # Step 3: Create repositories (fast - no GitHub fetch, no collaborators, no code files)
        repos_created = []
        for repo_info in scan_results["repositories"]:
            repo_doc = self._create_repository_from_local_fast(repo_info, users_created, 
                                                               skip_collaborators=skip_collaborators)
            if repo_doc:
                repos_created.append(repo_doc)
                
                # Skip code file ingestion if requested
                if not skip_code_files:
                    files_count = self._ingest_code_files(repo_doc.id, repo_info["path"], max_files=1000)
                    logger.info(f"Ingested {files_count} files for {repo_info['name']}")
        
        return {
            "users_created": len(users_created),
            "repositories_created": len(repos_created),
            "github_profiles_fetched": 0 if skip_github_fetch else len(github_profiles) if 'github_profiles' in locals() else 0,
            "users": users_created,
            "repositories": repos_created
        }
    
    def _create_or_update_user(self, local_username: str, user_info: Dict, github_profiles: Dict) -> Optional[User]:
        """Create or update user with GitHub profile data."""
        try:
            # Find existing user
            user_doc = User.objects(username=local_username).first()
            if not user_doc:
                user_doc = User(
                    username=local_username,
                    email=f"{local_username}@local.local",
                    password_hash="",  # Will be set on registration
                    github_username=local_username
                )
            
            # Get GitHub username - prioritize mapped username
            github_username = None
            if user_info.get("primary_github_username"):
                github_username = user_info["primary_github_username"]
            elif user_info.get("github_usernames"):
                # Use the first one (should be from mapping if available)
                github_username = list(user_info["github_usernames"])[0]
            
            # Fallback to local username
            if not github_username:
                github_username = local_username
            
            # Fetch GitHub profile if we have username
            if github_username:
                # Try to fetch if not already in profiles
                if github_username not in github_profiles:
                    try:
                        profile_data = github_profile_fetcher.fetch_user_profile(github_username)
                        if profile_data:
                            github_profiles[github_username] = profile_data
                    except Exception as e:
                        logger.warning(f"Could not fetch GitHub profile for {github_username}: {e}")
                
                if github_username in github_profiles:
                    profile_data = github_profiles[github_username]
                    profile = profile_data.get("profile", {})
                    analysis = profile_data.get("analysis", {})
                    
                    # Update user with GitHub data
                    user_doc.github_username = github_username
                    user_doc.github_id = profile.get("id")
                    user_doc.avatar_url = profile.get("avatar_url", "")
                    user_doc.public_repos_count = profile.get("public_repos", 0) or analysis.get("total_repos", 0)
                    if profile.get("bio"):
                        user_doc.bio = profile.get("bio")
                    
                    # Store interests
                    interests = profile_data.get("interests", [])
                    if interests:
                        user_doc.interests = interests[:20]  # Top 20 interests
                        # Also add to skills for backward compatibility
                        existing_skills = set(user_doc.skills or [])
                        existing_skills.update(interests[:15])
                        user_doc.skills = list(existing_skills)
                    
                    # Store analysis data
                    if analysis:
                        user_doc.languages = analysis.get("languages", {})
                        user_doc.top_languages = analysis.get("top_languages", [])
                        user_doc.frameworks = analysis.get("frameworks", [])
                        user_doc.total_stars = analysis.get("total_stars", 0)
                        user_doc.total_forks = analysis.get("total_forks", 0)
                        user_doc.commit_consistency = analysis.get("commit_consistency", 0.0)
                        user_doc.commit_rate = analysis.get("commit_rate", 0.0)
                        user_doc.active_repos_30d = analysis.get("active_repos_30d", 0)
                        user_doc.active_repos_90d = analysis.get("active_repos_90d", 0)
                        user_doc.avg_days_since_activity = analysis.get("avg_days_since_activity", 999.0)
                        user_doc.most_active_language = analysis.get("most_active_language", "")
                        
                        # Update skills with top languages and frameworks
                        existing_skills = set(user_doc.skills or [])
                        existing_skills.update(analysis.get("top_languages", []))
                        existing_skills.update(analysis.get("frameworks", []))
                        user_doc.skills = list(existing_skills)
            
            user_doc.updated_at = datetime.utcnow()
            user_doc.save()
            
            logger.info(f"Created/updated user: {local_username} (GitHub: {github_username})")
            return user_doc
            
        except Exception as e:
            logger.error(f"Error creating user {local_username}: {e}")
            return None
    
    def _create_repository_from_local_fast(self, repo_info: Dict, users: Dict, 
                                          skip_collaborators: bool = True) -> Optional[Repository]:
        """Create repository document quickly (skip slow operations)."""
        try:
            owner_username = repo_info.get("owner")
            user_doc = users.get(owner_username)
            
            if not user_doc:
                logger.warning(f"User not found for repo owner: {owner_username}")
                return None
            
            # Check if repo exists
            repo_name = repo_info.get("name")
            full_name = f"{owner_username}/{repo_name}"
            
            existing_repo = Repository.objects(full_name=full_name).first()
            if existing_repo:
                repo_doc = existing_repo
            else:
                repo_doc = Repository(full_name=full_name)
            
            # Update with local info
            repo_doc.name = repo_name
            repo_doc.description = repo_info.get("readme_content", "")[:500] if repo_info.get("readme_content") else ""
            
            # Try to get GitHub repo data if URL exists (quick check, don't fetch if not needed)
            github_url = repo_info.get("github_url")
            if github_url:
                try:
                    github_repo = self.github.get_repository(github_url)
                    if github_repo:
                        repo_doc.language = github_repo.get("language", "")
                        repo_doc.languages = github_repo.get("languages", {})
                        repo_doc.stars = github_repo.get("stars", 0)
                        repo_doc.forks = github_repo.get("forks", 0)
                        repo_doc.github_id = github_repo.get("id")
                        repo_doc.clone_url = github_repo.get("clone_url", "")
                except Exception as e:
                    logger.debug(f"Could not fetch GitHub data for {github_url}: {e}")
            
            # Extract tags from README
            if repo_info.get("readme_content"):
                tags = self._extract_tags_from_readme(repo_info["readme_content"])
                repo_doc.tags = tags
            
            repo_doc.updated_at = datetime.utcnow()
            repo_doc.save()
            
            # Create contribution record
            contribution = Contribution.objects(user_id=user_doc.id, repo_id=repo_doc.id).first()
            if not contribution:
                contribution = Contribution(
                    user_id=user_doc.id,
                    repo_id=repo_doc.id,
                    commits=repo_info.get("total_commits", 0),
                    role="owner"
                )
                contribution.save()
            
            # Skip collaborator extraction if requested
            if not skip_collaborators:
                repo_path = Path(repo_info.get("path", ""))
                if repo_path.exists():
                    try:
                        file_count = sum(1 for _ in repo_path.rglob('*') if _.is_file())
                        if file_count > 10000:
                            logger.info(f"Skipping collaborator extraction for large repo: {full_name}")
                        else:
                            collaborator_data = collaborator_extractor.extract_collaborators_from_repo(
                                repo_path, repo_doc.id
                            )
                            commit_details = collaborator_data.get("commit_details", [])[:500]
                            commits_created = collaborator_extractor.link_commits_to_users(
                                repo_doc.id, commit_details
                            )
                            logger.info(f"Created {commits_created} commit records for {full_name}")
                    except Exception as e:
                        logger.warning(f"Could not extract collaborators: {e}")
            
            logger.info(f"Created repository: {full_name}")
            return repo_doc
            
        except Exception as e:
            logger.error(f"Error creating repository: {e}")
            return None
    
    def _create_repository_from_local(self, repo_info: Dict, users: Dict) -> Optional[Repository]:
        """Create repository document from local repo info."""
        try:
            owner_username = repo_info.get("owner")
            user_doc = users.get(owner_username)
            
            if not user_doc:
                logger.warning(f"User not found for repo owner: {owner_username}")
                return None
            
            # Check if repo exists
            repo_name = repo_info.get("name")
            full_name = f"{owner_username}/{repo_name}"
            
            existing_repo = Repository.objects(full_name=full_name).first()
            if existing_repo:
                repo_doc = existing_repo
            else:
                repo_doc = Repository(full_name=full_name)
            
            # Update with local info
            repo_doc.name = repo_name
            repo_doc.description = repo_info.get("readme_content", "")[:500] if repo_info.get("readme_content") else ""
            
            # Try to get GitHub repo data if URL exists
            github_url = repo_info.get("github_url")
            if github_url:
                try:
                    github_repo = self.github.get_repository(github_url)
                    if github_repo:
                        repo_doc.language = github_repo.get("language", "")
                        repo_doc.languages = github_repo.get("languages", {})
                        repo_doc.stars = github_repo.get("stars", 0)
                        repo_doc.forks = github_repo.get("forks", 0)
                        repo_doc.github_id = github_repo.get("id")
                        repo_doc.clone_url = github_repo.get("clone_url", "")
                except Exception as e:
                    logger.warning(f"Could not fetch GitHub data for {github_url}: {e}")
            
            # Extract tags from README
            if repo_info.get("readme_content"):
                tags = self._extract_tags_from_readme(repo_info["readme_content"])
                repo_doc.tags = tags
            
            repo_doc.updated_at = datetime.utcnow()
            repo_doc.save()
            
            # Create contribution record
            contribution = Contribution.objects(user_id=user_doc.id, repo_id=repo_doc.id).first()
            if not contribution:
                contribution = Contribution(
                    user_id=user_doc.id,
                    repo_id=repo_doc.id,
                    commits=repo_info.get("total_commits", 0),
                    role="owner"
                )
                contribution.save()
            
            # Extract collaborators from git commits (skip if repo is too large)
            repo_path = Path(repo_info.get("path", ""))
            if repo_path.exists():
                try:
                    # Quick check: skip if repo has too many files (likely very large)
                    file_count = sum(1 for _ in repo_path.rglob('*') if _.is_file())
                    if file_count > 10000:  # Skip very large repos
                        logger.info(f"Skipping collaborator extraction for large repo: {full_name} ({file_count} files)")
                    else:
                        logger.info(f"Extracting collaborators from {repo_path}")
                        collaborator_data = collaborator_extractor.extract_collaborators_from_repo(
                            repo_path, repo_doc.id
                        )
                        
                        # Link commits to users (limit to avoid too many DB writes)
                        commit_details = collaborator_data.get("commit_details", [])[:500]  # Limit to 500 commits
                        commits_created = collaborator_extractor.link_commits_to_users(
                            repo_doc.id, commit_details
                        )
                        logger.info(f"Created {commits_created} commit records for {full_name}")
                        
                        # Build collaborator relationships
                        relationships = collaborator_extractor.build_collaborator_relationships(repo_doc.id)
                        logger.info(f"Found {len(relationships.get('collaborators', []))} collaborators for {full_name}")
                    
                except Exception as e:
                    logger.warning(f"Could not extract collaborators from {repo_path}: {e}")
            
            logger.info(f"Created repository: {full_name}")
            return repo_doc
            
        except Exception as e:
            logger.error(f"Error creating repository: {e}")
            return None
    
    def _ingest_code_files(self, repo_id: ObjectId, repo_path: str, max_files: int = 5000) -> int:
        """Ingest code files from local repository."""
        try:
            repo_path_obj = Path(repo_path)
            if not repo_path_obj.exists():
                return 0
            
            ingested_count = 0
            code_extensions = {
                '.py', '.js', '.ts', '.tsx', '.jsx', '.dart', '.kt', '.swift', 
                '.java', '.go', '.rs', '.cpp', '.c', '.cs', '.php', '.rb', 
                '.html', '.css', '.scss', '.json', '.yaml', '.yml'
            }
            
            # Walk directory and find code files
            for root, dirs, files in os.walk(repo_path_obj):
                # Skip common ignore directories
                dirs[:] = [d for d in dirs if d not in {'.git', 'node_modules', 'target', 'build', '__pycache__', '.venv', 'venv'}]
                
                for file in files:
                    if ingested_count >= max_files:
                        break
                    
                    file_path = Path(root) / file
                    if file_path.suffix.lower() in code_extensions:
                        try:
                            # Check if file already exists
                            relative_path = file_path.relative_to(repo_path_obj)
                            existing_file = CodeFile.objects(repo_id=repo_id, path=str(relative_path)).first()
                            if existing_file:
                                continue
                            
                            # Read file content
                            try:
                                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                                    content = f.read()
                            except Exception:
                                continue
                            
                            # Skip very large files
                            if len(content) > 1024 * 1024:  # 1MB limit
                                continue
                            
                            # Detect language
                            language = self._detect_language(file_path.name, file_path.suffix)
                            
                            # Create code file document
                            file_doc = CodeFile(
                                repo_id=repo_id,
                                path=str(relative_path),
                                name=file_path.name,
                                language=language,
                                content=content,
                                size=len(content),
                                lines=content.count('\n') + 1
                            )
                            file_doc.save()
                            ingested_count += 1
                            
                        except Exception as e:
                            logger.warning(f"Error ingesting file {file_path}: {e}")
                            continue
            
            return ingested_count
            
        except Exception as e:
            logger.error(f"Error ingesting code files: {e}")
            return 0
    
    def _detect_language(self, filename: str, extension: str) -> str:
        """Detect programming language from filename and extension."""
        ext_map = {
            '.py': 'Python',
            '.js': 'JavaScript',
            '.ts': 'TypeScript',
            '.tsx': 'TypeScript',
            '.jsx': 'JavaScript',
            '.dart': 'Dart',
            '.kt': 'Kotlin',
            '.swift': 'Swift',
            '.java': 'Java',
            '.go': 'Go',
            '.rs': 'Rust',
            '.cpp': 'C++',
            '.c': 'C',
            '.cs': 'C#',
            '.php': 'PHP',
            '.rb': 'Ruby',
            '.html': 'HTML',
            '.css': 'CSS',
            '.scss': 'SCSS',
            '.json': 'JSON',
            '.yaml': 'YAML',
            '.yml': 'YAML',
        }
        
        return ext_map.get(extension.lower(), 'Unknown')
    
    def _extract_tags_from_readme(self, readme_content: str) -> List[str]:
        """Extract tags/keywords from README content."""
        tags = []
        content_lower = readme_content.lower()
        
        # Common tech tags
        tech_keywords = [
            'react', 'vue', 'angular', 'next.js', 'django', 'flask', 'fastapi',
            'flutter', 'android', 'ios', 'python', 'javascript', 'typescript',
            'machine learning', 'ml', 'ai', 'data science', 'web development',
            'mobile development', 'backend', 'frontend', 'fullstack'
        ]
        
        for keyword in tech_keywords:
            if keyword in content_lower:
                tags.append(keyword.replace(' ', '-'))
        
        return tags[:10]  # Limit to 10 tags

# Global instance
local_file_ingestion = LocalFileIngestion()

