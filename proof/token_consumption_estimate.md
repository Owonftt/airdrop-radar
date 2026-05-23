# Token Consumption Estimate — Airdrop Radar

## Per-Agent Token Usage

Each agent query to Xiaomi MiMo consists of a system prompt + user prompt, with a structured JSON response.

### Opportunity Scanner
| Component | Tokens (est.) |
|-----------|---------------|
| System prompt | ~350 |
| User prompt | ~150 |
| Response (10 opportunities) | ~2,500 |
| **Total per call** | **~3,000** |

### Task Planner
| Component | Tokens (est.) |
|-----------|---------------|
| System prompt | ~250 |
| User prompt (with opportunity context) | ~800 |
| Response (7 tasks) | ~1,800 |
| **Total per call** | **~2,850** |

### Eligibility Checker
| Component | Tokens (est.) |
|-----------|---------------|
| System prompt | ~300 |
| User prompt (with opportunity list) | ~600 |
| Response (7 results) | ~2,200 |
| **Total per call** | **~3,100** |

### Reward Estimator
| Component | Tokens (est.) |
|-----------|---------------|
| System prompt | ~350 |
| User prompt (with opportunities + eligibility) | ~1,000 |
| Response (7 estimates) | ~2,500 |
| **Total per call** | **~3,850** |

## Full Pipeline Consumption

A complete user flow (discover → plan → check → estimate):

| Step | Agent | Tokens |
|------|-------|--------|
| 1 | Scanner | ~3,000 |
| 2 | Planner | ~2,850 |
| 3 | Checker | ~3,100 |
| 4 | Estimator | ~3,850 |
| **Total** | | **~12,800** |

## Cost Estimates (MiMo-7B-RL)

Assuming MiMo-7B-RL pricing of approximately $0.10 per 1M input tokens and $0.30 per 1M output tokens:

| Metric | Value |
|--------|-------|
| Input tokens per full pipeline | ~3,750 |
| Output tokens per full pipeline | ~9,050 |
| Estimated cost per full pipeline | ~$0.0031 |
| Cost per 1000 full pipeline runs | ~$3.10 |

## Optimization Notes

1. **Caching**: Opportunities can be cached for 15-30 minutes to reduce Scanner calls
2. **Batching**: Multiple wallets can share Scanner/Planner results
3. **Prompt compression**: System prompts can be shortened by ~30% if needed
4. **Streaming**: Responses can be streamed for better UX without affecting token count
5. **Model selection**: MiMo-7B offers good quality/cost ratio; larger models for higher accuracy
