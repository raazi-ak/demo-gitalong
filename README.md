# GitAlong Backend

A FastAPI-based backend for the GitAlong application with ML-powered recommendations.

## Project Structure

```
gitalong-backend/
├── app/
│   ├── main.py              # FastAPI entrypoint
│   ├── api/                 # API routes
│   │   ├── recommender.py   # Recommendation endpoints
│   │   └── users.py         # User management endpoints
│   ├── core/                # Configuration and utilities
│   │   ├── config.py        # App settings
│   │   └── logger.py        # Logging configuration
│   ├── db/                  # Database layer
│   │   ├── models.py        # SQLAlchemy models
│   │   ├── schemas.py       # Pydantic schemas
│   │   ├── session.py       # Database session
│   │   └── init_db.py       # Database initialization
│   ├── services/            # Business logic
│   │   ├── embeddings.py    # Text embedding service
│   │   └── recommender.py   # ML recommendation logic
│   └── tests/               # Unit tests
├── pyproject.toml           # Dependencies and configuration
└── README.md
```

## Setup

1. Install uv (if not already installed):
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Install dependencies:
   ```bash
   uv sync
   ```

3. Run the development server:
   ```bash
   uv run uvicorn app.main:app --reload
   ```

The API will be available at `http://localhost:8000`

## API Documentation

- Interactive API docs: `http://localhost:8000/docs`
- ReDoc documentation: `http://localhost:8000/redoc`

## Core Features

### User Management
- Create, read, update, delete users
- Store user skills and profiles
- GitHub integration ready

### ML-Powered Recommendations
- **Repository Recommendations**: Based on user skills and interests using sentence transformers
- **Collaborator Recommendations**: Find users with similar skills
- **Hybrid Recommendations**: Combined repository and collaborator suggestions
- **Feedback Collection**: Learn from user preferences

### Database Schema
- **Users**: Profile information, skills, GitHub data
- **Repositories**: GitHub repository metadata
- **Contributions**: User contribution history
- **Feedback**: User preference data
- **Embeddings**: Vector representations for ML

## Development

Install development dependencies:
```bash
uv sync --extra dev
```

Run tests:
```bash
uv run pytest
```

Format code:
```bash
uv run black .
uv run isort .
```

Lint code:
```bash
uv run flake8 .
```

## Environment Variables

```bash
# Database
DATABASE_URL=sqlite:///./gitalong.db  # or PostgreSQL URL

# ML/AI
EMBEDDING_MODEL=all-MiniLM-L6-v2
FAISS_INDEX_PATH=./data/faiss_index

# GitHub (optional)
GITHUB_CLIENT_ID=your_client_id
GITHUB_CLIENT_SECRET=your_client_secret

# Security
SECRET_KEY=your-secret-key
```

## Next Steps

1. **Data Ingestion**: Import GitHub repositories and user data
2. **FAISS Integration**: Implement vector similarity search
3. **Advanced ML**: Add collaborative filtering and hybrid approaches
4. **Real-time Updates**: WebSocket support for live recommendations
5. **Production Deployment**: Docker, Redis caching, monitoring
