# Cost vs Quality Tradeoff Analysis

## Model Options

| Model | TPM Limit (free) | Avg Latency | Output Quality | Cost/1M tokens |
|---|---|---|---|---|
| `llama-3.3-70b-versatile` | 12,000 | ~60-90s | ⭐⭐⭐⭐⭐ High | ~$0.59 |
| `llama-3.1-8b-instant` | 30,000 | ~20-35s | ⭐⭐⭐ Medium | ~$0.05 |
| `mixtral-8x7b-32768` | 5,000 | ~40-60s | ⭐⭐⭐⭐ Good | ~$0.24 |

## Pipeline Token Budget (per request, 70B model)

| Stage | Input tokens | Output tokens | Notes |
|---|---|---|---|
| Stage 1 — Intent | ~200 | ~400 | Smallest call |
| Stage 2 — Design | ~600 | ~800 | Medium |
| Stage 3 — DB | ~900 | ~1200 | Largest output |
| Stage 3 — API | ~1500 | ~1500 | Includes DB context |
| Stage 3 — UI | ~1800 | ~1200 | Includes API context |
| Stage 3 — Auth | ~900 | ~500 | Small |
| Stage 4 — Refinement | ~2500 | ~2000 | Full context pass |
| **Total** | **~8400** | **~7600** | **~16K tokens/request** |

## Tradeoff Decisions

### Why temperature=0.1?
- Lower temperature = more deterministic JSON structure
- Tradeoff: slightly less creative naming, but consistent field types and schema shapes
- Same prompt run 3x produces structurally identical output ~90% of the time

### Why 4 separate Stage 3 calls instead of 1?
- Single call for all schemas would need ~8K output tokens → hits context limits, degrades quality
- Separate calls allow each schema to be focused and complete
- Tradeoff: 4x the latency and cost for Stage 3, but ~3x better schema quality

### Why not stream responses?
- JSON mode requires complete response to validate structure
- Streaming partial JSON cannot be safely parsed or repaired
- Tradeoff: higher perceived latency, but guaranteed valid output

### Why Groq over OpenAI?
- Groq free tier: sufficient for development and demo
- OpenAI GPT-4o: better quality but ~10x cost
- For production: swap MODEL to `gpt-4o-mini` for best cost/quality ratio

## Recommended Configs

**Development / Testing:**
```python
MODEL = "llama-3.1-8b-instant"   # Fast, cheap, rarely rate-limited
```

**Demo / Submission:**
```python
MODEL = "llama-3.3-70b-versatile"  # Best quality, slower
```

**Production:**
```python
MODEL = "gpt-4o-mini"  # via OpenAI — best reliability + quality/cost
```
