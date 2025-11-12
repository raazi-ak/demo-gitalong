from typing import List, Dict, Optional
import logging
from app.db.models import User, Embedding
from app.services.simple_code_analyzer import simple_code_analyzer
from app.services.interest_extractor import interest_extractor
from app.services.embeddings import embedding_service
from bson import ObjectId

logger = logging.getLogger(__name__)

class ProfileBuilder:
    """Service for building comprehensive user profiles from code and interests."""
    
    def __init__(self):
        self.code_analyzer = simple_code_analyzer
        self.interest_extractor = interest_extractor
        self.embedding_service = embedding_service
    
    def build_user_profile(self, user_id: str, github_profile_data: Optional[Dict] = None) -> Dict:
        """Build comprehensive user profile."""
        try:
            user = User.objects(id=ObjectId(user_id)).first()
            if not user:
                return {}
            
            # Analyze code
            code_analysis = self.code_analyzer.analyze_user_code(user_id)
            
            # Extract interests
            interests = []
            if github_profile_data:
                # Extract from GitHub profile
                profile = github_profile_data.get("profile", {})
                bio = profile.get("bio", "")
                if bio:
                    interests.extend(self.interest_extractor.extract_from_bio(bio))
                
                # Extract from READMEs
                for readme_data in github_profile_data.get("readmes", []):
                    readme_interests = self.interest_extractor.extract_from_readme(
                        readme_data.get("content", "")
                    )
                    interests.extend(readme_interests)
                
                # Extract from repo descriptions
                repos = github_profile_data.get("repos", [])
                repo_interests = self.interest_extractor.extract_from_repos(repos)
                interests.extend(repo_interests)
            
            # Combine all interests
            all_interests = self.interest_extractor.combine_interests(interests)
            
            # Update user with extracted data
            user.skills = code_analysis.get("languages", [])
            user.bio = user.bio or ""
            
            # Add interests to skills or create separate field
            # For now, add top interests to skills
            top_interests = all_interests[:5]
            existing_skills = set(user.skills or [])
            existing_skills.update(top_interests)
            user.skills = list(existing_skills)
            
            user.save()
            
            # Create profile embedding
            profile_text = self._create_profile_text(user, code_analysis, all_interests)
            embedding = self.embedding_service.embed_text(profile_text)
            
            # Store embedding
            existing = Embedding.objects(
                entity_type="user",
                entity_id=user.id,
                model_name="profile"
            ).first()
            
            if existing:
                existing.vector = embedding
                existing.save()
            else:
                embedding_doc = Embedding(
                    entity_type="user",
                    entity_id=user.id,
                    vector=embedding,
                    model_name="profile"
                )
                embedding_doc.save()
            
            return {
                "user_id": str(user.id),
                "languages": code_analysis.get("languages", []),
                "expertise_areas": code_analysis.get("expertise_areas", []),
                "interests": all_interests,
                "frontend_score": code_analysis.get("frontend_score", 0.0),
                "backend_score": code_analysis.get("backend_score", 0.0),
                "mobile_score": code_analysis.get("mobile_score", 0.0)
            }
            
        except Exception as e:
            logger.error(f"Error building user profile: {e}")
            return {}
    
    def _create_profile_text(self, user: User, code_analysis: Dict, interests: List[str]) -> str:
        """Create text representation of user profile for embedding."""
        parts = []
        
        # Use GitHub top_languages if available (from GitHub analysis)
        if user.top_languages:
            parts.append(f"Languages: {', '.join(user.top_languages[:5])}")
        else:
            # Fallback to code analysis
            languages = code_analysis.get("languages", [])
            if languages:
                parts.append(f"Languages: {', '.join(languages[:5])}")
        
        # Frameworks from GitHub analysis
        if user.frameworks:
            parts.append(f"Frameworks: {', '.join(user.frameworks[:5])}")
        
        # Expertise areas
        expertise = code_analysis.get("expertise_areas", [])
        if expertise:
            parts.append(f"Expertise: {', '.join(expertise)}")
        
        # Interests (use GitHub interests if available)
        if user.interests:
            parts.append(f"Interests: {', '.join(user.interests[:10])}")
        elif interests:
            parts.append(f"Interests: {', '.join(interests[:10])}")
        
        # Skills
        if user.skills:
            parts.append(f"Skills: {', '.join(user.skills[:10])}")
        
        # Bio
        if user.bio:
            parts.append(f"Bio: {user.bio}")
        
        return ". ".join(parts)
    
    def get_or_create_profile_embedding(self, user_id: str) -> List[float]:
        """Get or create profile embedding for user."""
        user = User.objects(id=ObjectId(user_id)).first()
        if not user:
            return [0.0] * 384  # Default dimension
        
        existing = Embedding.objects(
            entity_type="user",
            entity_id=user.id,
            model_name="profile"
        ).first()
        
        if existing:
            return existing.vector
        
        # Create profile embedding
        code_analysis = self.code_analyzer.analyze_user_code(user_id)
        profile_text = self._create_profile_text(user, code_analysis, user.skills or [])
        embedding = self.embedding_service.embed_text(profile_text)
        
        # Store
        embedding_doc = Embedding(
            entity_type="user",
            entity_id=user.id,
            vector=embedding,
            model_name="profile"
        )
        embedding_doc.save()
        
        return embedding

# Global instance
profile_builder = ProfileBuilder()

