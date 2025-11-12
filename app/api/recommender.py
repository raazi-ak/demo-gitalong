from fastapi import APIRouter, HTTPException
from typing import List, Optional
from bson import ObjectId
from app.db.schemas import RepositoryRecommendation, CollaboratorRecommendation, RecommendationResponse, FeedbackCreate, RepositoryResponse
from app.services.simple_recommender import simple_recommender
from app.services.collaborative_filtering import collaborative_filtering
from app.services.hybrid_recommender import hybrid_recommender
from app.services.collaborator_extractor import collaborator_extractor
from app.db.models import Feedback, Repository, User
from app.api.users import user_to_response

def repo_to_response(repo: Repository) -> RepositoryResponse:
    """Convert Repository model to RepositoryResponse schema."""
    return RepositoryResponse(
        id=str(repo.id),
        name=repo.name,
        full_name=repo.full_name,
        description=repo.description,
        language=repo.language,
        languages=repo.languages or {},
        tags=repo.tags or [],
        stars=repo.stars or 0,
        forks=repo.forks or 0,
        github_id=repo.github_id,
        default_branch=repo.default_branch or "main",
        clone_url=repo.clone_url or "",
        created_at=repo.created_at,
        updated_at=repo.updated_at
    )

router = APIRouter()

@router.get("/recommend/repos", response_model=List[RepositoryRecommendation])
def recommend_repos(user_id: str, limit: int = 10, method: Optional[str] = "hybrid"):
    """Recommend repositories for a user.
    
    Methods: 
    - hybrid (default): Combines content-based + collaborative + graph-based
    - similarity: Content-based only (embeddings + interests)
    - collaborative: Matrix factorization (SVD/NMF)
    """
    try:
        if method == "hybrid":
            recs = hybrid_recommender.recommend_interested_repos(user_id, limit)
        elif method == "collaborative":
            recs = collaborative_filtering.recommend_repos(user_id, limit)
        else:
            # Default: similarity-based
            recs = simple_recommender.recommend_interested_repos(user_id, limit)
        
        # Convert to RepositoryRecommendation format
        recommendations = []
        for rec in recs:
            repo = Repository.objects(id=ObjectId(rec.get("repo_id"))).first()
            if repo:
                repo_response = repo_to_response(repo)
                recommendations.append(RepositoryRecommendation(
                    repository=repo_response,
                    score=rec.get("score", 0.0),
                    reason=f"Recommended via {method}"
                ))
        
        return recommendations[:limit]
        
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/recommend/collaborators", response_model=List[CollaboratorRecommendation])
def recommend_collaborators(user_id: str, limit: int = 10, method: Optional[str] = "hybrid"):
    """Recommend potential collaborators for a user.
    
    Methods:
    - hybrid (default): Combines content-based + collaborative + graph-based
    - similar: Similar developers (content-based only)
    - complementary: Complementary skills
    - collaborative: Matrix factorization
    """
    try:
        if method == "hybrid":
            recs = hybrid_recommender.recommend_similar_developers(user_id, limit)
        elif method == "complementary":
            recs = hybrid_recommender.recommend_complementary_coders(user_id, limit)
        elif method == "collaborative":
            recs = collaborative_filtering.recommend_collaborators(user_id, limit)
        else:
            # Default: similar developers
            recs = simple_recommender.recommend_similar_developers(user_id, limit)
        
        # Convert to CollaboratorRecommendation format
        recommendations = []
        for rec in recs:
            user = User.objects(id=ObjectId(rec.get("user_id"))).first()
            if user:
                user_response = user_to_response(user)
                recommendations.append(CollaboratorRecommendation(
                    user=user_response,
                    score=rec.get("score", 0.0),
                    reason=f"Recommended via {method}"
                ))
        
        return recommendations[:limit]
        
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/recommend/similar-developers")
def get_similar_developers(user_id: str, limit: int = 10):
    """Get developers with similar interests and skills."""
    try:
        recs = simple_recommender.recommend_similar_developers(user_id, limit)
        return recs
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/recommend/interested-repos")
def get_interested_repos(user_id: str, limit: int = 10):
    """Get repositories user might be interested in."""
    try:
        recs = simple_recommender.recommend_interested_repos(user_id, limit)
        return recs
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/recommend/complementary-coders")
def get_complementary_coders(user_id: str, limit: int = 10):
    """Get coders with complementary skills."""
    try:
        recs = simple_recommender.recommend_complementary_coders(user_id, limit)
        return recs
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/collaborators/{user_id}")
def get_user_collaborators(user_id: str):
    """Get all users who have collaborated with this user (worked on same repos)."""
    try:
        collaborators = collaborator_extractor.get_user_collaborators(user_id)
        return {
            "user_id": user_id,
            "collaborators": collaborators,
            "total_collaborators": len(collaborators)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get collaborators: {str(e)}")

@router.get("/repos/{repo_id}/collaborators")
def get_repo_collaborators(repo_id: str):
    """Get all collaborators for a repository."""
    try:
        collaborators = collaborator_extractor.get_repo_collaborators(ObjectId(repo_id))
        return {
            "repo_id": repo_id,
            "collaborators": collaborators,
            "total_collaborators": len(collaborators)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get repo collaborators: {str(e)}")

@router.get("/contributions/all")
def get_all_contributions():
    """Get all contributions for evaluation/metrics."""
    try:
        from app.db.models import Contribution, Repository, User
        
        contributions = Contribution.objects()
        result = []
        
        for contrib in contributions:
            user = User.objects(id=contrib.user_id).first()
            repo = Repository.objects(id=contrib.repo_id).first()
            
            if user and repo:
                # Get repo owner
                owner_username = repo.full_name.split('/')[0] if '/' in repo.full_name else None
                owner = User.objects(username=owner_username).first() if owner_username else None
                
                result.append({
                    "user_id": str(contrib.user_id),
                    "username": user.username,
                    "repo_id": str(contrib.repo_id),
                    "repo_name": repo.name,
                    "repo_full_name": repo.full_name,
                    "owner_id": str(owner.id) if owner else None,
                    "owner_username": owner_username,
                    "commits": contrib.commits,
                    "role": contrib.role
                })
        
        return {
            "total": len(result),
            "contributions": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get contributions: {str(e)}")

@router.post("/feedback")
def record_feedback(feedback: FeedbackCreate):
    """Record user feedback on recommendations for learning."""
    try:
        db_feedback = Feedback(
            user_id=ObjectId(feedback.user_id),
            target_type=feedback.target_type,
            target_id=ObjectId(feedback.target_id),
            action=feedback.action
        )
        db_feedback.save()
        return {"message": "Feedback recorded", "feedback_id": str(db_feedback.id)}
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to record feedback")