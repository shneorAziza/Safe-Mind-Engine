# SafeMind Project Status

Last updated 2026-12-22

This is the current handoff. Update it at the end of every session with the
implementation, verification and deployment state. Keep durable design rules
in [AI_AGENT_CONTEXT.md](AI_AGENT_CONTEXT.md) and rollout instructions in the
[AWS runbook](../deploy/aws/README.md).

## Production

- 2026-12-22 deployed output parsing and permanent profile deletion.
  Both worker stacks reached UPDATE_COMPLETE with only ImageUri changed.
  API alias safe-mind-api:prod switched to version 7 at 07:01:04 UTC.
  All three functions use safe-mind-api:output-purge-20261222 digest
  `sha256:cced23a064fedd3627a79aea080ab35560d53d53a927114d1dd8b50c73e5a773`.
  API rollback target is version 6. Keep the new worker for purging jobs.
  Private and public readiness, admin shell, JS and CSS byte comparisons
  and unauthorized parent list rejection passed. Both five-minute schedules
  remained enabled and targeted the correct functions. CloudWatch showed
  five jobs polled, zero polling errors, one waiting day, no sends or
  reviews and a successful availability run. No production deletion tested.
- Before rollout, 370 non-Eval events succeeded, 38 failed (16 unexpected_output,
  22 without codes), five pending. The latest 20 settled events succeeded
  before release. A local heartbeat is scheduled Dec 23–25 at 08:30 Israel
  time for post-release comparisons. The original cause remains unconfirmed.

- 2026-12-21 read-only review confirmed API alias version 6 and phone
  allowlist enforcement. Across non-Eval conversation dates Dec 10–20 UTC,
  164 successful Batch results used exactly 50 output tokens each, while
  all 15 failures used 99–140 and reported result_import/unexpected_output.
  The original response shapes are unavailable. No production changes.

- On 2026-12-09, deployed API version 6 with a console-only correction for
  coverage percentages, missing-reason counts and baseline badges. The image
  digest is `sha256:1a62c083e36ef028e54e5c46d8a3f5b7c984bccf3349b549d493d4e29457b667`.
  Private and public readiness, console, access-control and asset checksum
  checks passed. Both workers continue to use the version 5 image with coverage
  enabled on the conversation worker. Version 5 is the API rollback target.
  In a separate, approved transaction scoped to one device, reclassified
  eight legacy incomplete days as finalized, recorded coverage on one day
  below the threshold, and completed the 10-day baseline. The transaction
  preserved already-finalized snapshots and queued zero historical alerts.
  Authenticated production timeline readback confirmed the full baseline,
  saved coverage on the reviewed days and zero historical alert deliveries.
  Before committing the release source, a read-only check reconfirmed API
  version 6, active conversation coverage and public readiness HTTP 200.
  No deployment or test suite run was performed during the source handoff.
  GitHub PR #1 was checked read-only. It was mergeable into `main` and
  contained only the published release source commit. GitHub reported no
  CI statuses or workflow runs for that commit. Implementation and deployment
  were unchanged during the merge review, and tests were not rerun.

- On 2026-12-09, deployed conversation diagnostics in `safe-mind-api:prod`
  version 5 and updated both workers to image
  `sha256:0b9d82a73fe4346db0265488174b47433a498a01ab7fd8be3ee17110115e0ac3`.
  Version 4 remains available for API rollback. Private and public readiness,
  console shell, diagnostic asset and auth rejection checks passed. The public
  authenticated timeline and day details passed. Both worker stacks completed
  and CloudWatch showed successful scheduled runs with coverage off. After
  read-only historical comparison, enabled `CoverageEnabled=true` on the
  conversation worker at 10:36:58 UTC. The five-minute schedule and its existing
  alert-delivery settings were verified. The first scheduled run with coverage
  enabled finalized two days, recorded zero polling errors and sent zero
  WhatsApp messages. Historical records were left intact.
  The comparison found 11 of 12 closed days would qualify, the first 10 would
  complete calibration on December 6, and neither policy had an alert decision
  in that history. It used saved numeric scores without calling OpenAI or
  invoking delivery. Historical correction was deferred to a separate operation.

- On 2026-12-09, a read-only investigation cross-checked production MongoDB,
  the authenticated team timeline API, OpenAI Batch metadata and CloudWatch.
  The reviewed timeline had 103 scored units and 19 failed units across
  14 days with activity. Three days finalized, nine closed incomplete with
  `processing_failed`, and two remained open. No units were skipped for quota
  or marked late. All 19 failures remained on their first attempt. OpenAI
  counted 17 requests as completed and two as failed inside terminal batches.
  Three failures hit the old 200-token cap. All 13 later failures with measured
  usage used 99–205 output tokens against the current 400-token cap. All 19
  referenced output or error files returned 404. The importer keeps status and
  usage but discards response diagnostics, preventing exact attribution from
  retained data. Future diagnosis needs sanitized response and import reason
  codes before file cleanup.
  `safe-mind-api:prod` remained on version 4 and the conversation worker used
  the same November 30 image. Starting December 8 UTC, 410 CloudWatch worker
  summaries had zero poll errors, and no timeout entries matched the check.
  Production application records, settings and deployments were unchanged.
  No model requests, retries or messages were initiated.
  A follow-up read-only calculation found that an illustrative two-thirds
  score-coverage threshold would have qualified 11 of the 12 closed days in
  this snapshot, compared with three under the all-scores rule. This is a
  pilot proposal, with historical recalculation and alert decisions to be
  evaluated without delivery before adopting the rule. Production was not
  queried again in this follow-up.

- On 2026-12-06, a read-only AWS check confirmed that `safe-mind-api:prod`
  remains on version 4 with the November 30 image. Its source still uses the
  original seven scores, including `risk`. Meta confirmed all three approved
  Hebrew WhatsApp templates. OpenAI's published standard retention policy
  still lists Batch as ineligible for Zero Data Retention. Account-specific
  OpenAI retention settings were not inspected. No application changes,
  deployments, test runs, model requests or messages were made.

