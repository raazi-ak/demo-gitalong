"""
Script to create dummy data for testing recommendations.
Creates:
- Contribution records (user-repo links)
- Commit records (collaborations)
- Ensures embeddings exist for recommendations
"""
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.db.connection import init_db
from app.db.models import User, Repository, Contribution, Commit, Embedding
from app.services.embeddings import embedding_service
from app.services.profile_builder import profile_builder
from bson import ObjectId
from datetime import datetime, timedelta
import random

def create_dummy_data():
    """Create dummy contributions and commits for testing recommendations."""
    init_db()
    
    # Get all users
    users = list(User.objects())
    if len(users) < 2:
        print("Need at least 2 users. Please run Step 1 and Step 2 first.")
        return
    
    print(f"Found {len(users)} users")
    
    # Create some dummy repositories if they don't exist
    repos = []
    repo_names = [
        "web-app", "mobile-app", "ml-project", "api-server", 
        "data-pipeline", "frontend-ui", "backend-service", "ai-model"
    ]
    
    for i, repo_name in enumerate(repo_names):
        # Assign repos to different users
        owner = users[i % len(users)]
        full_name = f"{owner.username}/{repo_name}"
        
        repo = Repository.objects(full_name=full_name).first()
        if not repo:
            repo = Repository(
                full_name=full_name,
                name=repo_name,
                description=f"A {repo_name} project",
                language=["Python", "JavaScript", "TypeScript"][i % 3],
                stars=random.randint(0, 50),
                forks=random.randint(0, 10),
                tags=[repo_name.split('-')[0], "project"]
            )
            repo.save()
            print(f"Created repository: {full_name}")
        
        repos.append(repo)
    
    print(f"Working with {len(repos)} repositories")
    
    # Create Contribution records (user-repo links)
    contributions_created = 0
    for user in users:
        # Each user contributes to 2-4 repos
        num_repos = random.randint(2, min(4, len(repos)))
        user_repos = random.sample(repos, num_repos)
        
        for repo in user_repos:
            # Check if contribution exists
            contrib = Contribution.objects(
                user_id=user.id,
                repo_id=repo.id
            ).first()
            
            if not contrib:
                commits_count = random.randint(5, 50)
                contrib = Contribution(
                    user_id=user.id,
                    repo_id=repo.id,
                    commits=commits_count,
                    role=random.choice(['owner', 'contributor', 'maintainer']),
                    last_active=datetime.utcnow() - timedelta(days=random.randint(0, 30))
                )
                contrib.save()
                contributions_created += 1
                
                # Create some dummy commits
                for _ in range(min(commits_count, 10)):  # Limit to 10 commits per user-repo
                    commit = Commit(
                        repo_id=repo.id,
                        user_id=user.id,
                        sha=f"{random.randint(100000, 999999):x}" * 7,  # Dummy SHA
                        message=f"Update {repo.name}",
                        author_name=user.username,
                        author_email=f"{user.username}@example.com",
                        author_login=user.github_username,
                        date=datetime.utcnow() - timedelta(days=random.randint(0, 60)),
                        additions=random.randint(10, 100),
                        deletions=random.randint(0, 50)
                    )
                    commit.save()
    
    print(f"Created {contributions_created} contribution records")
    
    # Ensure all users have profile embeddings
    print("\nEnsuring profile embeddings exist...")
    for user in users:
        try:
            embedding = profile_builder.get_or_create_profile_embedding(str(user.id))
            print(f"  ✓ {user.username}: Profile embedding ready")
        except Exception as e:
            print(f"  ✗ {user.username}: Error - {e}")
    
    # Ensure all repos have embeddings
    print("\nEnsuring repository embeddings exist...")
    for repo in repos:
        try:
            embedding = embedding_service.get_or_create_repo_embedding(repo)
            print(f"  ✓ {repo.full_name}: Repository embedding ready")
        except Exception as e:
            print(f"  ✗ {repo.full_name}: Error - {e}")
    
    print("\n✅ Dummy data created successfully!")
    print(f"   - {len(users)} users")
    print(f"   - {len(repos)} repositories")
    print(f"   - {contributions_created} contributions")
    print(f"   - All embeddings ready for recommendations")

if __name__ == "__main__":
    create_dummy_data()

