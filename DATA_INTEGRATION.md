# Data Integration for Recommendations

## Overview
This document explains how we integrate repository data, collaborators, and relationships into our recommendation system.

## Data Sources

### 1. Repository Data (from GitHub)
- **Source**: GitHub API + Local git repos
- **Data Collected**:
  - Repository metadata (name, description, language, stars, forks)
  - Languages used (with byte counts)
  - Frameworks detected (from repo names/descriptions)
  - README content (for interests/tags)
  - GitHub URL and clone URL

### 2. Collaborator Data (from Git Commits)
- **Source**: Local git repository commit history
- **Data Collected**:
  - All commit authors (name, email, date, message)
  - Commit counts per author
  - Unique contributors per repository
  - Collaboration pairs (users who worked on same repos)

### 3. User Relationships
- **Source**: Contribution records + Commit history
- **Data Collected**:
  - User-Repository contributions (commits, role)
  - Shared repository patterns
  - Collaboration strength (based on shared repos + commit counts)

## Data Flow

### Step 1: Repository Ingestion
```
Local Git Repo → Scan commits → Extract authors → Create Commit documents
                ↓
            Create Repository document (with GitHub data)
                ↓
            Create Contribution records (user-repo links)
```

### Step 2: Collaborator Extraction
```
Git Commits → Extract unique authors → Match to Users → Create Commit documents
                ↓
            Build collaboration pairs → Calculate collaboration strength
```

### Step 3: Relationship Building
```
Contributions → Find shared repos → Calculate similarity scores
                ↓
            Build collaborator network → Use in recommendations
```

## How Data is Used in Recommendations

### 1. Content-Based Recommendations
**Uses**:
- Repository languages, frameworks, tags
- User interests, languages, frameworks
- Profile embeddings (includes all above)

**Method**: Cosine similarity on embeddings + Jaccard similarity on interests/languages

### 2. Collaborative Filtering
**Uses**:
- User-Repository contribution matrix
- Commit counts as implicit ratings

**Method**: Matrix factorization (SVD/NMF) via Surprise library

### 3. Graph-Based Recommendations
**Uses**:
- Actual collaborators (from git commits)
- Shared repository patterns
- Collaboration strength scores

**Method**: 
- Jaccard similarity on shared repos
- Boost scores for actual collaborators
- Network-based recommendations

### 4. Hybrid Approach (Default)
**Combines**:
- 50% Content-based (embeddings + interests + languages)
- 30% Collaborative filtering (matrix factorization)
- 20% Graph-based (actual collaborations)

## API Endpoints

### Get User Collaborators
```bash
GET /api/recommend/collaborators/{user_id}
```
Returns all users who have collaborated with this user (worked on same repos).

### Get Repository Collaborators
```bash
GET /api/recommend/repos/{repo_id}/collaborators
```
Returns all collaborators for a specific repository.

### Recommendations
```bash
# Hybrid (uses all data)
GET /api/recommend/collaborators?user_id=xxx&method=hybrid

# Content-based only
GET /api/recommend/collaborators?user_id=xxx&method=similar

# Collaborative filtering only
GET /api/recommend/collaborators?user_id=xxx&method=collaborative
```

## Data Models

### Commit
- Links commits to repositories
- Stores author info (name, email, GitHub username)
- Used to identify collaborators

### Contribution
- Links users to repositories
- Stores commit counts, role, last active date
- Used for collaborative filtering

### Repository
- Stores GitHub repository data
- Languages, frameworks, stars, forks
- Used for content-based recommendations

### User
- Stores profile data (interests, languages, frameworks)
- GitHub analysis data
- Used for all recommendation types

## Future Enhancements

1. **GitHub API Collaborators**: Fetch actual GitHub collaborators (not just commit authors)
2. **Pull Request Data**: Track PRs to identify reviewers/collaborators
3. **Issue Comments**: Track issue discussions for collaboration patterns
4. **Code Review Patterns**: Identify who reviews whose code
5. **Temporal Patterns**: Weight recent collaborations higher

