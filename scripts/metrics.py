#!/usr/bin/env python3
"""
Recommendation System Metrics Calculator
Calculates NDCG@K, Precision@K, Recall@K, MAP, Coverage, Diversity, etc.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import json
import subprocess
from typing import List, Dict, Set
from collections import defaultdict
import math

BASE_URL = "http://localhost:8000"

def api_get(endpoint: str, params: Dict = None) -> Dict:
    """Make API GET request using curl."""
    url = f"{BASE_URL}{endpoint}"
    
    if params:
        query_string = "&".join([f"{k}={v}" for k, v in params.items()])
        url = f"{url}?{query_string}"
    
    try:
        result = subprocess.run(["curl", "-s", url], capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            return json.loads(result.stdout)
        return {}
    except Exception as e:
        return {}

def mean(values: List[float]) -> float:
    """Calculate mean."""
    return sum(values) / len(values) if values else 0.0

def std(values: List[float]) -> float:
    """Calculate standard deviation."""
    if not values:
        return 0.0
    m = mean(values)
    variance = sum((x - m) ** 2 for x in values) / len(values)
    return math.sqrt(variance)

class RecommendationMetrics:
    """Calculate recommendation metrics."""
    
    def __init__(self):
        self.users = []
        self.ground_truth = {}
        
    def load_data(self):
        """Load users and ground truth."""
        print("Loading data...")
        
        # Load users
        users_data = api_get("/api/users")
        if users_data and isinstance(users_data, list):
            self.users = users_data
            print(f"✅ Loaded {len(self.users)} users")
        else:
            print("❌ Failed to load users")
            return False
        
        # Load ground truth from ALL contributions
        print("Loading ground truth from ALL contributions...")
        self.ground_truth = defaultdict(set)
        
        # Get all contributions from API
        contributions_data = api_get("/api/contributions/all")
        
        if contributions_data and 'contributions' in contributions_data:
            contributions = contributions_data['contributions']
            print(f"Found {len(contributions)} contributions")
            
            # Build ground truth: if user A contributed to repo owned by user B,
            # then user B should recommend user A (and potentially vice versa)
            user_map = {u['username']: str(u['id']) for u in self.users}
            
            for contrib in contributions:
                contributor_id = contrib.get('user_id')
                owner_id = contrib.get('owner_id')
                
                if contributor_id and owner_id and contributor_id != owner_id:
                    # Owner should recommend the contributor
                    self.ground_truth[owner_id].add(contributor_id)
                    # Also add bidirectional (contributor might recommend owner)
                    self.ground_truth[contributor_id].add(owner_id)
        else:
            print("⚠️  Could not load contributions from API, using fallback...")
            # Fallback: use manual relationships
            user_map = {u['username']: str(u['id']) for u in self.users}
            
            if 'raazifaisal' in user_map and 'shahzil' in user_map:
                self.ground_truth[user_map['raazifaisal']].add(user_map['shahzil'])
                self.ground_truth[user_map['shahzil']].add(user_map['raazifaisal'])
            
            if 'raazifaisal' in user_map and 'diya' in user_map:
                self.ground_truth[user_map['diya']].add(user_map['raazifaisal'])
            
            if 'sreevallabh' in user_map and 'raazifaisal' in user_map:
                self.ground_truth[user_map['sreevallabh']].add(user_map['raazifaisal'])
        
        total_relationships = sum(len(v) for v in self.ground_truth.values())
        users_with_gt = len([u for u in self.ground_truth if self.ground_truth[u]])
        
        print(f"✅ Loaded {total_relationships} ground truth relationships")
        print(f"✅ {users_with_gt}/{len(self.users)} users have ground truth")
        
        # Print details
        for user in self.users:
            user_id = str(user['id'])
            if user_id in self.ground_truth and self.ground_truth[user_id]:
                relevant_count = len(self.ground_truth[user_id])
                print(f"   {user['username']}: {relevant_count} relevant relationships")
        
        if total_relationships == 0:
            print("⚠️  Warning: No ground truth found!")
            return False
        
        return True
    
    def dcg(self, scores: List[float], k: int = None) -> float:
        """Calculate Discounted Cumulative Gain."""
        if k is None:
            k = len(scores)
        scores = scores[:k]
        return sum(score / math.log2(i + 2) for i, score in enumerate(scores))
    
    def ndcg_at_k(self, recommended: List[str], relevant: Set[str], k: int = 10) -> float:
        """Calculate NDCG@K."""
        if not relevant:
            return 0.0
        
        scores = [1.0 if rec_id in relevant else 0.0 for rec_id in recommended[:k]]
        dcg = self.dcg(scores, k)
        
        ideal_scores = [1.0] * min(len(relevant), k) + [0.0] * max(0, k - len(relevant))
        ideal_dcg = self.dcg(ideal_scores, k)
        
        return dcg / ideal_dcg if ideal_dcg > 0 else 0.0
    
    def precision_at_k(self, recommended: List[str], relevant: Set[str], k: int = 10) -> float:
        """Calculate Precision@K."""
        if k == 0:
            return 0.0
        recommended_k = set(recommended[:k])
        return len(relevant & recommended_k) / k
    
    def recall_at_k(self, recommended: List[str], relevant: Set[str], k: int = 10) -> float:
        """Calculate Recall@K."""
        if not relevant:
            return 0.0
        recommended_k = set(recommended[:k])
        return len(relevant & recommended_k) / len(relevant)
    
    def mean_average_precision(self, recommended: List[str], relevant: Set[str]) -> float:
        """Calculate Mean Average Precision."""
        if not relevant:
            return 0.0
        
        precisions = []
        relevant_count = 0
        
        for i, rec_id in enumerate(recommended):
            if rec_id in relevant:
                relevant_count += 1
                precisions.append(relevant_count / (i + 1))
        
        return sum(precisions) / len(relevant) if precisions else 0.0
    
    def evaluate_method(self, method: str = "hybrid", k_values: List[int] = [5, 10, 20]):
        """Evaluate a recommendation method."""
        print(f"\n{'='*80}")
        print(f"EVALUATING: {method.upper()}")
        print(f"{'='*80}\n")
        
        metrics = {
            'ndcg': defaultdict(list),
            'precision': defaultdict(list),
            'recall': defaultdict(list),
            'map': []
        }
        
        all_recommended_users = set()
        all_recommendations = []
        evaluated_users = 0
        
        for user in self.users:
            user_id = str(user['id'])
            username = user.get('username', 'unknown')
            
            # Get recommendations for ALL users
            recs = api_get("/api/recommend/collaborators", {
                "user_id": user_id,
                "method": method,
                "limit": str(max(k_values))
            })
            
            if not recs or not isinstance(recs, list):
                print(f"⚠️  No recommendations for {username}")
                continue
            
            recommended = [rec['user']['id'] for rec in recs]
            all_recommended_users.update(recommended)
            all_recommendations.append(recommended)
            
            # Only calculate metrics if we have ground truth
            if user_id in self.ground_truth and self.ground_truth[user_id]:
                relevant = self.ground_truth[user_id]
                
                # Calculate metrics
                for k in k_values:
                    metrics['ndcg'][k].append(self.ndcg_at_k(recommended, relevant, k))
                    metrics['precision'][k].append(self.precision_at_k(recommended, relevant, k))
                    metrics['recall'][k].append(self.recall_at_k(recommended, relevant, k))
                
                metrics['map'].append(self.mean_average_precision(recommended, relevant))
                evaluated_users += 1
            else:
                print(f"⚠️  No ground truth for {username}, skipping metrics (but recommendations generated)")
        
        # Print results
        print(f"Evaluated {evaluated_users} users\n")
        
        print("METRICS BY K:")
        print("-" * 80)
        for k in k_values:
            ndcg_vals = metrics['ndcg'][k]
            prec_vals = metrics['precision'][k]
            rec_vals = metrics['recall'][k]
            
            print(f"\nK = {k}:")
            print(f"  NDCG@{k}:     {mean(ndcg_vals):.4f} (std: {std(ndcg_vals):.4f})")
            print(f"  Precision@{k}: {mean(prec_vals):.4f} (std: {std(prec_vals):.4f})")
            print(f"  Recall@{k}:    {mean(rec_vals):.4f} (std: {std(rec_vals):.4f})")
        
        print(f"\n{'='*80}")
        print("OVERALL METRICS:")
        print(f"{'='*80}\n")
        
        map_vals = metrics['map']
        print(f"Mean Average Precision (MAP): {mean(map_vals):.4f} (std: {std(map_vals):.4f})")
        
        all_user_ids = {str(u['id']) for u in self.users}
        coverage = len(all_recommended_users) / len(all_user_ids) if all_user_ids else 0.0
        print(f"Coverage: {coverage:.4f} ({len(all_recommended_users)}/{len(all_user_ids)} users)")
        
        # Diversity (average pairwise Jaccard distance)
        diversity_scores = []
        for i in range(len(all_recommendations)):
            for j in range(i + 1, len(all_recommendations)):
                set_i = set(all_recommendations[i])
                set_j = set(all_recommendations[j])
                intersection = len(set_i & set_j)
                union = len(set_i | set_j)
                distance = 1.0 - (intersection / union if union > 0 else 0.0)
                diversity_scores.append(distance)
        
        diversity = mean(diversity_scores) if diversity_scores else 0.0
        print(f"Diversity: {diversity:.4f}")
        
        # Statistics
        print(f"\n{'='*80}")
        print("STATISTICS:")
        print(f"{'='*80}\n")
        
        avg_relevant = mean([len(self.ground_truth[uid]) for uid in self.ground_truth])
        print(f"Average relevant items per user: {avg_relevant:.2f}")
        
        total_relevant = sum(len(v) for v in self.ground_truth.values())
        print(f"Total relevant relationships: {total_relevant}")
        
        avg_recs = mean([len(recs) for recs in all_recommendations]) if all_recommendations else 0
        print(f"Average recommendations per user: {avg_recs:.2f}")
        
        return {
            'method': method,
            'ndcg': {k: mean(metrics['ndcg'][k]) for k in k_values},
            'precision': {k: mean(metrics['precision'][k]) for k in k_values},
            'recall': {k: mean(metrics['recall'][k]) for k in k_values},
            'map': mean(map_vals),
            'coverage': coverage,
            'diversity': diversity
        }
    
    def compare_methods(self, methods: List[str] = ["hybrid", "similar", "collaborative", "complementary"]):
        """Compare different methods."""
        print(f"\n{'='*80}")
        print("COMPARING RECOMMENDATION METHODS")
        print(f"{'='*80}\n")
        
        results = {}
        for method in methods:
            results[method] = self.evaluate_method(method, k_values=[5, 10, 20])
        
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
        
        # Add coverage and diversity to results
        for method in methods:
            if method in results:
                # Get coverage and diversity from last evaluation
                results[method]['coverage'] = results[method].get('coverage', 0.0)
                results[method]['diversity'] = results[method].get('diversity', 0.0)
        
        return results

def save_metrics_to_file(results: Dict, filename: str = "recommendation_metrics.json"):
    """Save metrics results to JSON file."""
    import json
    from datetime import datetime
    
    output = {
        "timestamp": datetime.now().isoformat(),
        "evaluation_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "results": results
    }
    
    filepath = os.path.join(os.path.dirname(__file__), "..", filename)
    
    try:
        with open(filepath, 'w') as f:
            json.dump(output, f, indent=2)
        print(f"\n✅ Metrics saved to: {filepath}")
        return filepath
    except Exception as e:
        print(f"❌ Error saving metrics: {e}")
        return None

def save_metrics_to_csv(results: Dict, filename: str = "recommendation_metrics.csv"):
    """Save metrics results to CSV file."""
    import csv
    from datetime import datetime
    
    filepath = os.path.join(os.path.dirname(__file__), "..", filename)
    
    try:
        with open(filepath, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["Method", "NDCG@5", "NDCG@10", "NDCG@20", "Precision@5", "Precision@10", 
                           "Precision@20", "Recall@5", "Recall@10", "Recall@20", "MAP", "Coverage", "Diversity"])
            
            for method, metrics in results.items():
                writer.writerow([
                    method,
                    metrics.get('ndcg', {}).get(5, 0),
                    metrics.get('ndcg', {}).get(10, 0),
                    metrics.get('ndcg', {}).get(20, 0),
                    metrics.get('precision', {}).get(5, 0),
                    metrics.get('precision', {}).get(10, 0),
                    metrics.get('precision', {}).get(20, 0),
                    metrics.get('recall', {}).get(5, 0),
                    metrics.get('recall', {}).get(10, 0),
                    metrics.get('recall', {}).get(20, 0),
                    metrics.get('map', 0),
                    metrics.get('coverage', 0),
                    metrics.get('diversity', 0)
                ])
        
        print(f"✅ Metrics saved to CSV: {filepath}")
        return filepath
    except Exception as e:
        print(f"❌ Error saving CSV: {e}")
        return None

def main():
    """Main function."""
    metrics = RecommendationMetrics()
    
    if not metrics.load_data():
        print("Failed to load data. Exiting.")
        return
    
    # Compare all methods and get results
    print("\n\n")
    results = metrics.compare_methods(["hybrid", "similar", "collaborative", "complementary"])
    
    # Save to files
    if results:
        print(f"\n{'='*80}")
        print("SAVING METRICS TO FILES")
        print(f"{'='*80}\n")
        
        save_metrics_to_file(results, "recommendation_metrics.json")
        save_metrics_to_csv(results, "recommendation_metrics.csv")

if __name__ == "__main__":
    main()

