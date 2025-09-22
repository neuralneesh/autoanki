import os
import time
import pandas as pd
import tiktoken
from tqdm import tqdm
from dotenv import load_dotenv
import openai

# Load API key from .env
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
assert OPENAI_API_KEY, "OPENAI_API_KEY not found in .env"
openai.api_key = OPENAI_API_KEY

# Config
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_ENCODING = "cl100k_base"
BATCH_SIZE = 50
INPUT_PATH = "./anki.txt"
OUTPUT_PATH = "./anki_embeddings.csv"

def load_dataset(input_datapath):
    """Load anki.txt, keep guid + all fields joined into 'card' text"""
    assert os.path.exists(input_datapath), f"{input_datapath} does not exist."
    raw = pd.read_csv(
        input_datapath,
        sep="\t",
        header=None,
        comment="#",
        engine="python",
        dtype=str,
        na_filter=False,
    )

    # first col = guid, rest = note fields
    raw.rename(columns={0: "guid"}, inplace=True)
    # join all remaining fields into a single string per row
    raw["card"] = raw.iloc[:, 1:].astype(str).agg(" ".join, axis=1)

    df = raw[["guid", "card"]].copy()
    return df

def add_token_counts(df, encoding):
    df["tokens"] = df.card.apply(lambda x: len(encoding.encode(str(x))))
    return df

def batched_embeddings(df, batch_size=BATCH_SIZE, resume=True):
    """Embed in batches, save incrementally, resume if file exists"""
    done_guids = set()
    if resume and os.path.exists(OUTPUT_PATH):
        old = pd.read_csv(OUTPUT_PATH)
        done_guids = set(old["guid"].tolist())
        print(f"Resuming: {len(done_guids)} cards already embedded.")

    mode = "a" if done_guids else "w"

    with open(OUTPUT_PATH, mode, newline="", encoding="utf-8") as f:
        if not done_guids:
            f.write("guid,card,tokens,emb\n")

        for start in tqdm(range(0, len(df), batch_size), desc="Embedding batches"):
            end = start + batch_size
            batch_df = df.iloc[start:end]

            # skip already processed
            batch_df = batch_df[~batch_df["guid"].isin(done_guids)]
            if batch_df.empty:
                continue

            texts = batch_df["card"].astype(str).tolist()

            try:
                resp = openai.Embedding.create(model=EMBEDDING_MODEL, input=texts)
            except Exception as e:
                print(f"Error on batch {start}:{end} → {e}, retrying in 10s")
                time.sleep(10)
                resp = openai.Embedding.create(model=EMBEDDING_MODEL, input=texts)

            batch_embeddings = [item["embedding"] for item in resp["data"]]
            batch_df = batch_df.copy()
            batch_df["emb"] = batch_embeddings

            batch_df.to_csv(f, header=False, index=False)

            time.sleep(0.2)

def main():
    df = load_dataset(INPUT_PATH)
    encoding = tiktoken.get_encoding(EMBEDDING_ENCODING)
    df = add_token_counts(df, encoding)

    batched_embeddings(df)

    print(f"✅ Embeddings written to {OUTPUT_PATH}")

if __name__ == "__main__":
    main()
