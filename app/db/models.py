from mongoengine import Document, EmbeddedDocument, fields
from datetime import datetime
from typing import List, Optional, Literal

class User(Document):
    """User document model."""
    username = fields.StringField(required=True, unique=True, max_length=50)
    email = fields.EmailField(required=True, unique=True, max_length=100)
    password_hash = fields.StringField(required=True)
    skills = fields.ListField(fields.StringField(), default=list)
    bio = fields.StringField(max_length=500)
    github_username = fields.StringField(max_length=50)
    github_id = fields.IntField()
    avatar_url = fields.StringField(max_length=500)
    public_repos_count = fields.IntField(default=0)
    profile_score = fields.FloatField(default=0.0)
    # GitHub analysis fields
    interests = fields.ListField(fields.StringField(), default=list)
    languages = fields.DictField(default=dict)  # Dict of language -> bytes
    top_languages = fields.ListField(fields.StringField(), default=list)
    frameworks = fields.ListField(fields.StringField(), default=list)
    total_stars = fields.IntField(default=0)
    total_forks = fields.IntField(default=0)
    commit_consistency = fields.FloatField(default=0.0)  # % of repos active in last 30 days
    commit_rate = fields.FloatField(default=0.0)  # Estimated commits per repo
    active_repos_30d = fields.IntField(default=0)
    active_repos_90d = fields.IntField(default=0)
    avg_days_since_activity = fields.FloatField(default=999.0)
    most_active_language = fields.StringField(max_length=50)
    created_at = fields.DateTimeField(default=datetime.utcnow)
    updated_at = fields.DateTimeField()
    
    meta = {
        'collection': 'users',
        'indexes': [
            'username',
            'email',
            'github_username',
            'github_id',
            'profile_score'
        ]
    }

class Repository(Document):
    """Repository document model."""
    name = fields.StringField(required=True, max_length=200)
    full_name = fields.StringField(required=True, unique=True, max_length=300)
    description = fields.StringField(max_length=1000)
    language = fields.StringField(max_length=50)
    languages = fields.DictField(default=dict)  # Dict of language -> bytes
    tags = fields.ListField(fields.StringField(), default=list)
    stars = fields.IntField(default=0)
    forks = fields.IntField(default=0)
    github_id = fields.IntField()
    default_branch = fields.StringField(max_length=100, default="main")
    clone_url = fields.StringField(max_length=500)
    created_at = fields.DateTimeField(default=datetime.utcnow)
    updated_at = fields.DateTimeField()
    
    meta = {
        'collection': 'repositories',
        'indexes': [
            'full_name',
            'language',
            'tags',
            'stars',
            'github_id'
        ]
    }

class Contribution(Document):
    """Contribution document model linking users to repositories."""
    user_id = fields.ObjectIdField(required=True)
    repo_id = fields.ObjectIdField(required=True)
    commits = fields.IntField(default=0)
    prs = fields.IntField(default=0)
    role = fields.StringField(choices=['contributor', 'maintainer', 'owner'], default='contributor')
    last_active = fields.DateTimeField(default=datetime.utcnow)
    created_at = fields.DateTimeField(default=datetime.utcnow)
    
    meta = {
        'collection': 'contributions',
        'indexes': [
            'user_id',
            'repo_id',
            'role',
            'last_active'
        ]
    }

class Embedding(Document):
    """Embedding document model for vector storage."""
    entity_type = fields.StringField(choices=['user', 'repository'], required=True)
    entity_id = fields.ObjectIdField(required=True)
    vector = fields.ListField(fields.FloatField(), required=True)
    model_name = fields.StringField(default='all-MiniLM-L6-v2', max_length=100)
    created_at = fields.DateTimeField(default=datetime.utcnow)
    
    meta = {
        'collection': 'embeddings',
        'indexes': [
            'entity_type',
            'entity_id',
            'model_name'
        ]
    }

class Commit(Document):
    """Commit document model."""
    user_id = fields.ObjectIdField()
    repo_id = fields.ObjectIdField(required=True)
    sha = fields.StringField(required=True, max_length=40)
    message = fields.StringField(max_length=2000)
    author_name = fields.StringField(max_length=200)
    author_email = fields.StringField(max_length=200)
    author_login = fields.StringField(max_length=100)
    additions = fields.IntField(default=0)
    deletions = fields.IntField(default=0)
    total_changes = fields.IntField(default=0)
    files_changed = fields.ListField(fields.DictField(), default=list)
    date = fields.DateTimeField(required=True)
    url = fields.StringField(max_length=500)
    created_at = fields.DateTimeField(default=datetime.utcnow)
    
    meta = {
        'collection': 'commits',
        'indexes': [
            'user_id',
            'repo_id',
            'sha',
            'author_login',
            'date'
        ]
    }

class CodeFile(Document):
    """Code file document model."""
    repo_id = fields.ObjectIdField(required=True)
    path = fields.StringField(required=True, max_length=500)
    name = fields.StringField(max_length=200)
    language = fields.StringField(max_length=50)
    content = fields.StringField()
    size = fields.IntField(default=0)
    lines = fields.IntField(default=0)
    sha = fields.StringField(max_length=40)
    url = fields.StringField(max_length=500)
    created_at = fields.DateTimeField(default=datetime.utcnow)
    
    meta = {
        'collection': 'code_files',
        'indexes': [
            'repo_id',
            'path',
            'language'
        ]
    }

class CodeAnalysis(Document):
    """Code analysis document model."""
    file_id = fields.ObjectIdField(required=True)
    complexity = fields.FloatField(default=0.0)
    functions = fields.ListField(fields.DictField(), default=list)
    classes = fields.ListField(fields.DictField(), default=list)
    imports = fields.ListField(fields.StringField(), default=list)
    patterns = fields.ListField(fields.StringField(), default=list)
    metrics = fields.DictField(default=dict)
    created_at = fields.DateTimeField(default=datetime.utcnow)
    
    meta = {
        'collection': 'code_analysis',
        'indexes': [
            'file_id'
        ]
    }

class Feedback(Document):
    """Feedback document model for user interactions."""
    user_id = fields.ObjectIdField(required=True)
    target_type = fields.StringField(choices=['repo', 'user'], required=True)
    target_id = fields.ObjectIdField(required=True)
    action = fields.StringField(choices=['swipe_right', 'swipe_left', 'like', 'save', 'dismiss'], required=True)
    created_at = fields.DateTimeField(default=datetime.utcnow)
    
    meta = {
        'collection': 'feedback',
        'indexes': [
            'user_id',
            'target_type',
            'target_id',
            'action',
            'created_at'
        ]
    }