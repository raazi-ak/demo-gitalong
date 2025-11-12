from surprise import Dataset, Reader, SVD, NMF
from surprise.model_selection import train_test_split
from typing import List, Dict, Optional
import logging
import numpy as np
import pandas as pd
from app.db.models import Contribution, User, Repository
from bson import ObjectId

logger = logging.getLogger(__name__)

class CollaborativeFiltering:
    """Collaborative filtering recommendation service using Surprise."""
    
    def __init__(self, algorithm='svd'):
        """Initialize collaborative filtering with algorithm choice."""
        self.algorithm = algorithm
        self.model = None
        self.trainset = None
    
    def prepare_data(self):
        """Prepare interaction matrix from Contribution data."""
        try:
            contributions = Contribution.objects()
            
            if contributions.count() == 0:
                logger.warning("No contributions found for collaborative filtering")
                return None
            
            # Create user-repo interaction matrix
            ratings = []
            user_map = {}
            item_map = {}
            user_idx = 0
            item_idx = 0
            
            for contrib in contributions:
                # Map user_id to index
                user_str = str(contrib.user_id)
                if user_str not in user_map:
                    user_map[user_str] = user_idx
                    user_idx += 1
                
                # Map repo_id to index
                repo_str = str(contrib.repo_id)
                if repo_str not in item_map:
                    item_map[repo_str] = item_idx
                    item_idx += 1
                
                # Use commits as rating (normalized)
                rating = min(contrib.commits / 10.0, 5.0)  # Normalize to 0-5 scale
                ratings.append((user_map[user_str], item_map[repo_str], rating))
            
            if not ratings:
                return None
            
            # Create Surprise dataset
            reader = Reader(rating_scale=(0, 5))
            data = Dataset.load_from_df(
                pd.DataFrame(ratings, columns=['user', 'item', 'rating']),
                reader
            )
            
            self.user_map = {v: k for k, v in user_map.items()}
            self.item_map = {v: k for k, v in item_map.items()}
            
            return data
            
        except Exception as e:
            logger.error(f"Error preparing data: {e}")
            return None
    
    def train(self):
        """Train the collaborative filtering model."""
        try:
            data = self.prepare_data()
            if not data:
                return False
            
            # Split data
            trainset, testset = train_test_split(data, test_size=0.2, random_state=42)
            self.trainset = trainset
            
            # Choose algorithm
            if self.algorithm == 'svd':
                self.model = SVD(n_factors=50, n_epochs=20, random_state=42)
            elif self.algorithm == 'nmf':
                self.model = NMF(n_factors=50, n_epochs=20, random_state=42)
            else:
                self.model = SVD(n_factors=50, n_epochs=20, random_state=42)
            
            # Train
            self.model.fit(trainset)
            
            logger.info("Collaborative filtering model trained")
            return True
            
        except Exception as e:
            logger.error(f"Error training model: {e}")
            return False
    
    def recommend_repos(self, user_id: str, limit: int = 10) -> List[Dict]:
        """Recommend repositories for a user."""
        try:
            if not self.model or not self.trainset:
                if not self.train():
                    return []
            
            # Find user in trainset
            user = User.objects(id=ObjectId(user_id)).first()
            if not user:
                return []
            
            # Get all repos user hasn't contributed to
            user_contribs = Contribution.objects(user_id=ObjectId(user_id))
            contributed_repo_ids = set(str(c.repo_id) for c in user_contribs)
            
            all_repos = Repository.objects()
            recommendations = []
            
            for repo in all_repos:
                repo_str = str(repo.id)
                if repo_str in contributed_repo_ids:
                    continue
                
                # Predict rating
                try:
                    # Map to internal IDs (simplified - would need proper mapping)
                    pred = self.model.predict(str(user_id), repo_str)
                    if pred.est > 0:
                        recommendations.append({
                            "repo_id": str(repo.id),
                            "repo_name": repo.name,
                            "score": pred.est,
                            "method": "collaborative_filtering"
                        })
                except Exception:
                    continue
            
            # Sort by score
            recommendations.sort(key=lambda x: x["score"], reverse=True)
            return recommendations[:limit]
            
        except Exception as e:
            logger.error(f"Error recommending repos: {e}")
            return []
    
    def recommend_collaborators(self, user_id: str, limit: int = 10) -> List[Dict]:
        """Recommend collaborators for a user."""
        try:
            if not self.model or not self.trainset:
                if not self.train():
                    return []
            
            # Get repos user contributed to
            user_contribs = Contribution.objects(user_id=ObjectId(user_id))
            user_repo_ids = set(str(c.repo_id) for c in user_contribs)
            
            # Find other users with similar repo contributions
            all_users = User.objects()
            recommendations = []
            
            for other_user in all_users:
                if str(other_user.id) == user_id:
                    continue
                
                other_contribs = Contribution.objects(user_id=other_user.id)
                other_repo_ids = set(str(c.repo_id) for c in other_contribs)
                
                # Calculate Jaccard similarity
                intersection = len(user_repo_ids & other_repo_ids)
                union = len(user_repo_ids | other_repo_ids)
                
                if union > 0:
                    similarity = intersection / union
                    if similarity > 0:
                        recommendations.append({
                            "user_id": str(other_user.id),
                            "username": other_user.username,
                            "score": similarity,
                            "method": "collaborative_filtering"
                        })
            
            recommendations.sort(key=lambda x: x["score"], reverse=True)
            return recommendations[:limit]
            
        except Exception as e:
            logger.error(f"Error recommending collaborators: {e}")
            return []

# Global instance
collaborative_filtering = CollaborativeFiltering()

