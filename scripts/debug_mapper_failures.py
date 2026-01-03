import logging
import sys
import pickle
import numpy as np
from pathlib import Path
from vertexai.language_models import TextEmbeddingModel

# Setup minimal logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("DebugMapper")

def debug_mapper():
    kb_path = Path("data/knowledge_base.pkl")
    if not kb_path.exists():
        print("❌ KB not found.")
        return

    print(f"Loading KB from {kb_path}...")
    with open(kb_path, "rb") as f:
        kb_data = pickle.load(f)
    
    factors = [item[0] for item in kb_data]
    embeddings = np.array([item[1] for item in kb_data])
    print(f"Loaded {len(factors)} factors.")

    model = TextEmbeddingModel.from_pretrained("text-embedding-004")

    queries = [
        ("Gaz Naturel", "EUR"), 
        ("Electricity (Facturé)", "kWh"),
        ("Semences d'endives", "EUR"), 
        ("Carburant (Essence/Diesel)", "EUR")
    ]

    for label, unit in queries:
        print(f"\n--- Testing: '{label}' ({unit}) ---")
        try:
            emb = model.get_embeddings([label])[0].values
            query_vec = np.array(emb)
            
            # Compute all scores
            norm_q = np.linalg.norm(query_vec)
            norm_db = np.linalg.norm(embeddings, axis=1)
            scores = np.dot(embeddings, query_vec) / (norm_db * norm_q)
            
            # Top 5
            top_k_idx = np.argsort(scores)[::-1][:5]
            
            print(f"Top 5 Matches:")
            for idx in top_k_idx:
                score = scores[idx]
                f = factors[idx]
                print(f"   {score:.4f} | {f.name} (Unit: {f.unit}, Cat: {f.category_path})")
                
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    debug_mapper()
