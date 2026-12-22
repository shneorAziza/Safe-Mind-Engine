# SafeMind Architecture and Working Guidelines

This file defines the durable design and engineering rules for SafeMind. Read it
and [production-readiness.md](production-readiness.md) at the start of every
session. Update this file when a design rule changes. Record implementation,
verification and rollout status in the readiness file at the end of every
session. [AGENTS.md](../AGENTS.md) defines the workflow.

## Product and system boundaries

SafeMind is a backend pilot for detecting sustained changes in a child's
psychological signals and notifying their parent. The scores describe patterns
relative to the child's own baseline. They are intended for monitoring and
contain no clinical diagnosis.

- FastAPI owns registration, app authentication, ingestion, health and internal
  Eval routes. The frontend contract is in [frontend-api-contract.md](frontend-api-contract.md).
- The app authenticates with a per-user bearer token from WhatsApp code
  verification. Ingestion also checks the registered device. Store the token
  hash and keep parent contacts in the backend's `app_users` collection.
- Keep backend integration credentials server-side. The production internal
  ingestion routes use the integration bearer token. The MongoDB team console
  uses a shared login form with revocable server sessions, same-origin writes,
  and the configured Eval credentials. Legacy Eval HTTP routes retain Basic Auth.
- The optional parent-phone allowlist is managed through authenticated Eval
  and requires a MongoDB replica set. Check the normalized phone before OTP
  delivery and token issuance and on each authenticated app request when
  enforcement is enabled. Revoke all of a removed parent's device tokens
  and reset availability monitoring atomically. Keep user history and work
  that was already accepted.
- Keep permanent profile deletion separate from access revocation. The team
  profile action requires the current approval ID and matching normalized
  phone. Purge all its devices and profile-owned MongoDB data atomically,
  preserving independent Eval runs. Serialize allowlisted OTP writes and
  app reservations with deletion. Keep only detached provider cleanup jobs
  until the worker reconciles and removes Batch files. Never import results
  or submit new work from a purging job.
- Use MongoDB Atlas for production storage. Conversation mode requires MongoDB
  transactions on a replica set. SQLite is for supported local and test paths.

## Conversation processing

- Preserve `POST /v1/app/messages` and the authenticated status endpoint.
  In `batch` and `direct`, an existing full-transcript item is still one
  analysis unit. When Android grouping is enabled, combine new accessibility
  turns by source and UTC capture day within the request. Preserve chronology
  and speaker labels. Redact each whole turn before splitting or sending.
  Split only above the configured context budget, measured conservatively
  on redacted input with room for instructions, schema and output. Score
  each unit with the shared Luna request and score validation. Keep `legacy`
  compatible with per-message ingestion and its own historical records.
- Reserve new app events and daily quota atomically before provider work.
  Count distinct events per child and UTC intake day. The default is 50.
  Replays reuse the same event and quota reservation. Track usage for each
  provider attempt, including known usage on failures. Keep missing usage
  distinct from zero and label cost as an estimate.
- In grouped ingestion, atomically associate device-scoped message identifiers
  with their analysis units, including skipped units, and record no turn text.
  An over-quota unit is skipped without a quota charge or provider attempt.
  A grouped request can receive `202` with skipped or failed events so the app
  can release the batch. Retry a failed unit once when the full original input
  can be reconstructed from a replay.
- Build the Batch payload in memory. The API submits work and the scheduled
  worker imports results, cleans provider files and finalizes eligible days.
  Preserve idempotency across retries, concurrent requests and partial failures.
  Keep allowlisted failure stages and codes in each attempt's operational
  metadata before cleaning up files. Reconcile uncertain submissions before
  creating new work. Re-read a transiently interrupted result without changing
  outcomes already recorded. Ingestion rejections before reservation have no
  provider attempt and are logged with a fixed code.
- Keep conversation event, job, quota, day and Eval run records separate
  from the legacy message score, daily signal and baseline records. Treat
  saved finalized days as immutable. Use explicit statuses for waiting,
  failures and completion.

## Scores, finalization and delivery

The score vector contains seven values on a 1 to 10 scale. The fields are
`positive_emotion`, `negative_emotion`, `loneliness`, `anxiety_stress`,
`hopelessness`, `self_worth_low` and `risk`. Low positive emotion and high
distress metrics can count as deviations in their respective directions.

- For conversation scoring, average the seven metrics with equal weight per
  eligible conversation. Group scores by conversation date and usage by
  intake date, both in UTC. Treat partial averages as provisional.
