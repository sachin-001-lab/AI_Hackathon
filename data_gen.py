"""
Synthetic (dummy) support dataset generator for the Case & Precedent Finder.

Product is FICTIONAL: "NimbusFlow Data Platform". No real customer / client data.
Creates 4 repositories + demo tickets under ./data :
  past_cases.json   - historical resolved / closed cases
  open_cases.json   - active (current) cases from other customers
  bugs.json         - engineering bug records
  playbooks.json    - troubleshooting playbooks / runbooks
  demo_tickets.json - incoming tickets used for the 3 acceptance scenarios (+ extras)

Run:  python data_gen.py
"""
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)
DATA = Path(__file__).parent / "data"
DATA.mkdir(exist_ok=True)
NOW = datetime.now()

CUSTOMERS = ["Acme Logistics", "Bluepeak Retail", "Northwind Health", "Orion Freight", "Lumen Bank (demo)",
             "Sable Energy", "Cobalt Telecom", "Harbor Insurance", "Vertex Foods", "Quill Publishing",
             "Granite Manufacturing", "Juniper Pharma", "Kestrel Airlines", "Maple Education", "Zenith Media"]
TSRS = ["Priya Nair", "Daniel Okafor", "Mei Lin", "Carlos Ruiz", "Aisha Khan", "Tom Becker", "Sara Iqbal"]
ENVS = ["On-prem, RHEL 8, 3 gateway nodes", "GCP GKE, 6 gateway pods", "AWS EC2, 2 gateway nodes",
        "Azure VM, single node", "On-prem, Windows Server 2019", "GCP Compute Engine, 4 nodes"]


