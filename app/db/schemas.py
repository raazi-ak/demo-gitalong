from pydantic import BaseModel, Field
from typing import List, Optional, Literal
from datetime import datetime
from bson import ObjectId

# User schemas
class UserBase(BaseModel):
    username: str
    email: str
    skills: List[str] = []
    bio: Optional[str] = None
    github_username: Optional[str] = None
    profile_score: float = 0.0
    # GitHub analysis fields
    interests: List[str] = []
    languages: Optional[dict] = None  # Dict of language -> bytes
    top_languages: List[str] = []
    frameworks: List[str] = []
    total_stars: int = 0
    total_forks: int = 0
    commit_consistency: float = 0.0
    commit_rate: float = 0.0
    active_repos_30d: int = 0
    active_repos_90d: int = 0
    avg_days_since_activity: float = 999.0
    most_active_language: Optional[str] = None
    public_repos_count: int = 0

class UserCreate(UserBase):
    password: str

class UserLogin(BaseModel):
    email: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class UserUpdate(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    skills: Optional[List[str]] = None
    bio: Optional[str] = None
    github_username: Optional[str] = None
    profile_score: Optional[float] = None
    interests: Optional[List[str]] = None
    languages: Optional[dict] = None
    top_languages: Optional[List[str]] = None
    frameworks: Optional[List[str]] = None
    total_stars: Optional[int] = None
    total_forks: Optional[int] = None
    commit_consistency: Optional[float] = None
    commit_rate: Optional[float] = None
    active_repos_30d: Optional[int] = None
    active_repos_90d: Optional[int] = None
    avg_days_since_activity: Optional[float] = None
    most_active_language: Optional[str] = None
    public_repos_count: Optional[int] = None

class UserResponse(UserBase):
    id: str
    created_at: datetime
    updated_at: Optional[datetime] = None

# Repository schemas
class RepositoryBase(BaseModel):
    name: str
    full_name: str
    description: Optional[str] = None
    language: Optional[str] = None
    tags: List[str] = []
    stars: int = 0
    forks: int = 0
    github_id: Optional[int] = None

class RepositoryCreate(RepositoryBase):
    pass

class RepositoryUpdate(BaseModel):
    name: Optional[str] = None
    full_name: Optional[str] = None
    description: Optional[str] = None
    language: Optional[str] = None
    tags: Optional[List[str]] = None
    stars: Optional[int] = None
    forks: Optional[int] = None
    github_id: Optional[int] = None

class RepositoryResponse(RepositoryBase):
    id: str
    created_at: datetime
    updated_at: Optional[datetime] = None

# Contribution schemas
class ContributionBase(BaseModel):
    user_id: str
    repo_id: str
    commits: int = 0
    prs: int = 0
    role: Literal["contributor", "maintainer", "owner"] = "contributor"
    last_active: datetime

class ContributionCreate(ContributionBase):
    pass

class ContributionResponse(ContributionBase):
    id: str
    created_at: datetime

# Feedback schemas
class FeedbackBase(BaseModel):
    user_id: str
    target_type: Literal["repo", "user"]
    target_id: str
    action: Literal["swipe_right", "swipe_left", "like", "save", "dismiss"]

class FeedbackCreate(FeedbackBase):
    pass

class FeedbackResponse(FeedbackBase):
    id: str
    created_at: datetime

# Recommendation schemas
class RecommendationRequest(BaseModel):
    user_id: str
    limit: int = 10

class RepositoryRecommendation(BaseModel):
    repository: RepositoryResponse
    score: float
    reason: str

class CollaboratorRecommendation(BaseModel):
    user: UserResponse
    score: float
    reason: str

class RecommendationResponse(BaseModel):
    repositories: List[RepositoryRecommendation]
    collaborators: List[CollaboratorRecommendation]