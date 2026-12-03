"""
Case & Precedent Finder - Triage Orchestration Engine

Pipeline:
  STAGE 1  extract_signals()      -> structured diagnostic signals (rules + optional Gemini, validated)
  STAGE 2  retrieve()             -> parallel search over 4 repositories (TF-IDF+ontology or Vertex embeddings)
  STAGE 3  rank + guardrails      -> hybrid score = semantic + entity + resolution-quality, x version multiplier
           synthesize()           -> grounded brief; every action cites a retrieved record id
"""
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from llm import LLM

DATA = Path(__file__).parent / "data"
FEEDBACK_FILE = DATA / "feedback.jsonl"

# ---------------------------------------------------------------------------
# Symptom <-> failure-mode ontology (bridges customer vocabulary and engineering vocabulary)
# ---------------------------------------------------------------------------
CONCEPTS = {
    "hang / stall": ["hang", "hangs", "hanging", "stall", "stalls", "stalled", "stuck", "freeze", "freezes",
                     "frozen", "spinner", "spinning", "keeps spinning", "keeps loading", "never finishes",
                     "never completes", "never complete", "nothing ever", "starvation", "starved", "blocked",
                     "block on", "deadlock", "unresponsive", "halts", "parked", "waiting state"],
    "timeout": ["timeout", "time out", "timed out", "times out", "504", "deadline exceeded", "leasetimeout"],
    "resource exhaustion": ["exhaustion", "exhausted", "pool", "starvation", "leak", "out of memory", "oom",
                            "outofmemory", "max connections", "too many connections", "drains", "saturat",
                            "thread", "heap"],
    "upgrade regression": ["upgrade", "upgraded", "upgrading", "the update", "an update", "new version",
                           "moved to", "after installing", "since moving", "since version", "regression", "patch"],
    "login loop": ["login loop", "redirect loop", "bounces them back", "back to the login", "back to login",
                   "again and again", "keeps redirecting", "redirected back", "sign-in loop", "login page"],
    "authentication": ["sso", "saml", "okta", "azure ad", "idp", "sign in", "log in", "login", "authentication",
                       "unauthorized", "401", "credential", "password", "token"],
    "large volume": ["large", "big ", "monthly", "bulk", "rows", "high volume", "million", "smaller",
                     "50k", "100k"],
    "partial progress": ["80%", "60%", "percent", "halfway", "near the end", "near completion", "partway",
                         "stops at", "at ~80"],
    "high latency / slow": ["slow", "latency", "sluggish", "takes forever", "degrad", "40 s", "minute to load"],
    "rendering": ["renders incorrectly", "rendering issue", "displays wrong", "squares", "blocks instead",
                  "instead of values", "instead of numbers", "garbled", "widget", "heatmap", "chart", "colors", "colour",
                  "shows solid", "cut-off", "truncat", "clipped", "glyph"],
    "locale / timezone": ["locale", "language", "arabic", "hebrew", "rtl", "right-to-left", "timezone",
                          "time zone", "daylight saving", "dst"],
    "rate limit": ["429", "too many requests", "throttl", "rate limit", "ratelimit", "quota", "retries",
                   "retry"],
    "email delivery": ["email", "smtp", "notification", "421", "delivered late", "arrive late"],
    "scheduled job skipped": ["skipped", "did not run", "didn't run", "misfire", "missed"],
    "disk full": ["disk", "enospc", "no space", "volume at 9", "spool"],
    "crash / restart": ["crash", "restarts", "restarting", "segfault", "fatal", "exited", "killed"],
    "tls / certificate": ["tls", "ssl", "handshake", "cipher", "certificate", "x509"],
    "data refresh failure": ["stopped refreshing", "refresh", "job fails", "jobs fail", "failed"],
}
CONCEPT_WEIGHT = {"upgrade regression": 0.4, "authentication": 0.6, "large volume": 0.6,
                  "data refresh failure": 0.5}

COMPONENTS = {
    "Gateway": ["gateway", "edge node", "proxy node"],
    "Batch Sync": ["batch", "sync", "replication", "bulk load", "nightly job"],
    "Reporting & Export": ["report", "export", "excel", "xlsx", "csv", "download", "pdf"],
    "Auth / SSO": ["sso", "saml", "okta", "azure ad", "login", "log in", "sign in", "signin", "session",
                   "authentication"],
    "Connectors": ["connector", "snowflake", "oracle", "jdbc", "postgres", "database connection"],
    "Scheduler": ["scheduler", "scheduled", "cron", "daylight saving"],
    "Public API": ["api", "rest", "endpoint", "429", "webhook", "integration"],
    "Dashboard UI": ["dashboard", "widget", "heatmap", "chart", "browser"],
    "Agent": ["agent", "collector", "spool"],
    "Notifications": ["email", "notification", "smtp", "alert"],
}
KNOWN_RELEASES = {(3, 6), (3, 7), (3, 8), (3, 9), (4, 0), (4, 1), (4, 2), (4, 3)}

