import os
import pandas as pd
import numpy as np
from openai import OpenAI
from tqdm import tqdm
from dotenv import load_dotenv
load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# ---------- Helpers ----------
def load_embeddings(path):
    """Load embeddings CSV into DataFrame with numpy arrays parsed."""
    def parse_emb(x):
        try:
            return np.array(eval(x)) if isinstance(x, str) else np.array(x)
        except Exception:
            return np.array([])
    
    df = pd.read_csv(path)
    df["emb"] = df["emb"].apply(parse_emb)
    return df

def cosine_similarity(vec_a, vec_b):
    """Cosine similarity between two vectors."""
    if vec_a.size == 0 or vec_b.size == 0:
        return -1
    return np.dot(vec_a, vec_b) / (np.linalg.norm(vec_a) * np.linalg.norm(vec_b))

def embed_objectives(path):
    """Embed learning objectives using OpenAI API."""
    df = pd.read_csv(path)
    df["emb"] = None
    
    for idx, row in tqdm(df.iterrows(), total=len(df), desc="Embedding objectives"):
        try:
            resp = client.embeddings.create(
                model="text-embedding-3-small",
                input=row["learning_objective"]
            )
            df.at[idx, "emb"] = resp.data[0].embedding
        except Exception as e:
            print(f"Error embedding row {idx}: {e}")
            df.at[idx, "emb"] = []
    
    return df

def assign_tag(score):
    if score >= 70:
        return "learning::1_highly_relevant"
    elif score >= 40:
        return "learning::2_moderately_relevant"
    else:
        return "learning::3_low_relevance"


def match_cards(emb_df, obj_df):
    results = []
    for _, obj in tqdm(obj_df.iterrows(), total=len(obj_df), desc="Matching cards"):
        # objective embedding
        obj_emb = np.array(obj["emb"])

        # compute cosine similarities
        emb_df["cosine_sim"] = emb_df["emb"].apply(lambda x: cosine_similarity(obj_emb, x))

        # pick the best matching card
        best_match = emb_df.loc[emb_df["cosine_sim"].idxmax()]

        # normalize cosine similarity to 0–100 score
        score = int(((best_match["cosine_sim"] + 1) / 2) * 100)

        results.append({
            "guid": best_match["guid"],
            "card": best_match["card"],
            "cosine_sim": best_match["cosine_sim"],
            "score": score,
            "objective": obj["learning_objective"],
            "tag": assign_tag(score)
        })

    return results
# ---------- Main ----------
def main(embeddings_path, objectives_path, output_path="learning_cards.csv"):
    emb_df = load_embeddings(embeddings_path)
    obj_df = embed_objectives(objectives_path)
    results = match_cards(emb_df, obj_df)
    results_df = pd.DataFrame(results)
    results_df.to_csv(output_path, index=False)
    print(f"✅ Saved matched cards to {output_path}")

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage: python select_cards.py anki_embeddings.csv learning_objectives.csv")
        sys.exit(1)
    
    main(sys.argv[1], sys.argv[2])
