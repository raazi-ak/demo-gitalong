#!/usr/bin/env python3
"""
Step-by-step pipeline verification script.
Run this inside the Docker container to verify each step.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db.connection import connect_to_mongo
from app.services.local_git_scanner import local_git_scanner
from app.services.github_profile_fetcher import github_profile_fetcher
from app.services.profile_builder import profile_builder
from app.services.code_parser import CodeParser
from app.services.codebert_embeddings import CodeBERTEmbeddings
from app.db.models import User, Repository, CodeFile, CodeAnalysis, Embedding

def step1_extract_usernames(codebase_path="codebase"):
    """Step 1: Extract GitHub usernames from codebase."""
    print("\n" + "="*60)
    print("STEP 1: Extracting GitHub Usernames from Codebase")
    print("="*60)
    
    result = local_git_scanner.scan_codebase_directory(codebase_path)
    
    github_usernames = [u for u in result['github_usernames'] if u]
    print(f"\n✓ Found {len(github_usernames)} unique GitHub usernames:")
    for username in sorted(github_usernames):
        print(f"  - {username}")
    
    print(f"\n✓ Found {len(result['users'])} users:")
    for username, info in result['users'].items():
        gh_usernames = list(info.get('github_usernames', []))
        print(f"  - {username}: GitHub usernames = {gh_usernames}")
        print(f"    Repos: {len(info.get('repositories', []))}")
    
    return result

def step2_fetch_profiles(github_usernames):
    """Step 2: Fetch GitHub profiles and READMEs."""
    print("\n" + "="*60)
    print("STEP 2: Fetching GitHub Profiles and READMEs")
    print("="*60)
    
    profiles = github_profile_fetcher.fetch_profiles_batch(list(github_usernames))
    
    print(f"\n✓ Fetched {len(profiles)} GitHub profiles:")
    for username, profile_data in profiles.items():
        profile = profile_data.get('profile', {})
        readmes = profile_data.get('readmes', [])
        interests = profile_data.get('interests', [])
        
        print(f"\n  Username: {username}")
        print(f"    - Name: {profile.get('name', 'N/A')}")
        print(f"    - Bio: {profile.get('bio', 'N/A')[:50]}...")
        print(f"    - Public Repos: {profile.get('public_repos', 0)}")
        print(f"    - READMEs fetched: {len(readmes)}")
        print(f"    - Interests extracted: {len(interests)}")
        if interests:
            print(f"    - Top interests: {', '.join(interests[:5])}")
    
    return profiles

def step3_verify_users():
    """Step 3: Verify users in database."""
    print("\n" + "="*60)
    print("STEP 3: Verifying Users in Database")
    print("="*60)
    
    users = User.objects()
    print(f"\n✓ Found {users.count()} users in database:")
    
    for user in users:
        print(f"\n  User: {user.username}")
        print(f"    - GitHub username: {user.github_username or 'N/A'}")
        print(f"    - GitHub ID: {user.github_id or 'N/A'}")
        print(f"    - Bio: {(user.bio or 'N/A')[:50]}...")
        print(f"    - Skills: {len(user.skills or [])} skills")
        if user.skills:
            print(f"    - Top skills: {', '.join((user.skills or [])[:5])}")
    
    return users

def step4_verify_code_parsing():
    """Step 4: Verify code parsing."""
    print("\n" + "="*60)
    print("STEP 4: Verifying Code Parsing")
    print("="*60)
    
    code_files = CodeFile.objects()
    analyses = CodeAnalysis.objects()
    
    print(f"\n✓ Code files: {code_files.count()}")
    print(f"✓ Code analyses: {analyses.count()}")
    
    # Count by language
    from collections import Counter
    languages = Counter([f.language for f in code_files if f.language])
    print(f"\n  Files by language:")
    for lang, count in languages.most_common(10):
        print(f"    - {lang}: {count}")
    
    return code_files.count(), analyses.count()

def step5_verify_embeddings():
    """Step 5: Verify embeddings."""
    print("\n" + "="*60)
    print("STEP 5: Verifying Embeddings")
    print("="*60)
    
    user_embeddings = Embedding.objects(entity_type="user")
    repo_embeddings = Embedding.objects(entity_type="repository")
    code_embeddings = Embedding.objects(entity_type="code_file")
    
    print(f"\n✓ User embeddings: {user_embeddings.count()}")
    print(f"✓ Repository embeddings: {repo_embeddings.count()}")
    print(f"✓ Code file embeddings: {code_embeddings.count()}")
    
    return user_embeddings.count(), repo_embeddings.count(), code_embeddings.count()

def main():
    connect_to_mongo()
    
    print("\n" + "="*60)
    print("GITALONG PIPELINE VERIFICATION")
    print("="*60)
    
    # Step 1
    scan_result = step1_extract_usernames("codebase")
    
    # Step 2
    if scan_result['github_usernames']:
        profiles = step2_fetch_profiles(scan_result['github_usernames'])
    else:
        print("\n⚠ No GitHub usernames found, skipping profile fetch")
        profiles = {}
    
    # Step 3
    users = step3_verify_users()
    
    # Step 4
    files_count, analyses_count = step4_verify_code_parsing()
    
    # Step 5
    user_emb, repo_emb, code_emb = step5_verify_embeddings()
    
    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    print(f"✓ GitHub usernames extracted: {len(scan_result['github_usernames'])}")
    print(f"✓ GitHub profiles fetched: {len(profiles)}")
    print(f"✓ Users in database: {users.count()}")
    print(f"✓ Code files: {files_count}")
    print(f"✓ Code analyses: {analyses_count}")
    print(f"✓ User embeddings: {user_emb}")
    print(f"✓ Repository embeddings: {repo_emb}")
    print(f"✓ Code embeddings: {code_emb}")
    print("\n" + "="*60)

if __name__ == "__main__":
    main()

