# Case Intelligence & Precedent Finder

AI-assisted triage for Technical Support Representatives. You paste a customer problem statement and the app returns ranked, explainable, version-aware matches across **past resolved cases, active open cases, known bugs and playbooks**, along with a grounded action brief.

All data is synthetic, for a fictional product called "NimbusFlow Data Platform". No client data is used.

## Quick start (local)
```bash
pip install -r requirements.txt
python data_gen.py          # creates dummy data in ./data
python evaluate.py          # coverage matrix -> docs/coverage_matrix.md (30/30)
streamlit run app.py        # http://localhost:8501
```
With no GCP variables set, the app runs fully offline using TF-IDF, the ontology, and template synthesis.

## Enable Vertex AI (Gemini + embeddings)
```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT=<your-project>      # PowerShell: $env:GOOGLE_CLOUD_PROJECT="<your-project>"
export GOOGLE_CLOUD_LOCATION=us-central1
export GEMINI_MODEL=gemini-2.5-flash            # any approved Gemini model
export EMBED_MODEL=text-embedding-005
streamlit run app.py
```
The sidebar shows 🟢 Vertex AI when it is active. Any API failure falls back to offline mode automatically.

## Deploy to Cloud Run
```bash
gcloud run deploy precedent-finder --source . --region us-central1 \
  --set-env-vars GOOGLE_CLOUD_PROJECT=<project>,GOOGLE_CLOUD_LOCATION=us-central1 \
  --service-account <sa-with-roles/aiplatform.user> --memory 1Gi --allow-unauthenticated
```
(Use `--no-allow-unauthenticated` plus IAP if it must stay internal.)

## Demo script (≈5 min)
| # | Sidebar → Load ticket | What to show |
|---|---|---|
| 1 | CASE-9110 (non-technical "Excel keeps spinning") | Stage 1 signals → BUG-2987 "thread-pool starvation" despite no shared words, PB-077 steps, CASE-7731 confirmed fix, CASE-7702 flagged *Unverified* |
| 2 | CASE-9104 (v4.2 batch stall at 80%) | 🚨 emerging-incident banner: CASE-9088 (Priya, 2h ago) + CASE-9097, BUG-3312 *Fix in Progress*, PB-109 workaround; click 🔗 Link duplicate |
| 3 | CASE-9112 (SSO loop on 4.3) | ⛔ "Do NOT apply" on the v3.8 precedent CASE-6120, BUG-2710 "fixed in 3.9", low confidence → diagnostic PB-131, no fabricated fix |
| 4 | CASE-9115 (Arabic heatmap, novel) | Novel-issue fallback → PB-140 diagnostics → 🚩 Flag knowledge gap |
| 5 | Coverage Matrix tab | Run → 30/30 checks |

## Files
- `app.py`: Streamlit TSR console
- `engine.py`: extraction, retrieval, ranking, guardrails, synthesis, feedback
- `llm.py`: Vertex AI / Gemini wrapper with safe fallback
- `data_gen.py`: dummy dataset generator
- `evaluate.py`: coverage matrix
- `docs/ARCHITECTURE.md`: architecture diagram and design
