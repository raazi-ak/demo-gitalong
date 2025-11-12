from transformers import AutoTokenizer, AutoModel
import torch
import numpy as np
from typing import List, Optional
import logging
from app.db.models import CodeFile, Commit, Repository, Embedding
from bson import ObjectId

logger = logging.getLogger(__name__)

class CodeBERTEmbeddings:
    """Service for generating CodeBERT embeddings."""
    
    def __init__(self, model_name: str = "microsoft/codebert-base"):
        """Initialize CodeBERT model."""
        self.model_name = model_name
        self.tokenizer = None
        self.model = None
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self._load_model()
    
    def _load_model(self):
        """Load CodeBERT model and tokenizer."""
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
            self.model = AutoModel.from_pretrained(self.model_name)
            self.model.to(self.device)
            self.model.eval()
            logger.info(f"Loaded CodeBERT model: {self.model_name} on {self.device}")
        except Exception as e:
            logger.error(f"Failed to load CodeBERT model: {e}")
            raise
    
    def embed_text(self, text: str, max_length: int = 512) -> List[float]:
        """Generate embedding for text (code or commit message)."""
        try:
            if not text or not text.strip():
                return [0.0] * 768  # Default dimension for codebert-base
            
            # Tokenize
            inputs = self.tokenizer(
                text,
                return_tensors="pt",
                max_length=max_length,
                truncation=True,
                padding=True
            ).to(self.device)
            
            # Generate embeddings
            with torch.no_grad():
                outputs = self.model(**inputs)
                # Use [CLS] token embedding
                embedding = outputs.last_hidden_state[:, 0, :].cpu().numpy()[0]
            
            return embedding.tolist()
            
        except Exception as e:
            logger.error(f"Error generating CodeBERT embedding: {e}")
            return [0.0] * 768
    
    def embed_code_file(self, code_file: CodeFile) -> Optional[List[float]]:
        """Generate embedding for a code file."""
        try:
            if not code_file.content:
                return None
            
            # Use first 2000 characters for embedding
            code_text = code_file.content[:2000]
            embedding = self.embed_text(code_text)
            
            # Store embedding
            existing = Embedding.objects(
                entity_type="code_file",
                entity_id=code_file.id,
                model_name="codebert"
            ).first()
            
            if existing:
                existing.vector = embedding
                existing.save()
            else:
                embedding_doc = Embedding(
                    entity_type="code_file",
                    entity_id=code_file.id,
                    vector=embedding,
                    model_name="codebert"
                )
                embedding_doc.save()
            
            return embedding
            
        except Exception as e:
            logger.error(f"Error embedding code file {code_file.path}: {e}")
            return None
    
    def embed_commit(self, commit: Commit) -> Optional[List[float]]:
        """Generate embedding for a commit (message + diff summary)."""
        try:
            # Combine commit message and file changes summary
            message = commit.message or ""
            
            # Create summary of file changes
            file_summary = []
            for file_info in commit.files_changed[:10]:  # Limit to first 10 files
                filename = file_info.get("filename", "")
                status = file_info.get("status", "")
                file_summary.append(f"{status}: {filename}")
            
            file_text = " ".join(file_summary)
            combined_text = f"{message} {file_text}"
            
            embedding = self.embed_text(combined_text[:1000])
            
            # Store embedding
            existing = Embedding.objects(
                entity_type="commit",
                entity_id=commit.id,
                model_name="codebert"
            ).first()
            
            if existing:
                existing.vector = embedding
                existing.save()
            else:
                embedding_doc = Embedding(
                    entity_type="commit",
                    entity_id=commit.id,
                    vector=embedding,
                    model_name="codebert"
                )
                embedding_doc.save()
            
            return embedding
            
        except Exception as e:
            logger.error(f"Error embedding commit {commit.sha}: {e}")
            return None
    
    def embed_repository(self, repo: Repository, code_files: Optional[List[CodeFile]] = None) -> Optional[List[float]]:
        """Generate embedding for a repository (aggregated from code files)."""
        try:
            # Get code files if not provided
            if not code_files:
                code_files = CodeFile.objects(repo_id=repo.id).limit(50)
            
            if not code_files:
                # Fallback to description
                text = f"{repo.name} {repo.description or ''}"
                return self.embed_text(text)
            
            # Aggregate embeddings from code files
            embeddings = []
            for code_file in code_files:
                if code_file.content:
                    # Get or create embedding for file
                    file_emb = Embedding.objects(
                        entity_type="code_file",
                        entity_id=code_file.id,
                        model_name="codebert"
                    ).first()
                    
                    if not file_emb:
                        file_emb_vec = self.embed_code_file(code_file)
                        if file_emb_vec:
                            embeddings.append(file_emb_vec)
                    else:
                        embeddings.append(file_emb.vector)
            
            if not embeddings:
                return None
            
            # Average embeddings
            avg_embedding = np.mean(embeddings, axis=0).tolist()
            
            # Store repository embedding
            existing = Embedding.objects(
                entity_type="repository",
                entity_id=repo.id,
                model_name="codebert"
            ).first()
            
            if existing:
                existing.vector = avg_embedding
                existing.save()
            else:
                embedding_doc = Embedding(
                    entity_type="repository",
                    entity_id=repo.id,
                    vector=avg_embedding,
                    model_name="codebert"
                )
                embedding_doc.save()
            
            return avg_embedding
            
        except Exception as e:
            logger.error(f"Error embedding repository {repo.full_name}: {e}")
            return None
    
    def get_or_create_repo_embedding(self, repo: Repository) -> List[float]:
        """Get or create CodeBERT embedding for repository."""
        existing = Embedding.objects(
            entity_type="repository",
            entity_id=repo.id,
            model_name="codebert"
        ).first()
        
        if existing:
            return existing.vector
        
        return self.embed_repository(repo) or [0.0] * 768

# Global instance (lazy loading to avoid loading model at import time)
codebert_embeddings: Optional[CodeBERTEmbeddings] = None

def get_codebert():
    """Get CodeBERT instance (lazy initialization)."""
    global codebert_embeddings
    if codebert_embeddings is None:
        codebert_embeddings = CodeBERTEmbeddings()
    return codebert_embeddings

