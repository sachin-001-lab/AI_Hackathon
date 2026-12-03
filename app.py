"""
Case Intelligence & Precedent Finder - TSR Triage Console (Streamlit)
Run:  streamlit run app.py
"""
import json

import pandas as pd
import streamlit as st

from engine import COMPONENTS, TriageEngine

st.set_page_config(page_title="Case & Precedent Finder", page_icon="🔎", layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.6rem;}
.sig {display:inline-block;padding:2px 10px;margin:2px 4px 2px 0;border-radius:12px;font-size:0.82rem;
      background:rgba(49,130,206,.12);border:1px solid rgba(49,130,206,.35);}
.flag-ok{color:#2f855a}.flag-info{color:#3182ce}.flag-warn{color:#b7791f}.flag-danger{color:#c53030;font-weight:600}
.small{font-size:0.85rem;opacity:.85}
</style>""", unsafe_allow_html=True)


@st.cache_resource
def get_engine():
    return TriageEngine()


eng = get_engine()

# ---- in-app refresh: reload data/code, rebuild index, re-run the open triage (no browser reload) ----
FORM_KEYS = ["case_id", "customer", "severity", "version", "text", "lk_query"]
if "restore_form" in st.session_state:
    st.session_state.update(st.session_state.pop("restore_form"))
if st.session_state.pop("refresh_pending", False):
    if st.session_state.get("result") and st.session_state.get("result_text"):
        st.session_state.result = eng.triage(st.session_state.result_text,
                                             {"version": st.session_state.get("version", "")})
    st.session_state.last_refresh = __import__("datetime").datetime.now().strftime("%H:%M:%S")
    st.toast("Refreshed: latest data loaded and index rebuilt")

SRC_LABEL = {"bug": "🐞 Known Bugs", "playbook": "📘 Playbooks", "past": "✅ Past Resolved Cases",
             "open": "🔥 Active Current Cases"}
FLAG_ICON = {"ok": "✔", "info": "ℹ", "warn": "⚠", "danger": "⛔"}
CONF_COLOR = {"High": "green", "Medium": "orange", "Low": "gray"}

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("🔎 Precedent Finder")
    st.caption("AI-assisted support triage - decision support only, nothing is sent to customers.")
    if st.button("🔄 Refresh", use_container_width=True,
                 help="Reload data and code changes, rebuild the index and re-run the current triage "
                      "without reloading the browser"):
        get_engine.clear()                      # drop cached engine -> fresh load from disk on rerun
        # widgets below haven't rendered yet in this run, so Streamlit would drop their values on rerun
        st.session_state.restore_form = {k: st.session_state.get(k) for k in FORM_KEYS
                                         if st.session_state.get(k) is not None}
        st.session_state.refresh_pending = True
        st.rerun()
    if st.session_state.get("last_refresh"):
        st.caption(f"Last refreshed at {st.session_state.last_refresh}")
    st.markdown(f"**LLM:** {'🟢 ' + eng.llm.mode + ' / ' + eng.llm.model if eng.llm.enabled else '⚪ Offline rules'}")
    if not eng.llm.enabled:
        st.caption(f"({eng.llm.reason})")
    st.markdown(f"**Retrieval:** {eng.retrieval_backend}")
    s = eng.stats()
    c1, c2 = st.columns(2)
    c1.metric("Past cases", s["past"]); c2.metric("Active cases", s["open"])
    c1.metric("Bugs", s["bug"]); c2.metric("Playbooks", s["playbook"])
    st.divider()
    st.subheader("Load a demo ticket")
    demo_names = ["— custom —"] + [f"{t['id']} · {t['scenario']}" for t in eng.demo_tickets]
    pick = st.selectbox("Scenario", demo_names, label_visibility="collapsed")
    if st.button("Load ticket", use_container_width=True) and pick != demo_names[0]:
        t = eng.demo_tickets[demo_names.index(pick) - 1]
        st.session_state.update(case_id=t["id"], customer=t["customer"], severity=t["severity"],
                                version=t.get("version", ""), text=t["text"], result=None)
        st.rerun()

# a ticket sent from Case Lookup -> Triage (must be applied before the intake widgets are created)
if st.session_state.get("pending_load"):
    p = st.session_state.pop("pending_load")
    st.session_state.update(case_id=p["id"], customer=p.get("customer", ""), severity=p.get("severity", "Sev 3"),
                            version=p.get("version", ""), text=p["text"], result=p.get("result"),
                            result_text=p["text"])

tab_triage, tab_lookup, tab_kb, tab_eval, tab_fb, tab_arch = st.tabs(
    ["🧭 Triage", "🔍 Case Lookup", "📚 Knowledge Base", "🧪 Coverage Matrix", "📝 Feedback Log",
     "🏗 Architecture"])

# ------------------------------------------------------------------ TRIAGE
with tab_triage:
    st.subheader("New case intake")
    a, b, c, d = st.columns([1, 1.4, 0.8, 0.8])
    st.session_state.setdefault("case_id", "CASE-NEW")
    case_id = a.text_input("Case ID", key="case_id")
    customer = b.text_input("Customer", key="customer")
    sev_opts = ["Sev 1", "Sev 2", "Sev 3", "Sev 4"]
    severity = c.selectbox("Severity", sev_opts, index=sev_opts.index(st.session_state.get("severity", "Sev 3")))
    version = d.text_input("Version (optional)", key="version", placeholder="auto-detect")
    text = st.text_area("Customer problem statement", key="text", height=110,
                        placeholder="Paste the customer's description exactly as written...")
    run = st.button("▶ Run triage", type="primary", disabled=not (text or "").strip())

    if run:
        with st.spinner("Extracting signals → searching 4 repositories → ranking → synthesizing..."):
            st.session_state.result = eng.triage(text, {"version": version})
            st.session_state.result_text = text

    res = st.session_state.get("result")
    if res:
        sig, A, R, brief = res["signals"], res["assessment"], res["results"], res["brief"]

        # ---------------- STAGE 1 ----------------
        st.markdown("### Stage 1 · Extracted diagnostic signals")
        left, right = st.columns([1.15, 1])
        with left:
            chips = lambda xs: " ".join(f"<span class='sig'>{x}</span>" for x in xs) or "<i>none</i>"  # noqa
            st.markdown(f"**Component:** {chips(sig['component'])}", unsafe_allow_html=True)
            st.markdown(f"**Version:** {chips([sig['version']] if sig['version'] else [])}"
                        + ("" if sig["version"] else " ⚠ <i>not stated - ask customer</i>"), unsafe_allow_html=True)
            st.markdown(f"**Failure patterns:** {chips(sig['failure_patterns'])}", unsafe_allow_html=True)
            st.markdown(f"**Error signatures:** {chips(sig['error_signatures'])}", unsafe_allow_html=True)
            st.markdown(f"**Recent changes:** {chips(sig['recent_changes'])}", unsafe_allow_html=True)
            st.markdown(f"**Environment:** {chips(sig['environment'])}  &nbsp; **Resource state:** "
                        f"{chips(sig['resource_state'])}", unsafe_allow_html=True)
            st.markdown("**Symptoms:**")
            for sy in sig["symptoms"]:
                st.markdown(f"- {sy}")
            if sig["expansion_terms"]:
                st.caption("LLM search-expansion terms (not a diagnosis): " + ", ".join(sig["expansion_terms"]))
            st.caption(f"Extracted by: {sig['extracted_by']} · Noise removed: {len(sig['noise_removed'])} sentence(s)")
        with right:
            with st.form("refine"):
                st.markdown("**Refine signals** (TSR override)")
                v2 = st.text_input("Version", value=sig["version"] or "")
                comp2 = st.multiselect("Component", list(COMPONENTS), default=sig["component"])
                env2 = st.text_input("Add environment detail", value="")
                err2 = st.text_input("Add error signature", value="")
                if st.form_submit_button("↻ Re-run with refinements"):
                    sig2 = dict(sig)
                    sig2.update(version=v2 or None, component=comp2,
                                environment=sig["environment"] + ([env2] if env2 else []),
                                error_signatures=sig["error_signatures"] + ([err2] if err2 else []),
                                extracted_by=sig["extracted_by"] + " + TSR refined")
                    st.session_state.result = eng.triage(st.session_state.result_text, signals=sig2)
                    st.rerun()

        # ---------------- STAGE 3 banners + brief ----------------
        st.markdown("### Stage 2 + 3 · Precedent briefing")
        t = res["timings"]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Overall confidence", A["overall"])
        m2.metric("Records searched", res["searched"], help="across 4 repositories in one query")
        m3.metric("Triage latency", f"{t['total_ms']:.0f} ms")
        m4.metric("Matches surfaced", sum(len(v) for v in R.values()))

        # ---------------- related existing cases (counted over the whole knowledge base) ----------------
        rc = A["related"]
        with st.container(border=True):
            st.markdown(f"**📊 Related existing cases for this issue: {rc['total']}**"
                        + (f" &nbsp;·&nbsp; {len(rc['customers'])} customer(s)" if rc["customers"] else ""))
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("🔥 Active now", len(rc["active"]),
                      help="Open cases from other customers describing the same issue")
            k2.metric("✅ Resolved, same version", len(rc["past_verified_compatible"]),
                      help="Confirmed fix or verified workaround on the customer's release line")
            k3.metric("🧬 Resolved, other version", len(rc["past_verified_other_version"]),
                      help="Same issue resolved on a different (or unknown) release line - re-validate the fix")
            k4.metric("⚠ Closed, unverified", len(rc["past_unverified"]),
                      help="Same issue but closed without a confirmed resolution")
            if rc["active"] and rc["active_same_version"]:
                st.caption(f"{len(rc['active_same_version'])} of {len(rc['active'])} active case(s) are on the "
                           f"customer's release line (v{sig['version']}).")
            with st.expander("Show case IDs and counting rule"):
                fmt = lambda xs: ", ".join(f"`{x}`" for x in xs) or "—"  # noqa: E731
                st.markdown(f"- **Active now:** {fmt(rc['active'])}\n"
                            f"- **Resolved, same version:** {fmt(rc['past_verified_compatible'])}\n"
                            f"- **Resolved, other version:** {fmt(rc['past_verified_other_version'])}\n"
                            f"- **Closed, unverified:** {fmt(rc['past_unverified'])}\n"
                            f"- **Linked bugs across these cases:** "
                            + (", ".join(f"`{b}` ×{n}" for b, n in rc["linked_bugs"].items()) or "—"))
                st.caption(f"Counted across ALL {res['searched']} records (not only the cards shown). "
                           f"A case counts as related only if {rc['rule']}. Loosely similar tickets are excluded.")

        if A["active_incident"]:
            peers = ", ".join(f"{m.id} ({m.rec['customer']}, {m.rec['opened_hours_ago']:.1f}h ago, TSR "
                              f"{m.rec['tsr']})" for m in A["peers"])
            st.error(f"🚨 **Emerging incident:** {A['cluster_size']} customers incl. this one report the same issue. "
                     f"Active peers: {peers}."
                     + (f" Linked bug(s): {', '.join(A['linked_bugs'])}." if A["linked_bugs"] else
                        " No bug linked yet - consider raising one."))
        if A["novel"]:
            st.warning("🧭 **Low confidence / possible novel issue.** No version-compatible verified bug, case or "
                       "resolution playbook found. The assistant will NOT propose a root cause - collect "
                       "diagnostics and escalate.")
        dangers = [m for m in A["version_mismatches"] if any(l == "danger" for l, _ in m.flags) and m.score >= 0.35]
        if dangers:
            st.warning("🧬 **Version guardrail:** " + "; ".join(
                f"{m.id} is from an incompatible version" for m in dangers[:3]) + ". See flags on cards.")

        with st.container(border=True):
            st.markdown(f"#### 📋 {brief['headline']}")
            if brief.get("summary"):
                st.write(brief["summary"])
            for i, act in enumerate(brief["actions"], 1):
                cites = " ".join(f"`{c}`" for c in act.get("citations", []))
                st.markdown(f"**{i}.** {act['text']} {cites}")
            st.caption(f"Synthesis: {brief['generated_by']} · every action cites a retrieved record")

        # ---------------- categorized match cards ----------------
        def card(m, key_prefix):
            r = m.rec
            with st.container(border=True):
                h1, h2 = st.columns([4, 1.3])
                h1.markdown(f"**{r['id']} · {r['title']}**")
                h2.markdown(f":{CONF_COLOR[m.confidence]}[**{m.confidence}** · {m.score:.2f}]")
                st.progress(min(1.0, m.score))
                meta = []
                if m.source == "bug":
                    meta = [f"Status: **{r['status']}**", f"Affects {r['affected_min']}–{r['affected_max']}",
                            f"Fixed in {r['fixed_in']}" if r.get("fixed_in") else
                            (f"Target {r['target_fix']}" if r.get("target_fix") else ""), f"Owner: {r['owner']}"]
                elif m.source == "playbook":
                    meta = [f"Type: **{r['type']}**", f"Status: {r['status']}",
                            f"Applies {r['applies_min']}–{r['applies_max']}"]
                elif m.source == "past":
                    meta = [f"v{r['version']}", f"Resolution: **{r['resolution_type'].replace('_', ' ')}**",
                            f"{r['customer']}", f"closed {r['closed']}"]
                else:
                    meta = [f"v{r['version']}", f"**{r['status']}**", f"{r['customer']}", f"TSR {r['tsr']}",
                            f"opened {r['opened_hours_ago']:.1f}h ago", f"bug: {r.get('linked_bug') or '—'}"]
                st.markdown("<span class='small'>" + " · ".join(x for x in meta if x) + "</span>",
                            unsafe_allow_html=True)
                st.markdown("**Why this matched**")
                for w in m.why or ["Weak textual similarity only"]:
                    st.markdown(f"- {w}")
                for lvl, msg in m.flags:
                    if lvl != "ok":
                        st.markdown(f"<div class='flag-{lvl}'>{FLAG_ICON[lvl]} {msg}</div>", unsafe_allow_html=True)
                with st.expander("Details, steps & citation"):
                    st.markdown(f"**Source record:** `{r['id']}` ({SRC_LABEL[m.source]})")
                    st.write(r.get("description") or r.get("summary"))
                    if m.steps:
                        st.markdown("**Grounded steps (verbatim from source):**")
                        for i, s_ in enumerate(m.steps, 1):
                            st.markdown(f"{i}. {s_}")
                    if r.get("verification"):
                        st.markdown(f"**Verification:** {r['verification']}")
                    st.caption(f"score = (0.6·semantic {m.semantic:.2f} + 0.2·entity {m.entity:.2f} + "
                               f"0.2·quality {m.quality:.2f}) × version {m.vmult:.2f}")
                fb = m.feedback
                if fb:
                    st.caption(f"Feedback: 👍 {fb.get('helpful', 0)} · ✅ {fb.get('confirmed', 0)} · "
                               f"✖ {fb.get('not_relevant', 0)}")
                b1, b2, b3, b4 = st.columns(4)
                k = f"{key_prefix}_{r['id']}"
                if b1.button("👍 Helpful", key=k + "h"):
                    eng.record_feedback(case_id, r["id"], "helpful"); st.toast(f"Logged: {r['id']} helpful")
                if b2.button("✅ Confirmed fix", key=k + "c"):
                    eng.record_feedback(case_id, r["id"], "confirmed_fix"); st.toast("Logged confirmed fix")
                if m.source == "open":
                    if b3.button("🔗 Link duplicate", key=k + "l"):
                        eng.record_feedback(case_id, r["id"], "link_duplicate"); st.toast(f"Linked to {r['id']}")
                if b4.button("✖ Not relevant", key=k + "n"):
                    eng.record_feedback(case_id, r["id"], "not_relevant"); st.toast("Logged")

        order = ["open", "bug", "playbook", "past"] if A["active_incident"] else ["bug", "playbook", "past", "open"]
        tabs = st.tabs([f"{SRC_LABEL[s_]} ({len(R[s_])})" for s_ in order]
                       + ([f"🩺 Diagnostic Playbooks ({len(A['diagnostic_playbooks'])})"] if A["novel"] else []))
        for tb, s_ in zip(tabs, order):
            with tb:
                if not R[s_]:
                    st.info("No relevant matches above threshold in this repository.")
                for m in R[s_]:
                    card(m, s_)
        if A["novel"]:
            with tabs[-1]:
                st.caption("Recommended for data collection only — no root cause asserted.")
                for m in A["diagnostic_playbooks"]:
                    card(m, "diag")

        st.divider()
        g1, g2 = st.columns([3, 1])
        gap_note = g1.text_input("Knowledge gap / escalation note",
                                 placeholder="e.g. Recurring issue on 4.3 - no bug or playbook exists")
        if g2.button("🚩 Flag knowledge gap", use_container_width=True):
            eng.record_feedback(case_id, "KNOWLEDGE-GAP", "flag_gap", gap_note)
            st.success("Gap flagged for Support Ops / Engineering review.")

        # ---------------- save this ticket back into the knowledge base ----------------
        st.markdown("### 💾 Save this ticket to the knowledge base")
        st.caption("No retraining needed - the record is indexed immediately and the next matching ticket will find it.")
        title_default = (sig["symptoms"][0] if sig["symptoms"] else st.session_state.result_text)[:90]
        comp_default = sig["component"][0] if sig["component"] else list(COMPONENTS)[0]
        s1, s2 = st.tabs(["🔥 Log as ACTIVE case (investigating)", "✅ CLOSE as resolved → past cases"])
        with s1, st.form("save_open"):
            o_title = st.text_input("Title", value=title_default)
            o1, o2, o3 = st.columns(3)
            o_comp = o1.selectbox("Component", list(COMPONENTS), index=list(COMPONENTS).index(comp_default))
            o_ver = o2.text_input("Version", value=sig["version"] or "")
            o_tsr = o3.text_input("Assigned TSR", value="")
            o_bug = st.selectbox("Linked bug (optional)", ["—"] + [m.id for m in R["bug"]])
            if st.form_submit_button("Save as active case"):
                added, errs = eng.add_records("open", [dict(
                    id=case_id, title=o_title, component=o_comp, version=o_ver, customer=customer,
                    tsr=o_tsr or "Unassigned", status="Investigating", severity=severity,
                    linked_bug=None if o_bug == "—" else o_bug, description=st.session_state.result_text,
                    environment=", ".join(sig["environment"]) or "Unknown")])
                if added:
                    st.success(f"{case_id} logged as active. Other TSRs triaging a similar ticket will now see it.")
                else:
                    st.error("; ".join(errs))
        with s2, st.form("save_past"):
            p_title = st.text_input("Title", value=title_default, key="p_title")
            c1_, c2_, c3_ = st.columns(3)
            p_comp = c1_.selectbox("Component", list(COMPONENTS), index=list(COMPONENTS).index(comp_default),
                                   key="p_comp")
            p_ver = c2_.text_input("Version", value=sig["version"] or "", key="p_ver")
            p_type = c3_.selectbox("Resolution type", ["confirmed_fix", "workaround", "no_response", "unverified"])
            p_res = st.text_area("Resolution (what actually fixed it)", height=80,
                                 placeholder="e.g. Applied PB-109, customer confirmed jobs complete")
            l1, l2 = st.columns(2)
            p_bug = l1.selectbox("Linked bug", ["—"] + [m.id for m in R["bug"]], key="p_bug")
            p_pb = l2.selectbox("Linked playbook", ["—"] + [m.id for m in R["playbook"]], key="p_pb")
            if st.form_submit_button("Close & add to past cases"):
                added, errs = eng.close_case(dict(
                    id=case_id, title=p_title, component=p_comp, version=p_ver, customer=customer,
                    description=st.session_state.result_text, resolution=p_res, resolution_type=p_type,
                    linked_bug=None if p_bug == "—" else p_bug, linked_playbook=None if p_pb == "—" else p_pb,
                    environment=", ".join(sig["environment"]) or "Unknown"))
                if added:
                    for fid in [x for x in (p_bug, p_pb) if x != "—"] if p_type == "confirmed_fix" else []:
                        eng.record_feedback(case_id, fid, "confirmed_fix", "auto on case close")
                    st.success(f"{case_id} added to past cases and index rebuilt "
                               f"({eng.stats()['past']} past cases now).")
                else:
                    st.error("; ".join(errs) or "Nothing saved")

# ------------------------------------------------------------------ CASE LOOKUP
LOC = {"open": ("🔥 Active case", "red"), "past": ("✅ Closed / past case", "green"),
       "bug": ("🐞 Bug record", "violet"), "playbook": ("📘 Playbook", "blue"),
       "intake": ("📥 Incoming ticket - not in knowledge base", "orange")}
with tab_lookup:
    st.subheader("Search by Case / Bug / Playbook ID")
    q1, q2 = st.columns([4, 1])
    query = q1.text_input("ID", key="lk_query", placeholder="e.g. CASE-9088, 9088, BUG-3312, PB-109",
                          label_visibility="collapsed")
    q2.button("🔍 Search", use_container_width=True, type="primary")
    if st.session_state.get("lk_done"):
        st.success(st.session_state.pop("lk_done"))

    hits = eng.find(query) if query else []
    if query and not hits:
        st.warning(f"No record found for **{query}** in active cases, past cases, bugs, playbooks or intake queue.")
    if len(hits) > 1:
        labels = [f"{r['id']} · {r['title'][:70]} ({LOC[s][0]})" for s, r in hits]
        sel = st.radio(f"{len(hits)} matches - pick one", labels, key="lk_pick")
        src, rec = hits[labels.index(sel)]
    elif hits:
        src, rec = hits[0]

    if hits:
        rid = rec["id"]
        hist = eng.history(rid)
        flags = [h for h in hist if h["action"] == "flag"]
        with st.container(border=True):
            h1, h2 = st.columns([3, 1.4])
            h1.markdown(f"### {rid} · {rec.get('title') or rec.get('scenario', '')}")
            h2.markdown(f":{LOC[src][1]}-background[**{LOC[src][0]}**]")
            if flags:
                st.markdown(":red[🚩 **Flagged:** " + " · ".join(f["note"] for f in flags[-3:]) + "]")
            fields = {"Status": rec.get("status") or (rec.get("resolution_type", "").replace("_", " ") or None),
                      "Component": rec.get("component"), "Version": rec.get("version") or (
                          f"{rec.get('affected_min') or rec.get('applies_min')}–"
                          f"{rec.get('affected_max') or rec.get('applies_max')}" if src in ("bug", "playbook")
                          else None),
                      "Customer": rec.get("customer"), "TSR": rec.get("tsr"), "Severity": rec.get("severity"),
                      "Linked bug": rec.get("linked_bug"), "Linked playbook": rec.get("linked_playbook"),
                      "Opened": rec.get("opened_at") or rec.get("opened"), "Closed": rec.get("closed")}
            fields = {k: v for k, v in fields.items() if v}
            cols = st.columns(min(5, len(fields)) or 1)
            for i, (k, v) in enumerate(fields.items()):
                cols[i % len(cols)].markdown(f"<span class='small'>{k}</span><br><b>{v}</b>", unsafe_allow_html=True)
            st.markdown("**Description**")
            st.write(rec.get("description") or rec.get("text") or rec.get("summary"))
            if rec.get("resolution"):
                st.markdown(f"**Resolution:** {rec['resolution']}")
            if rec.get("previous_resolution"):
                st.markdown(f"**Previous resolution (before reopen):** {rec['previous_resolution']}")
            if rec.get("steps"):
                st.markdown("**Steps:** " + " → ".join(rec["steps"]))

        is_case = src in ("open", "past", "intake")
        a1, a2, a3, a4, a5 = st.tabs(["↩ Reopen", "✅ Close", "🚩 Flag", "➕ Add to knowledge base",
                                      "🔎 Find precedents"])
        with a1:
            if src != "past":
                st.info("Only closed (past) cases can be reopened." + (" This case is already active."
                                                                       if src == "open" else ""))
            else:
                with st.form("lk_reopen"):
                    reason = st.text_input("Reason for reopening *", placeholder="e.g. Issue recurred after 4.2.1 patch")
                    tsr = st.text_input("Assign TSR", value=rec.get("tsr", ""))
                    if st.form_submit_button("↩ Reopen case", type="primary"):
                        if not reason.strip():
                            st.error("Reason is required.")
                        else:
                            ok, msg = eng.reopen_case(rid, reason, tsr or "Unassigned")
                            st.session_state.lk_done = msg if ok else None
                            if ok:
                                st.rerun()
                            st.error(msg)
        with a2:
            if src != "open":
                st.info("Only active cases can be closed." + (" This case is already closed." if src == "past" else "")
                        + (" Add it to the knowledge base first." if src == "intake" else ""))
            else:
                with st.form("lk_close"):
                    res_txt = st.text_area("Resolution (what fixed it) *", height=80)
                    c1_, c2_ = st.columns(2)
                    rtype = c1_.selectbox("Resolution type", ["confirmed_fix", "workaround", "no_response", "unverified"])
                    pbs = ["—"] + [p["id"] for p in eng.repos["playbook"]]
                    pb = c2_.selectbox("Linked playbook", pbs)
                    if st.form_submit_button("✅ Close case", type="primary"):
                        if not res_txt.strip():
                            st.error("Resolution is required.")
                        else:
                            ok, msg = eng.close_open_case(rid, res_txt, rtype, None if pb == "—" else pb)
                            if ok:
                                st.session_state.lk_done = msg
                                st.rerun()
                            st.error(msg)
        with a3:
            with st.form("lk_flag"):
                reason = st.selectbox("Flag reason", ["Needs review", "Possible duplicate", "Escalate to engineering",
                                                      "Outdated / incorrect information", "Knowledge gap",
                                                      "Customer impact rising"])
                note = st.text_input("Note")
                if st.form_submit_button("🚩 Flag"):
                    eng.flag(rid, reason, note)
                    st.session_state.lk_done = f"{rid} flagged: {reason}"
                    st.rerun()
        with a4:
            if src != "intake":
                st.info(f"{rid} is already in the knowledge base ({LOC[src][0]}).")
            else:
                sig0 = eng.extract_signals(rec["text"], {"version": rec.get("version", "")})
                with st.form("lk_add"):
                    as_what = st.radio("Add as", ["🔥 Active case", "✅ Resolved past case"], horizontal=True)
                    title = st.text_input("Title *", value=(sig0["symptoms"][0] if sig0["symptoms"] else "")[:90])
                    c1_, c2_, c3_ = st.columns(3)
                    comp0 = sig0["component"][0] if sig0["component"] else list(COMPONENTS)[0]
                    comp = c1_.selectbox("Component", list(COMPONENTS), index=list(COMPONENTS).index(comp0))
                    ver = c2_.text_input("Version *", value=sig0["version"] or "")
                    tsr = c3_.text_input("TSR", value="")
                    res_txt = st.text_area("Resolution (only for resolved)", height=70)
                    rtype = st.selectbox("Resolution type (only for resolved)",
                                         ["confirmed_fix", "workaround", "no_response", "unverified"])
                    if st.form_submit_button("➕ Add to knowledge base", type="primary"):
                        base = dict(id=rid, title=title, component=comp, version=ver,
                                    customer=rec.get("customer", "Unknown"), tsr=tsr or "Unassigned",
                                    description=rec["text"], environment=", ".join(sig0["environment"]) or "Unknown")
                        if as_what.startswith("🔥"):
                            added, errs = eng.add_records("open", [dict(base, status="New",
                                                                        severity=rec.get("severity", "Sev 3"))])
                        else:
                            added, errs = eng.add_records("past", [dict(base, resolution=res_txt,
                                                                        resolution_type=rtype)])
                        if added:
                            eng.record_feedback(rid, rid, "add_kb", as_what)
                            st.session_state.lk_done = f"{rid} added to knowledge base as {as_what}"
                            st.rerun()
                        st.error("; ".join(errs))
        with a5:
            text_ = rec.get("description") or rec.get("text") or ""
            st.caption("Runs the full triage pipeline on this record's description (excluding the record itself).")
            if not is_case:
                st.info("Precedent search is for cases. Bugs/playbooks are already knowledge items.")
            elif st.button("🔎 Run triage on this case", type="primary"):
                r_ = eng.triage(text_, {"version": rec.get("version", "")}, exclude=rid)  # never match itself
                st.session_state.pending_load = dict(id=rid, customer=rec.get("customer", ""), text=text_,
                                                     severity=rec.get("severity", "Sev 3"),
                                                     version=rec.get("version", ""), result=r_)
                st.rerun()
            if st.session_state.get("result") and st.session_state.get("case_id") == rid:
                st.success(f"Triage results for {rid} are loaded - open the 🧭 Triage tab.")

        st.markdown("**Activity history**")
        if hist:
            st.dataframe(pd.DataFrame(hist)[::-1], use_container_width=True, hide_index=True)
        else:
            st.caption("No actions recorded yet.")

# ------------------------------------------------------------------ KB
with tab_kb:
    src = st.radio("Repository", list(SRC_LABEL), format_func=lambda x: SRC_LABEL[x], horizontal=True)
    df = pd.DataFrame([{k: v for k, v in r.items() if not k.startswith("_")} for r in eng.repos[src]])
    st.dataframe(df, use_container_width=True, hide_index=True)

    from engine import REQUIRED
    st.markdown(f"#### ➕ Bulk add to {SRC_LABEL[src]}")
    st.caption(f"Upload CSV or JSON. Required columns: `{', '.join(REQUIRED[src])}`. "
               "List fields (steps, components, error_signatures) use `|` as separator. Same id = update.")
    tmpl = pd.DataFrame(columns=REQUIRED[src]).to_csv(index=False)
    st.download_button("Download CSV template", tmpl, file_name=f"{src}_template.csv")
    up = st.file_uploader("Upload file", type=["csv", "json"], key=f"up_{src}")
    if up is not None and st.button(f"Import into {SRC_LABEL[src]}", key=f"imp_{src}"):
        try:
            recs = (pd.read_csv(up, dtype=str).to_dict("records") if up.name.endswith(".csv")
                    else json.loads(up.read().decode("utf-8")))
            if isinstance(recs, dict):
                recs = [recs]
            added, errs = eng.add_records(src, recs)
            if added:
                st.success(f"Added/updated {len(added)}: {', '.join(added)} - index rebuilt.")
            for e_ in errs:
                st.error(e_)
        except Exception as ex:
            st.error(f"Could not read file: {ex}")

# ------------------------------------------------------------------ EVAL
with tab_eval:
    st.markdown("Automated checks for the acceptance scenarios and edge cases "
                "(symptom→bug mapping, concurrent incidents, version mismatch, novel-issue fallback).")
    if st.button("Run coverage matrix"):
        from evaluate import run_all
        df = run_all(eng)
        st.metric("Checks passed", f"{int(df.passed.sum())}/{len(df)}")
        summ = df.groupby(["ticket", "situation"]).agg(checks=("passed", "size"), passed=("passed", "sum"),
                                                       latency_ms=("latency_ms", "first")).reset_index()
        st.dataframe(summ, use_container_width=True, hide_index=True)
        st.dataframe(df, use_container_width=True, hide_index=True)

# ------------------------------------------------------------------ FEEDBACK
with tab_fb:
    log = eng.feedback_log()
    if log:
        st.dataframe(pd.DataFrame(log)[::-1], use_container_width=True, hide_index=True)
    else:
        st.info("No feedback yet. Use the buttons on match cards.")

# ------------------------------------------------------------------ ARCH
with tab_arch:
    st.graphviz_chart("""
digraph G { rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#EBF4FF", fontname=Helvetica];
 subgraph cluster_k {label="Unified Knowledge & Context Layer"; style=dashed;
   past [label="Past resolved cases"]; open [label="Active open cases"]; bugs [label="Bug tracker"];
   pb [label="Playbooks / runbooks"]; idx [label="Hybrid index\\n(Vertex embeddings | TF-IDF)\\n+ symptom ontology\\n+ metadata", fillcolor="#FEFCBF"]; }
 ui [label="TSR Triage UI\\n(Streamlit)", fillcolor="#C6F6D5"];
 ext [label="Stage 1\\nSignal extraction\\n(rules + Gemini, validated)"];
 ret [label="Stage 2\\nParallel retrieval\\n4 repositories"];
 rank [label="Stage 3\\nHybrid ranking\\nsemantic+entity+quality\\n× version multiplier"];
 guard [label="Guardrails\\nincident cluster · version drift\\nunverified · novel fallback", fillcolor="#FED7D7"];
 syn [label="Grounded synthesis\\n(citation-validated)"];
 fb [label="Feedback loop\\nhelpful / confirmed / link / gap"];
 past->idx; open->idx; bugs->idx; pb->idx;
 ui->ext->ret; idx->ret; ret->rank->guard->syn->ui; ui->fb->rank [style=dashed];
}""")
    st.markdown("See `docs/ARCHITECTURE.md` for the full write-up.")