- On 2026-12-03, a read-only AWS check confirmed that API Gateway targets
  `safe-mind-api:prod`, still on version 4 with the November 30 image digest.
  Batch mode, Android grouping and the phone allowlist are active. Both worker
  schedules remain enabled at five-minute intervals. The conversation schedule
  passes `send_alerts: true`; the API selects `safe_mind_parent_alert_v2`.
  Public readiness reported production MongoDB storage healthy. No new model
  requests, file deletions or WhatsApp deliveries were exercised.
  A follow-up read of AWS worker settings and Meta confirmed the active trend,
  availability and verification templates and their approved Hebrew wording.
  No messages were sent and no settings changed.

- On 2026-11-30, deployed the compact team console and the 400-token
  conversation output cap. The public `safe-mind-api:prod` alias points
  to version 4. The API and both workers use immutable ECR image digest
  `sha256:f50ab5bfc5dc3ee463e2ac1f805f310e2f4037061e368bb9b4b45a448451eccc`.
  Version 3 remains the rollback target and uses the same WhatsApp sender.
  All 72 packaged files matched the workspace. Compared with version 3,
  only the conversation cap and the three team console assets changed.
- Private and public smoke checks passed health, console shells and assets,
  the protected parent route, unauthenticated Ping, and initial rejection
  of an unapproved phone. Public team login, secure session and logout
  passed. Authenticated reads of the parent timeline, conversation
  metadata and Eval history also passed. Both worker stacks completed
  with their existing environments, schedules and delivery settings.
  CloudWatch recorded a completed scheduled invocation on the new
  image for each worker. Production credentials were retained.
- Read-only Meta and AWS checks confirmed that the public API and both
  workers use the connected WhatsApp sender ending in 1327. Meta still
  lists the previous sender as connected for other projects. SafeMind
  leaves it in place for those projects. One explicitly approved OTP
  from the already-active sender was accepted on version 3, and the
  recipient confirmed receipt. No test device was registered and no
  second OTP was sent.

- On 2026-11-30, a read-only review of the live parent console, MongoDB
  and OpenAI Batch metadata confirmed that the API alias still points to
  version 3. In the reviewed sample, 21 of 25 analysis units had scores,
  including 15 with all seven metrics at the minimum. Four units failed
  application score import despite successful Batch request status. Three
  reached the configured output-token cap. The fourth used fewer tokens.
  The importer had discarded the response-level failure reasons and all
  four jobs' provider files had been removed, so the exact causes could
  not be recovered. Two days were incomplete and two entered calibration.
  The console combined failed and skipped counts and omitted failure
  details. The timeline also filled the date range with individual empty
  rows. Application code, deployment and database records were unchanged.
  No test suite or new provider requests for scoring were run.

- Earlier on 2026-11-30, deployed the team console and coordinated the
  WhatsApp cutover in API version 3. That release used ECR image digest
  `sha256:ee970cf0469e01cd4f5e105d650e4cb081e639ad05fed30f813c01e485946fec`.
  The 72 packaged application files matched the tested workspace files.
  API version 2 remains available for rollback.
- The effective API and worker environments use the new sender. Both worker
  stacks pin the same Secrets Manager version. The App Ping worker retains
  `safe_mind_app_offline`. The API and conversation worker use the approved
  Hebrew `safe_mind_parent_alert_v2`. Both schedules are enabled at five-minute
  intervals. The conversation schedule passes `send_alerts: true` and automatic
  Eval delivery is disabled. A read-only query of the effective production
  database found zero `ready` and zero `sending` trend alerts before activation.
  CloudWatch recorded a completed scheduled run for each updated worker.
- Private version 3 checks passed readiness, the console shell and assets,
  protected routes and allowlist rejection. Public checks passed readiness,
  both console entry points, updated CSS, unauthenticated rejection, and
  login and logout with the existing Eval credentials. The allowlist was not
  changed. Production trend and offline
  delivery were already confirmed in an isolated test with the new sender.

- On 2026-11-26, the public API Gateway integration moved to the
  `safe-mind-api:prod` alias and was switched from baseline version 1 to
  release version 2 after private checks. Version 2 has phone enforcement,
  Android grouping and Batch enabled. The exact four approvals were verified
  in production MongoDB before cutover and through public Eval afterward.
  Public readiness returned `200`, a number outside the allowlist returned
  `403` before OTP delivery, and unauthenticated Ping and App Access returned
  `401`. There were no active unapproved devices to reconcile.
- The November 26 API and both worker Lambdas used the ECR image digest
  `sha256:97138cc339a3eda50c7693240402e94731a088e36192c07d86be72d81ce01b85`.
  The application source is commit `ca6f8ab`. The image reused the prior
  production Python 3.12 runtime after the full upload timed out. Worker
  templates use commit `ca2a6b6`, with reserved concurrency disabled for
  the account's quota.
- The production MongoDB, OpenAI and WhatsApp worker secret references
  were configured from the existing API settings without recording values.
  The project owner confirmed approval for processing real conversations
  through Batch. A direct synthetic Luna request passed with the production
  credential. A synthetic production Batch completed, its score was visible
  in public Eval, and OpenAI confirmed both test files were removed. Both
  worker functions passed manual invocations without
  sending messages. AWS Scheduler confirmed both schedules enabled at
  five-minute intervals. The release left conversation trend delivery off
  pending separate approval to send messages to parents.
- On 2026-11-29, read-only AWS checks confirmed both production schedules
  remained enabled at five-minute intervals. The conversation stack had
  `SendAlerts=false`, and the active schedule passed `send_alerts: false`.
  Batch polling and day finalization use the same worker independently of
  that flag. The App Ping schedule is separate. OTP delivery and device
  receipt were not exercised. A read-only production MongoDB query found
  zero trend alerts queued with `delivery: ready`. Both configured WhatsApp
  secret references had an `AWSCURRENT` version. The stack uses the
  `safe_mind_parent_alert` template. No messages were sent and no production
  settings or deployments were changed.
- Release source was deployed directly from the local checkout to AWS ECR.
  On 2026-11-26, GitHub still showed `96e1f1c` as the latest commit and the
  local `codex/production-release-20261126` branch had four release commits
  through `f31ce12` without a matching branch on GitHub. This check changed
  neither implementation nor deployment.

