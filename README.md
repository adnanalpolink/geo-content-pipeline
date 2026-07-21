# GEO Content Pipeline

A standalone, multi-agent pipeline that turns a topic into a **ready-for-review,
SEO- and GEO-optimized long-form article** — using a
**generate → critique → revise → score** loop instead of a one-shot LLM call.

It optimizes for both classic SEO (keyword coverage, structure, E-E-A-T) and
**GEO / AEO** — how likely AI answer engines (Google AI Overviews, ChatGPT,
Perplexity, Gemini, Copilot) are to extract and cite the content.

![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

> **The pipeline never auto-publishes.** It stops at a QA scorecard + draft for
> a human to review. There is no publish step by design.

## Why

One-shot "write me an SEO article" prompts produce generic, often-hallucinated,
keyword-stuffed drafts. This project instead splits the work across specialized
agents that research real SERP data, draft, then **independently critique and
fact-check** the draft and revise it until it clears quality thresholds — with a
human review checkpoint at the end.

## Architecture

```
Input: topic, locale, optional author/brand context
  │
  ▼
[1] Keyword Agent          — DataForSEO Labs → primary/secondary keywords + intent
[2] SERP + Competitor Data — DataForSEO SERP (organic + PAA) + On-Page content parsing
[3] Semantic SEO Agent     — entities/subtopics/question clusters from real SERP data
[4] Outline Agent          — tight, non-redundant structured outline (no duplication)
[5] Drafting Agent         — answer-first, no-fluff sections written from the outline
  │
  ▼  Critique / revise loop (capped iterations):
[6a] E-E-A-T Agent         — scores Experience/Expertise/Authority/Trust; flags claims
[6b] AI-Optimization Agent — scores AI-citability (answer-first, extractability, entities)
[6c] Fact-Check Agent      — verifies flagged claims via DataForSEO SERP search
[6d] Editor Agent          — applies findings → revised draft (content-only, structure-safe)
  │
  ▼
[7] QA Agent               — scorecard: keyword coverage, scores, readability, meta, JSON-LD
  │
  ▼
HUMAN REVIEW CHECKPOINT     — writes scorecard + article + schema, then stops
```

See [CONTENT-OPTIMIZATION.md](CONTENT-OPTIMIZATION.md) for the full
step-by-step content methodology behind each stage.

## Requirements

- Python 3.11+
- An [OpenRouter](https://openrouter.ai) API key (LLM access; models are
  configurable per agent)
- A [DataForSEO](https://dataforseo.com) account (keyword / SERP / on-page data)

## Setup

```bash
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

pip install -r requirements.txt

cp .env.example .env          # Windows: copy .env.example .env
# then fill in OPENROUTER_API_KEY, DATAFORSEO_LOGIN, DATAFORSEO_PASSWORD
```

Two things to verify before a real run (both flagged in code comments):

1. **Model slugs** in `config.yaml` (`models:`) — set the OpenRouter model IDs
   you want per tier; verify current slugs at https://openrouter.ai/models.
   Note that reasoning models need generous `max_tokens` headroom.
2. **DataForSEO endpoint paths** in `dataforseo/keywords.py`, `serp.py`, and
   `content.py` — confirm against your account's active subscriptions and the
   current DataForSEO docs (it has several overlapping content products).

## Usage

```bash
# Generate an article
python main.py generate "best project management software for startups"

# With overrides
python main.py generate "topic" --location "United Kingdom" --language en \
    --max-iterations 2 --score-threshold 85

# With author/brand context for stronger E-E-A-T grounding
cp author_context.example.json author_context.json   # edit it first
python main.py generate "topic" --author-context author_context.json

# Rerun a single stage after tweaking a prompt (downstream stages cascade)
python main.py generate "topic" --rerun-stage outline_agent

# Force a full rerun, ignoring saved state (DataForSEO responses stay cached)
python main.py generate "topic" --force

# Re-print a previous scorecard
python main.py show-scorecard best-project-management-software-for-startups
```

## Output

Each run writes to `output/<topic-slug>/`:

| File | What it is |
|------|-----------|
| `01_keywords.json` … `05_outline.json` | research + planning stages |
| `06_draft_v1.{json,md}` | first draft |
| `07_critique_*_v{N}.json`, `08_draft_v{N}.{json,md}` | critique/revision loop |
| `09_scorecard.{json,md}` | **read this before publishing** |
| `article.md` | final draft |
| `schema.jsonld` | draft Article structured data |
| `costs.jsonl` | per-call token usage for cost tracking |
| `run_state.json` | resumability tracking |

## Design notes

- **Resumable:** each stage's output is persisted and hash-tracked, so a crash
  mid-run resumes instead of restarting (and doesn't re-bill DataForSEO).
- **Robust external calls:** every LLM + DataForSEO call goes through one
  retry/backoff policy (`utils/retry.py`); empty/malformed model responses are
  retried and JSON-repaired with full task context.
- **Structure-safe:** structured data flows between stages as validated JSON
  (`pipeline/models.py`); Markdown is only rendered at the very end
  (`utils/markdown.py`), never parsed back out of prose.
- **Provider-agnostic LLM layer:** agents resolve their model from `config.yaml`
  via a thin client interface — no model IDs hardcoded in agent logic.

## Configuration

All tuning lives in `config.yaml`: per-agent model tiers (`strong`/`cheap`/
`fact_check`), critique-loop thresholds and iteration caps, DataForSEO research
parameters, and locale defaults. Secrets live only in `.env` (gitignored).

## Disclaimer

This is a content-drafting aid, not an autopilot. Generated drafts require human
review before publishing — verify facts, figures, and claims. AI-generated
content should demonstrate genuine expertise and value per search-engine
guidelines.

## License

[MIT](LICENSE) © 2026 Adnan Akram