ENV_PATTERNS = {
    "GCP": r"\b(gcp|gke|google cloud|compute engine)\b", "AWS": r"\b(aws|ec2|eks)\b",
    "Azure": r"\bazure vm|\baks\b", "Kubernetes": r"\b(kubernetes|k8s|gke|eks|aks|pods?)\b",
    "On-prem": r"\bon-?prem", "Windows": r"\bwindows\b", "Linux": r"\b(rhel|linux|ubuntu)\b",
    "Chrome": r"\bchrome\b", "Edge": r"\bedge\b(?! node)", "Okta": r"\bokta\b", "Azure AD": r"azure ad",
    "Snowflake": r"\bsnowflake\b", "Oracle": r"\boracle\b",
}
_C = r"(?:[^.,;]|\.(?=\d))"   # any char except clause breaks (keeps 'v4.2' intact)
CHANGE_PAT = rf"(since|after){_C}{{0,60}}(upgrad|update|moved to|install|rotat|chang|migrat|patch){_C}{{0,40}}|" \
             rf"(upgrad|rotat|migrat)[a-z]*{_C}{{0,50}}(yesterday|last night|weekend|tuesday|this morning)"
ERROR_PAT = r"\b(ERR-[A-Z]{2,}-\d+|HTTP \d{3}|[A-Z][a-zA-Z]+(?:Exception|Error|Timeout)|ORA-\d+|ENOSPC|\d{3} Too Many [A-Za-z ]+|PoolLeaseTimeout)\b"
NOISE_PAT = r"^(hi|hello|dear|thanks|thank you|regards|can you help|please help|cheers)\b"

REPO_FILES = {"bug": "bugs", "playbook": "playbooks", "past": "past_cases", "open": "open_cases"}
REQUIRED = {
    "past": ["id", "title", "component", "version", "description", "resolution", "resolution_type"],
    "open": ["id", "title", "component", "version", "description"],
    "bug": ["id", "title", "component", "description", "affected_min", "affected_max", "status"],
    "playbook": ["id", "title", "type", "status", "component", "applies_min", "applies_max", "steps", "summary"],
}
_today = lambda: datetime.now().strftime("%Y-%m-%d")  # noqa: E731
DEFAULTS = {
    "past": dict(customer="Unknown", tsr="Unknown", environment="Unknown", linked_bug=None, linked_playbook=None,
                 opened=_today, closed=_today),
    "open": dict(customer="Unknown", tsr="Unassigned", status="New", severity="Sev 3", linked_bug=None,
                 environment="Unknown", opened_hours_ago=0.0,
                 opened_ts=lambda: datetime.now().isoformat(timespec="seconds")),
    "bug": dict(error_signatures=[], fixed_in=None, target_fix=None, workaround_playbook=None, owner="Unknown",
                created=_today),
    "playbook": dict(linked_bugs=[], verification="", updated=_today),
}

RES_QUALITY = {"confirmed_fix": 1.0, "workaround": 0.8, "duplicate": 0.5, "unverified": 0.3, "no_response": 0.2}
BUG_QUALITY = {"Fixed": 0.95, "Fix in Progress": 0.95, "Open": 0.8, "Won't Fix": 0.65}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def vparse(s):
    if not s:
        return None
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", str(s))
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)) if m.group(3) else None)


def vstr(v):
    if not v:
        return "unknown"
    return f"{v[0]}.{v[1]}" + (f".{v[2]}" if v[2] is not None else "")


def vcmp(a, b):
    """compare a vs b; if a has unknown patch compare on major.minor only. returns -1/0/1"""
    if a[2] is None or b[2] is None:
        x, y = a[:2], b[:2]
    else:
        x, y = a, b
    return (x > y) - (x < y)


def find_concepts(text):
    t = " " + text.lower() + " "
    found = {}
    for label, kws in CONCEPTS.items():
        hits = [k for k in kws if (re.search(r"\b" + re.escape(k), t) if len(k) <= 4 else k in t)]
        if hits:
            found[label] = hits
    return found


def find_components(text):
    t = " " + text.lower() + " "
    scores = {}
    for comp, kws in COMPONENTS.items():
        n = sum(1 for k in kws if re.search(r"\b" + re.escape(k), t))
        if n:
            scores[comp] = n
    return [c for c, _ in sorted(scores.items(), key=lambda x: -x[1])]


def extract_version(text):
    cands = []
    for m in re.finditer(r"(?<![\d.])(v|version\s*|release\s*)?(\d+)\.(\d+)(?:\.(\d+))?(?![\d%])", text, re.I):
        v = (int(m.group(2)), int(m.group(3)), int(m.group(4)) if m.group(4) else None)
        if v[:2] not in KNOWN_RELEASES:
            continue
        ctx = text[max(0, m.start() - 25):m.start()].lower()
        score = 2 if m.group(1) else 0
        score += 1 if re.search(r"(upgrad|moved to|on |running|to |version)", ctx) else 0
        cands.append((score, v))
    return max(cands)[1] if cands else None


def concept_tokens(concepts):
    return " ".join("zz" + re.sub(r"[^a-z]", "", c) for c in concepts)