## Staging

- 2026-12-22 no separate staging deployment or live deletion test.

- The console correction and scoped historical update used synthetic checks and
  a private Lambda candidate. No separate AWS staging deployment was made.

- No separate AWS staging deployment was made for the conversation diagnostics
  release. The MongoDB checks used a disposable local replica set, and the
  published Lambda candidate was smoke-tested privately before cutover.

- Staging was unchanged on 2026-12-09 and was not checked during the production
  investigation.

- The 2026-12-06 AWS inventory found only the production SafeMind API and
  workers in the checked account and region. The API has only its default
  stage. No separate staging API or worker was found.

- No separate staging deployment was performed for version 4. The candidate
  was tested locally and invoked privately on the production Lambda before
  the public alias moved.

- No AWS staging deployment was performed for the November 30 release.
  The new sender was verified in an isolated local environment before cutover.
- The combined candidate has not been deployed to AWS staging. The app
  availability flow passed an isolated local end-to-end test with confirmed
  WhatsApp receipt. The 2026-11-22 read-only AWS check found the production
  API's default stage, no Lambda aliases and no separate SafeMind staging
  resources in the checked account and region. AWS staging verification needs
  an isolated API, worker and database.
- On 2026-11-10, a read-only Meta Graph API check confirmed
  `safe_mind_app_offline` is `APPROVED` in Hebrew (`he`) and classified as
  `UTILITY`. Implementation and deployment were unchanged by this check.

## Implemented locally

- 2026-12-22 release checks passed 149 tests on disposable MongoDB 8,
  Ruff, JS syntax, diff checks, four container handler imports, split JSON
  parsing and image environment-file exclusion. Removed the test container.
  Source push remains with the user. Fast-forwarded local main to origin/main
  (481deb3) and verified the uncommitted release diff was preserved. Added
  the local Eval JSON file to .gitignore. No deployment or suite rerun for
  the branch switch.

- 2026-12-21 moved permanent deletion from the profile to the dashboard
  three-dot menu beside access removal. Chrome verified both menu entries,
  removal from the profile, phone confirmation and cancellation on isolated
  synthetic MongoDB data. JS syntax and diff checks passed. The preview
  was subsequently stopped and port 8077 refused connections. No deletion,
  implementation change during shutdown, suite rerun, staging or production change.

- 2026-12-21 added permanent deletion for team-managed parent profiles.
  POST /admin/api/parents/{approval_id}/purge verifies the phone
  and approval together. Access removal still retains history. The purge
  transaction removes the approval, OTP challenges, all matching devices,
  legacy records, events, quotas, Android assignments, days and jobs.
  Detached purging jobs reconcile/cancel outstanding batches and delete
  provider files asynchronously. Roll out worker support before exposing
  the API action. Production and staging unchanged. No real profiles deleted.
  This covers active MongoDB records, not backups, device storage, already
  transmitted messages or provider retention beyond file cleanup.
- 149 tests passed on a disposable MongoDB 8 replica set, including rollback,
  stale authorization, cross-family and Eval isolation, late results and
  provider cleanup retries. One existing Mangum warning. Ruff, JS syntax,
  a Node confirmation component fixture and git diff --check passed. The
  temporary database was stopped. Browser E2E and live provider deletion
  were not tested. Validate both on synthetic staging data before release.

- 2026-12-21 local fix for Direct and Batch imports prefers one final_answer,
  joins text fragments, supports unphased output and rejects ambiguous or
  malformed responses with fixed codes. Replayed all 71 synthetic results
  in both modes with identical scores and usage after adding commentary and
  splitting text. All 143 tests passed with isolated MongoDB 8 (10 new cases).
  Warnings concerned Mangum and pytest cache permissions. Ruff on both edited
  Python files and git diff --check passed. The temporary database was stopped.
  No staging or production rollout.

  All 68 live synthetic Direct samples with
  unchanged scoring instructions and three modified controls passed import.
  Full synthetic responses are in ignored local data/luna-*-20261221.jsonl
  files. Splitting one valid JSON response across two output_text parts
  reproduced unexpected_output locally while SDK aggregation restored it.
  This does not establish the historical cause.

- 2026-12-22 recovered the completed synthetic Batch after a collector
  connection error. Saved 16 unique rows locally and confirmed provider
  input and output file deletion. All 16 had one final_answer with one
  content part and 50 output tokens. Both 2095395 and the local importer
  accepted all 16 with identical scores, also matching on 68 Direct controls.
  See data/luna-comparison-20261221.log. No unexpected_output reproduced.
  Real-world improvement remains unverified. No implementation changes,
  full suite rerun, staging or production changes.

- On 2026-12-09, checked the console correction with JavaScript syntax and
  rendered-element fixtures covering percentages, missing counts, and baseline
  and low-coverage statuses. A disposable local MongoDB replica set verified
  the scoped historical transaction, a repeat run, unchanged finalized records,
  and zero queued deliveries. The full suite was not rerun for this follow-up.
  A local cleanup check confirmed that both disposable MongoDB containers
  were removed and ports 8077 and 27089 had no listeners. No application server
  was started for this release. The cleanup check changed neither the
  implementation nor staging or production and did not rerun tests.

- On 2026-12-09, implemented optional two-thirds score coverage for daily
  closure and per-attempt diagnostics for Batch and Direct. Open-day revisions
  serialize score updates with closure. The team console shows saved coverage,
  missing reasons and sanitized attempt details. The Android contract and input
  retention policy were preserved. The historical comparison command reads only
  saved scores and never invokes delivery. All 133 tests passed against an
  isolated MongoDB 8 replica set with mocked providers. Ruff, JavaScript syntax,
  whitespace and offline Lambda handler imports passed. CloudFormation validated
  the conversation worker template, including the default-off flag.

- The 2026-12-09 investigation and recommendation changed only this handoff.
  Local synthetic responses confirmed that a provider incomplete response,
  model refusal and invalid score schema collapse to the same failure and
  usage record. The test suite was not run. Proposed implementation work is
  to record sanitized per-attempt codes before Batch cleanup, support bounded
  replay for recoverable failures while retaining input on-device under an
  explicit retention policy, and evaluate coverage-based day closing.

