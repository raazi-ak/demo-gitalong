from typing import List, Dict
import logging
from bson import ObjectId
from app.db.models import User, Repository, Embedding, Contribution
from app.services.similarity_calculator import similarity_calculator
from app.services.collaborative_filtering import collaborative_filtering
from app.services.embeddings import embedding_service
from app.services.profile_builder import profile_builder
from app.services.simple_code_analyzer import simple_code_analyzer

logger = logging.getLogger(__name__)

class SimpleRecommender:
    """Simple recommendation engine using cosine similarity and collaborative filtering."""
    
    def recommend_similar_developers(self, user_id: str, limit: int = 10) -> List[Dict]:
        """Recommend developers with similar interests and skills."""
        try:
            user = User.objects(id=ObjectId(user_id)).first()
            if not user:
                return []
            
            # Get user profile embedding
            user_embedding = profile_builder.get_or_create_profile_embedding(user_id)
            
            # Get all other users
            all_users = User.objects(id__ne=ObjectId(user_id))
            
            similarities = []
            for other_user in all_users:
                try:
                    # Calculate profile similarity (embedding-based)
                    profile_sim = similarity_calculator.calculate_profile_similarity(
                        user_id, str(other_user.id)
                    )
                    
                    # Calculate interest overlap (using new interests field)
                    interest_sim = similarity_calculator.calculate_interest_overlap(
                        user_id, str(other_user.id)
                    )
                    
                    # Calculate language similarity (from GitHub analysis)
                    lang_sim = similarity_calculator.calculate_language_similarity(
                        user_id, str(other_user.id)
                    )
                    
                    # Calculate framework similarity
                    framework_sim = similarity_calculator.calculate_framework_similarity(
                        user_id, str(other_user.id)
                    )
                    
                    # Combined score (weighted): profile embedding + interests + languages + frameworks
                    combined_score = (
                        profile_sim * 0.4 +      # Profile embedding (includes all data)
                        interest_sim * 0.3 +     # Interest overlap
                        lang_sim * 0.2 +          # Language similarity
                        framework_sim * 0.1       # Framework similarity
                    )
                    
                    similarities.append({
                        "user_id": str(other_user.id),
                        "username": other_user.username,
                        "github_username": other_user.github_username,
                        "score": combined_score,
                        "profile_similarity": profile_sim,
                        "interest_overlap": interest_sim,
                        "language_similarity": lang_sim,
                        "framework_similarity": framework_sim
                    })
                    
                except Exception as e:
                    logger.warning(f"Error calculating similarity for user {other_user.id}: {e}")
                    continue
            
            # Sort by score
            similarities.sort(key=lambda x: x["score"], reverse=True)
            return similarities[:limit]
            
        except Exception as e:
            logger.error(f"Error recommending similar developers: {e}")
            return []
    
    def recommend_interested_repos(self, user_id: str, limit: int = 10) -> List[Dict]:
        """Recommend repositories user might be interested in."""
        try:
            user = User.objects(id=ObjectId(user_id)).first()
            if not user:
                return []
            
            # Get user profile embedding
            user_embedding = profile_builder.get_or_create_profile_embedding(user_id)
            
            # Get repos user hasn't contributed to
            user_contribs = Contribution.objects(user_id=ObjectId(user_id))
            contributed_repo_ids = set(str(c.repo_id) for c in user_contribs)
            
            # Get all repos
            all_repos = Repository.objects(id__nin=[ObjectId(rid) for rid in contributed_repo_ids])
            
            recommendations = []
            for repo in all_repos:
                try:
                    # Get repo embedding
                    repo_embedding = embedding_service.get_or_create_repo_embedding(repo)
                    
                    # Calculate similarity
                    similarity = embedding_service.similarity(user_embedding, repo_embedding)
                    
                    recommendations.append({
                        "repo_id": str(repo.id),
                        "repo_name": repo.name,
                        "full_name": repo.full_name,
                        "description": repo.description,
                        "score": similarity,
                        "language": repo.language
                    })
                    
                except Exception as e:
                    logger.warning(f"Error processing repo {repo.id}: {e}")
                    continue
            
            # Sort by score
            recommendations.sort(key=lambda x: x["score"], reverse=True)
            return recommendations[:limit]
            
        except Exception as e:
            logger.error(f"Error recommending repos: {e}")
            return []
    
    def recommend_complementary_coders(self, user_id: str, limit: int = 10) -> List[Dict]:
        """Recommend coders with complementary skills."""
        try:
            user = User.objects(id=ObjectId(user_id)).first()
            if not user:
                return []
            
            # Get user's expertise
            user_analysis = simple_code_analyzer.analyze_user_code(user_id)
            user_expertise = set(user_analysis.get("expertise_areas", []))
            
            # Get all other users
            all_users = User.objects(id__ne=ObjectId(user_id))
            
            complementary_scores = []
            for other_user in all_users:
                try:
                    # Calculate complementarity
                    complement_score = similarity_calculator.calculate_complementarity_score(
                        user_id, str(other_user.id)
                    )
                    
                    # Also consider interest overlap (some shared interests is good)
                    interest_overlap = similarity_calculator.calculate_interest_overlap(
                        user_id, str(other_user.id)
                    )
                    
                    # Combined score: high complementarity + some interest overlap
                    combined_score = (complement_score * 0.7) + (interest_overlap * 0.3)
                    
                    if complement_score > 0:  # Only include if there's complementarity
                        complementary_scores.append({
                            "user_id": str(other_user.id),
                            "username": other_user.username,
                            "github_username": other_user.github_username,
                            "score": combined_score,
                            "complementarity": complement_score,
                            "interest_overlap": interest_overlap
                        })
                    
                except Exception as e:
                    logger.warning(f"Error calculating complementarity for user {other_user.id}: {e}")
                    continue
            
            # Sort by score
            complementary_scores.sort(key=lambda x: x["score"], reverse=True)
            return complementary_scores[:limit]
            
        except Exception as e:
            logger.error(f"Error recommending complementary coders: {e}")
            return []

# Global instance
simple_recommender = SimpleRecommender()

