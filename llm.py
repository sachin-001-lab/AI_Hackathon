"""
Thin wrapper over Google Gen AI SDK (Vertex AI on GCP).

Enabled when either:
  * GOOGLE_CLOUD_PROJECT is set (+ ADC creds: `gcloud auth application-default login` or a service account
    on Cloud Run)  -> Vertex AI
  * GEMINI_API_KEY is set                                   -> Gemini API (if allowed by your org)
Set CPF_OFFLINE=1 to force offline mode.

Every call is wrapped: on any failure the engine silently falls back to deterministic offline logic,
so the demo never breaks on stage.
"""
import json
import os
import re


class LLM:
    def __init__(self):
        self.enabled = False
        self.embeddings_enabled = False
        self.mode = "offline"
        self.reason = ""
        self.model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.embed_model = os.getenv("EMBED_MODEL", "text-embedding-005")
        if os.getenv("CPF_OFFLINE") == "1":
            self.reason = "CPF_OFFLINE=1"
            return
        project = os.getenv("GOOGLE_CLOUD_PROJECT")
        api_key = os.getenv("GEMINI_API_KEY")
        if not project and not api_key:
            self.reason = "No GOOGLE_CLOUD_PROJECT / GEMINI_API_KEY set"
            return
        try:
            from google import genai  # noqa
            from google.genai import types  # noqa
            self._types = types
            if project:
                self.client = genai.Client(vertexai=True, project=project,
                                           location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"))
                self.mode = f"Vertex AI ({project})"
            else:
                self.client = genai.Client(api_key=api_key)
                self.mode = "Gemini API"
            self.enabled = True
            self.embeddings_enabled = os.getenv("CPF_DISABLE_EMBEDDINGS") != "1"
        except Exception as e:  # pragma: no cover
            self.reason = f"SDK init failed: {e}"

    # ------------------------------------------------------------------
    def generate_json(self, prompt: str, system: str = None):
        if not self.enabled:
            return None
        try:
            cfg = self._types.GenerateContentConfig(
                system_instruction=system, temperature=0.1, response_mime_type="application/json")
            resp = self.client.models.generate_content(model=self.model, contents=prompt, config=cfg)
            txt = resp.text or ""
            txt = re.sub(r"^```(json)?|```$", "", txt.strip(), flags=re.M).strip()
            return json.loads(txt)
        except Exception as e:
            self.reason = f"generate failed: {e}"
            return None

    def embed(self, texts, task="RETRIEVAL_DOCUMENT"):
        if not (self.enabled and self.embeddings_enabled):
            return None
        try:
            out = []
            for i in range(0, len(texts), 50):
                resp = self.client.models.embed_content(
                    model=self.embed_model, contents=texts[i:i + 50],
                    config=self._types.EmbedContentConfig(task_type=task))
                out.extend([e.values for e in resp.embeddings])
            return out
        except Exception as e:
            self.reason = f"embedding failed: {e}"
            self.embeddings_enabled = False
            return None
