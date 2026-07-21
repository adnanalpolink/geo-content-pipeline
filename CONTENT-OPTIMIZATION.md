# Steps to Write SEO + GEO Optimized Content

The repeatable process this pipeline follows, synthesized from four
disciplines: **copywriting** (clarity & conversion), **SEO content brief**
(competitive keyword strategy), **SEO content** (on-page + E-E-A-T), and
**GEO content** (AI-citation readiness). Each step names the pipeline stage
that performs it and what "good" looks like, so it doubles as your
human-review checklist.

---

## 1. Pick the keyword & intent  → `keyword_agent`

- Choose ONE primary keyword by intent fit and realistic difficulty, not just
  volume, plus 3-8 genuinely related secondaries.
- Classify search intent (informational / commercial / transactional /
  navigational) — it dictates the whole page format.
- **Good:** the primary keyword and all secondaries serve one coherent intent
  a single page can satisfy.

## 2. Research the SERP & competitors  → `serp_research` + `competitor_research`

- Pull the live SERP: top organic pages, People Also Ask, related searches.
- Parse the top-ranking pages for their real headings and coverage (no
  scraping — DataForSEO On-Page).
- **Good:** you know what format Google rewards for this query (guide,
  listicle, comparison, FAQ) and what the ranking pages actually cover.

## 3. Map topical coverage & information gain  → `semantic_seo_agent`

- Extract must-cover entities and subtopics from real competitor content, and
  cluster the PAA questions.
- Decide the **information gain**: the ONE thing this page adds that no ranking
  page provides (original data, first-hand process, expert synthesis) — not
  "more detail".
- **Good:** coverage targets are grounded in real SERP data, and there's a
  clear unique angle.

## 4. Build a tight, non-redundant brief/outline  → `outline_agent`

- One concept = one home. No hub section that summarizes a topic AND separate
  sections repeating it; no H3 that restates its parent H2.
- No "Introduction" section — open on the first substantive, answer-first
  section. FAQ only for questions not answered in the body.
- Keyword placement plan: primary keyword in the title, H1, URL slug, first
  100 words, and one image alt. It does NOT need to be in every H2.
- Length by coverage, not padding: typically 8-14 sections, 1,500-2,500 words,
  most sections 120-250 words.
- **Good:** every subtopic appears exactly once; the outline is lean and each
  section has a distinct job.

## 5. Write the content  → `drafting_agent`

Per section, in this order of priority (see `prompts/drafting_agent.md`):

1. **Answer-first** — lead with the conclusion; make each paragraph quotable
   in isolation (one idea, self-contained).
2. **Clear & specific** — simple words, active voice, concrete numbers/named
   things, benefits not bare features, the audience's own language.
3. **Honest** — never fabricate stats/prices/dates; qualitative phrasing when
   unverified; acknowledge trade-offs.
4. **Naturally keyworded** — primary keyword only where it's the natural home;
   secondaries where they fit; never stuffed.
5. **Scannable** — 2-4 sentence paragraphs, 15-20 word sentences, lists/tables
   for steps and comparisons, no headings inside section body.
6. **No filler** — target word count is a ceiling; cut any sentence that
   carries no information; avoid the banned AI-slop phrases.

## 6. Critique for E-E-A-T  → `eeat_agent`

Score Experience, Expertise, Authoritativeness, Trustworthiness independently.
Actively hunt:
- Cross-section **contradictions** (a figure/threshold/timeline that disagrees
  between sections) — high severity.
- **Duplicated** content / cannibalization.
- **Fabricated or unverifiable claims** → flagged for fact-checking.
- Low-quality-AI markers: generic phrasing, empty structure, hedging overload,
  repetitive conclusions, filler.

## 7. Critique for AI citability (GEO)  → `ai_optimization_agent`

Score whether each section leads with a direct answer, has extractable
standalone passages, uses lists/tables/definition patterns, names entities
clearly, and directly answers the PAA question clusters.

## 8. Verify the facts  → `fact_check_agent`

Every claim the E-E-A-T critic flagged as unverifiable is searched (DataForSEO
SERP) and marked verified / refuted / inconclusive. Refuted claims must be
removed; inconclusive ones softened.

## 9. Revise  → `editor_agent`

Apply the findings from steps 6-8 to the section content (content-only edits,
structure preserved). Loop steps 6-9 until scores clear the threshold or the
iteration cap is hit.

## 10. Finalize & human review  → `qa_agent` + you

The pipeline produces `09_scorecard.md` with E-E-A-T score, AI-citability
score, keyword coverage, readability, a suggested meta title/description, and
JSON-LD. **Then you review before publishing.** Manual checklist:

- [ ] Primary keyword in title (50-60 chars), meta description (130-150
      chars), H1, first 100 words, one image alt.
- [ ] No two sections answer the same query or repeat the same figures.
- [ ] No contradictory numbers across sections.
- [ ] Every statistic is either verified or softened — none fabricated.
- [ ] Opens with a direct answer, no hype/"introduction" fluff.
- [ ] Scannable: short paragraphs, lists/tables where useful, clean H2→H3
      hierarchy (no skipped levels).
- [ ] The unique angle / information gain from step 3 is actually delivered.
- [ ] Real E-E-A-T signals present (author credentials, first-hand specifics,
      trade-offs) — especially critical for YMYL topics.

---

### Notes

- Word counts throughout are **coverage floors, not ranking targets** — Google
  has confirmed word count is not a direct ranking factor. A shorter page that
  fully answers the query beats a padded one.
- Readability (Flesch) and keyword density are quality indicators, not direct
  ranking factors — use them to keep content clear and natural, not to hit a
  number.
- E-E-A-T now applies to ALL competitive queries, not just YMYL (per the
  Dec 2025 Quality Rater Guidelines).
