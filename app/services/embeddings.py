import json
import numpy as np
from sentence_transformers import SentenceTransformer
from typing import List, Dict, Any
import logging
from bson import ObjectId
from app.db.models import User, Repository, Embedding

logger = logging.getLogger(__name__)

class EmbeddingService:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        """Initialize the embedding service with a sentence transformer model."""
        self.model_name = model_name
        self.model = None
        self._load_model()
    
    def _load_model(self):
        """Load the sentence transformer model."""
        try:
            self.model = SentenceTransformer(self.model_name)
            logger.info(f"Loaded embedding model: {self.model_name}")
        except Exception as e:
            logger.error(f"Failed to load embedding model: {e}")
            raise
    
    def embed_text(self, text: str) -> List[float]:
        """Generate embedding for a single text string."""
        if not self.model:
            raise RuntimeError("Model not loaded")
        
        try:
            embedding = self.model.encode([text])[0]
            return embedding.tolist()
        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}")
            raise
    
    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple text strings."""
        if not self.model:
            raise RuntimeError("Model not loaded")
        
        try:
            embeddings = self.model.encode(texts)
            return [emb.tolist() for emb in embeddings]
        except Exception as e:
            logger.error(f"Failed to generate embeddings: {e}")
            raise
    
    def embed_user_profile(self, skills: List[str], bio: str = "", interests: List[str] = None, 
                          top_languages: List[str] = None, frameworks: List[str] = None) -> List[float]:
        """Generate embedding for a user profile combining skills, bio, interests, languages, and frameworks."""
        parts = []
        
        if skills:
            parts.append(f"Skills: {', '.join(skills[:10])}")
        
        if interests:
            parts.append(f"Interests: {', '.join(interests[:10])}")
        
        if top_languages:
            parts.append(f"Languages: {', '.join(top_languages[:5])}")
        
        if frameworks:
            parts.append(f"Frameworks: {', '.join(frameworks[:5])}")
        
        if bio:
            parts.append(f"Bio: {bio}")
        
        profile_text = ". ".join(parts) if parts else "Developer"
        return self.embed_text(profile_text)
    
    def embed_repository(self, name: str, description: str = "", tags: List[str] = None) -> List[float]:
        """Generate embedding for a repository combining name, description, and tags."""
        repo_text = f"Repository: {name}"
        if description:
            repo_text += f" Description: {description}"
        if tags:
            tags_text = ", ".join(tags)
            repo_text += f" Tags: {tags_text}"
        return self.embed_text(repo_text)
    
    def get_or_create_user_embedding(self, user: User) -> List[float]:
        """Get or create embedding for a user."""
        # Try to get existing embedding
        existing_embedding = Embedding.objects(
            entity_type="user",
            entity_id=user.id
        ).first()
        
        if existing_embedding:
            return existing_embedding.vector
        
        # Create new embedding with all profile data
        user_embedding = self.embed_user_profile(
            skills=user.skills or [],
            bio=user.bio or "",
            interests=user.interests or [],
            top_languages=user.top_languages or [],
            frameworks=user.frameworks or []
        )
        
        # Store in database
        embedding_doc = Embedding(
            entity_type="user",
            entity_id=user.id,
            vector=user_embedding,
            model_name=self.model_name
        )
        embedding_doc.save()
        
        return user_embedding
    
    def get_or_create_repo_embedding(self, repo: Repository) -> List[float]:
        """Get or create embedding for a repository."""
        # Try to get existing embedding
        existing_embedding = Embedding.objects(
            entity_type="repository",
            entity_id=repo.id
        ).first()
        
        if existing_embedding:
            return existing_embedding.vector
        
        # Create new embedding
        repo_embedding = self.embed_repository(
            repo.name,
            repo.description or "",
            repo.tags
        )
        
        # Store in database
        embedding_doc = Embedding(
            entity_type="repository",
            entity_id=repo.id,
            vector=repo_embedding,
            model_name=self.model_name
        )
        embedding_doc.save()
        
        return repo_embedding
    
    def similarity(self, embedding1: List[float], embedding2: List[float]) -> float:
        """Calculate cosine similarity between two embeddings."""
        try:
            vec1 = np.array(embedding1)
            vec2 = np.array(embedding2)
            
            # Calculate cosine similarity
            dot_product = np.dot(vec1, vec2)
            norm1 = np.linalg.norm(vec1)
            norm2 = np.linalg.norm(vec2)
            
            if norm1 == 0 or norm2 == 0:
                return 0.0
            
            return dot_product / (norm1 * norm2)
        except Exception as e:
            logger.error(f"Failed to calculate similarity: {e}")
            return 0.0

# Global instance
embedding_service = EmbeddingService()