def d(days_ago):
    return (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# BUGS (engineering vocabulary on purpose -> symptom/root-cause vocabulary gap)
# ---------------------------------------------------------------------------
bugs = [
    dict(id="BUG-3312", title="Connection pool exhaustion in v4.2 async batch worker under high latency",
         component="Batch Sync", components=["Batch Sync", "Gateway"],
         description=("AsyncBatchWorker leases an upstream connection per chunk and does not release the lease "
                      "until the downstream ack arrives. When p99 ack latency exceeds ~300 ms the worker pool "
                      "(default batch.worker.pool.max=32) drains at roughly 80% job progress; remaining chunks block "
                      "on lease acquisition until BatchTimeoutException (ERR-GW-504) is raised. Host CPU/memory "
                      "remain nominal because threads are parked, not busy. Log signature: PoolLeaseTimeout."),
         error_signatures=["ERR-GW-504", "PoolLeaseTimeout", "BatchTimeoutException"],
         affected_min="4.2.0", affected_max="4.2.1", fixed_in=None, target_fix="4.2.2",
         status="Fix in Progress", workaround_playbook="PB-109", created=d(4), owner="Batch Platform Team"),
    dict(id="BUG-2987", title="Thread-pool starvation in CSV/XLSX serializer for large report exports",
         component="Reporting & Export", components=["Reporting & Export"],
         description=("ExportService submits row-serialization tasks to a bounded pool (export.serializer.threads=4) "
                      "and the parent task waits on child futures in the same pool. For exports above ~50k rows all "
                      "workers block on each other (nested-future starvation) and the export never completes; the UI "
                      "spinner remains indefinitely. Small exports are unaffected. Thread dump shows xlsx-serializer "
                      "threads in WAITING state."),
         error_signatures=["xlsx-serializer", "ExportTimeout"],
         affected_min="4.0.0", affected_max="4.1.2", fixed_in="4.1.3", target_fix=None,
         status="Fixed", workaround_playbook="PB-077", created=d(120), owner="Reporting Team"),
    dict(id="BUG-2710", title="Token cache race condition causes SSO redirect loop (v3.x session manager)",
         component="Auth / SSO", components=["Auth / SSO"],
         description=("Legacy SessionManager writes the SAML token to the cache asynchronously; when the browser "
                      "follows the post-assertion redirect before the write completes, the session lookup misses and "
                      "the user is redirected back to the IdP, producing a login loop. Session manager rewritten in 4.0."),
         error_signatures=["SessionLookupMiss", "SAML"],
         affected_min="3.6.0", affected_max="3.8.9", fixed_in="3.9.0", target_fix=None,
         status="Fixed", workaround_playbook="PB-088", created=d(620), owner="Identity Team"),
    dict(id="BUG-3001", title="Rate limiter counts client retries against tenant quota (HTTP 429 amplification)",
         component="Public API", components=["Public API"],
         description=("TokenBucketLimiter decrements the tenant bucket for retried requests including those "
                      "rejected with 429, so clients with aggressive retry policies lock themselves out for the "
                      "whole window. Response header X-RateLimit-Remaining stays 0."),
         error_signatures=["HTTP 429", "X-RateLimit-Remaining"],
         affected_min="4.0.0", affected_max="4.2.1", fixed_in=None, target_fix="4.3.1",
         status="Open", workaround_playbook="PB-060", created=d(60), owner="API Team"),
    dict(id="BUG-2650", title="Scheduler skips jobs during DST fall-back transition",
         component="Scheduler", components=["Scheduler"],
         description=("CronTrigger computes next-fire time in local wall-clock; during the repeated hour of a "
                      "DST fall-back the trigger is considered already fired and is skipped."),
         error_signatures=["MisfireSkipped"],
         affected_min="3.8.0", affected_max="4.1.1", fixed_in="4.1.2", target_fix=None,
         status="Fixed", workaround_playbook="PB-095", created=d(400), owner="Scheduler Team"),
    dict(id="BUG-3120", title="SMTP relay connection not reused, causing notification queue backlog",
         component="Notifications", components=["Notifications"],
         description=("NotificationDispatcher opens a new TLS session per message; relays with connection rate "
                      "limits throttle the dispatcher and the outbound queue grows; alert emails arrive hours late."),
         error_signatures=["421 Too many connections", "QueueDepthHigh"],
         affected_min="4.1.0", affected_max="4.2.1", fixed_in=None, target_fix="4.2.2",
         status="Fix in Progress", workaround_playbook="PB-102", created=d(30), owner="Platform Services"),
    dict(id="BUG-2899", title="Agent log rotation fails when disk >95% leading to collector crash loop",
         component="Agent", components=["Agent"],
         description=("LogRotator requires temporary space equal to the active log size; on nearly full volumes "
                      "rotation fails with ENOSPC and the collector process exits, systemd restarts it repeatedly."),
         error_signatures=["ENOSPC", "collector exited"],
         affected_min="3.9.0", affected_max="4.0.9", fixed_in="4.1.0", target_fix=None,
         status="Fixed", workaround_playbook="PB-064", created=d(300), owner="Agent Team"),
    dict(id="BUG-3205", title="Oracle JDBC connector TLS 1.3 handshake failure with legacy cipher suites",
         component="Connectors", components=["Connectors"],
         description=("Connector JVM in 4.2 disables TLS_RSA cipher suites; Oracle listeners configured with only "
                      "legacy suites fail handshake with javax.net.ssl.SSLHandshakeException."),
         error_signatures=["SSLHandshakeException", "ORA-29024"],
         affected_min="4.2.0", affected_max="4.2.9", fixed_in=None, target_fix=None,
         status="Open", workaround_playbook="PB-115", created=d(12), owner="Connectors Team"),
    dict(id="BUG-3044", title="Dashboard query-cache invalidation storm causes slow widget loading",
         component="Dashboard UI", components=["Dashboard UI"],
         description=("Every data refresh invalidates all cached widget queries tenant-wide, causing a burst of "
                      "recomputation; dashboards take 30-60 s to render for large tenants."),
         error_signatures=["CacheInvalidateAll"],
         affected_min="4.1.0", affected_max="4.2.0", fixed_in="4.2.1", target_fix=None,
         status="Fixed", workaround_playbook=None, created=d(90), owner="Dashboard Team"),
    dict(id="BUG-2777", title="Gateway memory leak in websocket keepalive handler",
         component="Gateway", components=["Gateway"],
         description=("KeepaliveHandler retains closed channel references; heap grows ~200 MB/day until OOM "
                      "and gateway node restarts."),
         error_signatures=["OutOfMemoryError", "KeepaliveHandler"],
         affected_min="4.0.0", affected_max="4.0.2", fixed_in="4.0.3", target_fix=None,
         status="Fixed", workaround_playbook=None, created=d(260), owner="Gateway Team"),
    dict(id="BUG-3330", title="PDF export truncates right-to-left (Hebrew) text in table cells",
         component="Reporting & Export", components=["Reporting & Export"],
         description=("PdfRenderer measures glyph width with LTR shaping; RTL strings in table cells are clipped."),
         error_signatures=["PdfRenderer"],
         affected_min="4.2.0", affected_max="4.2.9", fixed_in=None, target_fix=None,
         status="Open", workaround_playbook=None, created=d(20), owner="Reporting Team"),
    dict(id="BUG-3150", title="Snowflake connector caches credentials until service restart",
         component="Connectors", components=["Connectors"],
         description=("CredentialProvider caches secrets for the process lifetime; after password rotation, "
                      "jobs fail with authentication errors until the connector service is restarted."),
         error_signatures=["Authentication failed", "390100"],
         affected_min="4.0.0", affected_max="4.3.0", fixed_in=None, target_fix=None,
         status="Won't Fix", workaround_playbook="PB-071", created=d(150), owner="Connectors Team"),
]

# ---------------------------------------------------------------------------
# PLAYBOOKS
# ---------------------------------------------------------------------------
playbooks = [
    dict(id="PB-109", title="Mitigating v4.2 Batch Worker Pool Exhaustion", type="resolution", status="approved",
         component="Batch Sync", components=["Batch Sync", "Gateway"], applies_min="4.2.0", applies_max="4.2.1",
         linked_bugs=["BUG-3312"],
         summary="Verified configuration workaround for batch jobs stalling (~80%) with timeouts on v4.2 gateways.",
         steps=["Confirm signature: grep -c 'PoolLeaseTimeout' /var/log/nimbusflow/gateway.log (non-zero = match).",
                "Check worker pool metrics: nfctl metrics batch.worker.pool.active should equal pool.max at stall time.",
                "Set batch.worker.pool.max=96 in gateway.properties on every gateway node.",
                "Set batch.worker.lease.release_on_slow_ack=true (introduced in 4.2.0 as hidden flag).",
                "Perform a rolling restart: nfctl gateway restart --rolling.",
                "Re-run the failed batch job and verify completion; attach logs to BUG-3312."],
         verification="Job completes 100%; PoolLeaseTimeout count stays 0 for 24h.", updated=d(2)),
    dict(id="PB-077", title="Resolving report export hangs (serializer thread starvation)", type="resolution",
         status="approved", component="Reporting & Export", components=["Reporting & Export"],
         applies_min="4.0.0", applies_max="4.1.2", linked_bugs=["BUG-2987"],
         summary="Workaround and permanent fix for large CSV/XLSX exports that never complete.",
         steps=["Capture a thread dump during the hang: nfctl diag threaddump --service export.",
                "Confirm xlsx-serializer threads are all in WAITING state.",
                "Set export.serializer.threads=16 in export.properties.",
                "Enable streaming export: export.streaming=true (bypasses nested futures).",
                "Restart export service: nfctl service restart export.",
                "Permanent fix: upgrade to 4.1.3 or later."],
         verification="A >100k row export completes in < 2 minutes.", updated=d(100)),
    dict(id="PB-088", title="Fix SSO login loop via legacy token cache (v3.x only)", type="resolution",
         status="approved", component="Auth / SSO", components=["Auth / SSO"], applies_min="3.6.0",
         applies_max="3.8.9", linked_bugs=["BUG-2710"],
         summary="v3.x workaround: synchronous token cache writes. DO NOT apply on 4.x (flag removed).",
         steps=["Set auth.legacy_token_cache=true and auth.cache.write_mode=sync.",
                "Restart auth service.", "Upgrade to 3.9.0+ for permanent fix."],
         verification="User reaches landing page after one IdP round-trip.", updated=d(600)),
    dict(id="PB-131", title="SSO / login loop diagnostic data collection (v4.x)", type="diagnostic",
         status="approved", component="Auth / SSO", components=["Auth / SSO"], applies_min="4.0.0",
         applies_max="4.3.9", linked_bugs=[],
         summary="Data-collection playbook for authentication redirect loops on 4.x. Does not assert a root cause.",
         steps=["Collect a browser HAR file covering the full login attempt (include IdP redirects).",
                "Export auth service logs at DEBUG for the time window: nfctl logs auth --level debug --since 30m.",
                "Record IdP (Okta/Azure AD) SAML response and check NotBefore/NotOnOrAfter vs server clock (NTP).",
                "Check session cookie attributes (SameSite, Secure, Domain) in the HAR response headers.",
                "Note reverse proxy / load balancer in front of the gateway and any header rewriting.",
                "Escalate bundle to Identity Team if no known bug matches."],
         verification="Diagnostic bundle attached to case.", updated=d(15)),
    dict(id="PB-140", title="UI rendering anomaly diagnostic data collection", type="diagnostic",
         status="approved", component="Dashboard UI", components=["Dashboard UI"], applies_min="4.0.0",
         applies_max="4.3.9", linked_bugs=[],
         summary="Generic evidence collection for widgets/charts displaying incorrectly. No root cause asserted.",
         steps=["Capture screenshot + browser console log (F12 > Console) while reproducing.",
                "Record browser, version, OS, browser language/locale and display scaling.",
                "Reproduce with a different locale/user to isolate user-specific settings.",
                "Export widget definition JSON: Dashboard > Widget menu > Export definition.",
                "Collect HAR file of the dashboard load.",
                "Open engineering escalation with bundle if no known bug matches."],
         verification="Reproduction matrix completed.", updated=d(40)),
    dict(id="PB-150", title="Performance degradation / hang diagnostic bundle", type="diagnostic",
         status="approved", component="Gateway", components=["Gateway", "Batch Sync", "Reporting & Export"],
         applies_min="4.0.0", applies_max="4.3.9", linked_bugs=[],
         summary="Collect thread dumps, metrics and logs for any hang/stall/slowness before root-cause analysis.",
         steps=["Take 3 thread dumps 10 s apart: nfctl diag threaddump --all.",
                "Export metrics for the last 2h: nfctl metrics export --since 2h.",
                "Collect gateway and service logs: nfctl diag bundle --since 2h.",
                "Record recent changes (upgrade, config, network) and exact timestamps."],
         verification="Bundle uploaded.", updated=d(50)),
    dict(id="PB-060", title="Handling HTTP 429 Too Many Requests from Public API", type="resolution",
         status="approved", component="Public API", components=["Public API"], applies_min="4.0.0",
         applies_max="4.2.9", linked_bugs=["BUG-3001"],
         summary="Configure client back-off and temporary quota raise while BUG-3001 is open.",
         steps=["Confirm X-RateLimit-Remaining=0 and Retry-After header in client logs.",
                "Advise client to use exponential back-off honoring Retry-After.",
                "Temporary tenant quota raise: nfctl tenant quota set --api-rpm 2x (requires lead approval)."],
         verification="429 rate < 1%.", updated=d(55)),
    dict(id="PB-064", title="Recovering agent from disk-full crash loop", type="resolution", status="approved",
         component="Agent", components=["Agent"], applies_min="3.9.0", applies_max="4.0.9",
         linked_bugs=["BUG-2899"], summary="Free space and fix log rotation for agents on 3.9-4.0.",
         steps=["Free disk space below 85% (purge /var/lib/nimbusagent/spool/*.old).",
                "Set agent.log.max_size=200MB.", "Restart agent.", "Upgrade to 4.1.0+."],
         verification="Collector stable for 1h.", updated=d(280)),
    dict(id="PB-071", title="Connector credential rotation procedure", type="resolution", status="approved",
         component="Connectors", components=["Connectors"], applies_min="4.0.0", applies_max="4.3.9",
         linked_bugs=["BUG-3150"], summary="Rotate connector passwords without auth failures.",
         steps=["Update secret in Admin > Connector Vault.", "Restart connector service: nfctl service restart connectors.",
                "Run connection test from connector page."], verification="Connection test green.", updated=d(140)),
    dict(id="PB-095", title="Scheduler DST transition verification", type="resolution", status="approved",
         component="Scheduler", components=["Scheduler"], applies_min="3.8.0", applies_max="4.1.1",
         linked_bugs=["BUG-2650"], summary="Re-run skipped jobs and switch triggers to UTC.",
         steps=["List misfired jobs: nfctl scheduler misfires --since 48h.", "Re-trigger skipped jobs manually.",
                "Set scheduler.timezone=UTC.", "Upgrade to 4.1.2+."], verification="No misfires next DST.", updated=d(380)),
    dict(id="PB-102", title="Draining notification queue backlog", type="resolution", status="approved",
         component="Notifications", components=["Notifications"], applies_min="4.1.0", applies_max="4.2.1",
         linked_bugs=["BUG-3120"], summary="Enable SMTP connection pooling to drain delayed alert emails.",
         steps=["Check queue depth: nfctl notifications queue-depth.", "Set smtp.pool.enabled=true, smtp.pool.size=5.",
                "Restart notification service."], verification="Queue depth < 100.", updated=d(25)),
    dict(id="PB-115", title="TLS handshake troubleshooting for database connectors", type="resolution",
         status="approved", component="Connectors", components=["Connectors"], applies_min="4.0.0",
         applies_max="4.3.9", linked_bugs=["BUG-3205"],
         summary="Diagnose and work around TLS handshake failures between connectors and databases.",
         steps=["Run nfctl connector tls-probe --target <host:port> and note offered ciphers.",
                "If only TLS_RSA suites offered, set connector.jvm.tls.legacy_ciphers=true (temporary).",
                "Ask DBA to enable ECDHE cipher suites (permanent)."], verification="Probe succeeds.", updated=d(10)),
    dict(id="PB-120", title="Tuning gateway JVM heap for large sync jobs (DRAFT)", type="resolution",
         status="draft", component="Gateway", components=["Gateway", "Batch Sync"], applies_min="4.0.0",
         applies_max="4.2.9", linked_bugs=[],
         summary="Unreviewed community notes: increasing heap may help slow batch syncs.",
         steps=["Set -Xmx to 75% of node memory.", "Restart gateway."], verification="Not verified.", updated=d(70)),
]

# ---------------------------------------------------------------------------
# PAST CASES - hand-crafted precedents for scenarios
# ---------------------------------------------------------------------------
past_cases = [
    dict(id="CASE-7731", title="Large Excel export of monthly report never completes",
         component="Reporting & Export", version="4.1.0", customer="Harbor Insurance", tsr="Mei Lin",
         description=("Finance team export of the monthly ledger report to Excel keeps spinning forever; smaller "
                      "reports download fine. Started after upgrade to 4.1. Thread dump shows xlsx-serializer "
                      "threads WAITING."),
         resolution=("Applied PB-077: export.serializer.threads=16 and export.streaming=true. Customer confirmed "
                     "exports complete. Permanent fix shipped in 4.1.3 (BUG-2987)."),
         resolution_type="confirmed_fix", linked_bug="BUG-2987", linked_playbook="PB-077",
         environment="On-prem, RHEL 8", opened=d(110), closed=d(104)),
    dict(id="CASE-7702", title="Report download stuck in browser",
         component="Reporting & Export", version="4.1.0", customer="Quill Publishing", tsr="Tom Becker",
         description="User says the report download is stuck and nothing happens when exporting a big report.",
         resolution="Suggested clearing browser cache and trying another browser. Customer did not respond; auto-closed after 14 days.",
         resolution_type="no_response", linked_bug=None, linked_playbook=None,
         environment="Unknown", opened=d(115), closed=d(101)),
    dict(id="CASE-6120", title="Users stuck in SSO login loop with Okta",
         component="Auth / SSO", version="3.8.2", customer="Kestrel Airlines", tsr="Aisha Khan",
         description=("After clicking Sign in with Okta users bounce back to the login page repeatedly. "
                      "Intermittent, worse under load."),
         resolution=("Set auth.legacy_token_cache=true and auth.cache.write_mode=sync per PB-088. Customer confirmed "
                     "login works (BUG-2710)."),
         resolution_type="confirmed_fix", linked_bug="BUG-2710", linked_playbook="PB-088",
         obsolete_from="4.0.0",
         obsolete_note=("auth.legacy_token_cache was removed in 4.0; forcing it through overrides on 4.x disables "
                        "session binding (security risk)."),
         environment="AWS EC2, 2 gateway nodes", opened=d(640), closed=d(633)),
    dict(id="CASE-6188", title="Login redirect loop after IdP certificate rotation",
         component="Auth / SSO", version="3.8.0", customer="Maple Education", tsr="Carlos Ruiz",
         description="Users redirected back to login page after the Azure AD signing certificate was rotated.",
         resolution="Re-imported new IdP signing certificate into SAML trust store; login restored.",
         resolution_type="confirmed_fix", linked_bug=None, linked_playbook=None,
         environment="Azure VM, single node", opened=d(500), closed=d(498)),
    dict(id="CASE-8012", title="Nightly sync stalls at 60% due to target database lock contention",
         component="Batch Sync", version="4.1.2", customer="Sable Energy", tsr="Daniel Okafor",
         description=("Nightly batch sync stalls around 60% and then times out. DB monitoring showed row-lock waits "
                      "on the target warehouse table during concurrent ETL."),
         resolution="Rescheduled competing ETL job and rebuilt index on target table; sync completes.",
         resolution_type="confirmed_fix", linked_bug=None, linked_playbook=None,
         environment="On-prem, RHEL 8, 3 gateway nodes", opened=d(80), closed=d(76)),
    dict(id="CASE-8840", title="Batch replication stalls with ERR-GW-504 under WAN latency",
         component="Batch Sync", version="4.2.0", customer="Cobalt Telecom", tsr="Sara Iqbal",
         description=("After 4.2 upgrade, cross-region batch replication stalls near the end and fails with "
                      "ERR-GW-504 timeout. Gateway CPU fine. PoolLeaseTimeout in gateway.log."),
         resolution=("Applied PB-109 workaround (pool.max=96, release_on_slow_ack=true) and rolling restart. "
                     "Customer verified jobs complete; tracking permanent fix in BUG-3312."),
         resolution_type="workaround", linked_bug="BUG-3312", linked_playbook="PB-109",
         environment="GCP GKE, 6 gateway pods", opened=d(4), closed=d(3)),
    dict(id="CASE-8901", title="Gateway heap tuning suggested for slow sync",
         component="Gateway", version="4.2.0", customer="Zenith Media", tsr="Tom Becker",
         description="Batch sync slow on gateway nodes; customer asked if more memory would help.",
         resolution="Speculative: suggested increasing JVM heap per draft PB-120. No confirmation received; closed.",
         resolution_type="no_response", linked_bug=None, linked_playbook="PB-120",
         environment="Azure VM, single node", opened=d(9), closed=d(2)),
]

# ---------------------------------------------------------------------------
# Filler past cases (realistic noise) generated from templates
# ---------------------------------------------------------------------------
FILLER = [
    ("Connectors", "Snowflake connector authentication failed after password rotation",
     "Jobs fail with 'Authentication failed (390100)' since the service account password was rotated yesterday.",
     "Restarted connector service after updating secret in Connector Vault (PB-071).", "confirmed_fix", "BUG-3150", "PB-071"),
    ("Public API", "Integration receiving HTTP 429 Too Many Requests",
     "Customer's middleware gets 429 errors from the REST API after adding a new integration; retries make it worse.",
     "Configured exponential back-off honoring Retry-After per PB-060.", "workaround", "BUG-3001", "PB-060"),
    ("Scheduler", "Scheduled reports did not run on Sunday morning",
     "Several scheduled jobs were skipped during the daylight saving time change.",
     "Re-triggered missed jobs and set scheduler.timezone=UTC (PB-095).", "confirmed_fix", "BUG-2650", "PB-095"),
    ("Notifications", "Alert emails arriving hours late",
     "Threshold alert emails are delivered 2-3 hours after the event; SMTP relay shows 421 errors.",
     "Enabled SMTP connection pooling (PB-102); backlog drained.", "workaround", "BUG-3120", "PB-102"),
    ("Agent", "On-prem agent keeps restarting, disk almost full",
     "Collector process restarts every few minutes; server volume at 97%. ENOSPC in agent log.",
     "Freed disk space and set agent.log.max_size (PB-064).", "confirmed_fix", "BUG-2899", "PB-064"),
    ("Connectors", "Oracle connection fails with SSL handshake error",
     "Connector test fails with SSLHandshakeException against Oracle 12c listener.",
     "Enabled legacy cipher flag temporarily; DBA enabling ECDHE (PB-115).", "workaround", "BUG-3205", "PB-115"),
    ("Dashboard UI", "Dashboards take a minute to load after data refresh",
     "Large tenant dashboards slow to render after each hourly refresh.",
     "Upgraded to 4.2.1 containing cache fix.", "confirmed_fix", "BUG-3044", None),
    ("Gateway", "Gateway node restarts nightly with OutOfMemoryError",
     "Gateway heap grows steadily over the day then the node restarts with OOM.",
     "Upgraded to 4.0.3 with keepalive leak fix.", "confirmed_fix", "BUG-2777", None),
    ("Reporting & Export", "PDF export shows cut-off text in table",
     "Some table cells are truncated in PDF exports for Hebrew labels.",
     "Advised CSV export as interim; awaiting fix.", "workaround", "BUG-3330", None),
    ("Auth / SSO", "Users logged out every 15 minutes",
     "Session expires much faster than configured idle timeout.",
     "Corrected session.idle_timeout unit (minutes vs seconds) in config.", "confirmed_fix", None, None),
    ("Batch Sync", "Batch sync duplicates rows in target",
     "Re-run of failed sync inserts duplicate rows because upsert key not configured.",
     "Configured primary key mapping for upsert mode.", "confirmed_fix", None, None),
    ("Public API", "Webhook deliveries failing with 401",
     "Webhook endpoint returns 401 after customer rotated their API token.",
     "Customer updated webhook secret; deliveries resumed.", "confirmed_fix", None, None),
    ("Dashboard UI", "Chart colors wrong after theme change",
     "Custom theme colors not applied to bar charts.",
     "Cleared theme cache; customer did not confirm.", "no_response", None, None),
    ("Agent", "Agent cannot reach gateway through corporate proxy",
     "Agent registration times out; corporate proxy requires authentication.",
     "Configured agent.proxy.user / password; registration succeeded.", "confirmed_fix", None, None),
]
VERS_BY_COMPONENT = ["3.8.2", "3.9.1", "4.0.2", "4.0.3", "4.1.0", "4.1.1", "4.1.2", "4.2.0", "4.2.1"]
n = 7000
for comp, title, desc, res, rtype, bug, pb in FILLER:
    for _ in range(random.randint(2, 3)):
        n += random.randint(13, 61)
        days = random.randint(15, 700)
        past_cases.append(dict(
            id=f"CASE-{n}", title=title, component=comp, version=random.choice(VERS_BY_COMPONENT),
            customer=random.choice(CUSTOMERS), tsr=random.choice(TSRS), description=desc, resolution=res,
            resolution_type=rtype if random.random() > 0.15 else "no_response",
            linked_bug=bug, linked_playbook=pb, environment=random.choice(ENVS),
            opened=d(days), closed=d(days - random.randint(1, 10))))

# ---------------------------------------------------------------------------
# OPEN / ACTIVE CASES (opened_hours_ago -> recomputed at load time so demo stays "live")
# ---------------------------------------------------------------------------
open_cases = [
    dict(id="CASE-9088", title="Nightly batch sync stuck at 80% after 4.2 upgrade, timeout warning",
         component="Batch Sync", version="4.2.0", customer="Orion Freight", tsr="Priya Nair",
         status="Investigating", severity="Sev 2", opened_hours_ago=2.0, linked_bug="BUG-3312",
         description=("Since upgrading gateway nodes to 4.2 the nightly sync halts at ~80% and shows a timeout warning "
                      "ERR-GW-504. Resource usage normal."), environment="On-prem, RHEL 8, 3 gateway nodes"),
    dict(id="CASE-9097", title="Bulk sync jobs freeze near the end",
         component="Batch Sync", version="4.2.1", customer="Granite Manufacturing", tsr="Daniel Okafor",
         status="New", severity="Sev 3", opened_hours_ago=0.7, linked_bug=None,
         description="Bulk sync freezes near completion; gateway.log shows PoolLeaseTimeout.",
         environment="GCP Compute Engine, 4 nodes"),
    dict(id="CASE-9090", title="API clients throttled with 429", component="Public API", version="4.2.0",
         customer="Bluepeak Retail", tsr="Carlos Ruiz", status="Investigating", severity="Sev 3",
         opened_hours_ago=20, linked_bug="BUG-3001",
         description="Partner integration receiving 429 Too Many Requests for most of the hour.", environment="SaaS"),
    dict(id="CASE-9092", title="Alert emails delayed", component="Notifications", version="4.2.0",
         customer="Juniper Pharma", tsr="Mei Lin", status="Waiting on Customer", severity="Sev 3",
         opened_hours_ago=30, linked_bug="BUG-3120",
         description="Alert notifications arrive late; SMTP relay logs 421.", environment="On-prem"),
    dict(id="CASE-9101", title="Oracle connector TLS handshake failure", component="Connectors", version="4.2.1",
         customer="Lumen Bank (demo)", tsr="Aisha Khan", status="Investigating", severity="Sev 2",
         opened_hours_ago=6, linked_bug="BUG-3205",
         description="SSLHandshakeException connecting to Oracle after upgrade.", environment="On-prem"),
    dict(id="CASE-9085", title="Agent disk usage high", component="Agent", version="4.1.2",
         customer="Vertex Foods", tsr="Tom Becker", status="Investigating", severity="Sev 4",
         opened_hours_ago=50, linked_bug=None, description="Agent spool directory growing; disk 88%.",
         environment="Windows Server 2019"),
    dict(id="CASE-9099", title="Dashboard slow for large tenant", component="Dashboard UI", version="4.2.0",
         customer="Zenith Media", tsr="Sara Iqbal", status="Investigating", severity="Sev 3",
         opened_hours_ago=12, linked_bug=None, description="Dashboards take 40 s to render after refresh.",
         environment="SaaS"),
]

# ---------------------------------------------------------------------------
# DEMO / INCOMING TICKETS (acceptance scenarios)
# ---------------------------------------------------------------------------
demo_tickets = [
    dict(id="CASE-9110", scenario="S1 - Historical case + playbook (non-technical language)",
         customer="Northwind Health", severity="Sev 3", version="", component="",
         text=("Hi team, ever since the update on Tuesday, whenever our finance folks try to download the big monthly "
               "report into Excel the screen just keeps spinning and nothing ever downloads. Smaller reports seem fine. "
               "We're on 4.1.1 I think. Can you help? Thanks!")),
    dict(id="CASE-9104", scenario="S2 - Active incident & concurrent case detection",
         customer="Acme Logistics", severity="Sev 2", version="", component="",
         text=("Since upgrading our gateway nodes to v4.2 last night, nightly batch syncs stall at 80% with a timeout "
               "warning, even though CPU and memory look normal.")),
    dict(id="CASE-9112", scenario="S3a - Version mismatch guardrail (newer version)",
         customer="Kestrel Airlines", severity="Sev 2", version="", component="",
         text=("Our users can't get into the portal anymore. After we moved to 4.3 over the weekend, clicking "
               "'Sign in with Okta' just bounces them back to the login page again and again. Happens in Chrome and "
               "Edge. Nothing changed on the Okta side.")),
    dict(id="CASE-9115", scenario="S3b - Novel issue, no exact match",
         customer="Sable Energy", severity="Sev 3", version="", component="",
         text=("Since moving to version 4.3, the heatmap widget on our Operations dashboard shows solid purple squares "
               "instead of values, but only for colleagues in Riyadh whose browser language is Arabic. English users "
               "see it correctly.")),
    dict(id="CASE-9118", scenario="Extra - Vocabulary gap (credentials)",
         customer="Maple Education", severity="Sev 3", version="4.2.1", component="",
         text=("Our Snowflake data stopped refreshing this morning, the job says authentication failed. Our security "
               "team changes passwords every 90 days and did it yesterday.")),
    dict(id="CASE-9120", scenario="Extra - Vocabulary gap (API throttling)",
         customer="Harbor Insurance", severity="Sev 3", version="4.2.0", component="",
         text=("Our new integration keeps getting rejected by your API with a 'too many requests' message and it gets "
               "worse when our system retries.")),
]

for name, obj in [("bugs", bugs), ("playbooks", playbooks), ("past_cases", past_cases),
                  ("open_cases", open_cases), ("demo_tickets", demo_tickets)]:
    (DATA / f"{name}.json").write_text(json.dumps(obj, indent=2), encoding="utf-8")

print(f"bugs={len(bugs)} playbooks={len(playbooks)} past_cases={len(past_cases)} "
      f"open_cases={len(open_cases)} demo_tickets={len(demo_tickets)} -> {DATA}")
