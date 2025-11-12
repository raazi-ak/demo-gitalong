import re
from typing import List, Set, Dict
from collections import Counter
import logging

logger = logging.getLogger(__name__)

class InterestExtractor:
    """Service for extracting interests from text using keyword matching."""
    
    def __init__(self):
        self.interest_keywords = {
            # Domains
            "healthcare": ["health", "medical", "healthcare", "hospital", "patient", "clinical", "wellness", "fitness"],
            "agriculture": ["agriculture", "farming", "crop", "farmer", "agritech", "irrigation"],
            "education": ["education", "learning", "teaching", "student", "course", "tutorial"],
            "finance": ["finance", "banking", "payment", "transaction", "crypto", "blockchain"],
            "ecommerce": ["ecommerce", "shopping", "retail", "marketplace", "store"],
            "social": ["social", "community", "chat", "messaging", "network"],
            "travel": ["travel", "tourism", "booking", "hotel", "flight"],
            
            # Technologies
            "machine-learning": ["machine learning", "ml", "ai", "artificial intelligence", "deep learning", "neural network", "tensorflow", "pytorch"],
            "web-development": ["web development", "frontend", "backend", "fullstack", "react", "vue", "angular", "next.js"],
            "mobile-development": ["mobile", "android", "ios", "flutter", "react native", "swift", "kotlin"],
            "data-science": ["data science", "data analysis", "pandas", "numpy", "jupyter", "analytics"],
            "devops": ["devops", "docker", "kubernetes", "ci/cd", "aws", "azure", "cloud"],
            "backend": ["backend", "api", "server", "django", "flask", "fastapi", "express", "node.js"],
            "frontend": ["frontend", "ui", "ux", "react", "vue", "angular", "css", "html", "javascript"],
        }
    
    def extract_interests(self, text: str, min_occurrences: int = 1) -> List[str]:
        """Extract interests from text."""
        if not text:
            return []
        
        text_lower = text.lower()
        interest_scores = Counter()
        
        # Score each interest category
        for interest, keywords in self.interest_keywords.items():
            score = 0
            for keyword in keywords:
                # Count occurrences
                count = text_lower.count(keyword)
                score += count
            
            if score >= min_occurrences:
                interest_scores[interest] = score
        
        # Return top interests
        return [interest for interest, score in interest_scores.most_common(10)]
    
    def extract_from_readme(self, readme_content: str) -> List[str]:
        """Extract interests from README content."""
        return self.extract_interests(readme_content)
    
    def extract_from_bio(self, bio: str) -> List[str]:
        """Extract interests from GitHub bio."""
        return self.extract_interests(bio)
    
    def extract_from_repos(self, repos: List[Dict]) -> List[str]:
        """Extract interests from repository descriptions."""
        all_text = " ".join([repo.get("description", "") for repo in repos])
        return self.extract_interests(all_text)
    
    def combine_interests(self, *interest_lists: List[str]) -> List[str]:
        """Combine multiple interest lists, removing duplicates."""
        combined = set()
        for interest_list in interest_lists:
            combined.update(interest_list)
        return list(combined)

# Global instance
interest_extractor = InterestExtractor()

