CREATE RANGE INDEX `entity_id` FOR (n:`Entity`) ON (n.`id`);
CREATE VECTOR INDEX `ingredient_profile` FOR (n:`Ingredient`) ON (n.`profile`) OPTIONS {indexConfig: {`vector.default_search_expansion_factor`: 3.0,`vector.dimensions`: 1195,`vector.hnsw.ef_construction`: 100,`vector.hnsw.m`: 16,`vector.quantization.type`: 'BINARY',`vector.similarity_function`: 'COSINE'}};
