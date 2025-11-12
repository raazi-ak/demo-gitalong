"""
Evaluation script for recommendation system.
Calculates metrics like NDCG@K, Precision@K, Recall@K, MAP, Coverage, Diversity, etc.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import json
import subprocess
import numpy as np
from typing import List, Dict, Set
from collections import defaultdict
import math

BASE_URL = "http://localhost:8000"

def api_get(endpoint: str, params: Dict = None) -> Dict:
    """Make API GET request using curl."""
    url = f"{BASE_URL}{endpoint}"
    cmd = ["curl", "-s", url]
    
    if params:
        query_string = "&".join([f"{k}={v}" for k, v in params.items()])
        cmd[-1] = f"{url}?{query_string}"
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            return json.loads(result.stdout)
        return {}
    except Exception as e:
        return {}

class RecommendationEvaluator:
    """Evaluate recommendation system performance."""
    
    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url
        self.users = []
        self.recommendations = {}
        self.ground_truth = {}  # Actual collaborations/contributions
        
    def load_users(self):
        """Load all users from API."""
        try:
            users_data = api_get("/api/users")
            if users_data:
                self.users = users_data if isinstance(users_data, list) else []
                print(f"✅ Loaded {len(self.users)} users")
                return True
            return False
        except Exception as e:
            print(f"❌ Error loading users: {e}")
            return False
    
    def load_ground_truth(self):
        """Load ground truth from actual contributions."""
        try:
            # Get all contributions
            from app.db.models import Contribution, User
            from app.db.database import connect_db
            connect_db()
            
            self.ground_truth = defaultdict(set)
            contributions = Contribution.objects()
            
            for contrib in contributions:
                user_id = str(contrib.user_id)
                repo_id = str(contrib.repo_id)
                # Get repo owner
                from app.db.models import Repository
                repo = Repository.objects(id=contrib.repo_id).first()
                if repo:
                    # Find owner from full_name
                    owner_username = repo.full_name.split('/')[0]
                    owner = User.objects(username=owner_username).first()
                    if owner and str(owner.id) != user_id:
                        self.ground_truth[user_id].add(str(owner.id))
            
            print(f"✅ Loaded ground truth: {sum(len(v) for v in self.ground_truth.values())} relationships")
            return True
        except Exception as e:
            print(f"❌ Error loading ground truth: {e}")
            return False
    
    def get_recommendations(self, user_id: str, method: str = "hybrid", limit: int = 10) -> List[str]:
        """Get recommendations for a user."""
        try:
            recs = api_get("/api/recommend/collaborators", {
                "user_id": user_id,
                "method": method,
                "limit": str(limit)
            })
            if recs and isinstance(recs, list):
                return [rec['user']['id'] for rec in recs]
            return []
        except Exception as e:
            return []
    
    def dcg(self, scores: List[float], k: int = None) -> float:
        """Calculate Discounted Cumulative Gain."""
        if k is None:
            k = len(scores)
        scores = scores[:k]
        return sum(score / math.log2(i + 2) for i, score in enumerate(scores))
    
    def ndcg_at_k(self, recommended: List[str], relevant: Set[str], k: int = 10) -> float:
        """Calculate Normalized Discounted Cumulative Gain at K."""
        if not relevant:
            return 0.0
        
        # Binary relevance scores
        scores = [1.0 if rec_id in relevant else 0.0 for rec_id in recommended[:k]]
        
        # Calculate DCG
        dcg = self.dcg(scores, k)
        
        # Calculate ideal DCG (all relevant items at top)
        ideal_scores = [1.0] * min(len(relevant), k) + [0.0] * max(0, k - len(relevant))
        ideal_dcg = self.dcg(ideal_scores, k)
        
        if ideal_dcg == 0:
            return 0.0
        
        return dcg / ideal_dcg
    
    def precision_at_k(self, recommended: List[str], relevant: Set[str], k: int = 10) -> float:
        """Calculate Precision@K."""
        if k == 0:
            return 0.0
        recommended_k = set(recommended[:k])
        relevant_k = relevant & recommended_k
        return len(relevant_k) / k
    
    def recall_at_k(self, recommended: List[str], relevant: Set[str], k: int = 10) -> float:
        """Calculate Recall@K."""
        if not relevant:
            return 0.0
        recommended_k = set(recommended[:k])
        relevant_k = relevant & recommended_k
        return len(relevant_k) / len(relevant)
    
    def mean_average_precision(self, recommended: List[str], relevant: Set[str]) -> float:
        """Calculate Mean Average Precision (MAP)."""
        if not relevant:
            return 0.0
        
        precisions = []
        relevant_count = 0
        
        for i, rec_id in enumerate(recommended):
            if rec_id in relevant:
                relevant_count += 1
                precision = relevant_count / (i + 1)
                precisions.append(precision)
        
        if not precisions:
            return 0.0
        
        return sum(precisions) / len(relevant)
    
    def coverage(self, all_users: Set[str], recommended_users: Set[str]) -> float:
        """Calculate coverage - fraction of users that can be recommended."""
        if not all_users:
            return 0.0
        return len(recommended_users) / len(all_users)
    
    def diversity(self, recommendations: List[List[str]]) -> float:
        """Calculate diversity - average pairwise dissimilarity."""
        if not recommendations or len(recommendations) < 2:
            return 0.0
        
        total_diversity = 0.0
        pairs = 0
        
        for i in range(len(recommendations)):
            for j in range(i + 1, len(recommendations)):
                rec_i = set(recommendations[i])
                rec_j = set(recommendations[j])
                
                # Jaccard distance (1 - similarity)
                intersection = len(rec_i & rec_j)
                union = len(rec_i | rec_j)
                distance = 1.0 - (intersection / union if union > 0 else 0.0)
                
                total_diversity += distance
                pairs += 1
        
        return total_diversity / pairs if pairs > 0 else 0.0
    
    def evaluate(self, method: str = "hybrid", k_values: List[int] = [5, 10, 20]):
        """Evaluate recommendation system."""
        print(f"\n{'='*80}")
        print(f"EVALUATING RECOMMENDATION SYSTEM - Method: {method}")
        print(f"{'='*80}\n")
        
        if not self.load_users():
            return
        
        if not self.load_ground_truth():
            return
        
        all_user_ids = {str(u['id']) for u in self.users}
        all_recommended_users = set()
        all_recommendations = []
        
        metrics = {
            'ndcg': defaultdict(list),
            'precision': defaultdict(list),
            'recall': defaultdict(list),
            'map': []
        }
        
        evaluated_users = 0
        
        for user in self.users:
            user_id = str(user['id'])
            
            # Skip if no ground truth
            if user_id not in self.ground_truth or not self.ground_truth[user_id]:
                continue
            
            # Get recommendations
            recommended = self.get_recommendations(user_id, method=method, limit=max(k_values))
            if not recommended:
                continue
            
            relevant = self.ground_truth[user_id]
            all_recommended_users.update(recommended)
            all_recommendations.append(recommended)
            
            # Calculate metrics for different K values
            for k in k_values:
                metrics['ndcg'][k].append(self.ndcg_at_k(recommended, relevant, k))
                metrics['precision'][k].append(self.precision_at_k(recommended, relevant, k))
                metrics['recall'][k].append(self.recall_at_k(recommended, relevant, k))
            
            metrics['map'].append(self.mean_average_precision(recommended, relevant))
            evaluated_users += 1
        
        # Print results
        print(f"Evaluated {evaluated_users} users with ground truth\n")
        
        print("METRICS BY K:")
        print("-" * 80)
        for k in k_values:
            ndcg_mean = np.mean(metrics['ndcg'][k])
            precision_mean = np.mean(metrics['precision'][k])
            recall_mean = np.mean(metrics['recall'][k])
            
            print(f"\nK = {k}:")
            print(f"  NDCG@{k}:     {ndcg_mean:.4f} (std: {np.std(metrics['ndcg'][k]):.4f})")
            print(f"  Precision@{k}: {precision_mean:.4f} (std: {np.std(metrics['precision'][k]):.4f})")
            print(f"  Recall@{k}:    {recall_mean:.4f} (std: {np.std(metrics['recall'][k]):.4f})")
        
        print(f"\n{'='*80}")
        print("OVERALL METRICS:")
        print(f"{'='*80}\n")
        
        map_mean = np.mean(metrics['map'])
        print(f"Mean Average Precision (MAP): {map_mean:.4f} (std: {np.std(metrics['map']):.4f})")
        
        coverage_score = self.coverage(all_user_ids, all_recommended_users)
        print(f"Coverage: {coverage_score:.4f} ({len(all_recommended_users)}/{len(all_user_ids)} users)")
        
        diversity_score = self.diversity(all_recommendations)
        print(f"Diversity: {diversity_score:.4f}")
        
        # Additional statistics
        print(f"\n{'='*80}")
        print("STATISTICS:")
        print(f"{'='*80}\n")
        
        avg_relevant_per_user = np.mean([len(self.ground_truth[uid]) for uid in self.ground_truth])
        print(f"Average relevant items per user: {avg_relevant_per_user:.2f}")
        
        total_relevant = sum(len(v) for v in self.ground_truth.values())
        print(f"Total relevant relationships: {total_relevant}")
        
        avg_recs_per_user = np.mean([len(recs) for recs in all_recommendations]) if all_recommendations else 0
        print(f"Average recommendations per user: {avg_recs_per_user:.2f}")
        
        return {
            'ndcg': {k: np.mean(metrics['ndcg'][k]) for k in k_values},
            'precision': {k: np.mean(metrics['precision'][k]) for k in k_values},
            'recall': {k: np.mean(metrics['recall'][k]) for k in k_values},
            'map': map_mean,
            'coverage': coverage_score,
            'diversity': diversity_score
        }
    
    def compare_methods(self, methods: List[str] = ["hybrid", "similar", "collaborative", "complementary"]):
        """Compare different recommendation methods."""
        print(f"\n{'='*80}")
        print("COMPARING RECOMMENDATION METHODS")
        print(f"{'='*80}\n")
        
        results = {}
        
        for method in methods:
            print(f"\n{'='*80}")
            print(f"Method: {method.upper()}")
            print(f"{'='*80}")
            results[method] = self.evaluate(method=method, k_values=[5, 10])
        
        # Comparison table
        print(f"\n{'='*80}")
        print("COMPARISON TABLE")
        print(f"{'='*80}\n")
        
        print(f"{'Method':<15} {'NDCG@10':<12} {'Precision@10':<15} {'Recall@10':<12} {'MAP':<10}")
        print("-" * 80)
        
        for method in methods:
            if method in results:
                r = results[method]
                print(f"{method:<15} {r['ndcg'][10]:<12.4f} {r['precision'][10]:<15.4f} {r['recall'][10]:<12.4f} {r['map']:<10.4f}")
        
        return results

def main():
    """Main evaluation function."""
    evaluator = RecommendationEvaluator()
    
    # Evaluate hybrid method
    evaluator.evaluate(method="hybrid", k_values=[5, 10, 20])
    
    # Compare all methods
    print("\n\n")
    evaluator.compare_methods(["hybrid", "similar", "collaborative", "complementary"])

if __name__ == "__main__":
    main()

