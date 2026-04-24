CREATE INDEX IF NOT EXISTS recipe_embeddings_ivfflat
ON recipe_embeddings
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);

ANALYZE recipe_embeddings;