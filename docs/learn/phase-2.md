# Phase 2 — Knowledge base + hybrid retrieval (study guide)

## What we built and why

The interviewer needs good material to ask from and to cite in ideal answers. This phase adds:

- **Content** (`server/knowledge/`): 10 topic notes (DSA, DBMS, OS, CN, OOP, Python,
  JavaScript/Web, ML basics, System design, HR/STAR), a question bank of 82 questions with
  difficulty, role tags and key points, and 5 interview presets.
- **Ingestion** (`server/scripts/ingest.py`): splits notes into chunks by heading, embeds them,
  and upserts rows by a stable `ref` + content hash, so re-running only embeds what changed. Each
  run stamps rows with a new `kb_version`.
- **Hybrid retrieval** (`server/app/services/retriever.py`): vector search (pgvector cosine)
  and keyword search (Postgres full-text) run side by side; Reciprocal Rank Fusion merges them;
  MMR reorders for diversity; filters narrow by topic, difficulty and role; recently asked
  questions are removed per user; results are cached per `kb_version`.
- **Eval set draft** (`eval/retrieval_set.json`): 50 queries with the refs that should come
  back, used in Phase 8 to measure Recall@5 and MRR for each retrieval mode.

## Key concepts in simple words

- **Embedding:** a list of numbers representing meaning. Similar texts have vectors pointing in
  similar directions, measured by cosine similarity (1 = same direction).
- **Vector search:** find the rows whose embedding is closest to the query's embedding. An
  HNSW index makes this fast by searching a layered graph of neighbours (approximate, not exact).
- **Full-text search:** Postgres turns text into a `tsvector` of stemmed words ("indexes" →
  "index") and matches a `tsquery`. Great for exact terms like "SYN-ACK" or "GIL" that
  embeddings can blur.
- **Why hybrid:** vectors catch paraphrases ("dictionary lookup" ≈ "hash table"), keywords
  catch rare exact terms. Combining them is more robust than either alone.
- **Reciprocal Rank Fusion:** score = Σ 1 / (60 + rank). Uses only ranks, so we never have to
  compare a cosine score with a text-rank score. Items ranked well by both lists win.
- **MMR (Maximal Marginal Relevance):** pick the next result by relevance minus similarity to
  what's already picked (λ = 0.7 favours relevance). Avoids five near-identical chunks.
- **Content hash + upsert:** hash each chunk's text; if the hash didn't change, skip the
  (paid) embedding call. `INSERT ... ON CONFLICT (ref) DO UPDATE` inserts or updates in one statement.
- **Versioned cache keys:** `ret:<kb_version>:<hash>`. Re-ingesting bumps the version, so old
  cache entries are simply never read again; no manual invalidation needed.
- **Recall@k and MRR:** Recall@5 = did a relevant item appear in the top 5. MRR = average of
  1 / (rank of the first relevant item); rewards putting it first.

## Files to read, in order

1. `server/knowledge/notes/dbms.md` (one example note), `questions.json`, `presets.json`
2. `server/scripts/ingest.py`
3. `server/alembic/versions/*_knowledge_refs.py`
4. `server/app/services/retriever.py` (start with `search`, then `_rank`, then `rrf`, `mmr_order`)
5. `server/tests/test_retriever.py`, `server/tests/test_ingest.py`
6. `eval/retrieval_set.json`
7. `docs/decisions.md` D10-D12

## Rejected alternatives

- **A separate vector database (Pinecone, Qdrant):** another service to run and pay for;
  pgvector keeps vectors next to relational data with transactions, and our corpus is small.
- **Vector-only retrieval:** misses exact technical terms; keyword-only misses paraphrases.
- **Weighted score sum instead of RRF:** needs score normalisation and tuning; RRF is
  parameter-light and robust.
- **Re-embedding everything on every ingest:** simpler, but wastes money and time.
- **A cross-encoder reranker:** better precision but slower and costlier; it's a stretch goal
  to try only if Phase 8 eval shows a gain.

## Interview questions

1. **What is RAG and why use it here?** Retrieve relevant notes/questions and put them in the
   prompt so questions and ideal answers are grounded and citable, reducing hallucination.
2. **Why hybrid search?** Embeddings capture meaning, full-text captures exact rare terms;
   fusing both is more robust. Example: "GIL" vs "why Python threads don't speed up CPU work".
3. **How does RRF work and why not average the scores?** Sum of 1/(k + rank); the raw scores
   from cosine and ts_rank are on different scales, ranks are comparable.
4. **What does MMR solve?** Redundant results. It trades a bit of relevance for diversity.
5. **What is HNSW?** A multi-layer proximity graph for approximate nearest-neighbour search:
   fast queries, slightly approximate results, more memory than IVF indexes.
6. **How do you avoid re-embedding unchanged content?** Store a content hash per stable ref and
   only embed rows whose hash changed.
7. **How is the cache invalidated after the knowledge base changes?** The `kb_version` is part
   of every retrieval cache key; a re-ingest bumps it.
8. **Why apply the "already asked" filter after the cache?** The cache is shared across users;
   per-user data must never be cached in a shared entry or decide what others see.
9. **How would you evaluate retrieval?** A labelled set of queries → relevant ids; compute
   Recall@k and MRR for each pipeline variant and keep only stages that help.
10. **How would you scale this to millions of chunks?** Tune HNSW (`m`, `ef_search`), partition
    by topic or tenant, precompute embeddings in a worker queue, cache hot queries, and consider
    a dedicated vector store if Postgres becomes the bottleneck.

## Exercise

Add a new section to `server/knowledge/notes/os.md` (for example "## Interrupts"), run
`uv run python -m scripts.ingest`, and check the report: exactly one chunk should be embedded.
Then search for "hardware interrupt handling" with `mode="fts"` and `mode="vector"` and compare.
