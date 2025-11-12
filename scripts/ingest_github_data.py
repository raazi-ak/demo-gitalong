#!/usr/bin/env python3
"""
Orchestration script for end-to-end GitHub data pipeline.

Usage:
    python scripts/ingest_github_data.py --usernames user1 user2 --repos owner/repo1 owner/repo2
"""

import argparse
import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db.connection import connect_to_mongo
from app.services.data_ingestion import data_ingestion_service
from app.services.code_parser import code_parser
from app.services.commit_analyzer import commit_analyzer
from app.services.graph_builder import graph_builder
from app.services.codebert_embeddings import get_codebert
from app.services.gnn_embeddings import gnn_embeddings
from app.services.embedding_fusion import embedding_fusion
from app.db.models import Repository, CodeFile, Commit
from app.core.logger import logger

def main():
    parser = argparse.ArgumentParser(description="Ingest GitHub data and build recommendation system")
    parser.add_argument("--usernames", nargs="+", help="GitHub usernames to ingest", default=[])
    parser.add_argument("--repos", nargs="+", help="Repository full names (owner/repo)", default=[])
    parser.add_argument("--skip-parse", action="store_true", help="Skip code parsing")
    parser.add_argument("--skip-graph", action="store_true", help="Skip graph building")
    parser.add_argument("--skip-embeddings", action="store_true", help="Skip embedding generation")
    
    args = parser.parse_args()
    
    if not args.usernames and not args.repos:
        print("Error: Must provide at least one username or repository")
        parser.print_help()
        sys.exit(1)
    
    # Connect to MongoDB
    print("Connecting to MongoDB...")
    connect_to_mongo()
    
    try:
        # Step 1: Ingest users and repositories
        print("\n=== Step 1: Ingesting GitHub Data ===")
        
        for username in args.usernames:
            print(f"Ingesting user: {username}")
            repos = data_ingestion_service.ingest_user_repositories(username, limit=10)
            print(f"  Ingested {len(repos)} repositories")
        
        for repo_full_name in args.repos:
            print(f"Ingesting repository: {repo_full_name}")
            result = data_ingestion_service.ingest_full_repository(repo_full_name)
            if result.get("repository"):
                print(f"  Commits: {result.get('commits', 0)}")
                print(f"  Files: {result.get('files', 0)}")
        
        # Step 2: Parse code files
        if not args.skip_parse:
            print("\n=== Step 2: Parsing Code Files ===")
            code_files = CodeFile.objects()
            parsed_count = 0
            total = code_files.count()
            
            for idx, code_file in enumerate(code_files, 1):
                try:
                    analysis = code_parser.parse_file(code_file)
                    if analysis:
                        parsed_count += 1
                    if idx % 10 == 0:
                        print(f"  Parsed {idx}/{total} files...")
                except Exception as e:
                    logger.warning(f"Error parsing file {code_file.path}: {e}")
            
            print(f"  Parsed {parsed_count} code files")
        
        # Step 3: Build graph
        if not args.skip_graph:
            print("\n=== Step 3: Building Neo4j Graph ===")
            graph_builder.build_full_graph()
            print("  Graph built successfully")
        
        # Step 4: Generate embeddings
        if not args.skip_embeddings:
            print("\n=== Step 4: Generating Embeddings ===")
            
            # CodeBERT embeddings
            print("  Generating CodeBERT embeddings...")
            codebert = get_codebert()
            repos = Repository.objects()
            codebert_count = 0
            
            for repo in repos:
                try:
                    codebert.embed_repository(repo)
                    codebert_count += 1
                except Exception as e:
                    logger.warning(f"Error embedding repo {repo.full_name}: {e}")
            
            print(f"    Generated CodeBERT embeddings for {codebert_count} repositories")
            
            # GNN embeddings
            print("  Generating GNN embeddings...")
            gnn_count = gnn_embeddings.generate_and_store()
            print(f"    Generated GNN embeddings for {gnn_count} nodes")
            
            # Fuse embeddings
            print("  Fusing embeddings...")
            fused_count = 0
            for repo in repos:
                try:
                    embedding_fusion.fuse_repo_embeddings(str(repo.id))
                    fused_count += 1
                except Exception as e:
                    logger.warning(f"Error fusing embeddings: {e}")
            
            print(f"    Fused embeddings for {fused_count} repositories")
        
        print("\n=== Pipeline Completed Successfully ===")
        print(f"  Users: {len(args.usernames)}")
        print(f"  Repositories: {len(args.repos) + sum(len(data_ingestion_service.ingest_user_repositories(u, limit=0)) for u in args.usernames)}")
        
    except Exception as e:
        logger.error(f"Pipeline failed: {e}")
        print(f"\nError: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()