- Eligibility closes at 00:05 UTC on the following day. With coverage-based
  closing enabled, close when all eligible units settle or 26 hours after the
  cutoff. A day qualifies if at least two-thirds of eligible units have scores.
  Save qualifying and low-coverage days with the scored and eligible counts,
  missing reasons and available mean. Failed and skipped units count toward
  the eligible total. Low-coverage days are excluded from alert decisions
  and the baseline. Results imported after closure appear only in history.
  With coverage disabled, day closing retains the all-scores rule and waits
  up to 26 hours for any missing score.
- Use the first 10 qualifying signal days for the fixed baseline vector. Empty
  days do not count. Use the shared deterministic engine to compare subsequent
  days and keep a separate streak per metric. The default alert rule requires
  at least three metrics to each reach a three-day deviation streak on the
  same finalized day. Compute reasons from metric differences in code.
- Separate an alert decision from a delivery attempt. Send parent alerts from
  closed-day finalization. Require a provider message ID to record WhatsApp
  acceptance. Track acceptance separately from actual receipt. Route uncertain
  sends to review to avoid duplicate notifications.
- Track app availability from authenticated device check-ins. Start monitoring
  after the first accepted ping and use server-side UTC time. The independently
  scheduled MongoDB worker claims one WhatsApp attempt per 24-hour outage and
  uses a dedicated availability template. Missing check-ins indicate a possible
  connectivity or app issue. A new ping clears the outage and allows a later
  one to be detected. Keep provider failures and interrupted claims for review
  during the current outage.

## Privacy, Eval and testing

- Redact before invoking a model. The current pattern rules cover email, URLs,
  supported phone formats, ID-like digit sequences and supported street-address
  formats. Pattern matching is limited to what the rules recognize.
- Store numeric scores and necessary operational metadata for real conversations.
  Keep raw and redacted transcripts, quotes, summaries and evidence phrases out
  of storage, logs, errors, Eval and exports. Omit submitted values from
  ingestion validation errors. Treat embeddings as a separate
  privacy decision that requires explicit review. Keep secrets out of version
  control and build inputs.
- Delete OpenAI Batch files after importing results. The input file has a
  48-hour expiry as a backstop. Treat Batch as a path with temporary provider
  storage and outside the project's Zero Data Retention path. Use synthetic
  data for verification until provider eligibility and retention have been
  reviewed for the intended use.
- Keep the parent history and Eval results views read-only. Share the
  day view, baseline display and score tables between them. Display
  conversation status, closed-day decisions and delivery separately.
  Keep the parent device's saved baseline independent of its date filter.
  Eval uses only the selected run's data for its baseline and results.
- Run historical simulations with synthetic `timestamp,transcript` datasets
  and a separate run ID and simulation clock. Reuse the scorer and alert
  engine. Isolate runs from app quotas, production decisions and delivery.
  Persist run metadata, scores and usage. Keep new transcripts ephemeral.
  Automatic Eval WhatsApp delivery requires explicit per-run consent to a test
  destination and a separate environment flag. Send only for actual engine
  decisions once a run settles. Claim attempts atomically and do not retry
  uncertain sends. Keep the full destination out of reports and remove it
  after delivery settles.
- Test scoring, quota, finalization and alerts with fixed inputs and provider
  mocks where practical. Use isolated databases and synthetic data for
  integration and staging checks. Verify the public contract and older records
  when changing shared paths. Keep release preparation separate from deploying
  code or enabling Batch and WhatsApp in production.

## Where to work

| Area | Entry points |
| --- | --- |
| App authentication and ingestion | `safe_mind/api/app_auth.py`, `safe_mind/api/ingestion.py`, `safe_mind/pipeline.py` |
| Redaction and model requests | `safe_mind/privacy/redactor.py`, `safe_mind/analysis/conversations.py` |
| Storage and quota | `safe_mind/storage/conversations.py`, `safe_mind/storage/mongo_store.py` |
| Worker, scores and alerts | `safe_mind/lambda_conversations.py`, `safe_mind/alerts/conversation_days.py`, `safe_mind/alerts/engine.py` |
| Team console and Eval | `safe_mind/api/team_admin.py`, `safe_mind/api/team_session.py`, `safe_mind/api/eval_simulation.py`, `safe_mind/api/eval_assets/admin.js` |
| Runtime settings and health | `safe_mind/core/config.py`, `safe_mind/api/health.py`, `safe_mind/api/metrics.py` |

See the [project README](../README.md) for local setup and tests, the
[Eval guide](eval-ui.md) for simulation, and the
[AWS runbook](../deploy/aws/README.md) for builds, rollout and rollback.
