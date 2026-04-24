INSERT INTO user_embeddings (user_id, embedding, model_name, model_version)
SELECT 
    1,
    embedding,
    'init',
    'v1'
FROM recipe_embeddings
LIMIT 1
ON CONFLICT (user_id) DO NOTHING;
