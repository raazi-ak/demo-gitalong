import json
import numpy as np
from typing import List, Dict, Any, Tuple
from bson import ObjectId
from app.db.models import User, Repository, Embedding, Contribution, Feedback
from app.db.schemas import RepositoryRecommendation, CollaboratorRecommendation, RecommendationResponse
from app.services.embeddings import embedding_service
import logging

logger = logging.getLogger(__name__)

class RecommenderService:
    def __init__(self):
        self.embedding_service = embedding_service
    
    def recommend_repositories(self, user_id: str, limit: int = 10) -> List[RepositoryRecommendation]:
        """Recommend repositories for a user based on similarity."""
        try:
            # Get user
            user = User.objects(id=ObjectId(user_id)).first()
            if not user:
                raise ValueError(f"User {user_id} not found")
            
            # Get user embedding
            user_embedding = self.embedding_service.get_or_create_user_embedding(user)
            
            # Get all repository embeddings
            repo_embeddings = Embedding.objects(entity_type="repository")
            
            if not repo_embeddings:
                return []
            
            # Calculate similarities
            similarities = []
            for repo_emb in repo_embeddings:
                similarity = self.embedding_service.similarity(user_embedding, repo_emb.vector)
                
                # Get repository details
                repo = Repository.objects(id=repo_emb.entity_id).first()
                if repo:
                    similarities.append((repo, similarity))
            
            # Sort by similarity and return top results
            similarities.sort(key=lambda x: x[1], reverse=True)
            
            recommendations = []
            for repo, score in similarities[:limit]:
                recommendations.append(RepositoryRecommendation(
                    repository=repo,
                    score=float(score),
                    reason=f"Similar to your skills and interests (similarity: {score:.3f})"
                ))
            
            return recommendations
            
        except Exception as e:
            logger.error(f"Error in recommend_repositories: {e}")
            return []
    
    def recommend_collaborators(self, user_id: str, limit: int = 10) -> List[CollaboratorRecommendation]:
        """Recommend collaborators for a user based on skill similarity."""
        try:
            # Get user
            user = User.objects(id=ObjectId(user_id)).first()
            if not user:
                raise ValueError(f"User {user_id} not found")
            
            # Get user embedding
            user_embedding = self.embedding_service.get_or_create_user_embedding(user)
            
            # Get all user embeddings except current user
            user_embeddings = Embedding.objects(
                entity_type="user",
                entity_id__ne=user.id
            )
            
            if not user_embeddings:
                return []
            
            # Calculate similarities
            similarities = []
            for user_emb in user_embeddings:
                other_user_embedding = user_emb.vector
                similarity = self.embedding_service.similarity(user_embedding, other_user_embedding)
                
                # Get user details
                other_user = User.objects(id=user_emb.entity_id).first()
                if other_user:
                    similarities.append((other_user, similarity))
            
            # Sort by similarity and return top results
            similarities.sort(key=lambda x: x[1], reverse=True)
            
            recommendations = []
            for other_user, score in similarities[:limit]:
                recommendations.append(CollaboratorRecommendation(
                    user=other_user,
                    score=float(score),
                    reason=f"Similar skills and interests (similarity: {score:.3f})"
                ))
            
            return recommendations
            
        except Exception as e:
            logger.error(f"Error in recommend_collaborators: {e}")
            return []
    
    def get_hybrid_recommendations(self, user_id: str, limit: int = 10) -> RecommendationResponse:
        """Get both repository and collaborator recommendations."""
        repo_recs = self.recommend_repositories(user_id, limit)
        collab_recs = self.recommend_collaborators(user_id, limit)
        
        return RecommendationResponse(
            repositories=repo_recs,
            collaborators=collab_recs
        )
    
    def get_recommendations_by_contribution_history(self, user_id: str, limit: int = 10) -> List[RepositoryRecommendation]:
        """Get repository recommendations based on user's contribution history."""
        try:
            # Get user's contributions
            contributions = Contribution.objects(user_id=ObjectId(user_id))
            
            if not contributions:
                return []
            
            # Get repositories user has contributed to
            contributed_repo_ids = [c.repo_id for c in contributions]
            
            # Find similar repositories based on language and tags
            user_repos = Repository.objects(id__in=contributed_repo_ids)
            
            if not user_repos:
                return []
            
            # Get user's preferred languages and tags
            user_languages = set(repo.language for repo in user_repos if repo.language)
            user_tags = set()
            for repo in user_repos:
                user_tags.update(repo.tags)
            
            # Find similar repositories
            similar_repos = Repository.objects(
                id__nin=contributed_repo_ids,
                language__in=list(user_languages)
            )
            
            # Score repositories based on language and tag overlap
            recommendations = []
            for repo in similar_repos:
                score = 0.0
                if repo.language in user_languages:
                    score += 0.5
                
                tag_overlap = len(set(repo.tags) & user_tags)
                if tag_overlap > 0:
                    score += 0.3 * (tag_overlap / len(user_tags))
                
                if score > 0:
                    recommendations.append(RepositoryRecommendation(
                        repository=repo,
                        score=score,
                        reason=f"Similar to your contribution history (language: {repo.language}, tags: {tag_overlap} overlap)"
                    ))
            
            # Sort by score and return top results
            recommendations.sort(key=lambda x: x.score, reverse=True)
            return recommendations[:limit]
            
        except Exception as e:
            logger.error(f"Error in get_recommendations_by_contribution_history: {e}")
            return []

# Global instance
recommender_service = RecommenderService()