import os
import json
import numpy as np
import psycopg2
from psycopg2.extras import execute_values
from sentence_transformers import SentenceTransformer

from fastapi import FastAPI, Body
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

DB = os.environ["DATABASE_URL"]
model = SentenceTransformer('all-MiniLM-L6-v2')
app = FastAPI()

# CORS — must be added immediately after app creation
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000","http://127.0.0.1:3000",],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Helper ───────────────────────────────────────────────────────────────────

def get_conn():
    return psycopg2.connect(DB)

def parse_embedding(raw) -> np.ndarray:
    """
    pgvector returns embeddings as a string like '[0.1,0.2,...]'
    or sometimes as a list. This handles both.
    """
    if isinstance(raw, str):
        return np.array(json.loads(raw), dtype=np.float32)
    elif isinstance(raw, list):
        return np.array(raw, dtype=np.float32)
    else:
        # already numpy or similar
        return np.array(raw, dtype=np.float32)

def update_user_embedding(user_id: int):
    conn = get_conn()

    with conn.cursor() as cur:
        cur.execute("""
            SELECT e.embedding
            FROM interactions i
            JOIN recipe_embeddings e ON i.recipe_id = e.recipe_id
            WHERE i.user_id = %s SELECT e.embedding, i.action
            LIMIT 50
        """, (user_id,))
        positives = cur.fetchall()

        cur.execute("""
            SELECT e.embedding
            FROM interactions i
            JOIN recipe_embeddings e ON i.recipe_id = e.recipe_id
            WHERE i.user_id = %s AND i.action = 'skip'
            LIMIT 50
        """, (user_id,))
        negatives = cur.fetchall()

    conn.close()

    if not positives:
        return

    pos_vecs = []
    for emb, action in positives:
        vec = parse_embedding(emb)
        weight = 2.0 if action == "cook" else 1.0
        pos_vecs.append(vec * weight)

    pos_vecs = np.array(pos_vecs, dtype=np.float32)
    pos_mean = pos_vecs.mean(axis=0)

    # Parse string → numpy
    # pos_vecs = np.array([parse_embedding(p[0]) for p in positives], dtype=np.float32)
    # pos_mean = pos_vecs.mean(axis=0)

    if negatives:
        neg_vecs = np.array([parse_embedding(n[0]) for n in negatives], dtype=np.float32)
        neg_mean = neg_vecs.mean(axis=0)
    else:
        neg_mean = np.zeros_like(pos_mean)

    new_embedding = 0.8 * pos_mean - 0.2 * neg_mean

    # Normalize for cosine similarity
    norm = np.linalg.norm(new_embedding)
    if norm == 0:
        return
    new_embedding = new_embedding / norm

    vec_str = "[" + ",".join(f"{x:.6f}" for x in new_embedding.tolist()) + "]"

    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO user_embeddings (user_id, embedding, model_name, model_version)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (user_id)
            DO UPDATE SET
              embedding = EXCLUDED.embedding,
              updated_at = now()
        """, (user_id, vec_str, "user-v1", "v1"))
    conn.commit()
    conn.close()


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.get("/feed")
def get_feed(user_id: int, limit: int = 10):
    conn = get_conn()

    with conn.cursor() as cur:
        cur.execute("""
            SELECT embedding FROM user_embeddings WHERE user_id = %s
        """, (user_id,))
        result = cur.fetchone()

        if not result:
            cur.execute("""
                SELECT id, title, ingredients
                FROM recipes ORDER BY random() LIMIT %s
            """, (limit,))
            rows = cur.fetchall()
            conn.close()
            return [{"id": r[0], "title": r[1], "ingredients": r[2]} for r in rows]

        user_embedding = result[0]

        cur.execute("""
            SELECT r.id, r.title, r.ingredients,
                   1 - (e.embedding <=> %s) AS score
            FROM recipe_embeddings e
            JOIN recipes r ON r.id = e.recipe_id
            ORDER BY e.embedding <=> %s
            LIMIT %s
        """, (user_embedding, user_embedding, limit))

        rows = cur.fetchall()

    conn.close()
    return [
        {"id": r[0], "title": r[1], "ingredients": r[2], "score": float(r[3])}
        for r in rows
    ]


@app.post("/interact")
def interact(
    user_id: int = Body(...),
    recipe_id: int = Body(...),
    action: str = Body(...),
    value: dict = Body(default={})
):
    conn = get_conn()

    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO interactions (user_id, recipe_id, action, value_json)
            VALUES (%s, %s, %s, %s)
        """, (user_id, recipe_id, action, json.dumps(value)))

    conn.commit()
    conn.close()

    update_user_embedding(user_id)

    return {"status": "ok"}


@app.post("/search")
def search(user_id: int = Body(...), ingredients: list[str] = Body(...)):

    query = ", ".join(ingredients)
    embedding = model.encode(query).tolist()
    vec = "[" + ",".join(map(str, embedding)) + "]"

    conn = get_conn()

    with conn.cursor() as cur:
        # get user embedding
        cur.execute("""
            SELECT embedding FROM user_embeddings WHERE user_id = %s
        """, (user_id,))
        user = cur.fetchone()

        if user:
            user_vec = user[0]

            cur.execute("""
                SELECT r.id, r.title,
                       (0.7 * (e.embedding <=> %s) +
                        0.3 * (e.embedding <=> %s)) AS score
                FROM recipe_embeddings e
                JOIN recipes r ON r.id = e.recipe_id
                ORDER BY score ASC
                LIMIT 10
            """, (vec, user_vec))

        else:
            cur.execute("""
                SELECT r.id, r.title
                FROM recipe_embeddings e
                JOIN recipes r ON r.id = e.recipe_id
                ORDER BY e.embedding <=> %s
                LIMIT 10
            """, (vec,))

        rows = cur.fetchall()

    conn.close()

    return [{"id": r[0], "title": r[1]} for r in rows]


@app.get("/recipe/{recipe_id}")
def get_recipe(recipe_id: int):
    conn = get_conn()

    with conn.cursor() as cur:
        cur.execute("""
            SELECT id, title, ingredients, directions
            FROM recipes
            WHERE id = %s
        """, (recipe_id,))
        r = cur.fetchone()

    conn.close()

    if not r:
        return {"error": "not found"}

    return {
        "id": r[0],
        "title": r[1],
        "ingredients": r[2],
        "directions": r[3],
    }

@app.get("/ingredients/suggest")
def suggest_ingredients():
    return [
        "chicken",
        "rice",
        "eggs",
        "garlic",
        "onion",
        "tomato",
        "cheese",
        "milk",
        "flour",
        "potato",
        "spinach",
        "noodles"
    ]