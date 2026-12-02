Provider: `openai` · run 2026-12-02T07:21 UTC

| Retrieval (notes) | Recall@5 | MRR |
|---|---|---|
| vector | 0.96 | 0.897 |
| fts | 0.94 | 0.818 |
| hybrid | 1.0 | 0.922 |
| hybrid_mmr | 1.0 | 0.927 |

| Repeat rate over 5 sessions | Rate |
|---|---|
| without already-asked filter | 0.76 |
| with filter | 0.0 |

| Scoring vs reference labels (AI-written, not human) | Value |
|---|---|
| Spearman correlation (30 answers) | 0.919 |
| Mean absolute error (0-10) | 0.79 |
| Std dev over 3 runs | 0.25 |

| Performance | Value |
|---|---|
| Question generation avg / p95 | 6493 / 9860 ms |
| Answer evaluation avg / p95 | 27980 / 58797 ms |
| Tokens per interview | 30027 |
| Cost per interview | $0.03364 |

| Caching (same interview, cold vs warm) | Cold | Warm |
|---|---|---|
| Embedding API calls | 8 | 4 |
| Cache hit rate | 0.0 | 0.385 |
| Avg question latency | 5114 ms | 5340 ms |