- On 2026-12-03, reviewed the December technical specification in read-only
  mode. The application and deployments were unchanged. Nine alert-engine and
  redaction tests passed. The full suite was not rerun. The review identified
  wording gaps around per-request Android grouping, Batch file retention and
  cleanup, the seven deployed scores, incomplete-day timing, CRM activity
  versus Ping-only notifications, and access revocation versus full deletion.
  Android release behavior, external consent and questionnaire workflows,
  third-party reporting, and any roadmap commitments await owner confirmation.

- On 2026-11-30, stopped the local team console preview and verified that
  TCP port 8077 was closed on both loopback addresses. The isolated
  database was left running. A read-only GitHub check confirmed that
  `origin/main` matched the current local commit before the pending
  release changes. No application files, staging or production deployments,
  or Git branches were changed in this session. Tests were not rerun.

- On 2026-11-30, removed an unused icon-button parameter and spacing
  variable. Updated the local sender setting to match production after
  verifying the local credential could read the connected sender.
  JavaScript syntax, Ruff and whitespace checks passed. All 121 tests
  passed locally and in the final AMD64 candidate with isolated MongoDB.
  The image passed offline handler, asset, scoring-cap and build-input
  checks. Pytest reported existing Mangum and Starlette deprecations.

- On 2026-11-30, made the Eval Dataset check and run buttons equal
  width across the full action row. Browser checks confirmed equal
  widths at 320, 390, 768 and 1280 pixels and that a successful
  Dataset check enabled the run action. No new run or provider calls
  were made. The test suite was not rerun for this CSS change.
  Staging and production were unchanged.

- On 2026-11-30, placed Save on the left and Cancel on the right in the
  shared parent dialog. Made the Eval form more compact and moved its
  actions next to the Dataset preview prompt. Eval accepts local Israeli
  test numbers and converts them before sending the existing API payload.
  The shared baseline now scrolls with the page. Browser checks at 320,
  390, 768 and 1280 pixels covered the compact form, dialog order,
  consent reset, a synthetic local-number Eval run with simulated
  providers, and baseline scrolling. All 16 targeted console and Eval
  tests passed against isolated MongoDB. The synthetic preview remains
  available on port 8077. Staging and production were unchanged.

- On 2026-11-30, moved score and conversation controls into the shared
  timeline rows. Removed duplicate expansion status text, added daily
  estimated cost and signed deviation counts, and left empty-day status
  and controls blank. Aligned the parent and Eval summaries, raised the
  copy controls, moved dialog actions left, and brought expected-date
  chips beside the picker. The WhatsApp consent target now fills green
  when checked and explains how to enable it.
  Browser checks covered the parent profile, Eval, dialog alignment,
  expansion, mixed deviations and consent at 320, 390, 768 and 1280
  pixels. JavaScript fixtures checked missing, zero and partial costs.
  All 16 targeted MongoDB console and Eval tests passed. The synthetic
  preview remains available on port 8077. No live WhatsApp messages
  were sent. Staging and production were unchanged.

- On 2026-11-30, applied the approved compact dashboard styling across
  the team console, including sign-in, navigation, dialogs, parent
  history and Eval. Eval now groups date controls, uses icon-based
  test-delivery consent and highlights expected versus actual alert
  dates. Parent history keeps empty day rows at the normal height and
  opens per-attempt token details from the conversation cost column.
  The preview remains available at `http://127.0.0.1:8077/admin` with
  synthetic data and simulated providers. Browser checks covered
  320, 390, 768 and 1280 pixels, keyboard focus and Escape, range
  submission, date duplicates and removal, consent reset, conversation
  detail and completed Eval runs with matching and differing dates.
  JavaScript fixtures covered pending progress, failed versus skipped
  counts, and full, partial and missing estimates. All 34 targeted
  tests passed against the isolated local MongoDB instance. JavaScript
  syntax and whitespace checks passed. No live provider requests,
  staging deployments or production deployments were made.

- On 2026-11-30, styled the dashboard status picker with SafeMind colors
  and restored a distinct top table border with matching header corners.
  The native control keeps its default picker where customizable selects
  are unsupported. The local browser verified the expanded picker, mouse
  and keyboard selection, Escape and focus return, and the layout at
  390 and 1280 pixels. The synthetic preview remains on port 8077.
  The backend suite was not rerun for this CSS change. Staging and
  production were unchanged.

- On 2026-11-30, raised Luna's shared Direct and Batch output cap to 400
  tokens. Compacted the dashboard with Heebo, filled search and status
  controls, inset keyboard focus, an accessible plus button and dashes for
  missing usage. Prepared two design examples with synthetic entries.
  The isolated preview was restarted at `http://127.0.0.1:8077/admin`.
  Browser checks covered the search, status filter, missing cost, opening
  and closing the add dialog, and keyboard focus at 320, 390 and 1280
  pixels. Readiness returned 200. All 26 targeted tests passed against
  local MongoDB. JavaScript syntax, Ruff and whitespace checks passed.
  No live scoring requests were run. Staging and production were unchanged.

- On 2026-11-30, traced the 200-token conversation output cap to the
  initial Luna scorer commit `ca6f8ab`. Direct and Batch share the cap and
  a seven-integer response schema. The commit gives no specific rationale
  for the cap. A search found no installed design skills in the project
  directories, so the requested removal needs the skill names or paths.
  Staging and production were unchanged by that review.

- On 2026-11-29, prepared the next production release with trend alert
  delivery enabled in the [worker parameter file](../deploy/aws/conversation-worker.production-parameters.json).
  CloudFormation accepted the worker template and all three planned parameter
  values. The runbook describes activation, backlog review and pausing trend
  delivery while keeping Batch processing active. The user approved enabling
  trend delivery as part of the upcoming release and asked to defer rollout.
  The worker test covers the scheduler flag, one send attempt, provider
  acceptance and uncertain outcomes routed to review.
  The local Linux AMD64 image `safe-mind-api:release-prep-20261129`, ID
  `sha256:ee970cf0469e01cd4f5e105d650e4cb081e639ad05fed30f813c01e485946fec`,
  passed a network-disabled smoke check for all four Lambda handlers,
  readiness through API Gateway HTTP API v2, and the updated console assets.
  The suite passed 121 tests both on the host and in the candidate image,
  using isolated local MongoDB replica-set data. Pytest reported Mangum and
  Starlette deprecations. Ruff, JavaScript syntax and whitespace checks passed.
  The image stayed local until the November 30 release. No staging deployment
  or live WhatsApp delivery test was run in this preparation step.

