from typing import List, Dict, Optional
import logging
from bson import ObjectId
from app.db.models import User, Repository, Contribution
from app.services.simple_recommender import simple_recommender
from app.services.collaborative_filtering import collaborative_filtering
from app.services.similarity_calculator import similarity_calculator
from app.services.collaborator_extractor import collaborator_extractor
import numpy as np

logger = logging.getLogger(__name__)

class HybridRecommender:
    """
    Hybrid recommendation system combining:
    1. Content-based (embeddings, interests, languages, frameworks)
    2. Collaborative filtering (SVD/NMF matrix factorization)
    3. Graph-based (user-repo contribution patterns)
    """
    
    def __init__(self):
        self.content_weight = 0.5  # Weight for content-based
        self.cf_weight = 0.3       # Weight for collaborative filtering
        self.graph_weight = 0.2     # Weight for graph-based
    
    def recommend_similar_developers(self, user_id: str, limit: int = 10, 
                                    use_cf: bool = True) -> List[Dict]:
        """
        Hybrid recommendation for similar developers.
        
        Combines:
        - Content-based: Profile embeddings + interests + languages + frameworks
        - Collaborative: Users who contributed to similar repos
        - Graph-based: Users connected through shared repos
        """
        try:
            user = User.objects(id=ObjectId(user_id)).first()
            if not user:
                return []
            
            # 1. Content-based recommendations (always available)
            content_recs = simple_recommender.recommend_similar_developers(user_id, limit * 2)
            content_scores = {rec["user_id"]: rec["score"] for rec in content_recs}
            
            # 2. Collaborative filtering (if interaction data exists)
            cf_scores = {}
            if use_cf:
                try:
                    cf_recs = collaborative_filtering.recommend_collaborators(user_id, limit * 2)
                    for rec in cf_recs:
                        cf_scores[rec["user_id"]] = rec["score"]
                except Exception as e:
                    logger.debug(f"CF not available: {e}")
            
            # 3. Graph-based (user-repo contribution patterns)
            graph_scores = self._calculate_graph_similarity(user_id)
            
            # Combine scores
            all_user_ids = set(content_scores.keys()) | set(cf_scores.keys()) | set(graph_scores.keys())
            
            combined_recs = []
            for other_user_id in all_user_ids:
                content_score = content_scores.get(other_user_id, 0.0)
                cf_score = cf_scores.get(other_user_id, 0.0)
                graph_score = graph_scores.get(other_user_id, 0.0)
                
                # Normalize scores to 0-1 range
                content_norm = min(content_score, 1.0)
                cf_norm = min(cf_score, 1.0)
                graph_norm = min(graph_score, 1.0)
                
                # Weighted combination
                if len(cf_scores) > 0:  # If CF data available
                    combined_score = (
                        content_norm * self.content_weight +
                        cf_norm * self.cf_weight +
                        graph_norm * self.graph_weight
                    )
                else:  # Fallback to content + graph only
                    combined_score = (
                        content_norm * 0.7 +
                        graph_norm * 0.3
                    )
                
                if combined_score > 0:
                    other_user = User.objects(id=ObjectId(other_user_id)).first()
                    if other_user:
                        combined_recs.append({
                            "user_id": other_user_id,
                            "username": other_user.username,
                            "github_username": other_user.github_username,
                            "score": combined_score,
                            "content_score": content_score,
                            "cf_score": cf_score,
                            "graph_score": graph_score,
                            "method": "hybrid"
                        })
            
            # Sort and return top results
            combined_recs.sort(key=lambda x: x["score"], reverse=True)
            return combined_recs[:limit]
            
        except Exception as e:
            logger.error(f"Error in hybrid developer recommendation: {e}")
            # Fallback to content-based only
            return simple_recommender.recommend_similar_developers(user_id, limit)
    
    def recommend_interested_repos(self, user_id: str, limit: int = 10,
                                   use_cf: bool = True) -> List[Dict]:
        """
        Hybrid recommendation for repositories.
        
        Combines:
        - Content-based: Profile-repo embedding similarity
        - Collaborative: Repos liked by similar users
        - Graph-based: Repos connected to user's contributed repos
        """
        try:
            # 1. Content-based
            content_recs = simple_recommender.recommend_interested_repos(user_id, limit * 2)
            content_scores = {rec["repo_id"]: rec["score"] for rec in content_recs}
            
            # 2. Collaborative filtering
            cf_scores = {}
            if use_cf:
                try:
                    cf_recs = collaborative_filtering.recommend_repos(user_id, limit * 2)
                    for rec in cf_recs:
                        cf_scores[rec["repo_id"]] = rec["score"]
                except Exception as e:
                    logger.debug(f"CF not available: {e}")
            
            # 3. Graph-based (repos similar to user's contributed repos)
            graph_scores = self._calculate_repo_graph_similarity(user_id)
            
            # Combine scores
            all_repo_ids = set(content_scores.keys()) | set(cf_scores.keys()) | set(graph_scores.keys())
            
            combined_recs = []
            for repo_id in all_repo_ids:
                content_score = content_scores.get(repo_id, 0.0)
                cf_score = cf_scores.get(repo_id, 0.0)
                graph_score = graph_scores.get(repo_id, 0.0)
                
                # Normalize and combine
                content_norm = min(content_score, 1.0)
                cf_norm = min(cf_score, 1.0)
                graph_norm = min(graph_score, 1.0)
                
                if len(cf_scores) > 0:
                    combined_score = (
                        content_norm * self.content_weight +
                        cf_norm * self.cf_weight +
                        graph_norm * self.graph_weight
                    )
                else:
                    combined_score = (
                        content_norm * 0.7 +
                        graph_norm * 0.3
                    )
                
                if combined_score > 0:
                    repo = Repository.objects(id=ObjectId(repo_id)).first()
                    if repo:
                        combined_recs.append({
                            "repo_id": repo_id,
                            "repo_name": repo.name,
                            "full_name": repo.full_name,
                            "description": repo.description,
                            "score": combined_score,
                            "content_score": content_score,
                            "cf_score": cf_score,
                            "graph_score": graph_score,
                            "method": "hybrid"
                        })
            
            combined_recs.sort(key=lambda x: x["score"], reverse=True)
            return combined_recs[:limit]
            
        except Exception as e:
            logger.error(f"Error in hybrid repo recommendation: {e}")
            return simple_recommender.recommend_interested_repos(user_id, limit)
    
    def recommend_complementary_coders(self, user_id: str, limit: int = 10) -> List[Dict]:
        """
        Hybrid recommendation for complementary coders.
        
        Uses content-based (skill complementarity) + graph-based (different repo patterns).
        """
        try:
            # Content-based complementarity (already implemented)
            content_recs = simple_recommender.recommend_complementary_coders(user_id, limit * 2)
            content_scores = {rec["user_id"]: rec["score"] for rec in content_recs}
            
            # Graph-based: Users who work on different repos but could complement
            graph_scores = self._calculate_complementary_graph_similarity(user_id)
            
            # Combine
            all_user_ids = set(content_scores.keys()) | set(graph_scores.keys())
            
            combined_recs = []
            for other_user_id in all_user_ids:
                content_score = content_scores.get(other_user_id, 0.0)
                graph_score = graph_scores.get(other_user_id, 0.0)
                
                # For complementarity, we want different but connected
                combined_score = (
                    content_score * 0.7 +  # Skill complementarity is primary
                    graph_score * 0.3      # Some connection through repo network
                )
                
                if combined_score > 0:
                    other_user = User.objects(id=ObjectId(other_user_id)).first()
                    if other_user:
                        combined_recs.append({
                            "user_id": other_user_id,
                            "username": other_user.username,
                            "github_username": other_user.github_username,
                            "score": combined_score,
                            "content_score": content_score,
                            "graph_score": graph_score,
                            "method": "hybrid"
                        })
            
            combined_recs.sort(key=lambda x: x["score"], reverse=True)
            return combined_recs[:limit]
            
        except Exception as e:
            logger.error(f"Error in hybrid complementary recommendation: {e}")
            return simple_recommender.recommend_complementary_coders(user_id, limit)
    
    def _calculate_graph_similarity(self, user_id: str) -> Dict[str, float]:
        """Calculate similarity based on shared repository contributions and actual collaborations."""
        try:
            user_contribs = Contribution.objects(user_id=ObjectId(user_id))
            user_repo_ids = set(str(c.repo_id) for c in user_contribs)
            
            if not user_repo_ids:
                return {}
            
            # Get actual collaborators (users who worked on same repos)
            actual_collaborators = collaborator_extractor.get_user_collaborators(user_id)
            collaborator_scores = {
                collab["user_id"]: collab["collaboration_strength"] / 10.0  # Normalize
                for collab in actual_collaborators
            }
            
            # Also find users who contributed to same repos (broader network)
            all_users = User.objects(id__ne=ObjectId(user_id))
            graph_scores = {}
            
            for other_user in all_users:
                other_contribs = Contribution.objects(user_id=other_user.id)
                other_repo_ids = set(str(c.repo_id) for c in other_contribs)
                
                if not other_repo_ids:
                    continue
                
                # Jaccard similarity on shared repos
                intersection = len(user_repo_ids & other_repo_ids)
                union = len(user_repo_ids | other_repo_ids)
                
                if union > 0:
                    similarity = intersection / union
                    
                    # Boost score if they're actual collaborators
                    if str(other_user.id) in collaborator_scores:
                        similarity = max(similarity, collaborator_scores[str(other_user.id)])
                    
                    graph_scores[str(other_user.id)] = similarity
            
            return graph_scores
            
        except Exception as e:
            logger.error(f"Error calculating graph similarity: {e}")
            return {}
    
    def _calculate_repo_graph_similarity(self, user_id: str) -> Dict[str, float]:
        """Calculate repo similarity based on user's contribution patterns."""
        try:
            user_contribs = Contribution.objects(user_id=ObjectId(user_id))
            user_repo_ids = set(str(c.repo_id) for c in user_contribs)
            
            if not user_repo_ids:
                return {}
            
            # Find repos that share contributors with user's repos
            repo_scores = {}
            
            for user_repo_id in user_repo_ids:
                # Get all contributors to this repo
                repo_contribs = Contribution.objects(repo_id=ObjectId(user_repo_id))
                contributor_ids = set(str(c.user_id) for c in repo_contribs)
                
                # For each contributor, get their other repos
                for contrib_id in contributor_ids:
                    if contrib_id == user_id:
                        continue
                    
                    other_contribs = Contribution.objects(user_id=ObjectId(contrib_id))
                    for other_contrib in other_contribs:
                        other_repo_id = str(other_contrib.repo_id)
                        if other_repo_id not in user_repo_ids:
                            # Boost score for repos connected through contributors
                            repo_scores[other_repo_id] = repo_scores.get(other_repo_id, 0.0) + 0.1
            
            # Normalize scores
            if repo_scores:
                max_score = max(repo_scores.values())
                if max_score > 0:
                    repo_scores = {k: v / max_score for k, v in repo_scores.items()}
            
            return repo_scores
            
        except Exception as e:
            logger.error(f"Error calculating repo graph similarity: {e}")
            return {}
    
    def _calculate_complementary_graph_similarity(self, user_id: str) -> Dict[str, float]:
        """Calculate complementary similarity: users working on different but related repos."""
        try:
            user_contribs = Contribution.objects(user_id=ObjectId(user_id))
            user_repo_ids = set(str(c.repo_id) for c in user_contribs)
            
            if not user_repo_ids:
                return {}
            
            # Find users who work on different repos but in similar domains
            all_users = User.objects(id__ne=ObjectId(user_id))
            graph_scores = {}
            
            for other_user in all_users:
                other_contribs = Contribution.objects(user_id=other_user.id)
                other_repo_ids = set(str(c.repo_id) for c in other_contribs)
                
                if not other_repo_ids:
                    continue
                
                # For complementarity, we want some overlap but not too much
                intersection = len(user_repo_ids & other_repo_ids)
                union = len(user_repo_ids | other_repo_ids)
                
                if union > 0:
                    # Prefer users with some connection but different focus
                    overlap_ratio = intersection / union
                    # Score higher for moderate overlap (0.1-0.3)
                    if 0.1 <= overlap_ratio <= 0.3:
                        graph_scores[str(other_user.id)] = 1.0 - abs(overlap_ratio - 0.2)
                    elif overlap_ratio < 0.1:
                        # Too different, lower score
                        graph_scores[str(other_user.id)] = overlap_ratio * 2
                    else:
                        # Too similar, lower score for complementarity
                        graph_scores[str(other_user.id)] = (1.0 - overlap_ratio) * 0.5
            
            return graph_scores
            
        except Exception as e:
            logger.error(f"Error calculating complementary graph similarity: {e}")
            return {}

# Global instance
hybrid_recommender = HybridRecommender()

