from fastapi import APIRouter, HTTPException
from typing import List, Optional
from pydantic import BaseModel
import logging
from app.services.local_file_ingestion import local_file_ingestion
from app.services.simple_code_analyzer import simple_code_analyzer
from app.services.profile_builder import profile_builder
from app.services.embeddings import embedding_service
from app.services.code_parser import CodeParser
from app.services.codebert_embeddings import CodeBERTEmbeddings
from app.services.github_profile_fetcher import github_profile_fetcher
from app.services.local_git_scanner import local_git_scanner
from app.db.models import Repository, CodeFile, User, Contribution, Commit

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/ingestion/step1-extract-usernames")
def step1_extract_usernames(codebase_path: str = "codebase"):
    """Step 1: Extract GitHub usernames from codebase."""
    try:
        result = local_git_scanner.scan_codebase_directory(codebase_path)
        
        github_usernames = [u for u in result['github_usernames'] if u]
        
        return {
            "step": 1,
            "message": "GitHub usernames extracted",
            "github_usernames": sorted(github_usernames),
            "total_usernames": len(github_usernames),
            "users_found": {
                username: {
                    "primary_github_username": info.get('primary_github_username'),
                    "github_usernames": list(info.get('github_usernames', [])),
                    "repos_count": len(info.get('repositories', []))
                }
                for username, info in result['users'].items()
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/ingestion/test-single-profile/{username}")
def test_single_profile(username: str):
    """Test fetching a single profile to check performance."""
    import time
    start_time = time.time()
    
    try:
        logger.info(f"Starting to fetch profile for: {username}")
        
        # Step 1: Fetch user profile
        step1_start = time.time()
        profile_data = github_profile_fetcher.fetch_user_profile(username)
        step1_time = time.time() - step1_start
        
        if not profile_data:
            return {
                "error": "Failed to fetch profile",
                "username": username
            }
        
        p = profile_data.get('profile', {})
        readmes = profile_data.get('readmes', [])
        interests = profile_data.get('interests', [])
        analysis = profile_data.get('analysis', {})
        
        total_time = time.time() - start_time
        
        return {
            "username": username,
            "profile": {
                "login": p.get('login'),
                "name": p.get('name'),
                "bio": p.get('bio'),
                "public_repos": p.get('public_repos') or analysis.get('total_repos', 0),
                "avatar_url": p.get('avatar_url')
            },
            "readmes": {
                "count": len(readmes),
                "repos": [r.get('repo') for r in readmes[:5]]
            },
            "interests": {
                "count": len(interests),
                "top_10": interests[:10]
            },
            "analysis": {
                "total_repos": analysis.get('total_repos', 0),
                "top_languages": analysis.get('top_languages', []),
                "frameworks": analysis.get('frameworks', []),
                "total_stars": analysis.get('total_stars', 0),
                "total_forks": analysis.get('total_forks', 0),
                "average_stars_per_repo": analysis.get('average_stars_per_repo', 0),
                "commit_consistency": analysis.get('commit_consistency', 0.0),
                "commit_rate": analysis.get('commit_rate', 0.0),
                "active_repos_30d": analysis.get('active_repos_30d', 0),
                "active_repos_90d": analysis.get('active_repos_90d', 0),
                "avg_days_since_activity": analysis.get('avg_days_since_activity', 999.0),
                "most_active_language": analysis.get('most_active_language')
            },
            "timing": {
                "profile_fetch_seconds": round(step1_time, 2),
                "total_seconds": round(total_time, 2)
            }
        }
    except Exception as e:
        logger.error(f"Error fetching profile: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/ingestion/step2-fetch-profiles")
def step2_fetch_profiles():
    """Step 2: Fetch GitHub profiles for all users, store in DB and save JSON backups."""
    import time
    import json
    from pathlib import Path
    from datetime import datetime
    
    start_time = time.time()
    
    try:
        # First get usernames from codebase
        scan_result = local_git_scanner.scan_codebase_directory("codebase")
        github_usernames = [u for u in scan_result['github_usernames'] if u]
        
        if not github_usernames:
            return {
                "step": 2,
                "message": "No GitHub usernames found",
                "profiles_fetched": 0
            }
        
        logger.info(f"Fetching {len(github_usernames)} profiles...")
        
        # Create backup directory (in codebase folder)
        backup_dir = Path("/app/codebase")
        backup_dir.mkdir(parents=True, exist_ok=True)
        
        # Fetch profiles one by one to see progress
        profiles = {}
        profile_details = []
        users_updated = 0
        
        for idx, username in enumerate(github_usernames, 1):
            try:
                logger.info(f"Fetching profile {idx}/{len(github_usernames)}: {username}")
                profile_start = time.time()
                profile_data = github_profile_fetcher.fetch_user_profile(username)
                profile_time = time.time() - profile_start
                
                if profile_data:
                    profiles[username] = profile_data
                    p = profile_data.get('profile', {})
                    readmes = profile_data.get('readmes', [])
                    interests = profile_data.get('interests', [])
                    analysis = profile_data.get('analysis', {})
                    
                    # Save to JSON file
                    json_file = backup_dir / f"{username}.json"
                    with open(json_file, 'w', encoding='utf-8') as f:
                        json.dump({
                            "username": username,
                            "fetched_at": datetime.utcnow().isoformat(),
                            "profile_data": profile_data
                        }, f, indent=2, default=str)
                    logger.info(f"Saved profile backup: {json_file}")
                    
                    # Store in database
                    try:
                        user = User.objects(github_username=username).first()
                        if not user:
                            # Try to find by username from mapping
                            scan_users = scan_result.get('users', {})
                            local_username = None
                            for local_user, info in scan_users.items():
                                if info.get('primary_github_username') == username:
                                    local_username = local_user
                                    break
                            
                            if local_username:
                                user = User.objects(username=local_username).first()
                        
                        if user:
                            # Update user with profile data
                            user.github_username = username
                            user.github_id = p.get('id')
                            user.avatar_url = p.get('avatar_url', '')
                            user.public_repos_count = p.get('public_repos', 0) or analysis.get('total_repos', 0)
                            if p.get('bio'):
                                user.bio = p.get('bio')
                            
                            # Store interests
                            if interests:
                                user.interests = interests[:20]
                                existing_skills = set(user.skills or [])
                                existing_skills.update(interests[:15])
                                user.skills = list(existing_skills)
                            
                            # Store analysis data
                            if analysis:
                                user.languages = analysis.get('languages', {})
                                user.top_languages = analysis.get('top_languages', [])
                                user.frameworks = analysis.get('frameworks', [])
                                user.total_stars = analysis.get('total_stars', 0)
                                user.total_forks = analysis.get('total_forks', 0)
                                user.commit_consistency = analysis.get('commit_consistency', 0.0)
                                user.commit_rate = analysis.get('commit_rate', 0.0)
                                user.active_repos_30d = analysis.get('active_repos_30d', 0)
                                user.active_repos_90d = analysis.get('active_repos_90d', 0)
                                user.avg_days_since_activity = analysis.get('avg_days_since_activity', 999.0)
                                user.most_active_language = analysis.get('most_active_language', '')
                                
                                # Update skills with languages and frameworks
                                existing_skills = set(user.skills or [])
                                existing_skills.update(analysis.get('top_languages', []))
                                existing_skills.update(analysis.get('frameworks', []))
                                user.skills = list(existing_skills)
                            
                            user.updated_at = datetime.utcnow()
                            user.save()
                            users_updated += 1
                            logger.info(f"Updated user in DB: {username}")
                    except Exception as db_error:
                        logger.warning(f"Could not update user in DB for {username}: {db_error}")
                    
                    profile_details.append({
                        "github_username": username,
                        "name": p.get('name'),
                        "bio": (p.get('bio') or '')[:100],
                        "public_repos": p.get('public_repos') or analysis.get('total_repos', 0),
                        "readmes_count": len(readmes),
                        "interests_count": len(interests),
                        "top_interests": interests[:5],
                        "top_languages": analysis.get('top_languages', [])[:5],
                        "frameworks": analysis.get('frameworks', [])[:5],
                        "total_stars": analysis.get('total_stars', 0),
                        "commit_consistency": analysis.get('commit_consistency', 0.0),
                        "commit_rate": analysis.get('commit_rate', 0.0),
                        "active_repos_30d": analysis.get('active_repos_30d', 0),
                        "most_active_language": analysis.get('most_active_language'),
                        "fetch_time_seconds": round(profile_time, 2),
                        "saved_to_db": True
                    })
            except Exception as e:
                logger.error(f"Error fetching profile for {username}: {e}")
                continue
        
        # Save combined backup
        combined_backup = backup_dir / "all_profiles.json"
        with open(combined_backup, 'w', encoding='utf-8') as f:
            json.dump({
                "fetched_at": datetime.utcnow().isoformat(),
                "total_profiles": len(profiles),
                "profiles": profiles
            }, f, indent=2, default=str)
        logger.info(f"Saved combined backup: {combined_backup}")
        
        total_time = time.time() - start_time
        
        return {
            "step": 2,
            "message": "GitHub profiles fetched and stored",
            "total_usernames": len(github_usernames),
            "profiles_fetched": len(profiles),
            "users_updated_in_db": users_updated,
            "backup_location": str(backup_dir),
            "total_time_seconds": round(total_time, 2),
            "profiles": profile_details
        }
    except Exception as e:
        logger.error(f"Error in step2: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/ingestion/load-profiles-from-backup")
def load_profiles_from_backup():
    """Load GitHub profiles from JSON backup files into database."""
    import json
    from pathlib import Path
    from datetime import datetime
    
    try:
        backup_dir = Path("/app/codebase")
        if not backup_dir.exists():
            return {
                "error": "Backup directory not found",
                "path": str(backup_dir)
            }
        
        # Load all individual profile files
        profile_files = list(backup_dir.glob("*.json"))
        profile_files = [f for f in profile_files if f.name != "all_profiles.json"]
        
        if not profile_files:
            return {
                "message": "No profile backup files found",
                "backup_dir": str(backup_dir)
            }
        
        users_updated = 0
        errors = []
        
        for json_file in profile_files:
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    backup_data = json.load(f)
                
                username = backup_data.get('username')
                profile_data = backup_data.get('profile_data', {})
                
                if not username or not profile_data:
                    continue
                
                p = profile_data.get('profile', {})
                interests = profile_data.get('interests', [])
                analysis = profile_data.get('analysis', {})
                
                # Find or create user
                user = User.objects(github_username=username).first()
                if not user:
                    # Try to find by local username
                    scan_result = local_git_scanner.scan_codebase_directory("codebase")
                    scan_users = scan_result.get('users', {})
                    local_username = None
                    for local_user, info in scan_users.items():
                        if info.get('primary_github_username') == username:
                            local_username = local_user
                            break
                    
                    if local_username:
                        user = User.objects(username=local_username).first()
                
                # Create user if doesn't exist
                if not user:
                    local_username = local_username or username  # Fallback to GitHub username
                    user = User(
                        username=local_username,
                        email=f"{local_username}@local.local",
                        password_hash="",  # Will be set on registration
                        github_username=username
                    )
                    logger.info(f"Creating new user: {local_username} (GitHub: {username})")
                
                if user:
                    # Update user with profile data
                    user.github_username = username
                    user.github_id = p.get('id')
                    user.avatar_url = p.get('avatar_url', '')
                    user.public_repos_count = p.get('public_repos', 0) or analysis.get('total_repos', 0)
                    if p.get('bio'):
                        user.bio = p.get('bio')
                    
                    # Store interests
                    if interests:
                        user.interests = interests[:20]
                        existing_skills = set(user.skills or [])
                        existing_skills.update(interests[:15])
                        user.skills = list(existing_skills)
                    
                    # Store analysis data
                    if analysis:
                        user.languages = analysis.get('languages', {})
                        user.top_languages = analysis.get('top_languages', [])
                        user.frameworks = analysis.get('frameworks', [])
                        user.total_stars = analysis.get('total_stars', 0)
                        user.total_forks = analysis.get('total_forks', 0)
                        user.commit_consistency = analysis.get('commit_consistency', 0.0)
                        user.commit_rate = analysis.get('commit_rate', 0.0)
                        user.active_repos_30d = analysis.get('active_repos_30d', 0)
                        user.active_repos_90d = analysis.get('active_repos_90d', 0)
                        user.avg_days_since_activity = analysis.get('avg_days_since_activity', 999.0)
                        user.most_active_language = analysis.get('most_active_language', '')
                        
                        # Update skills
                        existing_skills = set(user.skills or [])
                        existing_skills.update(analysis.get('top_languages', []))
                        existing_skills.update(analysis.get('frameworks', []))
                        user.skills = list(existing_skills)
                    
                    user.updated_at = datetime.utcnow()
                    user.save()
                    users_updated += 1
                    
            except Exception as e:
                errors.append(f"{json_file.name}: {str(e)}")
                logger.error(f"Error loading profile from {json_file}: {e}")
                continue
        
        return {
            "message": "Profiles loaded from backup",
            "files_processed": len(profile_files),
            "users_updated": users_updated,
            "errors": errors if errors else None
        }
    except Exception as e:
        logger.error(f"Error loading profiles from backup: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/ingestion/step3-ingest-codebase")
def step3_ingest_codebase(codebase_path: str = "codebase", 
                         skip_github_fetch: bool = True,
                         skip_collaborators: bool = True, 
                         skip_code_files: bool = True):
    """Step 3: Ingest codebase repositories (fast mode - skips slow operations).
    
    Args:
        skip_github_fetch: Use existing user data, don't fetch GitHub profiles again
        skip_collaborators: Don't extract collaborators from git commits
        skip_code_files: Don't ingest code files
    """
    try:
        result = local_file_ingestion.ingest_codebase(
            codebase_path,
            skip_github_fetch=skip_github_fetch,
            skip_collaborators=skip_collaborators,
            skip_code_files=skip_code_files
        )
        return {
            "step": 3,
            "message": "Codebase ingested (fast mode)",
            "users_created": result["users_created"],
            "repositories_created": result["repositories_created"],
            "github_profiles_fetched": result["github_profiles_fetched"],
            "skipped_github_fetch": skip_github_fetch,
            "skipped_collaborators": skip_collaborators,
            "skipped_code_files": skip_code_files
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/ingestion/step4-generate-profiles")
def step4_generate_profiles():
    """Step 4: Generate user profiles with interests and skills."""
    try:
        users = User.objects()
        profiles_generated = 0
        profile_details = []
        
        for user in users:
            try:
                # Fetch GitHub profile if we have username
                profile_data = None
                if user.github_username:
                    try:
                        profile_data = github_profile_fetcher.fetch_user_profile(user.github_username)
                    except Exception as e:
                        logger.warning(f"Could not fetch GitHub profile: {e}")
                
                profile_info = profile_builder.build_user_profile(str(user.id), profile_data)
                profiles_generated += 1
                
                profile_details.append({
                    "username": user.username,
                    "github_username": user.github_username,
                    "languages": profile_info.get("languages", []),
                    "expertise_areas": profile_info.get("expertise_areas", []),
                    "interests": profile_info.get("interests", [])[:10],
                    "skills_count": len(user.skills or [])
                })
            except Exception as e:
                logger.warning(f"Error building profile for user {user.id}: {e}")
        
        return {
            "step": 4,
            "message": "Profiles generated",
            "profiles_generated": profiles_generated,
            "total_users": users.count(),
            "profiles": profile_details
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/ingestion/step5-parse-code")
def step5_parse_code():
    """Step 5: Parse code files using AST."""
    try:
        code_parser = CodeParser()
        code_files = CodeFile.objects()
        parsed_count = 0
        total = code_files.count()
        parse_details = []
        
        for idx, code_file in enumerate(code_files, 1):
            try:
                analysis = code_parser.parse_file(code_file)
                if analysis:
                    parsed_count += 1
                    if parsed_count <= 5:  # Show first 5
                        parse_details.append({
                            "file": code_file.path,
                            "language": code_file.language,
                            "functions": len(analysis.functions),
                            "classes": len(analysis.classes),
                            "complexity": analysis.complexity
                        })
            except Exception as e:
                logger.warning(f"Error parsing file {code_file.path}: {e}")
        
        return {
            "step": 5,
            "message": "Code parsing completed",
            "parsed_files": parsed_count,
            "total_files": total,
            "sample_parsed": parse_details
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/ingestion/step6-generate-code-embeddings")
def step6_generate_code_embeddings():
    """Step 6: Generate CodeBERT embeddings for code files."""
    try:
        codebert = CodeBERTEmbeddings()
        code_files = CodeFile.objects()
        embedded_count = 0
        total = code_files.count()
        
        for idx, code_file in enumerate(code_files, 1):
            try:
                if code_file.content:
                    embedding = codebert.embed_code_file(code_file)
                    if embedding:
                        embedded_count += 1
                if idx % 100 == 0:
                    logger.info(f"Embedded {idx}/{total} files...")
            except Exception as e:
                logger.warning(f"Error embedding file {code_file.path}: {e}")
        
        return {
            "step": 6,
            "message": "Code embeddings generated",
            "embedded_files": embedded_count,
            "total_files": total
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/ingestion/create-dummy-data")
def create_dummy_data():
    """Create dummy relationships (contributions/commits) between existing users and repos."""
    from datetime import datetime, timedelta
    import random
    
    try:
        # Delete old dummy repositories (ones that don't match codebase structure)
        all_repos = list(Repository.objects())
        dummy_repos_deleted = 0
        for repo in all_repos:
            # Check if it's a dummy repo (has generic names like web-app, mobile-app, etc.)
            dummy_names = ["web-app", "mobile-app", "ml-project", "api-server", 
                          "data-pipeline", "frontend-ui", "backend-service", "ai-model",
                          "typescript-app", "flutter-app", "android-app", "ios-app",
                          "go-service", "react-app", "node-api"]
            if any(dummy_name in repo.name for dummy_name in dummy_names):
                # Delete contributions and commits for this repo
                Contribution.objects(repo_id=repo.id).delete()
                Commit.objects(repo_id=repo.id).delete()
                repo.delete()
                dummy_repos_deleted += 1
        
        # Get all users
        users = list(User.objects())
        if len(users) < 2:
            return {
                "error": "Need at least 2 users. Please run Step 1 and Step 2 first.",
                "users_found": len(users),
                "dummy_repos_deleted": dummy_repos_deleted
            }
        
        # Get existing repositories from codebase (ingested in Step 3)
        repos = list(Repository.objects())
        
        if len(repos) == 0:
            return {
                "error": "No repositories found. Please run Step 3 to ingest repositories from codebase first.",
                "repos_found": 0,
                "dummy_repos_deleted": dummy_repos_deleted,
                "message": "Run: POST /api/ingestion/step3-ingest-codebase"
            }
        
        # Create Contribution records - link users to repos based on shared interests/languages
        contributions_created = 0
        commits_created = 0
        
        for user in users:
            user_langs = set(user.top_languages or [])
            user_interests = set(user.interests or [])
            
            # Find repos that match user's interests/languages
            matching_repos = []
            for repo in repos:
                # Check if repo matches user's languages
                repo_lang_match = repo.language in user_langs if repo.language else False
                
                # Check if repo tags match user interests
                repo_tags = set(repo.tags or [])
                interest_match = len(repo_tags & user_interests) > 0
                
                # User owns their own repos
                is_owner = repo.full_name.startswith(f"{user.username}/")
                
                if is_owner or repo_lang_match or interest_match:
                    matching_repos.append(repo)
            
            # Also add some random repos for variety (but fewer)
            if len(matching_repos) < 3:
                other_repos = [r for r in repos if r not in matching_repos]
                matching_repos.extend(random.sample(other_repos, min(2, len(other_repos))))
            
            # Limit to 3-4 repos per user
            user_repos = matching_repos[:random.randint(3, min(4, len(matching_repos)))]
            
            for repo in user_repos:
                contrib = Contribution.objects(
                    user_id=user.id,
                    repo_id=repo.id
                ).first()
                
                if not contrib:
                    # More commits if user owns the repo or it matches their skills
                    is_owner = repo.full_name.startswith(f"{user.username}/")
                    base_commits = random.randint(20, 50) if is_owner else random.randint(5, 25)
                    
                    contrib = Contribution(
                        user_id=user.id,
                        repo_id=repo.id,
                        commits=base_commits,
                        role='owner' if is_owner else random.choice(['contributor', 'maintainer']),
                        last_active=datetime.utcnow() - timedelta(days=random.randint(0, 30))
                    )
                    contrib.save()
                    contributions_created += 1
                    
                    # Create dummy commits (limit to avoid too many)
                    num_commits = min(base_commits, 15)
                    for i in range(num_commits):
                        # Create commit messages based on user interests
                        if user_interests:
                            interest = random.choice(list(user_interests)[:3])
                            commit_msg = f"Add {interest} feature to {repo.name}"
                        else:
                            commit_msg = f"Update {repo.name}"
                        
                        commit = Commit(
                            repo_id=repo.id,
                            user_id=user.id,
                            sha=f"{random.randint(100000, 999999):x}" * 7,
                            message=commit_msg[:200],
                            author_name=user.username,
                            author_email=f"{user.username}@example.com",
                            author_login=user.github_username,
                            date=datetime.utcnow() - timedelta(days=random.randint(0, 60)),
                            additions=random.randint(10, 100),
                            deletions=random.randint(0, 50)
                        )
                        commit.save()
                        commits_created += 1
        
        # Ensure embeddings exist
        from app.services.embeddings import embedding_service
        from app.services.profile_builder import profile_builder
        
        embeddings_created = 0
        for user in users:
            try:
                profile_builder.get_or_create_profile_embedding(str(user.id))
                embeddings_created += 1
            except:
                pass
        
        repo_embeddings_created = 0
        for repo in repos:
            try:
                embedding_service.get_or_create_repo_embedding(repo)
                repo_embeddings_created += 1
            except:
                pass
        
        return {
            "message": "Dummy relationships created",
            "dummy_repos_deleted": dummy_repos_deleted,
            "users": len(users),
            "repositories": len(repos),
            "contributions_created": contributions_created,
            "commits_created": commits_created,
            "user_embeddings": embeddings_created,
            "repo_embeddings": repo_embeddings_created
        }
        
    except Exception as e:
        logger.error(f"Error creating dummy data: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/ingestion/create-manual-relationships")
def create_manual_relationships():
    """Create specific manual relationships:
    - raazi contributed to shahzil's repos
    - shahzil contributed to raazi's repos
    - raazi contributed to diya's repos
    - sreevallabh contributed to raazi's repos
    """
    from datetime import datetime, timedelta
    import random
    
    try:
        # Get users by username
        raazi = User.objects(username="raazifaisal").first()
        shahzil = User.objects(username="shahzil").first()
        diya = User.objects(username="diya").first()
        sreevallabh = User.objects(username="sreevallabh").first()
        
        if not all([raazi, shahzil, diya, sreevallabh]):
            missing = [name for name, user in [("raazi", raazi), ("shahzil", shahzil), 
                                               ("diya", diya), ("sreevallabh", sreevallabh)] if not user]
            raise HTTPException(status_code=404, detail=f"Users not found: {', '.join(missing)}")
        
        # Get repos owned by each user
        shahzil_repos = list(Repository.objects(full_name__startswith=f"{shahzil.username}/"))
        raazi_repos = list(Repository.objects(full_name__startswith=f"{raazi.username}/"))
        diya_repos = list(Repository.objects(full_name__startswith=f"{diya.username}/"))
        
        relationships_created = []
        commits_created = 0
        
        # 1. raazi contributed to shahzil's repos
        if shahzil_repos:
            for repo in shahzil_repos[:2]:  # Limit to 2 repos
                contrib = Contribution.objects(user_id=raazi.id, repo_id=repo.id).first()
                if not contrib:
                    commits_count = random.randint(5, 15)
                    contrib = Contribution(
                        user_id=raazi.id,
                        repo_id=repo.id,
                        commits=commits_count,
                        role="contributor",
                        last_active=datetime.utcnow() - timedelta(days=random.randint(0, 30))
                    )
                    contrib.save()
                    relationships_created.append(f"raazi -> {repo.name}")
                    
                    # Create some commits
                    for i in range(min(commits_count, 10)):
                        commit = Commit(
                            repo_id=repo.id,
                            user_id=raazi.id,
                            sha=f"{random.randint(100000, 999999):x}" * 7,
                            message=f"Contribution to {repo.name}",
                            author_name=raazi.username,
                            author_email=f"{raazi.username}@example.com",
                            author_login=raazi.github_username,
                            date=datetime.utcnow() - timedelta(days=random.randint(0, 60)),
                            additions=random.randint(10, 100),
                            deletions=random.randint(0, 50)
                        )
                        commit.save()
                        commits_created += 1
        
        # 2. shahzil contributed to raazi's repos
        if raazi_repos:
            for repo in raazi_repos[:2]:  # Limit to 2 repos
                contrib = Contribution.objects(user_id=shahzil.id, repo_id=repo.id).first()
                if not contrib:
                    commits_count = random.randint(5, 15)
                    contrib = Contribution(
                        user_id=shahzil.id,
                        repo_id=repo.id,
                        commits=commits_count,
                        role="contributor",
                        last_active=datetime.utcnow() - timedelta(days=random.randint(0, 30))
                    )
                    contrib.save()
                    relationships_created.append(f"shahzil -> {repo.name}")
                    
                    # Create some commits
                    for i in range(min(commits_count, 10)):
                        commit = Commit(
                            repo_id=repo.id,
                            user_id=shahzil.id,
                            sha=f"{random.randint(100000, 999999):x}" * 7,
                            message=f"Contribution to {repo.name}",
                            author_name=shahzil.username,
                            author_email=f"{shahzil.username}@example.com",
                            author_login=shahzil.github_username,
                            date=datetime.utcnow() - timedelta(days=random.randint(0, 60)),
                            additions=random.randint(10, 100),
                            deletions=random.randint(0, 50)
                        )
                        commit.save()
                        commits_created += 1
        
        # 3. raazi contributed to diya's repos
        if diya_repos:
            for repo in diya_repos[:2]:  # Limit to 2 repos
                contrib = Contribution.objects(user_id=raazi.id, repo_id=repo.id).first()
                if not contrib:
                    commits_count = random.randint(5, 15)
                    contrib = Contribution(
                        user_id=raazi.id,
                        repo_id=repo.id,
                        commits=commits_count,
                        role="contributor",
                        last_active=datetime.utcnow() - timedelta(days=random.randint(0, 30))
                    )
                    contrib.save()
                    relationships_created.append(f"raazi -> {repo.name} (diya's repo)")
                    
                    # Create some commits
                    for i in range(min(commits_count, 10)):
                        commit = Commit(
                            repo_id=repo.id,
                            user_id=raazi.id,
                            sha=f"{random.randint(100000, 999999):x}" * 7,
                            message=f"Contribution to {repo.name}",
                            author_name=raazi.username,
                            author_email=f"{raazi.username}@example.com",
                            author_login=raazi.github_username,
                            date=datetime.utcnow() - timedelta(days=random.randint(0, 60)),
                            additions=random.randint(10, 100),
                            deletions=random.randint(0, 50)
                        )
                        commit.save()
                        commits_created += 1
        
        # 4. sreevallabh contributed to raazi's repos
        if raazi_repos:
            for repo in raazi_repos[:2]:  # Limit to 2 repos (different from shahzil's)
                contrib = Contribution.objects(user_id=sreevallabh.id, repo_id=repo.id).first()
                if not contrib:
                    commits_count = random.randint(5, 15)
                    contrib = Contribution(
                        user_id=sreevallabh.id,
                        repo_id=repo.id,
                        commits=commits_count,
                        role="contributor",
                        last_active=datetime.utcnow() - timedelta(days=random.randint(0, 30))
                    )
                    contrib.save()
                    relationships_created.append(f"sreevallabh -> {repo.name} (raazi's repo)")
                    
                    # Create some commits
                    for i in range(min(commits_count, 10)):
                        commit = Commit(
                            repo_id=repo.id,
                            user_id=sreevallabh.id,
                            sha=f"{random.randint(100000, 999999):x}" * 7,
                            message=f"Contribution to {repo.name}",
                            author_name=sreevallabh.username,
                            author_email=f"{sreevallabh.username}@example.com",
                            author_login=sreevallabh.github_username,
                            date=datetime.utcnow() - timedelta(days=random.randint(0, 60)),
                            additions=random.randint(10, 100),
                            deletions=random.randint(0, 50)
                        )
                        commit.save()
                        commits_created += 1
        
        return {
            "message": "Manual relationships created",
            "relationships": relationships_created,
            "contributions_created": len(relationships_created),
            "commits_created": commits_created
        }
    except Exception as e:
        logger.error(f"Error creating manual relationships: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/ingestion/generate-embeddings")
def generate_embeddings(skip_code_embeddings: bool = True):
    """Generate embeddings for users and repos (skip code embeddings).
    
    User embeddings use: GitHub data (interests, languages, frameworks, bio, skills)
    Repo embeddings use: repo data (name, description, tags)
    Relationships are used in recommendations, not in embeddings.
    """
    from app.services.embeddings import embedding_service
    
    try:
        users_embedded = 0
        repos_embedded = 0
        
        # Generate user embeddings (based on GitHub profile data)
        users = User.objects()
        for user in users:
            try:
                embedding_service.get_or_create_user_embedding(user)
                users_embedded += 1
            except Exception as e:
                logger.warning(f"Error embedding user {user.username}: {e}")
        
        # Generate repo embeddings (based on repo data)
        repos = Repository.objects()
        for repo in repos:
            try:
                embedding_service.get_or_create_repo_embedding(repo)
                repos_embedded += 1
            except Exception as e:
                logger.warning(f"Error embedding repo {repo.name}: {e}")
        
        return {
            "message": "Embeddings generated (profile and repo only)",
            "users_embedded": users_embedded,
            "repos_embedded": repos_embedded,
            "code_embeddings_skipped": skip_code_embeddings,
            "note": "User embeddings use: interests, top_languages, frameworks, bio, skills from GitHub. Repo embeddings use: name, description, tags. Relationships are used in recommendations."
        }
    except Exception as e:
        logger.error(f"Error generating embeddings: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/ingestion/train-collaborative-filtering")
def train_collaborative_filtering():
    """Train collaborative filtering model on existing contribution relationships.
    
    This uses the Contribution data (user-repo relationships) to train a matrix
    factorization model (SVD) for recommendations.
    """
    from app.services.collaborative_filtering import collaborative_filtering
    
    try:
        # Count contributions
        contrib_count = Contribution.objects().count()
        if contrib_count == 0:
            return {
                "message": "No contributions found. Please create relationships first.",
                "contributions_count": 0,
                "trained": False
            }
        
        # Train the model
        trained = collaborative_filtering.train()
        
        if trained:
            return {
                "message": "Collaborative filtering model trained successfully",
                "contributions_count": contrib_count,
                "trained": True,
                "algorithm": collaborative_filtering.algorithm
            }
        else:
            return {
                "message": "Failed to train collaborative filtering model",
                "contributions_count": contrib_count,
                "trained": False
            }
    except Exception as e:
        logger.error(f"Error training collaborative filtering: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/ingestion/verify-step/{step_number}")
def verify_step(step_number: int):
    """Verify a specific step's results."""
    try:
        if step_number == 1:
            # Verify usernames extracted
            scan_result = local_git_scanner.scan_codebase_directory("codebase")
            github_usernames = [u for u in scan_result['github_usernames'] if u]
            return {
                "step": 1,
                "github_usernames": github_usernames,
                "count": len(github_usernames)
            }
        elif step_number == 2:
            # Verify profiles fetched
            users = User.objects(github_username__ne=None).filter(github_username__ne="")
            profile_details = []
            for user in users:
                profile_details.append({
                    "username": user.username,
                    "github_username": user.github_username,
                    "has_bio": bool(user.bio),
                    "skills_count": len(user.skills or []),
                    "avatar_url": user.avatar_url or "N/A"
                })
            return {
                "step": 2,
                "users_with_github": users.count(),
                "profiles": profile_details
            }
        elif step_number == 3:
            # Verify ingestion
            users = User.objects()
            repos = Repository.objects()
            code_files = CodeFile.objects()
            return {
                "step": 3,
                "users": users.count(),
                "repositories": repos.count(),
                "code_files": code_files.count()
            }
        elif step_number == 4:
            # Verify profiles
            from app.db.models import Embedding
            user_embeddings = Embedding.objects(entity_type="user")
            return {
                "step": 4,
                "user_embeddings": user_embeddings.count(),
                "users": User.objects().count()
            }
        elif step_number == 5:
            # Verify code parsing
            from app.db.models import CodeAnalysis
            analyses = CodeAnalysis.objects()
            return {
                "step": 5,
                "code_analyses": analyses.count(),
                "code_files": CodeFile.objects().count()
            }
        elif step_number == 6:
            # Verify embeddings
            from app.db.models import Embedding
            code_embeddings = Embedding.objects(entity_type="code_file")
            return {
                "step": 6,
                "code_embeddings": code_embeddings.count(),
                "code_files": CodeFile.objects().count()
            }
        else:
            raise HTTPException(status_code=400, detail="Invalid step number")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
