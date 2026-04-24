CREATE EXTENSION IF NOT EXISTS vector;

-- Core recipes table (store raw + lightly structured)
CREATE TABLE IF NOT EXISTS recipes (
  id           BIGSERIAL PRIMARY KEY,
  title        TEXT NOT NULL,
  ingredients  TEXT,
  directions   TEXT,
  link         TEXT,
  source       TEXT,
  ner          JSONB,
  created_at   TIMESTAMPTZ DEFAULT now()
);

-- Prevent easy duplicates (tweak later if needed)
CREATE UNIQUE INDEX IF NOT EXISTS recipes_uniq ON recipes (title, source, link);

-- Embeddings (384 dims for all-MiniLM-L6-v2)
CREATE TABLE IF NOT EXISTS recipe_embeddings (
  recipe_id     BIGINT PRIMARY KEY REFERENCES recipes(id) ON DELETE CASCADE,
  embedding     vector(384) NOT NULL,
  model_name    TEXT NOT NULL,
  model_version TEXT NOT NULL,
  updated_at    TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS user_embeddings (
    user_id      BIGINT PRIMARY KEY,
    embedding    vector(384) NOT NULL,
    model_name   TEXT NOT NULL,
    model_version TEXT NOT NULL,
    updated_at   TIMESTAMPTZ DEFAULT now()
);
-- pgvector index for fast ANN search (create after you embed enough rows)
-- You can create this later once you have embeddings:
-- CREATE INDEX recipe_embeddings_ivfflat ON recipe_embeddings USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Interactions (you'll need this next)
CREATE TABLE IF NOT EXISTS interactions (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL,
    recipe_id   BIGINT NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    action      TEXT NOT NULL CHECK (action IN ('view','save','cook','skip','rate','remix')),
    value_json  JSONB DEFAULT '{}',
    ts          TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS interactions_user_idx ON interactions(user_id);
CREATE INDEX IF NOT EXISTS interactions_recipe_idx ON interactions(recipe_id);

-- Remixes (for later)
CREATE TABLE IF NOT EXISTS remixes (
    id               BIGSERIAL PRIMARY KEY,
    parent_recipe_id BIGINT REFERENCES recipes(id),
    child_recipe_id  BIGINT REFERENCES recipes(id),
    user_id          BIGINT NOT NULL,
    remix_prompt     TEXT,
    ts               TIMESTAMPTZ DEFAULT now()
);

-- User preferences (for onboarding quiz)
CREATE TABLE IF NOT EXISTS user_preferences (
    user_id          BIGINT PRIMARY KEY,
    diet_type        TEXT DEFAULT 'none',
    allergies_json   JSONB DEFAULT '[]',
    cuisine_likes    JSONB DEFAULT '[]',
    time_budget_mins INT DEFAULT 30,
    skill_level      TEXT DEFAULT 'intermediate',
    updated_at       TIMESTAMPTZ DEFAULT now()
);