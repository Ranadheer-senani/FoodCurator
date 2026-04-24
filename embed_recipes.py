import os
import numpy as np
import psycopg2
from psycopg2.extras import execute_values
from sentence_transformers import SentenceTransformer
from tqdm import tqdm
from dotenv import load_dotenv
import torch

load_dotenv()
DB = os.environ["DATABASE_URL"]

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_VERSION = "v1"
DIM = 384

def build_text(title, ingredients, directions):
    # Keep it short-ish; directions can be huge
    parts = []
    if title: parts.append(title)
    if ingredients: parts.append("Ingredients: " + ingredients[:800])
    if directions: parts.append("Directions: " + directions[:800])
    return "\n".join(parts)

def main(batch_size=256, max_rows=None):
    model = SentenceTransformer(MODEL_NAME)
    if torch.cuda.is_available():
        model.to('cuda')

    with psycopg2.connect(DB) as conn:
        with conn.cursor() as cur:
            cur.execute("SET statement_timeout = '0';")
        conn.commit()

        # count candidates
        with conn.cursor() as cur:
            cur.execute("""
                SELECT count(*)
                FROM recipes r
                LEFT JOIN recipe_embeddings e ON e.recipe_id = r.id
                WHERE e.recipe_id IS NULL
            """)
            total = cur.fetchone()[0]
        if max_rows is not None:
            total = min(total, max_rows)

        pbar = tqdm(total=total, desc="Embedding recipes", unit="recipes")

        done = 0
        last_id = 0

        while done < total:
            fetch_n = min(5000, total - done)

            with conn.cursor() as cur:
                cur.execute("""
                    SELECT r.id, r.title, r.ingredients, r.directions
                    FROM recipes r
                    LEFT JOIN recipe_embeddings e ON e.recipe_id = r.id
                    WHERE e.recipe_id IS NULL
                      AND r.id > %s
                    ORDER BY r.id
                    LIMIT %s
                """, (last_id, fetch_n))
                rows = cur.fetchall()

            if not rows:
                break

            ids = [r[0] for r in rows]
            texts = [build_text(r[1], r[2], r[3]) for r in rows]

            embeddings = model.encode(
                texts,
                batch_size=batch_size,
                show_progress_bar=False,
                normalize_embeddings=True
            )
            embeddings = np.asarray(embeddings, dtype=np.float32)

            data = []
            for rid, emb in zip(ids, embeddings):
                # pgvector expects something like '[0.1,0.2,...]'
                vec = "[" + ",".join(f"{x:.6f}" for x in emb.tolist()) + "]"
                data.append((rid, vec, MODEL_NAME, MODEL_VERSION))

            with conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO recipe_embeddings (recipe_id, embedding, model_name, model_version)
                    VALUES %s
                    ON CONFLICT (recipe_id)
                    DO UPDATE SET
                      embedding = EXCLUDED.embedding,
                      model_name = EXCLUDED.model_name,
                      model_version = EXCLUDED.model_version,
                      updated_at = now()
                    """,
                    data,
                    page_size=2000
                )
            conn.commit()

            last_id = ids[-1]
            done += len(ids)
            pbar.update(len(ids))

        pbar.close()

    print("Done embedding.")

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--max_rows", type=int, default=None)
    args = ap.parse_args()
    main(batch_size=args.batch, max_rows=args.max_rows)