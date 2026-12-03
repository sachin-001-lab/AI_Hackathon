"""
Precedent & Edge-Case Coverage Matrix - automated evaluation.
Runs every demo scenario through the engine and checks retrieval + guardrail expectations.
Writes docs/coverage_matrix.md and docs/coverage_matrix.csv

Run: python evaluate.py
"""
from pathlib import Path

import pandas as pd

from engine import TriageEngine

# expectation types:
#   top1:<src>:<id>   id must be rank-1 in that source     top3:<src>:<id>  within top-3
#   peer:<id>         flagged as active peer case           incident:<bool>  novel:<bool>
#   flag:<id>:<text>  match card for id carries a flag containing text
#   diag:<id>         recommended diagnostic playbook       noact:<id>       brief must NOT recommend applying id
#   rel:<bucket>:<id>   related-case count includes id in that bucket (bucket 'past' = any past bucket)
#   nrel:<id>           look-alike case must NOT be counted as related (precision of the counts)
SCENARIOS = [
    ("CASE-9110", "Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook)",
     ["top1:bug:BUG-2987", "top1:playbook:PB-077", "top3:past:CASE-7731", "flag:CASE-7702:Unverified",
      "novel:False", "incident:False",
      "rel:past_verified_compatible:CASE-7731", "rel:past_unverified:CASE-7702",
      "nrel:CASE-9097", "nrel:CASE-8840", "nrel:CASE-9088"]),
    ("CASE-9104", "Concurrent / emerging incident (active peer cases + bug in progress)",
     ["incident:True", "peer:CASE-9088", "peer:CASE-9097", "top1:bug:BUG-3312", "top1:playbook:PB-109",
      "top3:past:CASE-8840", "flag:CASE-8012:Version drift", "flag:PB-120:Draft",
      "rel:active:CASE-9088", "rel:active:CASE-9097", "rel:past_verified_compatible:CASE-8840",
      "rel:past_verified_other_version:CASE-8012", "nrel:CASE-7731"]),
    ("CASE-9112", "Version & environment drift (v3.8 precedent vs v4.3 customer)",
     ["novel:True", "flag:CASE-6120:Do NOT apply", "flag:BUG-2710:Fixed in", "flag:PB-088:written for",
      "diag:PB-131", "noact:PB-088",
      "rel:past_verified_other_version:CASE-6120", "rel:past_verified_other_version:CASE-6188"]),
    ("CASE-9115", "Novel issue - no exact match (no fabricated fix)",
     ["novel:True", "incident:False", "diag:PB-140",
      "nrel:CASE-7705", "nrel:CASE-7738", "nrel:CASE-8018", "nrel:CASE-7999", "nrel:CASE-9099"]),
    ("CASE-9118", "Vocabulary gap - credential rotation",
     ["top1:bug:BUG-3150", "top1:playbook:PB-071", "novel:False",
      "rel:past:CASE-7014", "rel:past:CASE-7032", "nrel:CASE-7787", "nrel:CASE-6120", "nrel:CASE-6188"]),
    ("CASE-9120", "Vocabulary gap - API throttling + concurrent case",
     ["top1:bug:BUG-3001", "top1:playbook:PB-060", "peer:CASE-9090", "incident:True",
      "rel:active:CASE-9090", "rel:past:CASE-7080", "rel:past:CASE-7141"]),
]


def check(res, exp):
    r, a, brief = res["results"], res["assessment"], res["brief"]
    kind, _, rest = exp.partition(":")
    if kind in ("top1", "top3"):
        src, rid = rest.split(":")
        ids = [m.id for m in r[src]]
        k = 1 if kind == "top1" else 3
        return rid in ids[:k], f"rank={ids.index(rid) + 1 if rid in ids else '-'}"
    if kind == "peer":
        ids = [m.id for m in a["peers"]]
        return rest in ids, f"peers={ids}"
    if kind in ("incident", "novel"):
        val = a["active_incident"] if kind == "incident" else a["novel"]
        return str(val) == rest, f"{kind}={val}"
    if kind == "flag":
        rid, text = rest.split(":", 1)
        allm = [m for v in r.values() for m in v]
        m = next((m for m in allm if m.id == rid), None)
        if not m:
            return False, "not surfaced"
        ok = any(text.lower() in msg.lower() for _, msg in m.flags)
        return ok, "flagged" if ok else f"flags={[f for _, f in m.flags]}"
    if kind == "diag":
        ids = [m.id for m in a["diagnostic_playbooks"]]
        return rest in ids, f"diag={ids}"
    if kind in ("rel", "nrel"):
        rc = a["related"]
        buckets = ["active", "past_verified_compatible", "past_verified_other_version", "past_unverified"]
        where = [b for b in buckets if (rest.split(":")[-1]) in rc[b]]
        if kind == "nrel":
            return not where, "not counted" if not where else f"wrongly counted in {where}"
        bucket, rid = rest.split(":")
        ok = bool(where) if bucket == "past" else bucket in where
        return ok, f"in {where or 'none'}"
    if kind == "noact":
        bad = [x for x in brief["actions"] if rest in x.get("citations", []) and "apply" in x["text"].lower()
               and "guardrail" not in x["text"].lower()]
        return not bad, "not recommended" if not bad else "recommended!"
    return False, "unknown check"


def run_all(engine=None):
    engine = engine or TriageEngine()
    tickets = {t["id"]: t for t in engine.demo_tickets}
    rows = []
    for tid, situation, exps in SCENARIOS:
        t = tickets[tid]
        res = engine.triage(t["text"], {"version": t.get("version", "")})
        for e in exps:
            ok, detail = check(res, e)
            rows.append(dict(ticket=tid, situation=situation, check=e, passed=ok, detail=detail,
                             latency_ms=round(res["timings"]["total_ms"], 1)))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = run_all()
    out = Path(__file__).parent / "docs"
    out.mkdir(exist_ok=True)
    df.to_csv(out / "coverage_matrix.csv", index=False)
    summ = df.groupby(["ticket", "situation"]).agg(checks=("passed", "size"), passed=("passed", "sum"),
                                                   latency_ms=("latency_ms", "first")).reset_index()
    retr = df[df.check.str.startswith(("top1", "top3", "peer", "diag"))]
    cnt = df[df.check.str.startswith(("rel", "nrel"))]
    guard = df[~df.index.isin(retr.index) & ~df.index.isin(cnt.index)]
    md = ["# Precedent & Edge-Case Coverage Matrix", "",
          f"Overall: **{df.passed.sum()}/{len(df)} checks passed** | "
          f"Retrieval precision checks: {retr.passed.sum()}/{len(retr)} | "
          f"Guardrail checks: {guard.passed.sum()}/{len(guard)} | "
          f"Related-case count checks: {cnt.passed.sum()}/{len(cnt)}", "",
          "## Per scenario", "", summ.to_markdown(index=False), "", "## All checks", "",
          df.to_markdown(index=False)]
    (out / "coverage_matrix.md").write_text("\n".join(md), encoding="utf-8")
    print(df.to_string(index=False))
    print(f"\nPASSED {df.passed.sum()}/{len(df)}")
