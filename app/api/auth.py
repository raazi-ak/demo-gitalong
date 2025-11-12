from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from datetime import timedelta
from bson import ObjectId
from app.db.schemas import UserLogin, Token, UserResponse
from app.db.models import User
from app.core.security import verify_password, create_access_token, decode_access_token
from app.core.config import settings

router = APIRouter()
security = HTTPBearer()

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> User:
    """Get current authenticated user from JWT token."""
    token = credentials.credentials
    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")
    
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")
    
    try:
        user = User.objects(id=ObjectId(user_id)).first()
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")
    
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    
    return user

@router.post("/auth/register", response_model=UserResponse)
def register(user_data: UserLogin):
    """Register a new user with email and password."""
    # Check if user already exists
    existing_user = User.objects(email=user_data.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="User with this email already exists")
    
    # Create new user (minimal fields for registration)
    from app.core.security import hash_password
    from datetime import datetime
    
    db_user = User(
        username=user_data.email.split("@")[0],  # Use email prefix as default username
        email=user_data.email,
        password_hash=hash_password(user_data.password),
        skills=[],
        profile_score=0.0,
        created_at=datetime.utcnow()
    )
    
    db_user.save()
    
    return UserResponse(
        id=str(db_user.id),
        username=db_user.username,
        email=db_user.email,
        skills=db_user.skills,
        bio=db_user.bio,
        github_username=db_user.github_username,
        profile_score=db_user.profile_score,
        created_at=db_user.created_at,
        updated_at=db_user.updated_at
    )

@router.post("/auth/login", response_model=Token)
def login(credentials: UserLogin):
    """Login with email and password."""
    user = User.objects(email=credentials.email).first()
    if not user:
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    
    if not verify_password(credentials.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    
    # Create access token
    access_token = create_access_token(
        data={"sub": str(user.id), "email": user.email},
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    
    return Token(access_token=access_token, token_type="bearer")

@router.get("/auth/me", response_model=UserResponse)
def get_current_user_info(current_user: User = Depends(get_current_user)):
    """Get current authenticated user information."""
    return UserResponse(
        id=str(current_user.id),
        username=current_user.username,
        email=current_user.email,
        skills=current_user.skills,
        bio=current_user.bio,
        github_username=current_user.github_username,
        profile_score=current_user.profile_score,
        created_at=current_user.created_at,
        updated_at=current_user.updated_at
    )

