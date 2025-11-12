from fastapi import APIRouter, HTTPException
from typing import List
from datetime import datetime
from bson import ObjectId
from app.db.schemas import UserCreate, UserResponse, UserUpdate
from app.db.models import User
from app.core.security import hash_password

router = APIRouter()

def user_to_response(user: User) -> UserResponse:
    """Convert User model to UserResponse schema."""
    return UserResponse(
        id=str(user.id),
        username=user.username,
        email=user.email,
        skills=user.skills or [],
        bio=user.bio,
        github_username=user.github_username,
        profile_score=user.profile_score,
        interests=user.interests or [],
        languages=user.languages or {},
        top_languages=user.top_languages or [],
        frameworks=user.frameworks or [],
        total_stars=user.total_stars or 0,
        total_forks=user.total_forks or 0,
        commit_consistency=user.commit_consistency or 0.0,
        commit_rate=user.commit_rate or 0.0,
        active_repos_30d=user.active_repos_30d or 0,
        active_repos_90d=user.active_repos_90d or 0,
        avg_days_since_activity=user.avg_days_since_activity or 999.0,
        most_active_language=user.most_active_language,
        public_repos_count=user.public_repos_count or 0,
        created_at=user.created_at,
        updated_at=user.updated_at
    )

@router.post("/users", response_model=UserResponse)
def create_user(user: UserCreate):
    """Create a new user."""
    try:
        # Check if user already exists
        existing_user = User.objects(
            (User.username == user.username) | (User.email == user.email)
        ).first()
        
        if existing_user:
            raise HTTPException(status_code=400, detail="User with this username or email already exists")
        
        # Hash password
        password_hash = hash_password(user.password)
        
        # Create new user
        db_user = User(
            username=user.username,
            email=user.email,
            password_hash=password_hash,
            skills=user.skills,
            bio=user.bio,
            github_username=user.github_username,
            profile_score=user.profile_score
        )
        
        db_user.save()
        return user_to_response(db_user)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to create user")

@router.get("/users", response_model=List[UserResponse])
def list_users(skip: int = 0, limit: int = 10):
    """List users with pagination."""
    users = User.objects.skip(skip).limit(limit)
    return [user_to_response(user) for user in users]

@router.get("/repositories")
def list_repositories(skip: int = 0, limit: int = 100):
    """Get all repositories."""
    from app.db.models import Repository
    from app.api.recommender import repo_to_response
    
    repos = Repository.objects().skip(skip).limit(limit)
    return [repo_to_response(repo).dict() for repo in repos]

@router.get("/users/{user_id}/repositories")
def get_user_repositories(user_id: str):
    """Get all repositories for a specific user from MongoDB (only owned repos)."""
    from app.db.models import Repository, Contribution
    from app.api.recommender import repo_to_response
    
    try:
        # Get user to find their username
        user = User.objects(id=ObjectId(user_id)).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Get all contributions for this user where they are the owner
        contributions = Contribution.objects(user_id=ObjectId(user_id), role='owner')
        
        # Get repository IDs
        repo_ids = [contrib.repo_id for contrib in contributions]
        
        if not repo_ids:
            return []
        
        # Fetch repositories
        repos = Repository.objects(id__in=repo_ids)
        
        # Filter by username in full_name to ensure they're the owner
        username = user.username
        github_username = user.github_username
        
        # Convert to response format with contribution info
        result = []
        contrib_dict = {str(c.repo_id): c for c in contributions}
        
        for repo in repos:
            # Only include repos where the user is the owner (check full_name)
            full_name = repo.full_name or ""
            if full_name.startswith(f"{username}/") or (github_username and full_name.startswith(f"{github_username}/")):
                repo_data = repo_to_response(repo).dict()
                contrib = contrib_dict.get(str(repo.id))
                if contrib:
                    repo_data['role'] = contrib.role
                    repo_data['commits'] = contrib.commits
                result.append(repo_data)
        
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get user repositories: {str(e)}")

@router.get("/users/{user_id}", response_model=UserResponse)
def get_user(user_id: str):
    """Get user by ID."""
    try:
        user = User.objects(id=ObjectId(user_id)).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user_to_response(user)
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=400, detail="Invalid user ID")

@router.put("/users/{user_id}", response_model=UserResponse)
def update_user(user_id: str, user_update: UserUpdate):
    """Update user information."""
    try:
        user = User.objects(id=ObjectId(user_id)).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Update only provided fields
        update_data = user_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(user, field, value)
        
        user.updated_at = datetime.utcnow()
        user.save()
        return user_to_response(user)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid user ID")

@router.delete("/users/{user_id}")
def delete_user(user_id: str):
    """Delete a user."""
    try:
        user = User.objects(id=ObjectId(user_id)).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        user.delete()
        return {"message": "User deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid user ID")