# ---------------------------------------------------------------------------
# data classes
# ---------------------------------------------------------------------------
@dataclass
class Match:
    source: str          # bug | playbook | past | open
    rec: dict
    score: float = 0.0
    base: float = 0.0     # relevance before the version multiplier (is it the same issue?)
    semantic: float = 0.0
    entity: float = 0.0
    quality: float = 0.0
    vmult: float = 1.0
    confidence: str = "Low"
    why: list = field(default_factory=list)
    flags: list = field(default_factory=list)   # (level, message) level in ok|info|warn|danger
    steps: list = field(default_factory=list)
    feedback: dict = field(default_factory=dict)

    @property
    def id(self):
        return self.rec["id"]


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
class TriageEngine:
    def __init__(self, data_dir=DATA):
        self.data_dir = Path(data_dir)
        self.llm = LLM()
        self.load()

    # ------------------------------ ingestion --------------------------------
    def load(self):
        def rd(n):
            return json.loads((self.data_dir / f"{n}.json").read_text(encoding="utf-8"))
        self.repos = {"bug": rd("bugs"), "playbook": rd("playbooks"), "past": rd("past_cases"),
                      "open": rd("open_cases")}
        self.demo_tickets = rd("demo_tickets")
        now = datetime.now()
        for r in self.repos["open"]:  # keep active cases "live" for demo
            if r.get("opened_ts"):    # cases logged from the UI carry a real timestamp
                r["opened_hours_ago"] = (now - datetime.fromisoformat(r["opened_ts"])).total_seconds() / 3600
            r["opened_at"] = (now - timedelta(hours=r["opened_hours_ago"])).strftime("%Y-%m-%d %H:%M")
        self.docs, self.doc_concepts = [], []
        for src, recs in self.repos.items():
            for r in recs:
                txt = self.doc_text(src, r)
                c = set(find_concepts(txt))
                r["_text"], r["_concepts"] = txt, c
                self.docs.append((src, r))
        corpus = [r["_text"] + " " + concept_tokens(r["_concepts"]) for _, r in self.docs]
        self.vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", min_df=1)
        self.X = self.vec.fit_transform(corpus)
        self.vocab = np.array(self.vec.get_feature_names_out())
        self.emb = None
        self.retrieval_backend = "TF-IDF + symptom/failure-mode ontology (offline)"
        if self.llm.embeddings_enabled:
            self._build_embeddings()

    def _build_embeddings(self):
        texts = [r["_text"][:3000] for _, r in self.docs]
        h = hashlib.md5(("|".join(texts) + self.llm.embed_model).encode()).hexdigest()[:12]
        cache = self.data_dir / f".emb_{h}.npy"
        if cache.exists():
            self.emb = np.load(cache)
        else:
            e = self.llm.embed(texts, "RETRIEVAL_DOCUMENT")
            if e:
                self.emb = np.array(e, dtype=np.float32)
                np.save(cache, self.emb)
        if self.emb is not None:
            self.emb /= np.linalg.norm(self.emb, axis=1, keepdims=True) + 1e-9
            self.retrieval_backend = f"Vertex AI embeddings ({self.llm.embed_model}) + ontology + TF-IDF"

    @staticmethod
    def doc_text(src, r):
        parts = [r.get("title", ""), r.get("description", ""), r.get("summary", ""), r.get("resolution", ""),
                 " ".join(r.get("steps", [])), " ".join(r.get("error_signatures", [])), r.get("component", "")]
        return " ".join(p for p in parts if p)

    def stats(self):
        return {k: len(v) for k, v in self.repos.items()}

    # ------------------------------ STAGE 1 ----------------------------------
    def extract_signals(self, text, meta=None):
        meta = meta or {}
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        noise = [s for s in sentences if re.match(NOISE_PAT, s.lower()) and len(s) < 40]
        core = " ".join(s for s in sentences if s not in noise)

        concepts = find_concepts(core)
        comps = find_components(core)
        version = vparse(meta.get("version")) or extract_version(core)
        errors = sorted(set(m.group(0) for m in re.finditer(ERROR_PAT, core)))
        if re.search(r"\btime ?out\b", core, re.I) and not errors:
            errors = ["timeout warning"]
        env = [k for k, p in ENV_PATTERNS.items() if re.search(p, core, re.I)]
        changes = [m.group(0).strip() for m in re.finditer(CHANGE_PAT, core, re.I)]
        resource = re.findall(r"(?:cpu|memory|ram|disk)[^.,;]{0,30}(?:normal|fine|ok|high|low|full)", core, re.I)
        symptoms = [s for s in sentences if s not in noise and find_concepts(s)
                    and not re.match(r"^(we're|we are) on", s.lower())]

        sig = dict(
            component=[meta["component"]] if meta.get("component") else comps[:2],
            version=vstr(version) if version else None,
            symptoms=symptoms[:4] or [core[:200]],
            failure_patterns=list(concepts.keys()),
            error_signatures=errors,
            environment=env + ([meta["environment"]] if meta.get("environment") else []),
            recent_changes=changes[:3],
            resource_state=resource,
            noise_removed=noise,
            expansion_terms=[],
            extracted_by="rules",
        )

        # ---- optional Gemini refinement (validated, cannot invent version/component) ----
        if self.llm.enabled:
            out = self.llm.generate_json(
                LLM_EXTRACT_PROMPT.format(components=list(COMPONENTS), text=text, meta=json.dumps(meta)),
                system="You are a precise support-engineering signal extractor. Output JSON only.")
            if isinstance(out, dict):
                sig["extracted_by"] = "rules + Gemini"
                for k in ["symptoms", "error_signatures", "environment", "recent_changes", "resource_state"]:
                    vals = [v for v in out.get(k, []) if isinstance(v, str)]
                    if k == "symptoms" and vals:
                        sig[k] = vals[:5]
                    else:
                        sig[k] = list(dict.fromkeys(sig[k] + vals))[:6]
                comps_llm = [c for c in out.get("component", []) if c in COMPONENTS]
                if comps_llm and not meta.get("component"):
                    sig["component"] = list(dict.fromkeys(comps_llm + sig["component"]))[:2]
                v = vparse(out.get("version"))
                if v and not sig["version"] and vstr(v)[:3] in text:     # grounding check
                    sig["version"] = vstr(v)
                sig["expansion_terms"] = [t for t in out.get("technical_terms", []) if isinstance(t, str)][:8]
                extra = find_concepts(" ".join(sig["expansion_terms"] + sig["symptoms"]))
                for c in extra:
                    if c not in sig["failure_patterns"]:
                        sig["failure_patterns"].append(c)
        return sig

    # ------------------------------ STAGE 2 + 3 -------------------------------
    def triage(self, text, meta=None, signals=None, exclude=None):
        t0 = time.perf_counter()
        sig = signals or self.extract_signals(text, meta)
        t1 = time.perf_counter()
        query = self._query_text(text, sig)
        qvec = self.vec.transform([query + " " + concept_tokens(sig["failure_patterns"])])
        sims = (self.X @ qvec.T).toarray().ravel()
        esims = None
        if self.emb is not None:
            qe = self.llm.embed([query], "RETRIEVAL_QUERY")
            if qe:
                q = np.array(qe[0], dtype=np.float32)
                esims = self.emb @ (q / (np.linalg.norm(q) + 1e-9))
        fb = self.feedback_summary()

        # parallel per-repository retrieval (mirrors fan-out to separate source systems)
        def run(src):
            out = []
            for i, (s, r) in enumerate(self.docs):
                if s == src and r["id"] != exclude:
                    out.append(self._score(src, r, sig, qvec, sims[i],
                                           None if esims is None else esims[i], fb.get(r["id"], {})))
            out.sort(key=lambda m: -m.score)
            return src, out

        with ThreadPoolExecutor(max_workers=4) as ex:
            full = dict(ex.map(run, ["bug", "playbook", "past", "open"]))
        results = {s: [m for m in ms if m.score >= 0.30][:5] for s, ms in full.items()}   # cards: top 5
        t2 = time.perf_counter()

        assessment = self._guardrails(results, sig)
        assessment["related"] = self.related_cases(full, sig)    # counts over ALL records, not just top 5
        brief = self.synthesize(text, sig, results, assessment)
        t3 = time.perf_counter()
        return dict(signals=sig, results=results, assessment=assessment, brief=brief,
                    timings=dict(extract_ms=(t1 - t0) * 1e3, retrieve_rank_ms=(t2 - t1) * 1e3,
                                 synth_ms=(t3 - t2) * 1e3, total_ms=(t3 - t0) * 1e3),
                    searched=sum(len(v) for v in self.repos.values()))

    def _query_text(self, text, sig):
        return " ".join([text] + sig["symptoms"] + sig["error_signatures"] + sig["component"]
                        + sig["expansion_terms"])

    # ---- hybrid scoring -------------------------------------------------------
    def _score(self, src, r, sig, qvec, tfidf_sim, emb_sim, fb):
        m = Match(source=src, rec=r, feedback=fb)
        qc = set(sig["failure_patterns"])
        dc = r["_concepts"]
        wsum = sum(CONCEPT_WEIGHT.get(c, 1.0) for c in qc) or 1
        overlap = sum(CONCEPT_WEIGHT.get(c, 1.0) for c in qc & dc) / wsum
        lex = min(1.0, tfidf_sim / 0.30)
        if emb_sim is not None:
            emb = float(np.clip((emb_sim - 0.45) / 0.35, 0, 1))
            m.semantic = 0.45 * emb + 0.30 * overlap + 0.25 * lex
        else:
            m.semantic = 0.55 * overlap + 0.45 * lex

        # entity overlap: component + exact error signatures
        rcomps = set(r.get("components") or [r.get("component")])
        comp_hit = bool(rcomps & set(sig["component"]))
        rtext = r["_text"].lower()
        errs = [e for e in sig["error_signatures"] if e.lower() != "timeout warning"]
        err_hits = [e for e in errs if e.lower() in rtext]
        m.entity = (0.6 * comp_hit + 0.4 * (len(err_hits) / len(errs))) if errs else (1.0 if comp_hit else 0.0)

        # resolution validity / quality
        if src == "past":
            m.quality = RES_QUALITY.get(r.get("resolution_type"), 0.5)
            if r.get("resolution_type") in ("no_response", "unverified"):
                m.flags.append(("warn", "Unverified resolution - case closed without customer confirmation"))
        elif src == "bug":
            m.quality = BUG_QUALITY.get(r["status"], 0.7)
        elif src == "playbook":
            m.quality = 1.0 if r["status"] == "approved" else 0.35
            if r["status"] != "approved":
                m.flags.append(("warn", "Draft playbook - not reviewed/approved"))
        else:
            m.quality = 0.85
        if fb.get("confirmed", 0):
            m.quality = min(1.0, m.quality + 0.05 * fb["confirmed"])

        # version awareness
        m.vmult, vflags = self._version(src, r, vparse(sig["version"]))
        m.flags = vflags + m.flags

        base = 0.60 * m.semantic + 0.20 * m.entity + 0.20 * m.quality
        m.base = round(float(base), 3)
        if src == "open" and r.get("opened_hours_ago", 99) <= 24 and m.semantic > 0.4:
            base = min(1.0, base * 1.08)                                    # emerging-issue recency boost
        m.score = round(float(base * m.vmult), 3)
        m.semantic = float(m.semantic)
        m.confidence = "High" if m.score >= 0.65 else "Medium" if m.score >= 0.45 else "Low"

        # ---- explainability ("why this matched") ----
        shared = [c for c in qc & dc if c != "upgrade regression"]
        if shared:
            m.why.append("Same failure pattern: " + ", ".join(sorted(shared)))
        if comp_hit:
            m.why.append("Same component: " + ", ".join(sorted(rcomps & set(sig["component"]))))
        if err_hits:
            m.why.append("Exact error signature: " + ", ".join(err_hits))
        terms = self._top_terms(qvec, r)
        if terms:
            m.why.append("Key term overlap: " + ", ".join(terms))
        for lvl, msg in vflags:
            if lvl == "ok":
                m.why.append(msg)
        if src == "past" and r.get("resolution_type") == "confirmed_fix":
            m.why.append("Resolution confirmed by customer")
        if fb.get("confirmed"):
            m.why.append(f"{fb['confirmed']} TSR(s) marked this as a confirmed fix")

        # grounded next steps (verbatim from record)
        if src == "playbook":
            m.steps = r["steps"]
        elif src == "past":
            m.steps = [r["resolution"]]
        elif src == "bug":
            m.steps = [f"Workaround playbook: {r['workaround_playbook']}" if r.get("workaround_playbook")
                       else "No documented workaround",
                       f"Status: {r['status']}" + (f" - fixed in {r['fixed_in']}" if r.get("fixed_in") else "")
                       + (f" - target fix {r['target_fix']}" if r.get("target_fix") else "")]
        return m

    def _top_terms(self, qvec, r, k=4):
        idx = next(i for i, (_, rr) in enumerate(self.docs) if rr is r)
        prod = self.X[idx].multiply(qvec).toarray().ravel()
        top = [self.vocab[i] for i in prod.argsort()[::-1][:k + 3] if prod[i] > 0]
        return [t for t in top if not t.startswith("zz")][:k]

    @staticmethod
    def _version(src, r, cv):
        flags = []
        if cv is None:
            return 0.9, [("info", "Customer version unknown - confirm version before applying any fix")]
        if src in ("past", "open"):
            rv = vparse(r.get("version"))
            if rv is None:
                return 0.9, flags
            mult = 1.0
            if rv[:2] == cv[:2]:
                flags.append(("ok", f"Same release line (v{rv[0]}.{rv[1]})"))
            elif rv[0] == cv[0]:
                mult = 0.8
                flags.append(("warn", f"Version drift: precedent on v{vstr(rv)}, customer on v{vstr(cv)} - "
                                      "re-validate workaround"))
            else:
                mult = 0.55
                flags.append(("danger", f"Major version mismatch: precedent on v{vstr(rv)}, customer on "
                                        f"v{vstr(cv)} - workaround may be obsolete"))
            obs = vparse(r.get("obsolete_from"))
            if obs and vcmp(cv, obs) >= 0:
                mult *= 0.8
                flags.append(("danger", f"Do NOT apply on v{vstr(cv)}: {r.get('obsolete_note', 'obsolete')}"))
            return mult, flags
        lo = vparse(r.get("affected_min") or r.get("applies_min"))
        hi = vparse(r.get("affected_max") or r.get("applies_max"))
        fixed = vparse(r.get("fixed_in"))
        if src == "bug" and fixed and vcmp(cv, fixed) >= 0:
            if cv[2] is None and cv[:2] == fixed[:2]:
                return 0.9, [("info", f"Fixed in {vstr(fixed)} - confirm customer's patch level")]
            return 0.45, [("warn", f"Fixed in v{vstr(fixed)}; customer on v{vstr(cv)} - only relevant if regression")]
        if lo and hi and vcmp(cv, lo) >= 0 and vcmp(cv, hi) <= 0:
            label = "affected range" if src == "bug" else "playbook applicability"
            return 1.0, [("ok", f"v{vstr(cv)} within {label} {vstr(lo)}-{vstr(hi)}")]
        what = "Bug affects" if src == "bug" else "Playbook written for"
        return 0.5, [("warn", f"{what} v{vstr(lo)}-{vstr(hi)}; customer on v{vstr(cv)}")]

    # ---- related-case counts -------------------------------------------------
    # "Related" = the SAME issue, judged before the version penalty, with strict gates so that loosely similar
    # tickets are not counted. Version applicability is reported as a separate bucket, not used to drop cases.
    REL_SEMANTIC, REL_BASE = 0.5, 0.55

    def related_cases(self, full, sig):
        cv = vparse(sig["version"])
        rel = lambda m: m.semantic >= self.REL_SEMANTIC and m.base >= self.REL_BASE  # noqa: E731

        def same_line(m):
            rv = vparse(m.rec.get("version"))
            return bool(cv and rv and rv[:2] == cv[:2])

        def compatible(m):   # factual: same major.minor release line and not explicitly blocked
            return same_line(m) and not any("Do NOT" in msg for _, msg in m.flags)

        active = [m for m in full["open"] if rel(m)]
        past = [m for m in full["past"] if rel(m)]
        verified = [m for m in past if m.rec.get("resolution_type") in ("confirmed_fix", "workaround")]
        unverified = [m for m in past if m not in verified]
        ids = lambda ms: [m.id for m in ms]  # noqa: E731
        bugs = {}
        for m in active + past:
            if m.rec.get("linked_bug"):
                bugs[m.rec["linked_bug"]] = bugs.get(m.rec["linked_bug"], 0) + 1
        return dict(
            total=len(active) + len(past),
            active=ids(active), active_same_version=ids([m for m in active if same_line(m)]),
            past=ids(past),
            past_verified_compatible=ids([m for m in verified if compatible(m)]),
            past_verified_other_version=ids([m for m in verified if not compatible(m)]),
            past_unverified=ids(unverified),
            customers=sorted({m.rec.get("customer") for m in active + past if m.rec.get("customer")}),
            linked_bugs=dict(sorted(bugs.items(), key=lambda x: -x[1])),
            rule=f"semantic >= {self.REL_SEMANTIC} and relevance (before version penalty) >= {self.REL_BASE}",
        )

    # ---- guardrails ------------------------------------------------------------
    def _guardrails(self, results, sig):
        cv = vparse(sig["version"])
        # strict gates: a peer/root-cause claim needs BOTH a strong final score AND real semantic overlap
        peers = [m for m in results["open"] if m.score >= 0.55 and m.semantic >= 0.5]
        root = [m for m in results["bug"] + results["past"]
                if m.score >= 0.6 and m.semantic >= 0.5 and m.vmult >= 0.8]
        fix_pbs = [m for m in results["playbook"]
                   if m.rec["type"] == "resolution" and m.score >= 0.6 and m.semantic >= 0.5 and m.vmult >= 0.8]
        novel = not root and not fix_pbs
        mismatched = [m for m in results["past"] + results["bug"] + results["playbook"]
                      if any(l == "danger" or ("mismatch" in msg or "Fixed in" in msg or "written for" in msg)
                             for l, msg in m.flags if l in ("warn", "danger"))]
        unverified = [m for m in results["past"] if m.rec.get("resolution_type") in ("no_response", "unverified")]
        diag = []
        if novel:
            cand = [(self._score("playbook", p, sig, self.vec.transform([" ".join(sig["symptoms"])]), 0, None, {}), p)
                    for p in self.repos["playbook"] if p["type"] == "diagnostic"]
            for m, p in cand:
                if set(p["components"]) & set(sig["component"]):
                    m.score += 0.2
            diag = [m for m, _ in sorted(cand, key=lambda x: -x[0].score)][:2]
        linked_bugs = sorted({m.rec.get("linked_bug") for m in peers if m.rec.get("linked_bug")})
        top = max([m.score for v in results.values() for m in v] or [0])
        return dict(active_incident=bool(peers), peers=peers, linked_bugs=linked_bugs,
                    cluster_size=len(peers) + 1,
                    same_version_peers=[m for m in peers if cv and vparse(m.rec["version"])[:2] == cv[:2]],
                    novel=novel, diagnostic_playbooks=diag, version_mismatches=mismatched,
                    unverified=unverified, top_score=top,
                    overall="High" if top >= 0.65 and not novel else "Medium" if top >= 0.45 and not novel else "Low")

    # ---- synthesis (grounded) -----------------------------------------------
    def synthesize(self, text, sig, results, a):
        brief = self._template_brief(sig, results, a)
        if self.llm.enabled:
            ctx = []
            for src, ms in results.items():
                for m in ms[:3]:
                    r = m.rec
                    ctx.append({"id": r["id"], "source": src, "title": r["title"], "score": m.score,
                                "status": r.get("status") or r.get("resolution_type"),
                                "version": r.get("version") or f"{r.get('affected_min') or r.get('applies_min')}-"
                                                              f"{r.get('affected_max') or r.get('applies_max')}",
                                "flags": [f for _, f in m.flags], "text": r["_text"][:700]})
            out = self.llm.generate_json(LLM_SYNTH_PROMPT.format(
                ticket=text, signals=json.dumps({k: v for k, v in sig.items() if k != "noise_removed"}),
                records=json.dumps(ctx, indent=1), novel=a["novel"], incident=a["active_incident"]),
                system="You are a grounded support triage assistant. Use ONLY the provided records. JSON only.")
            allowed = {c["id"] for c in ctx}
            if isinstance(out, dict) and out.get("actions"):
                cited = {c for act in out["actions"] for c in act.get("citations", [])}
                mentioned = set(re.findall(r"\b(?:CASE|BUG|PB)-\d+\b", json.dumps(out)))
                if cited <= allowed and mentioned <= allowed:          # hallucination guard
                    brief = dict(headline=out.get("headline", brief["headline"]),
                                 summary=out.get("summary", ""), actions=out["actions"],
                                 generated_by=f"Gemini ({self.llm.model}) - citation-validated")
                else:
                    brief["generated_by"] += " (LLM output rejected: cited ids outside retrieved set)"
        return brief

    def _template_brief(self, sig, results, a):
        acts, head = [], []
        if a["active_incident"]:
            p = a["peers"]
            head.append(f"EMERGING INCIDENT - {len(p)} active peer case(s) match this ticket")
            for m in p:
                acts.append(dict(text=f"Link as related to {m.id} ({m.rec['customer']}, v{m.rec['version']}, "
                                      f"opened {m.rec['opened_hours_ago']:.1f}h ago, TSR {m.rec['tsr']}, "
                                      f"status {m.rec['status']}) - coordinate instead of investigating in parallel.",
                                 citations=[m.id]))
        strong = lambda m: m.score >= 0.6 and m.semantic >= 0.5 and m.vmult >= 0.8  # noqa: E731
        bugs = [m for m in results["bug"] if strong(m)]
        if bugs and not a["novel"]:
            b = bugs[0]
            head.append(f"Likely known bug {b.id} ({b.rec['status']})")
            fix = (f"fixed in {b.rec['fixed_in']}" if b.rec.get("fixed_in")
                   else f"target fix {b.rec['target_fix']}" if b.rec.get("target_fix") else "no fix version yet")
            acts.append(dict(text=f"Attach case to {b.id}: {b.rec['title']} ({fix}).", citations=[b.id]))
        pbs = [m for m in results["playbook"] if strong(m) and m.rec["status"] == "approved"
               and m.rec["type"] == "resolution"]
        if pbs and not a["novel"]:
            pb = pbs[0]
            acts.append(dict(text=f"Apply approved playbook {pb.id} - {pb.rec['title']}. First step: "
                                  f"{pb.rec['steps'][0]}", citations=[pb.id]))
            if pb.rec.get("verification"):
                acts.append(dict(text=f"Verify: {pb.rec['verification']}", citations=[pb.id]))
        past = [m for m in results["past"] if strong(m) and m.quality >= 0.8]
        if past and not a["novel"]:
            acts.append(dict(text=f"Reference precedent {past[0].id} (resolved: {past[0].rec['resolution_type']}).",
                             citations=[past[0].id]))
        if a["novel"]:
            head.append("NO VERIFIED PRECEDENT - possible new issue; no root cause asserted")
            for m in a["diagnostic_playbooks"]:
                acts.append(dict(text=f"Collect diagnostics with {m.id} - {m.rec['title']} "
                                      f"(start: {m.rec['steps'][0]})", citations=[m.id]))
            acts.append(dict(text="Flag knowledge gap / escalate to engineering with the diagnostic bundle. "
                                  "Do not promise a fix to the customer yet.", citations=[]))
        danger = [m for m in a["version_mismatches"]
                  if m.score >= 0.4 and any(l == "danger" for l, _ in m.flags)]
        danger.sort(key=lambda m: (not any("Do NOT" in msg for _, msg in m.flags), -m.score))
        for m in danger[:2]:
            msgs = [msg for l, msg in m.flags if l == "danger"]
            msg = next((x for x in msgs if "Do NOT" in x), msgs[0])
            acts.append(dict(text=f"Version guardrail on {m.id}: {msg}", citations=[m.id]))
        for m in a["unverified"][:1]:
            if m.score >= 0.45:
                acts.append(dict(text=f"Skip {m.id} as evidence - closed without verified resolution.",
                                 citations=[m.id]))
        if not sig["version"]:
            acts.insert(0, dict(text="Ask customer for exact product version (affects which precedents apply).",
                                citations=[]))
        return dict(headline=" | ".join(head) or "Related precedents found - review match cards",
                    summary="", actions=acts, generated_by="Deterministic grounded template")

    # ------------------------------ knowledge-base updates ------------------
    # No model training: adding a record + rebuilding the index makes it searchable immediately.
    def add_records(self, repo, recs):
        """Validate, upsert (by id) into the repository JSON, then rebuild the index. Returns (added, errors)."""
        path = self.data_dir / f"{REPO_FILES[repo]}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        pos = {r["id"]: i for i, r in enumerate(data)}
        added, errors = [], []
        for raw in recs:
            r = {k: v for k, v in raw.items() if not k.startswith("_") and v not in (None, "") and v == v}
            missing = [f for f in REQUIRED[repo] if not r.get(f)]
            if missing:
                errors.append(f"{r.get('id', '?')}: missing {missing}")
                continue
            for f in ("steps", "components", "error_signatures", "linked_bugs"):
                if isinstance(r.get(f), str):
                    r[f] = [x.strip() for x in r[f].split("|") if x.strip()]
            for k, v in DEFAULTS[repo].items():
                r.setdefault(k, v() if callable(v) else v)
            if r["id"] in pos:
                data[pos[r["id"]]] = r
            else:
                pos[r["id"]] = len(data)
                data.append(r)
            added.append(r["id"])
        if added:
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            self.load()
        return added, errors

    def close_case(self, rec):
        """Move a case into past_cases (and remove it from open_cases if it was logged as active)."""
        added, errors = self.add_records("past", [rec])
        if added:
            path = self.data_dir / "open_cases.json"
            data = [r for r in json.loads(path.read_text(encoding="utf-8")) if r["id"] != rec["id"]]
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            self.load()
        return added, errors

    # ------------------------------ case lookup & lifecycle ----------------
    def find(self, query):
        """Lookup by id across all repositories + intake (demo) tickets.
        Accepts 'CASE-9104', 'case 9104', '9104', 'bug-3312', 'PB-109'. Exact match first, then partial."""
        q = re.sub(r"\s+", "-", query.strip().upper())
        if not q:
            return []
        digits = re.sub(r"\D", "", q)
        pool = [(src, r) for src, recs in self.repos.items() for r in recs]
        in_kb = {r["id"] for _, r in pool}
        pool += [("intake", t) for t in self.demo_tickets if t["id"] not in in_kb]
        exact = [(s, r) for s, r in pool if r["id"].upper() == q]
        if exact:
            return exact
        return [(s, r) for s, r in pool
                if q in r["id"].upper() or (digits and len(digits) >= 3 and r["id"].endswith(digits))][:20]

    def reopen_case(self, case_id, reason, tsr="Unassigned"):
        """past -> open (status Reopened). Original resolution kept for context."""
        path = self.data_dir / "past_cases.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        rec = next((r for r in data if r["id"] == case_id), None)
        if not rec:
            return False, f"{case_id} is not a closed case"
        new = dict(id=rec["id"], title=rec["title"], component=rec["component"], version=rec["version"],
                   customer=rec.get("customer", "Unknown"), tsr=tsr, status="Reopened",
                   severity=rec.get("severity", "Sev 3"), linked_bug=rec.get("linked_bug"),
                   description=rec["description"] + f" [Reopened: {reason}]",
                   previous_resolution=rec.get("resolution"), environment=rec.get("environment", "Unknown"))
        added, errs = self.add_records("open", [new])
        if not added:
            return False, "; ".join(errs)
        path.write_text(json.dumps([r for r in data if r["id"] != case_id], indent=2), encoding="utf-8")
        self.load()
        self.record_feedback(case_id, case_id, "reopen", reason)
        return True, f"{case_id} reopened and moved to active cases"

    def close_open_case(self, case_id, resolution, resolution_type, linked_playbook=None):
        rec = next((r for r in self.repos["open"] if r["id"] == case_id), None)
        if not rec:
            return False, f"{case_id} is not an active case"
        new = {k: v for k, v in rec.items() if not k.startswith("_") and k not in
               ("status", "opened_hours_ago", "opened_at", "opened_ts", "severity", "previous_resolution")}
        new.update(resolution=resolution, resolution_type=resolution_type,
                   linked_playbook=linked_playbook or rec.get("linked_playbook"))
        added, errs = self.close_case(new)
        if added:
            self.record_feedback(case_id, case_id, "close", f"{resolution_type}: {resolution}")
            return True, f"{case_id} closed and added to past cases"
        return False, "; ".join(errs)

    def flag(self, case_id, reason, note=""):
        self.record_feedback(case_id, case_id, "flag", f"{reason}: {note}" if note else reason)

    def history(self, item_id):
        return [e for e in self.feedback_log() if e["item"] == item_id or e["ticket"] == item_id]

    # ------------------------------ feedback loop --------------------------
    def record_feedback(self, ticket_id, item_id, action, note=""):
        FEEDBACK_FILE.parent.mkdir(exist_ok=True)
        with FEEDBACK_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(dict(ts=datetime.now().isoformat(timespec="seconds"), ticket=ticket_id,
                                    item=item_id, action=action, note=note)) + "\n")

    def feedback_log(self):
        if not FEEDBACK_FILE.exists():
            return []
        return [json.loads(l) for l in FEEDBACK_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]

    def feedback_summary(self):
        s = {}
        for e in self.feedback_log():
            d = s.setdefault(e["item"], {})
            key = {"confirmed_fix": "confirmed", "helpful": "helpful", "not_relevant": "not_relevant"}.get(e["action"])
            if key:
                d[key] = d.get(key, 0) + 1
        return s


