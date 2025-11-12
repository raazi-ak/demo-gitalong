import numpy as np
from typing import List, Dict, Tuple
import logging
from app.db.models import User, Embedding
from app.services.profile_builder import profile_builder
from bson import ObjectId

logger = logging.getLogger(__name__)

class SimilarityCalculator:
    """Service for calculating similarities between users."""
    
    def calculate_profile_similarity(self, user1_id: str, user2_id: str) -> float:
        """Calculate cosine similarity between two user profiles."""
        try:
            emb1 = profile_builder.get_or_create_profile_embedding(user1_id)
            emb2 = profile_builder.get_or_create_profile_embedding(user2_id)
            
            return self._cosine_similarity(emb1, emb2)
            
        except Exception as e:
            logger.error(f"Error calculating profile similarity: {e}")
            return 0.0
    
    def calculate_interest_overlap(self, user1_id: str, user2_id: str) -> float:
        """Calculate Jaccard similarity of interests using the new interests field."""
        try:
            user1 = User.objects(id=ObjectId(user1_id)).first()
            user2 = User.objects(id=ObjectId(user2_id)).first()
            
            if not user1 or not user2:
                return 0.0
            
            # Use the new interests field (extracted from GitHub)
            interests1 = set(user1.interests or [])
            interests2 = set(user2.interests or [])
            
            # Fallback to skills if interests not available
            if not interests1:
                interests1 = set(user1.skills or [])
            if not interests2:
                interests2 = set(user2.skills or [])
            
            if not interests1 and not interests2:
                return 0.0
            
            intersection = len(interests1 & interests2)
            union = len(interests1 | interests2)
            
            return intersection / union if union > 0 else 0.0
            
        except Exception as e:
            logger.error(f"Error calculating interest overlap: {e}")
            return 0.0
    
    def calculate_language_similarity(self, user1_id: str, user2_id: str) -> float:
        """Calculate similarity based on programming languages from GitHub analysis."""
        try:
            user1 = User.objects(id=ObjectId(user1_id)).first()
            user2 = User.objects(id=ObjectId(user2_id)).first()
            
            if not user1 or not user2:
                return 0.0
            
            # Use top_languages from GitHub analysis
            langs1 = set(user1.top_languages or [])
            langs2 = set(user2.top_languages or [])
            
            # Fallback to languages dict keys if top_languages not available
            if not langs1 and user1.languages:
                langs1 = set(user1.languages.keys())
            if not langs2 and user2.languages:
                langs2 = set(user2.languages.keys())
            
            if not langs1 and not langs2:
                return 0.0
            
            intersection = len(langs1 & langs2)
            union = len(langs1 | langs2)
            
            return intersection / union if union > 0 else 0.0
            
        except Exception as e:
            logger.error(f"Error calculating language similarity: {e}")
            return 0.0
    
    def calculate_framework_similarity(self, user1_id: str, user2_id: str) -> float:
        """Calculate similarity based on frameworks."""
        try:
            user1 = User.objects(id=ObjectId(user1_id)).first()
            user2 = User.objects(id=ObjectId(user2_id)).first()
            
            if not user1 or not user2:
                return 0.0
            
            frameworks1 = set(user1.frameworks or [])
            frameworks2 = set(user2.frameworks or [])
            
            if not frameworks1 and not frameworks2:
                return 0.0
            
            intersection = len(frameworks1 & frameworks2)
            union = len(frameworks1 | frameworks2)
            
            return intersection / union if union > 0 else 0.0
            
        except Exception as e:
            logger.error(f"Error calculating framework similarity: {e}")
            return 0.0
    
    def calculate_skill_similarity(self, user1_id: str, user2_id: str) -> float:
        """Calculate similarity based on programming languages (uses GitHub analysis data)."""
        # Use the new language similarity method
        return self.calculate_language_similarity(user1_id, user2_id)
    
    def calculate_complementarity_score(self, user1_id: str, user2_id: str) -> float:
        """Calculate how complementary two users' skills are."""
        try:
            from app.services.simple_code_analyzer import simple_code_analyzer
            
            analysis1 = simple_code_analyzer.analyze_user_code(user1_id)
            analysis2 = simple_code_analyzer.analyze_user_code(user2_id)
            
            # Define complementary pairs
            complementary_pairs = [
                ("frontend", "backend"),
                ("mobile", "backend"),
                ("frontend", "machine-learning"),
                ("backend", "machine-learning"),
            ]
            
            expertise1 = set(analysis1.get("expertise_areas", []))
            expertise2 = set(analysis2.get("expertise_areas", []))
            
            # Check for complementary expertise
            complementarity = 0.0
            
            for area1 in expertise1:
                for area2 in expertise2:
                    if (area1, area2) in complementary_pairs or (area2, area1) in complementary_pairs:
                        complementarity += 1.0
            
            # Normalize
            if len(expertise1) > 0 and len(expertise2) > 0:
                complementarity = complementarity / max(len(expertise1), len(expertise2))
            
            return min(complementarity, 1.0)
            
        except Exception as e:
            logger.error(f"Error calculating complementarity: {e}")
            return 0.0
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        try:
            v1 = np.array(vec1)
            v2 = np.array(vec2)
            
            dot_product = np.dot(v1, v2)
            norm1 = np.linalg.norm(v1)
            norm2 = np.linalg.norm(v2)
            
            if norm1 == 0 or norm2 == 0:
                return 0.0
            
            return dot_product / (norm1 * norm2)
            
        except Exception as e:
            logger.error(f"Error calculating cosine similarity: {e}")
            return 0.0

# Global instance
similarity_calculator = SimilarityCalculator()