- On 2026-11-29, implemented the approved score-table mockup in the shared
  team console stylesheet. Baseline and daily scores use equally spaced,
  centered columns. The daily score table spans the expanded panel below
  its existing controls, with each change directly below its score.
  Chrome measured matching column positions in Eval at 320, 390, 1280 and
  1440 pixels and in the demo parent profile at 1280 pixels. Switching
  between scores and conversations worked in Eval. The full test suite was
  not rerun. Staging and production were unchanged.

- On 2026-11-29, restarted the team console preview at
  `http://localhost:8077/eval` with its isolated synthetic MongoDB data and
  simulated providers. The local UI now uses lighter Noto Sans Hebrew,
  neutral timeline rows, and labeled icon controls for copying the run ID,
  copying its link and signing out. The run completion icon and the compact
  day rows retain their existing meanings for assistive technology.
  Local readiness and the updated assets returned HTTP 200. Chrome verified
  the saved run, keyboard focus and its copy tooltip, and opening and closing
  the alert day and switching to per-conversation scores. JavaScript syntax
  and whitespace checks passed. The full test suite was not rerun. Staging
  and production were unchanged.

- On 2026-11-27, compacted the Eval results summary and reused the parent
  profile's sticky baseline and newest-first day rows. Expanded days show
  saved daily scores, deviations, individual conversation scores, and
  delivery status when available. The run header retains the copy controls,
  progress, expected and actual alert days, token usage and estimated cost.
  The follow-up removed unused styles, simplified result rendering, and
  aligned the team console guide, README, architecture notes, app API
  contract and AWS guide with the current UI and legacy routes. The local
  preview on port 8077 passed Chrome checks at 320, 390, 1024 and 1440 pixels
  on a saved 54-conversation run. The in-progress summary passed with a
  browser fixture, and the parent profile's live conversation fetch still
  worked. All 120 tests passed against the local MongoDB replica set. Ruff,
  JavaScript syntax and whitespace checks passed. Pytest reported a Mangum
  deprecation and a local cache write warning. No live provider calls or
  deployment were performed. Staging and production were unchanged.

- On 2026-11-27, compacted the expanded parent-day views. Daily scores and
  conversation counts now use the toolbar space. Zero counts, missing
  delivery state and decision rationale are omitted. A follow-up removed the
  saved daily score heading. Chrome confirmed all seven scores remain visible.
  Chrome passed the toolbar checks at
  320, 390, 768, 1024 and 1440 pixels, including browser fixtures with
  nonzero counts and a delivery state. JavaScript syntax and whitespace
  passed. Backend tests were not rerun for this frontend change. Staging
  and production were unchanged.

- On 2026-11-27, pinned the selected device's baseline above the parent
  timeline and displayed saved daily and individual conversation scores in
  rows. The timeline API exposes the baseline computed by the alert engine
  from the first ten saved finalized days, independent of date filters.
  Chrome passed at 320, 390, 1024 and 1440 pixels, including a historical
  date-range change and the existing Eval timeline. All 120 tests passed
  with isolated local MongoDB databases. The preview was restarted on port
  8077. Staging and production were unchanged.

- On 2026-11-27, reviewed the parent-profile screenshot and generated a
  design proposal with grouped overview metrics, a left-aligned edit action,
  and separate daily scores and conversations views. Revised the mockup to
  show newest-first full-width day rows with inline expanded details and
  subtle status colors. Implemented the approved design in the local parent
  profile. Chrome verified sorting, status labels, full-width expansion,
  keyboard toggles, score comparisons and conversation details at 320, 390,
  768, 1024 and 1440 pixels. The existing Eval timeline also passed its
  browser check. JavaScript syntax and whitespace passed. Backend tests
  were not rerun for this frontend change. Staging and production were
  unchanged.

- On 2026-11-27, compacted the parent header, metrics and range controls,
  aligned selection and disclosure chevrons, and put day details beside the
  timeline on desktop and directly below the selected day on narrower
  screens. Chrome verified the parent profile at 390, 768, 1024 and 1440 pixels
  and the shared timeline in Eval. JavaScript syntax and whitespace passed.
  Backend tests were not rerun for this frontend change. Staging and
  production were unchanged.

- On 2026-11-27, reviewed screenshots of the local team console and proposed
  a compact parent list, a responsive Eval workspace, and per-parent estimated
  model costs. Generated a side-by-side visual mockup for design review.
  Implemented the approved design with the supplied light SafeMind logo,
  one row per parent, separate Eval setup, history and results views, and
  persistent navigation. Cost estimates reuse per-attempt pricing by model,
  mode and context tier and distinguish partial and unavailable estimates.
  All 119 tests passed with isolated test databases on local MongoDB. Chrome
  verified the refreshed preview at 390, 1024 and 1440 pixels. Staging and
  production were unchanged.

- On 2026-11-27, started a loopback-only team console preview at
  `http://localhost:8077/admin` using a dedicated local MongoDB replica set
  and synthetic records. The preview simulates Luna and WhatsApp. Chrome
  verified form login, the dashboard and deep-link recovery of a finished
  54-conversation, 18-day run. No staging or production changes were made.

- On 2026-11-27, added the Hebrew team console with a shared login form,
  revocable sessions, parent access management, and per-device activity,
  usage and scoring history. MongoDB deployments serve the console at
  `/admin` and the new simulation screen at `/eval`.
- Eval now validates a guided 18-day, 54-conversation JSON scenario, keeps
  run IDs and deep links, reports progress, and compares expected and actual
  alert days. The worker can deliver opted-in simulation alerts separately
  from app trend alerts. Enable the API and worker flags together in the
  isolated test environment. No production deployment was made.

