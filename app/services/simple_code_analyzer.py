import os
import re
from typing import Dict, List, Set
from pathlib import Path
from collections import Counter
import logging
from app.db.models import CodeFile, User, Repository
from bson import ObjectId

logger = logging.getLogger(__name__)

class SimpleCodeAnalyzer:
    """Simple code analyzer for extracting languages and expertise areas."""
    
    def __init__(self):
        self.language_extensions = {
            '.py': 'Python',
            '.js': 'JavaScript',
            '.ts': 'TypeScript',
            '.tsx': 'TypeScript',
            '.jsx': 'JavaScript',
            '.dart': 'Dart',
            '.kt': 'Kotlin',
            '.swift': 'Swift',
            '.java': 'Java',
            '.go': 'Go',
            '.rs': 'Rust',
            '.cpp': 'C++',
            '.c': 'C',
            '.cs': 'C#',
            '.php': 'PHP',
            '.rb': 'Ruby',
        }
        
        self.frontend_patterns = [
            'components', 'src/', 'public/', 'pages/', 'views/', 
            '.jsx', '.tsx', '.css', '.scss', 'frontend', 'client'
        ]
        
        self.backend_patterns = [
            'api/', 'server/', 'routes/', 'models/', 'controllers/',
            'backend', 'server.py', 'app.py', 'main.py', 'service'
        ]
        
        self.mobile_patterns = [
            'android/', 'ios/', 'lib/', 'pubspec.yaml', 'gradle',
            'xcodeproj', 'AppDelegate', 'MainActivity'
        ]
    
    def analyze_user_code(self, user_id: str) -> Dict:
        """Analyze user's code to extract expertise."""
        try:
            from app.db.models import Contribution, CodeFile
            
            # Get repos user contributed to
            contributions = Contribution.objects(user_id=ObjectId(user_id))
            repo_ids = [c.repo_id for c in contributions]
            
            if not repo_ids:
                return {
                    "languages": [],
                    "expertise_areas": [],
                    "project_types": [],
                    "frontend_score": 0.0,
                    "backend_score": 0.0,
                    "mobile_score": 0.0
                }
            
            # Get code files
            code_files = CodeFile.objects(repo_id__in=repo_ids)
            
            # Analyze languages
            languages = Counter()
            frontend_count = 0
            backend_count = 0
            mobile_count = 0
            total_files = 0
            
            for code_file in code_files:
                total_files += 1
                
                # Count languages
                if code_file.language and code_file.language != "Unknown":
                    languages[code_file.language] += 1
                
                # Check file path patterns
                path_lower = code_file.path.lower()
                
                if any(pattern in path_lower for pattern in self.frontend_patterns):
                    frontend_count += 1
                
                if any(pattern in path_lower for pattern in self.backend_patterns):
                    backend_count += 1
                
                if any(pattern in path_lower for pattern in self.mobile_patterns):
                    mobile_count += 1
            
            # Calculate scores
            if total_files > 0:
                frontend_score = frontend_count / total_files
                backend_score = backend_count / total_files
                mobile_score = mobile_count / total_files
            else:
                frontend_score = 0.0
                backend_score = 0.0
                mobile_score = 0.0
            
            # Determine expertise areas
            expertise_areas = []
            if frontend_score > 0.3:
                expertise_areas.append("frontend")
            if backend_score > 0.3:
                expertise_areas.append("backend")
            if mobile_score > 0.3:
                expertise_areas.append("mobile")
            if not expertise_areas:
                # Default based on languages
                top_langs = [lang for lang, _ in languages.most_common(3)]
                if any(lang in ["JavaScript", "TypeScript"] for lang in top_langs):
                    expertise_areas.append("frontend")
                if any(lang in ["Python", "Java", "Go"] for lang in top_langs):
                    expertise_areas.append("backend")
            
            # Determine project types
            project_types = []
            if mobile_score > 0.2:
                project_types.append("mobile")
            if frontend_score > 0.2 or backend_score > 0.2:
                project_types.append("web")
            
            # Check for ML indicators
            ml_keywords = ["tensorflow", "pytorch", "sklearn", "pandas", "numpy", "model", "training"]
            ml_count = sum(1 for f in code_files if any(kw in f.path.lower() or (f.content and any(kw in f.content.lower()[:1000] for kw in ml_keywords)) for kw in ml_keywords))
            if ml_count > 5:
                project_types.append("ml")
                expertise_areas.append("machine-learning")
            
            return {
                "languages": [lang for lang, _ in languages.most_common(10)],
                "expertise_areas": expertise_areas,
                "project_types": project_types,
                "frontend_score": frontend_score,
                "backend_score": backend_score,
                "mobile_score": mobile_score,
                "total_files": total_files
            }
            
        except Exception as e:
            logger.error(f"Error analyzing user code: {e}")
            return {
                "languages": [],
                "expertise_areas": [],
                "project_types": [],
                "frontend_score": 0.0,
                "backend_score": 0.0,
                "mobile_score": 0.0
            }
    
    def analyze_repository(self, repo_id: str) -> Dict:
        """Analyze repository to extract languages and type."""
        try:
            code_files = CodeFile.objects(repo_id=ObjectId(repo_id))
            
            languages = Counter()
            for code_file in code_files:
                if code_file.language and code_file.language != "Unknown":
                    languages[code_file.language] += 1
            
            # Determine repo type
            repo_type = "unknown"
            path_samples = [f.path.lower() for f in code_files[:20]]
            all_paths = " ".join(path_samples)
            
            if any(p in all_paths for p in self.mobile_patterns):
                repo_type = "mobile"
            elif any(p in all_paths for p in self.frontend_patterns):
                repo_type = "frontend"
            elif any(p in all_paths for p in self.backend_patterns):
                repo_type = "backend"
            
            return {
                "languages": [lang for lang, _ in languages.most_common(5)],
                "type": repo_type
            }
            
        except Exception as e:
            logger.error(f"Error analyzing repository: {e}")
            return {"languages": [], "type": "unknown"}

# Global instance
simple_code_analyzer = SimpleCodeAnalyzer()