LLM_EXTRACT_PROMPT = """Extract diagnostic signals from this customer support ticket.
Allowed components: {components}
Ticket metadata: {meta}
Ticket: \"\"\"{text}\"\"\"
Return JSON with keys:
 component: list (from allowed components only),
 version: string or null (ONLY if explicitly written in the ticket),
 symptoms: list of short technical restatements of user-visible symptoms,
 error_signatures: list (exact codes/messages quoted in ticket only),
 environment: list, recent_changes: list, resource_state: list,
 technical_terms: list of up to 8 engineering terms likely used in bug reports for this failure mode
   (e.g. 'thread pool starvation', 'connection pool exhaustion') - used ONLY for search expansion.
Do not invent facts not present in the ticket."""

LLM_SYNTH_PROMPT = """New ticket: \"\"\"{ticket}\"\"\"
Extracted signals: {signals}
Retrieved records (the ONLY allowed evidence): {records}
Guardrail state: novel_issue={novel}, active_incident={incident}
Write a triage brief for the Technical Support Representative (not the customer).
Rules: cite record ids for every action; never cite ids not in the records; if novel_issue is true do NOT state
a root cause or fix - recommend diagnostic data collection and escalation; respect version-mismatch flags
(never recommend a workaround flagged 'Do NOT apply'); mention active peer cases first if active_incident.
Return JSON: {{"headline": str, "summary": str (<=3 sentences),
 "actions": [{{"text": str, "citations": [ids]}}] (max 6, ordered)}}"""