- On 2026-11-26, updated the Eval dataset prompt and paste instructions to
  match the CSV and JSON formats accepted by the parser, including field names,
  UTC timestamps, escaping and dataset limits. Both prompt examples passed
  the local preview API. Markdown fences and pasted Python reproduced the
  reported 422. The prompt now asks for inline data instead of files or
  scripts. Converted the supplied 17-record synthetic example to JSON and
  verified its dates and count through the local preview API.
  Eval tests returned 21 passed and one skipped without a MongoDB replica
  set. Ruff and dashboard JavaScript syntax checks passed. No staging or
  production deployment was performed.

- Conversation scoring with Luna direct or Batch, one seven-metric score
  per conversation, a 50-conversation daily default quota, and usage and
  estimated cost per user and provider attempt.
- The opt-in Android adapter groups turns by source and UTC capture day in
  Batch and Direct using the existing Android payload. It preserves speaker
  order, deduplicates messages across overlapping requests, and accounts for
  skips and failures without storing transcripts. Oversize groups split
  against a conservative budget based on the published Luna context window.
  Eligible skips and failures leave incomplete days, with reasons in Eval.
- A worker for Batch collection and cleanup, daily closure and separate
  WhatsApp delivery. The worker template defaults to a disabled schedule
  and delivery off.
- The legacy Eval dashboard with manual UID entry and a user picker, newest
  days first, conversation and day states, usage and Excel export. Synthetic
  direct and resumable Batch simulations use the shared scoring and alert
  logic. The WhatsApp test action appears in the simulation sidebar when an
  alert and valid test destination are available.
- Legacy Eval **App Access** manages the same list of approved parent phones
  as the team console using
  existing Basic Auth and MongoDB. The API flag
  `SAFE_MIND_PHONE_ALLOWLIST_ENABLED` defaults to false for manual seeding.
  When enabled, registration and existing app tokens require membership.
  Removal atomically replaces all associated token hashes with invalid
  markers and clears availability state. Prior history is retained.
- Production-only authentication for internal direct ingestion using the
  existing server-side integration token. App ingestion and local direct
  ingestion contracts are unchanged.
- Authenticated `POST /v1/app/ping` records the last successful check-in for a
  registered device. A separate MongoDB Lambda worker checks every five minutes
  once scheduled and attempts a dedicated parent WhatsApp alert after 24 hours
  without a check-in. Monitoring starts on the first ping. Each outage allows
  one automatic attempt, and a subsequent ping resets the outage. The frontend
  contract and AWS runbook describe the handoff.
- The release review fixed two failure paths. WhatsApp template requests require
  a provider message ID to count as accepted. Internal ingestion validation
  errors omit submitted values, including conversation text.

## Verified

- On 2026-11-30, exercised the login-code routes, authenticated Ping,
  app-availability worker, and conversation trend worker with the new sender
  against a disposable local MongoDB replica set and synthetic scores. Meta
  accepted exactly one Hebrew message per trigger, including the approved
  `safe_mind_parent_alert_v2` after 13 synthetic days closed. Re-running both
  workers sent no duplicates. The recipient confirmed all three messages.
  The isolated container was removed. A live configuration check found the
  production API and App Ping worker still use the previous sender, so it
  remains active pending the coordinated cutover. No test suite run,
  application change, or staging or production deployment was performed.

- On 2026-11-29, verified that the active production API alias and App Ping
  worker still use the previous WhatsApp sender. The conversation worker has
  no effective sender while delivery is off, and both worker stacks reference
  the same sender secret. The next production release is prepared to use
  approved template `safe_mind_parent_alert_v2`. During that release, rotate
  the shared sender value to Meta Phone Number ID `1479357255257978`, update
  the API candidate, and verify the effective sender in both workers. The
  new sender is connected and its display name is pending Meta review. No
  runtime configuration, Meta sender registration or deployment changed here.

- On 2026-11-29, submitted the revised Hebrew parent trend-alert text as
  `safe_mind_parent_alert_v2` with three bold spans, numbered guidance and
  the `Safe Mind` footer. Meta readback matched the requested body and footer.
  Meta subsequently reported `APPROVED` in category `MARKETING`. A live AWS
  check confirmed that the production stack still selects
  `safe_mind_parent_alert` with `SendAlerts=false`. Meta accepted one test
  WhatsApp with the new template from the new sender to the requested test
  destination. The recipient confirmed receipt and appearance. No test suite
  run, application change or deployment was performed.

- On 2026-11-29, read-only Meta Graph API checks confirmed that the existing
  local WhatsApp token is valid and has both `whatsapp_business_management`
  and `whatsapp_business_messaging`. Meta reports that the configured business
  account is approved and verified. Meta accepted a new sender with the
  `SafeMind` display name, verified ownership by SMS, and registered it with
  Cloud API after the prior WhatsApp account release propagated. Meta readback
  confirmed `CONNECTED` and `VERIFIED`. The registration PIN was stored in
  AWS Secrets Manager. Meta accepted one `hello_world` test message from the
  new sender to the authorized destination, and the recipient confirmed
  receipt. The sender profile photo was replaced with the supplied dark
  logo without the wordmark, and Meta readback confirmed the photo changed.
  Meta rejected the `Safe Mind` display-name edit while the initial `SafeMind`
  name is pending review. The latest 2026-11-30 read-only Meta check showed
  `CONNECTED` and `PENDING_REVIEW`, with no new name request. The parent-alert
  template has a `Safe Mind` footer. No templates, application code, staging
  or production deployments were changed in the follow-up. Sender cutover
  remains pending. No test suite was run.

- On 2026-11-29, mapped pre-production acceptance requirements against the
  application contracts, alert engine, current tests and AWS runbook. The
  requirements cover Android access and ingestion, scoring and day closure,
  delivery and recovery, privacy, the team console and Eval, and release
  readiness. The next step is to turn them into a test matrix for a specific
  release candidate, using isolated data and an approved test destination for
  live WhatsApp checks. No tests, live environment checks, application code
  changes or deployment changes were made in this review.

