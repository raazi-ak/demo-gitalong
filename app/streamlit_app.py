"""
Streamlit GUI for GitAlong Recommendation System
"""
import streamlit as st
import requests
import json
from typing import List, Dict, Optional
import pandas as pd

BASE_URL = "http://localhost:8000"

# Page config
st.set_page_config(
    page_title="GitAlong - Developer Recommendations",
    page_icon="👥",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        margin-bottom: 1rem;
    }
    .metric-card {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
    }
    .recommendation-card {
        border-left: 4px solid #1f77b4;
        padding: 1rem;
        margin: 0.5rem 0;
        background-color: #f8f9fa;
    }
</style>
""", unsafe_allow_html=True)

@st.cache_data(ttl=60)
def get_users():
    """Get all users. Returns None on connection error, empty list if no users."""
    try:
        resp = requests.get(f"{BASE_URL}/api/users", timeout=5)
        if resp.status_code == 200:
            return resp.json()
        else:
            st.error(f"❌ API returned status {resp.status_code}: {resp.text[:200]}")
            return None
    except requests.exceptions.ConnectionError:
        st.error(f"❌ Cannot connect to API at {BASE_URL}. Is the backend running?")
        return None
    except requests.exceptions.Timeout:
        st.error(f"❌ Request to {BASE_URL} timed out.")
        return None
    except Exception as e:
        st.error(f"❌ Error connecting to API: {str(e)}")
        return None

@st.cache_data(ttl=60)
def get_repositories():
    """Get all repositories."""
    try:
        resp = requests.get(f"{BASE_URL}/api/repositories", timeout=5)
        if resp.status_code == 200:
            repos = resp.json()
            return repos if isinstance(repos, list) else []
        return []
    except:
        return []

def get_user_repos(user_id: str):
    """Get repositories for a specific user from MongoDB."""
    try:
        resp = requests.get(f"{BASE_URL}/api/users/{user_id}/repositories", timeout=5)
        if resp.status_code == 200:
            return resp.json()
        return []
    except:
        return []

def get_recommendations(user_id: str, method: str, limit: int = 10):
    """Get recommendations for a user."""
    try:
        resp = requests.get(
            f"{BASE_URL}/api/recommend/collaborators",
            params={"user_id": user_id, "method": method, "limit": limit},
            timeout=10
        )
        if resp.status_code == 200:
            return resp.json()
        return []
    except:
        return []

def get_repo_recommendations(user_id: str, limit: int = 10):
    """Get repository recommendations for a user."""
    try:
        resp = requests.get(
            f"{BASE_URL}/api/recommend/repos",
            params={"user_id": user_id, "method": "hybrid", "limit": limit},
            timeout=10
        )
        if resp.status_code == 200:
            return resp.json()
        return []
    except:
        return []

def get_user_collaborators(user_id: str):
    """Get actual collaborators for a user."""
    try:
        resp = requests.get(f"{BASE_URL}/api/collaborators/{user_id}", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            return data.get('collaborators', [])
        return []
    except Exception as e:
        return []

def main():
    """Main Streamlit app."""
    
    # Header
    st.markdown('<div class="main-header">👥 GitAlong - Developer Recommendations</div>', unsafe_allow_html=True)
    
    # Sidebar - User Selection
    st.sidebar.header("👤 Select User")
    
    users = get_users()
    if users is None:
        # Connection error - get_users() already showed the error
        return
    
    if not users:
        st.warning("⚠️ No users found in the database. Please run the data ingestion pipeline first.")
        st.info("💡 To populate the database, use the ingestion API endpoints or run the ingestion scripts.")
        return
    
    user_options = {f"{u['username']} (@{u.get('github_username', 'N/A')})": u for u in users}
    selected_user_name = st.sidebar.selectbox(
        "Choose a user:",
        options=list(user_options.keys()),
        key="user_selector"
    )
    
    selected_user = user_options[selected_user_name]
    st.session_state.selected_user = selected_user
    
    # Main content
    user_id = selected_user['id']
    username = selected_user['username']
    github_username = selected_user.get('github_username', 'N/A')
    
    # User Info Section
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric("GitHub Username", github_username)
    
    with col2:
        st.metric("Total Stars", selected_user.get('total_stars', 0))
    
    with col3:
        st.metric("Public Repos", selected_user.get('public_repos_count', 0))
    
    # Tabs
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "📊 Profile", 
        "📁 Repositories", 
        "🤝 Relationships",
        "👥 Similar Developers",
        "📦 Repo Recommendations",
        "🔗 Complementary Coders"
    ])
    
    # Tab 1: Profile
    with tab1:
        st.header(f"Profile: {username}")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("Interests")
            interests = selected_user.get('interests', [])
            if interests:
                st.write(", ".join(interests[:20]))
            else:
                st.info("No interests found")
            
            st.subheader("Top Languages")
            top_languages = selected_user.get('top_languages', [])
            if top_languages:
                lang_data = pd.DataFrame({
                    'Language': top_languages[:10],
                    'Rank': range(1, min(11, len(top_languages) + 1))
                })
                st.dataframe(lang_data, use_container_width=True, hide_index=True)
            else:
                st.info("No language data")
        
        with col2:
            st.subheader("Frameworks")
            frameworks = selected_user.get('frameworks', [])
            if frameworks:
                st.write(", ".join(frameworks))
            else:
                st.info("No frameworks detected")
            
            st.subheader("Skills")
            skills = selected_user.get('skills', [])
            if skills:
                st.write(", ".join(skills[:20]))
            else:
                st.info("No skills found")
            
            st.subheader("Activity Stats")
            col_a, col_b = st.columns(2)
            with col_a:
                st.metric("Active Repos (30d)", selected_user.get('active_repos_30d', 0))
                st.metric("Commit Rate", f"{selected_user.get('commit_rate', 0):.1f}/repo")
            with col_b:
                st.metric("Active Repos (90d)", selected_user.get('active_repos_90d', 0))
                st.metric("Consistency", f"{selected_user.get('commit_consistency', 0):.1f}%")
    
    # Tab 2: Repositories
    with tab2:
        st.header("Your Repositories")
        
        user_repos = get_user_repos(user_id)
        
        if user_repos:
            st.write(f"Found {len(user_repos)} repositories")
            
            for repo in user_repos:
                with st.expander(f"📁 {repo.get('name', 'Unknown')} - {repo.get('full_name', '')}"):
                    col1, col2, col3 = st.columns(3)
                    
                    with col1:
                        st.write(f"**Language:** {repo.get('language', 'N/A')}")
                        st.write(f"**Stars:** ⭐ {repo.get('stars', 0)}")
                    
                    with col2:
                        st.write(f"**Forks:** 🍴 {repo.get('forks', 0)}")
                        if repo.get('tags'):
                            st.write(f"**Tags:** {', '.join(repo.get('tags', [])[:5])}")
                    
                    with col3:
                        if repo.get('description'):
                            st.write(f"**Description:** {repo.get('description', '')[:200]}")
        else:
            st.info("No repositories found for this user")
    
    # Tab 3: Relationships
    with tab3:
        st.header("Collaboration Relationships")
        
        collaborators = get_user_collaborators(user_id)
        
        if collaborators:
            st.write(f"Found {len(collaborators)} collaborators")
            
            for collab in collaborators:
                with st.expander(f"🤝 {collab.get('username', 'Unknown')} - {collab.get('shared_repos', 0)} shared repos"):
                    col1, col2 = st.columns(2)
                    
                    with col1:
                        st.write(f"**Shared Repos:** {collab.get('shared_repos', 0)}")
                        st.write(f"**Total Commits:** {collab.get('total_commits', 0)}")
                    
                    with col2:
                        if collab.get('repos'):
                            st.write("**Repositories:**")
                            for repo_name in collab.get('repos', [])[:5]:
                                st.write(f"- {repo_name}")
        else:
            st.info("No collaboration relationships found")
        
        # Show contribution stats
        st.subheader("Contribution Statistics")
        contributions_data = requests.get(f"{BASE_URL}/api/contributions/all", timeout=5)
        if contributions_data.status_code == 200:
            contribs = contributions_data.json().get('contributions', [])
            user_contribs = [c for c in contribs if c.get('user_id') == user_id]
            
            if user_contribs:
                st.write(f"Total contributions: {len(user_contribs)}")
                
                contrib_df = pd.DataFrame(user_contribs)
                if 'repo_name' in contrib_df.columns:
                    st.dataframe(
                        contrib_df[['repo_name', 'commits', 'role']].head(10),
                        use_container_width=True,
                        hide_index=True
                    )
    
    # Tab 4: Similar Developers
    with tab4:
        st.header("Recommendations: Similar Developers")
        
        method = st.selectbox(
            "Recommendation Method:",
            ["hybrid", "similar", "collaborative", "complementary"],
            key="similar_method"
        )
        
        limit = st.slider("Number of recommendations:", 5, 20, 10, key="similar_limit")
        
        if st.button("Get Recommendations", key="get_similar"):
            with st.spinner("Loading recommendations..."):
                recommendations = get_recommendations(user_id, method, limit)
                
                if recommendations:
                    st.success(f"Found {len(recommendations)} recommendations")
                    
                    for i, rec in enumerate(recommendations, 1):
                        rec_user = rec.get('user', {})
                        score = rec.get('score', 0)
                        reason = rec.get('reason', '')
                        
                        with st.container():
                            st.markdown(f"""
                            <div class="recommendation-card">
                                <h3>#{i} {rec_user.get('username', 'Unknown')} (@{rec_user.get('github_username', 'N/A')})</h3>
                                <p><strong>Score:</strong> {score:.4f} | <strong>Method:</strong> {reason}</p>
                            </div>
                            """, unsafe_allow_html=True)
                            
                            col1, col2, col3 = st.columns(3)
                            
                            with col1:
                                if rec_user.get('interests'):
                                    st.write(f"**Interests:** {', '.join(rec_user.get('interests', [])[:5])}")
                            
                            with col2:
                                if rec_user.get('top_languages'):
                                    st.write(f"**Languages:** {', '.join(rec_user.get('top_languages', [])[:3])}")
                            
                            with col3:
                                if rec_user.get('frameworks'):
                                    st.write(f"**Frameworks:** {', '.join(rec_user.get('frameworks', [])[:3])}")
                            
                            st.divider()
                else:
                    st.warning("No recommendations found")
    
    # Tab 5: Repository Recommendations
    with tab5:
        st.header("Recommendations: Repositories")
        
        limit = st.slider("Number of recommendations:", 5, 20, 10, key="repo_limit")
        
        if st.button("Get Repository Recommendations", key="get_repos"):
            with st.spinner("Loading repository recommendations..."):
                recommendations = get_repo_recommendations(user_id, limit)
                
                if recommendations:
                    st.success(f"Found {len(recommendations)} repository recommendations")
                    
                    for i, rec in enumerate(recommendations, 1):
                        repo = rec.get('repository', {})
                        score = rec.get('score', 0)
                        reason = rec.get('reason', '')
                        
                        with st.container():
                            st.markdown(f"""
                            <div class="recommendation-card">
                                <h3>#{i} {repo.get('name', 'Unknown')} ({repo.get('full_name', '')})</h3>
                                <p><strong>Score:</strong> {score:.4f} | <strong>Reason:</strong> {reason}</p>
                            </div>
                            """, unsafe_allow_html=True)
                            
                            col1, col2, col3 = st.columns(3)
                            
                            with col1:
                                st.write(f"**Language:** {repo.get('language', 'N/A')}")
                                st.write(f"**Stars:** ⭐ {repo.get('stars', 0)}")
                            
                            with col2:
                                st.write(f"**Forks:** 🍴 {repo.get('forks', 0)}")
                                if repo.get('tags'):
                                    st.write(f"**Tags:** {', '.join(repo.get('tags', [])[:5])}")
                            
                            with col3:
                                if repo.get('description'):
                                    st.write(f"**Description:** {repo.get('description', '')[:200]}")
                            
                            st.divider()
                else:
                    st.warning("No repository recommendations found")
    
    # Tab 6: Complementary Coders
    with tab6:
        st.header("Recommendations: Complementary Coders")
        st.caption("Developers with complementary skills for creating new projects")
        
        limit = st.slider("Number of recommendations:", 5, 20, 10, key="complementary_limit")
        
        if st.button("Get Complementary Coders", key="get_complementary"):
            with st.spinner("Loading complementary coders..."):
                recommendations = get_recommendations(user_id, "complementary", limit)
                
                if recommendations:
                    st.success(f"Found {len(recommendations)} complementary coders")
                    
                    for i, rec in enumerate(recommendations, 1):
                        rec_user = rec.get('user', {})
                        score = rec.get('score', 0)
                        reason = rec.get('reason', '')
                        
                        with st.container():
                            st.markdown(f"""
                            <div class="recommendation-card">
                                <h3>#{i} {rec_user.get('username', 'Unknown')} (@{rec_user.get('github_username', 'N/A')})</h3>
                                <p><strong>Score:</strong> {score:.4f} | <strong>Method:</strong> {reason}</p>
                            </div>
                            """, unsafe_allow_html=True)
                            
                            col1, col2, col3 = st.columns(3)
                            
                            with col1:
                                if rec_user.get('interests'):
                                    st.write(f"**Interests:** {', '.join(rec_user.get('interests', [])[:5])}")
                            
                            with col2:
                                if rec_user.get('top_languages'):
                                    st.write(f"**Languages:** {', '.join(rec_user.get('top_languages', [])[:3])}")
                            
                            with col3:
                                if rec_user.get('frameworks'):
                                    st.write(f"**Frameworks:** {', '.join(rec_user.get('frameworks', [])[:3])}")
                            
                            st.divider()
                else:
                    st.warning("No complementary coders found")

if __name__ == "__main__":
    main()

