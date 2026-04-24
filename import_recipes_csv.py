import os, json, ast
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from tqdm import tqdm
from dotenv import load_dotenv

load_dotenv()
DB = os.environ["DATABASE_URL"]

REQUIRED_COLS = ["title", "ingredients", "directions", "link", "source", "NER"]

def parse_maybe_list_or_json(x):
    """
    Handles cases like:
      - '["a","b"]' (JSON)
      - "['a', 'b']" (python literal)
      - plain string
      - NaN
    Returns: (text_repr, jsonb_or_none)
    """
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None, None
    if not isinstance(x, str):
        x = str(x)

    s = x.strip()
    if not s:
        return None, None

    # Try JSON
    try:
        obj = json.loads(s)
        return s, obj
    except Exception:
        pass

    # Try python literal
    try:
        obj = ast.literal_eval(s)
        # Only store as JSONB if it's list/dict-like
        if isinstance(obj, (list, dict)):
            return s, obj
    except Exception:
        pass

    # Fallback: keep as text only
    return s, None

def main(csv_path: str = 'full_dataset.csv', limit_rows: int = 100_000, chunk_size: int = 10_000):
    total_inserted = 0

    with psycopg2.connect(DB) as conn:
        with conn.cursor() as cur:
            cur.execute("SET statement_timeout = '0';")
        conn.commit()

        # Read in chunks to avoid RAM blowup
        reader = pd.read_csv(
            csv_path,
            chunksize=chunk_size,
            dtype=str,
            on_bad_lines="skip",   # if your CSV is messy; remove if clean
            engine="python"        # more tolerant with quotes/newlines
        )

        pbar = tqdm(total=limit_rows, desc="Importing rows", unit="rows")

        for df in reader:
            # Ensure required columns exist
            missing = [c for c in REQUIRED_COLS if c not in df.columns]
            if missing:
                raise ValueError(f"Missing columns in CSV: {missing}. Found: {list(df.columns)}")

            # Keep only required columns, normalize nulls
            df = df[REQUIRED_COLS].fillna("")

            rows = []
            for _, r in df.iterrows():
                title = (r["title"] or "").strip()
                if not title:
                    continue

                ingredients_text, _ = parse_maybe_list_or_json(r["ingredients"])
                directions_text, _ = parse_maybe_list_or_json(r["directions"])
                link = (r["link"] or "").strip() or None
                source = (r["source"] or "").strip() or None
                _, ner_obj = parse_maybe_list_or_json(r["NER"])

                rows.append((title, ingredients_text, directions_text, link, source, json.dumps(ner_obj) if ner_obj is not None else None))

            if not rows:
                continue

            with conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO recipes (title, ingredients, directions, link, source, ner)
                    VALUES %s
                    ON CONFLICT (title, source, link) DO NOTHING
                    """,
                    rows,
                    page_size=2000
                )
            conn.commit()

            inserted_now = len(rows)
            total_inserted += inserted_now
            pbar.update(inserted_now)

            if total_inserted >= limit_rows:
                break

        pbar.close()

    print(f"Done. Attempted to insert ~{total_inserted} rows (dedupe may reduce actual inserts).")

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, help="Path to your recipes CSV")
    ap.add_argument("--limit", type=int, default=100_000, help="How many rows to ingest first")
    ap.add_argument("--chunk", type=int, default=10_000, help="CSV chunk size")
    args = ap.parse_args()
    main(args.csv, args.limit, args.chunk)