- On 2026-11-27, reviewed the local team console on port 8077 using
  synthetic data. Checked Eval setup and history, reopened the saved run,
  expanded its alert day, switched between daily and conversation scores,
  and opened a demo parent profile from the dashboard. Proposed a visual-only
  refresh for the shared stylesheet, preserving RTL layout, control positions
  and interaction order. The mockups explored lighter Hebrew type, subtler
  separators, familiar icons for copy and exit controls, and less repeated
  status text while retaining labels for metrics and alert states. Application
  code, the local server, staging and production deployments were unchanged.
  No test suite, new Eval run, provider call or live environment check was
  run in this review.

- On 2026-11-27, all 118 tests passed against a temporary local MongoDB 8
  replica set. Both Eval paths processed 54 conversations with provider mocks.
  Tests verified the engine's actual decision triggered one simulated send
  even when the date differed from the expected date, and no decision
  triggered no send. Luna returned 54 conversations in the guided format
  and passed the 18-day validation without editing the output.
- Chrome passed the team flow at 390px and 1280px, including login, logout,
  deep links, parent details, preview, consent gating, and screenshots.
  A local API Gateway HTTP API v2 smoke passed secure cookie handoff and
  revocation. Ruff, JavaScript syntax and whitespace checks passed.
  CloudFormation validated the updated worker template. No live WhatsApp
  delivery, AWS staging deployment, or production deployment was run.

- On 2026-11-27, the original WhatsApp setup chat confirmed that SafeMind
  used an existing Meta token and sender ID from local configuration. A
  read-only Meta Graph API check confirmed that the locally configured sender
  is connected through Cloud API, belongs to the configured business account,
  and that the account has all three SafeMind Hebrew templates approved.
  Permission to add a number was not tested. No application changes,
  message sends, test suite runs or staging or production deployments occurred.
- On 2026-11-26, reviewed the WhatsApp sender replacement procedure against
  the source, deployment templates and Meta and AWS documentation. The API
  and App Ping worker need the new sender ID. Update the token if it lacks
  access to the new sender. The conversation worker resolves WhatsApp secrets
  when parent-alert delivery is enabled. Live AWS alias and stack checks
  could not reach the regional endpoints. No messages, tests, application
  changes or staging or production deployments were performed.
- On 2026-11-25, the local HTTP smoke server and its isolated MongoDB
  replica set were stopped. The test ports were verified closed. No tests
  were rerun and no application or AWS deployment changes were made.
- On 2026-11-25, final release checks passed all 112 local MongoDB tests,
  Ruff, dashboard syntax, Lambda template JSON and whitespace checks.
  Chrome verified the final App Access layouts in the live local Eval.
  The current Linux AMD64 image `safe-mind-api:local-release-check-20261125`
  (image ID `sha256:2ca22999a1b1a77c93fd7f2cda9c946ad19fd758d5ee345d4df6a571210fd192`)
  loaded all four Lambda handlers and passed local API Gateway v2 readiness,
  Basic Auth and dashboard asset checks. No `.env` files were present in the
  image. The image was not pushed. The follow-up read of the outstanding
  synthetic Batch still showed two pending units. No new provider requests
  were submitted and no release implementation or deployment was changed.
- On 2026-11-25, App Access moved to the top bar. The approval form and
  approved list now sit side by side on desktop and stack on narrow screens.
  Chrome verified both layouts and navigation back to Dashboard on the
  restarted local server. JavaScript syntax, Ruff and whitespace checks
  passed. No backend changes, tests of providers, image rebuild or AWS
  deployment were performed for this layout update.
- On 2026-11-25, the App Access implementation passed 112 tests against a
  local MongoDB replica set, including normalization, Basic Auth,
  simultaneous removal and verification, multi-device revocation, old
  challenges after reapproval, ping reset and rollout reconciliation.
  Chrome verified add, confirmation and remove on an isolated database.
  The regular local Eval instance served the tab with enforcement off.
  The local Linux AMD64 image `safe-mind-api:local-app-access-20261125`
  (image ID `sha256:e6f2613fa0cd5fdfd78949ea0849e4afebb42f00255b920749c338da3d3fd98d`)
  loaded all four Lambda handlers. Tests used synthetic numbers and mocked
  providers. No Android or AWS configuration was changed.
- On 2026-11-25, the Eval conversation summary was updated to show five
  cards in one row when space allows and balanced rows of three and two in
  narrower layouts. The live local dashboard passed browser layout checks at
  1243, 620 and 390 pixels. All 107 tests passed again with local MongoDB.
  The updated Linux AMD64 image `safe-mind-api:local-preprod-ui-20261125`
  (image ID `sha256:a901123e834455a3f8de2ec0656f72712a877579d2b69bc3dead0c491b41ea6d`)
  passed handler imports and local HTTP API v2 readiness and Eval checks.
  AWS CloudFormation accepted both worker templates through read-only
  validation. The local server was restarted with the updated UI. Nothing
  was published.
- A 2026-11-25 retry with the funded OpenAI credential passed real Luna
  Direct. Two synthetic grouped units, including long Hebrew input, returned
  valid seven-metric vectors and recorded 5,762 provider input tokens.
  A separate 13-day synthetic Direct simulation finalized all days, built
  its baseline from the first ten days, and produced exactly one alert
  decision on day 13. Delivery was not invoked. The synthetic Batch was
  accepted but remained in progress after the 15-minute local polling run.
  OpenAI reported zero completed and zero failed requests out of two.
  The local events are pending, so live import and file cleanup for this
  run remain unverified.
- On 2026-11-25, the local pre-production run passed all 107 tests against an
  isolated MongoDB replica set and repeated the Batch and Direct Android HTTP
  smoke with simulated providers. Live local Eval returned its authenticated
  dashboard, JavaScript, user list and usage report. The local Batch smoke
  server was left running with simulated providers.
- Docker built `safe-mind-api:local-preprod-20261125` for Linux AMD64, image ID
  `sha256:0033e1616e028ab920a9ab68506391348a6dde80bb2a18ec289dd597a1f4a61d`.
  The four Lambda handlers and the Eval asset loaded. API Gateway HTTP API v2
  readiness and Eval requests passed via the Lambda handler inside the image.
  The image was not published.
