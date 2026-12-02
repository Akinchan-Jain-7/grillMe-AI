# Phase 8 — Evaluation (study guide)

> Status: measured with the real provider on 2026-12-02 (results in the README and
> `eval/results/`). The 30 reference scores were written by the AI assistant, not a human
> interviewer (the owner chose not to label), and the README discloses this.

## What the numbers told us

- Notes: hybrid + MMR is best (Recall@5 1.00, MRR 0.927). Question bank: vector-only is best
  (0.94 / 0.90); full-text search hurts on one-sentence questions, so the app now uses vector-only
  there. That's "keep a technique only if eval shows it helps" in practice.
- The 7-day filter takes the repeat rate from 0.76 to 0.00.
- The scorer agrees with the reference scores (Spearman 0.92, MAE 0.79) and is consistent
  (std dev 0.25 over 3 runs).
- Answer evaluation is slow (avg 28 s, p95 59 s); a 4-question interview costs about USD 0.034.
- Caching halves embedding calls but doesn't change latency, because the chat model dominates.

## What we built and why

`eval/run_eval.py` is the single source of every number we will ever quote. It measures:

1. **Retrieval quality:** for 50 hand-written queries (`eval/retrieval_set.json`) with known
   relevant notes and questions, how often the right ones appear in the top 5 (Recall@5) and how
   high the first right one ranks (MRR), for vector-only, full-text-only, hybrid (RRF) and
   hybrid + MMR. A stage is kept only if it helps.
2. **Repeat rate:** across 5 simulated sessions, how often a user sees a question again, with and
   without the "asked in the last 7 days" filter.
3. **Scoring reliability:** does the AI score answers like a human? Spearman correlation and mean
   absolute error against the owner's labels, plus the spread over 3 runs of the same answer.
4. **Performance and cost:** average and p95 latency to generate a question and to score an
   answer; tokens and dollars per full interview (from `usage_logs`).
5. **Caching:** the same interview twice, cold then warm: embedding API calls saved, cache hit
   rate, latency change.

## Key concepts in simple words

- **Recall@k:** of the items that should be found, what fraction is in the top k.
- **MRR (mean reciprocal rank):** average of 1 / (position of the first correct result). 1.0
  means the right answer is always first; 0.5 means usually second.
- **Spearman correlation:** do two lists rank items in the same order? It compares ranks, not raw
  values, so a scorer that is consistently 1 point harsher can still correlate perfectly.
- **MAE (mean absolute error):** average size of the difference between AI and human scores.
- **p95 latency:** 95% of requests are faster than this; it shows the slow tail users notice,
  which averages hide.
- **Cold vs warm cache:** the first run fills the cache; the second shows the savings.
- **Why fake runs don't count:** the fake provider uses word-hash embeddings and keyword scoring;
  its numbers test the pipeline, not the product.

## Files to read, in order

1. `eval/run_eval.py` (metric helpers at the top, then one function per section)
2. `eval/retrieval_set.json`, `eval/answers_labeled.json`
3. `docs/decisions.md` D20

## Rejected alternatives

- **LLM-as-judge for retrieval relevance:** cheaper to label by hand at this size, and less circular.
- **Scipy for Spearman:** a 10-line rank function is enough and easy to explain.
- **Measuring only averages:** p95 shows the slow tail that users actually feel.

## Interview questions

1. **How did you evaluate your RAG retrieval?** A labelled set of 50 queries with relevant ids;
   Recall@5 and MRR per pipeline variant; keep a stage only if it improves the metrics.
2. **How do you know the AI grades fairly?** Compare with human labels using Spearman (ordering)
   and MAE (size of error), and check consistency over repeated runs.
3. **Why Spearman instead of Pearson?** Scores are ordinal and the AI may be shifted; ranks capture
   "better answers get higher scores" without assuming a linear relationship.
4. **How did you measure the cache's value?** The same script cold vs warm: fewer embedding calls,
   higher hit rate, lower latency.
5. **What does an interview cost?** Tokens and cost summed from per-call usage logs over full
   scripted interviews (real numbers pending).
6. **Why include a prompt-injection answer in the labelled set?** To check the scorer gives it a low
   score in practice, not just in unit tests.

## Exercise

Add a "hybrid + reranker" mode to the retrieval section (stretch goal): rerank the top 20 with a
cross-encoder or an LLM call, and compare Recall@5 / MRR and latency with `hybrid_mmr`.
