# Case & Precedent Finder: Architecture & Triage Flow

```mermaid
flowchart LR
  subgraph K[Unified Knowledge & Context Layer]
    P[(Past resolved cases)] --> I
    O[(Active open cases)] --> I
    B[(Bug tracker)] --> I
    R[(Playbooks / runbooks)] --> I
    I[Hybrid index<br/>Vertex AI text-embedding-005 or TF-IDF<br/>+ symptom↔failure-mode ontology<br/>+ metadata: version, component, status, resolution]
  end
  UI[TSR Triage UI<br/>Streamlit] --> S1[Stage 1: Signal extraction<br/>rules + Gemini, validated]
  S1 --> S2[Stage 2: Parallel retrieval<br/>4 repositories fan-out]
  I --> S2
  S2 --> S3[Stage 3: Hybrid ranking<br/>0.6 semantic + 0.2 entity + 0.2 quality<br/>× version multiplier]
  S3 --> G[Guardrails<br/>incident clustering · version drift<br/>unverified fixes · novel-issue fallback]
  G --> SY[Grounded synthesis<br/>citation-validated brief]
  SY --> UI
  UI -. feedback: helpful / confirmed / link duplicate / flag gap .-> S3
```

## Layers

| Layer | Implementation | File |
|---|---|---|
| TSR Triage Interface | Streamlit: intake panel, extracted signals + TSR refinement, incident/novel/version banners, triage brief, categorized match cards, feedback buttons | `app.py` |
| Triage Orchestration Service | `TriageEngine.triage()`: extract → parallel retrieve (ThreadPool across 4 sources) → rank → guardrails → synthesize; feedback log | `engine.py` |
| Unified Knowledge & Context Layer | 4 JSON repositories with metadata, one hybrid index (Vertex embeddings when on GCP, TF-IDF bi-grams + ontology concept tokens offline) | `data/*.json`, `engine.py` |
| Synthesis & Grounding Engine | Gemini (Vertex AI) brief restricted to retrieved records; output **rejected** if it cites any id outside the retrieved set; deterministic template fallback | `engine.py`, `llm.py` |

## Ranking formula

```
semantic = 0.55·ontology_concept_overlap + 0.45·tfidf      (offline)
         = 0.45·embedding + 0.30·concept_overlap + 0.25·tfidf   (Vertex)
entity   = 0.6·component_match + 0.4·exact_error_signature_overlap
quality  = confirmed_fix 1.0 | workaround 0.8 | no_response 0.2 ; approved playbook 1.0 | draft 0.35 ; + TSR "confirmed" feedback
version  = same line 1.0 | minor drift 0.8 | major mismatch 0.55 | bug already fixed 0.45 | obsolete workaround ×0.8
score    = (0.6·semantic + 0.2·entity + 0.2·quality) × version   (+8% recency boost for open cases < 24h)
```

## Guardrails

| Risk | Mechanism |
|---|---|
| Symptom vs root-cause vocabulary gap | Symptom↔failure-mode ontology ("keeps spinning" ≡ "starvation"/"blocked"); Gemini search-expansion terms; Vertex semantic embeddings |
| Concurrent / emerging incidents | Open cases with score ≥ 0.55 and semantic ≥ 0.5 raise an incident banner, list the peer TSRs and linked bug, and are shown first |
| Version drift | Version multiplier + explicit flags; `obsolete_from` metadata produces a "Do NOT apply" flag |
| Unverified fixes | "No response" or speculative closures get low quality weight and an "Unverified" flag; the brief tells the TSR to skip them |
| Novel issues | If no version-compatible bug/case/resolution playbook passes the strict gate, the brief asserts no root cause and recommends diagnostic playbooks + knowledge-gap flag |
| Hallucination | LLM may only cite retrieved ids (validated in code); version extracted by LLM accepted only if present in ticket text |
| Out of scope respected | No auto-reply to customers, no bug-status changes; feedback is logged only |

## Production path on GCP
- Index: swap the in-memory matrix for **Vertex AI Vector Search** or **AlloyDB / Cloud SQL pgvector**, with metadata filters on version and component.
- Ingestion: Cloud Run jobs or Pub/Sub pulling from the ticketing system, bug tracker, and KB; re-embed on change.
- Feedback: write to BigQuery / Firestore and use the "confirmed" counts as a ranking feature (already wired).
- Serving: Cloud Run (Dockerfile included) with a service account that has `roles/aiplatform.user`.