- A separate 2026-11-25 attempt against real Luna used synthetic inputs and a
  dedicated localhost database. Direct returned app HTTP 503, with a provider
  diagnostic of `429 credit_balance_exhausted`. Batch creation returned
  `400 billing_hard_limit_reached`, and its uploaded test file was cleaned up
  by the worker. The later funded retry is recorded above. No real WhatsApp
  message was sent, and AWS deployment was unchanged.
- On 2026-11-22, live localhost HTTP smoke checks passed against Uvicorn and an
  isolated MongoDB replica set in both Batch and Direct with Android grouping
  enabled. Synthetic requests exercised auth start and verify, wrong and reused
  codes, authenticated ping, GET/PATCH profile, grouped Android messages, a
  full-transcript request, status lookup and rejection responses. Four Android
  turns became three analysis units, including a 12,431-character redacted
  Hebrew unit. Identical and overlapping retries reused prior assignments.
  The 50-unit quota returned a documented skip on the next unit. Batch moved
  from pending to completed and cleaned up the simulated provider files.
  MongoDB checks confirmed the check-in, hashed app token and no transcript in
  the event, job or assignment records. WhatsApp and Luna were simulated.
  The Android binary and real provider delivery were not exercised. The
  local test API and its isolated MongoDB were subsequently stopped and
  their ports verified closed. Server implementation and AWS deployment
  were unchanged.
- On 2026-11-22, the local Android smoke launcher enabled Eval. An ASGI
  check confirmed that `/eval` returns HTML with Basic Auth and `401` without
  it. The application defaults and AWS configuration were unchanged.
- On 2026-11-22, **107 tests passed with no skips** on a temporary localhost
  MongoDB 8.0 replica set. New coverage includes Android payloads, long
  redacted Hebrew input and fallback splitting, overlapping replays and
  concurrency across UTC intake days, quota exhaustion, provider failure
  before and after acknowledgment, historical day immutability, and Eval
  omission reasons. Providers were mocked. Ruff, dashboard JavaScript syntax,
  Lambda template JSON and whitespace checks passed. The only pytest warning
  was an existing Mangum event-loop deprecation. Live Luna limits, latency
  and cost, and the actual Android client against AWS staging were not tested.
- On 2026-11-19, a source review for Legal confirmed that one daily metric
  crossing its two-point threshold is an internal flag. A parent alert
  requires at least three metrics to each cross their threshold on three
  consecutive calendar days, after ten complete baseline days. Calendar
  gaps reset the streak, and a continuing qualifying streak does not trigger
  a new alert each day. WhatsApp delivery is separately enabled and uses a
  configured template with no per-alert body parameters. Implementation
  and deployment were unchanged. No tests or live checks were run.
- On 2026-11-19, a read-only cost review confirmed that the local Luna
  Standard and Batch estimate rates match published OpenAI short-context
  input, cached input and output rates. Eval reports estimated cost and
  token usage for conversation attempts. A local tokenizer estimate using
  the repository's prompts and sample output schemas found about 52% fewer
  tokens and 84% lower model cost with daily grouping, and about 84% fewer
  tokens and 95% lower model cost with five multi-day groups. These are
  sample-specific estimates using the legacy `gpt-4o-mini` default, compact
  sample outputs and an approximate Luna token count. Provider-reported
  usage, actual billing and the deployed analyzer configuration were not
  verified. Implementation and deployment were unchanged. No tests, model
  calls or live environment checks were run.
- On 2026-11-16, a local source review confirmed that conversation direct and
  Batch share the same instructions, redacted transcript input and strict
  seven-score JSON schema. The legacy OpenAI analyzer uses JSON object mode
  and local validation. Implementation and deployment were unchanged; tests,
  model calls and live environment checks were not run for this review.
- The combined candidate passed **98 tests with no skips** on 2026-11-10 against
  a temporary localhost MongoDB replica set. Coverage included concurrent quota
  reservations, simulation isolation, ping outage deduplication and recovery,
  validation response privacy, and mocked WhatsApp responses.
- Ruff, whitespace checks, and syntax checks for the Eval JavaScript asset and
  rendered inline script passed. Both worker templates passed offline
  CloudFormation lint for `us-east-1`. The rebuilt wheel included the Eval asset
  and all four Lambda handlers imported from its contents.
- A synthetic app conversation was accepted by OpenAI Batch. The result
  was imported and the Batch files were cleaned up. Manual checks covered
  the app's authentication and quota responses.
- A 16-day synthetic Luna direct simulation produced an alert decision.
  A browser check verified that the WhatsApp test controls appear only
  when applicable.
- On 2026-11-10, the local app availability sender submitted one test message
  to the authorized test destination using the approved Hebrew
  `safe_mind_app_offline` template. Meta returned HTTP 200 and a message ID.
  The recipient confirmed receipt in WhatsApp. Implementation and deployment
  were unchanged.
- On 2026-11-10, the real `POST /v1/app/ping` endpoint and app availability
  worker ran against a temporary localhost MongoDB replica set. The worker
  skipped devices before the first ping and below the 24-hour cutoff. After
  backdating a synthetic device past the cutoff, it submitted exactly one test
  message. Meta returned HTTP 200 and a message ID. A repeat invocation sent
  nothing and a new ping reset the outage. The recipient confirmed receipt of
  the automatic message in WhatsApp. Implementation and deployment were unchanged.
- AWS accepted the conversation worker CloudFormation template in an earlier
  read-only validation. Live AWS checks for the combined candidate could not
  run because AWS credentials were unavailable during the release review.

## Production follow-up

- Verify that an approved Android device can complete login and submit an
  authenticated Ping. Production OTP receipt from the 1327 sender was
  confirmed during the version 4 rollout.
- Observe CloudWatch worker summaries and review counts during initial use.
- Verify existing server-side callers of `POST /v1/ingest/messages` supply
  the configured integration token. Complete the documented Hebrew and
  English cost comparison with representative synthetic traffic.
