# SafeMind Project Status

Last updated 2026-11-25

This is the current handoff. Update it at the end of every session with the
implementation, verification and deployment state. Keep durable design rules
in [AI_AGENT_CONTEXT.md](AI_AGENT_CONTEXT.md) and rollout instructions in the
[AWS runbook](../deploy/aws/README.md).

## Production

- The existing `safe-mind-api` AWS Lambda is active in `us-east-1` and uses an
  `x86_64` image, MongoDB and API Gateway. The 2026-11-22 read-only check
  found neither `SAFE_MIND_CONVERSATION_MODE` nor
  `SAFE_MIND_CONVERSATION_APP_GROUPING` configured. The conversation, Android
  grouping and Eval release candidate remains local. No image was pushed
  and no AWS resource was changed.
- The public gateway forwards requests to FastAPI. The existing production
  Lambda already has an integration token configured. The new requirement
  for that token on `POST /v1/ingest/messages` is in the local candidate.
- On 2026-11-25, the read-only public check returned `200 ready`. Live OpenAPI
  still lacked the new ping, conversation status and App Access routes.
  The existing integration-token setting is present, and the new phone
  allowlist flag is absent. No production configuration was changed.
- The rollout planning follow-up confirmed that the HTTP API's
  `ANY /{proxy+}` route uses the unqualified `safe-mind-api` Lambda ARN, with
  automatic deployment on the default stage and no existing Lambda alias.
  The owner selected manual preseeding before the first enforced public
  release. No numbers were written to MongoDB and no deployment was made
  during planning.

## Staging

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
- An updated Eval dashboard with manual UID entry and a user picker, newest
  days first, conversation and day states, usage and Excel export. Synthetic
  direct and resumable Batch simulations use the shared scoring and alert
  logic. The WhatsApp test action appears in the simulation sidebar when an
  alert and valid test destination are available.
- Eval **App Access** manages a shared list of approved parent phones using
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

## Pending before production

The 2026-11-25 local run verified the current worktree and a local Lambda image.
The combined candidate still contains uncommitted work. There is no AWS staging
environment. After funding the OpenAI account, Direct passed and Batch
submission was accepted. A prior live synthetic run verified Batch scoring,
import and cleanup. The latest synthetic run was still pending at the end of
its polling window. The owner confirmed that this delay does not change the
planned Batch rollout.

1. Capture the intended release changes in a reproducible revision and record
   the published image digest when release is approved. The Linux AMD64 image
   smoke and Python wheel check passed locally. Verify that existing production
   callers of internal ingestion send the integration token required by this image.
2. Supply valid MongoDB and OpenAI secret references for the worker and
   verify deployment permissions. The 2026-11-25 read-only recheck found
   that neither of the default references nor either default WhatsApp
   reference under `safe-mind/prod/` exists. Supply explicit existing
   references or provision the defaults before enabling the corresponding
   workers. Secret values were not read.
3. Complete the Hebrew and English cost and alert comparison in the AWS runbook. With no
   AWS staging environment, verify the actual Android binary against an isolated
   test API and account for AWS integration checks before enabling features.
4. Obtain a decision on provider retention and eligibility from Legal before
   processing real conversations through Batch. Production deployment and
   activation are pending explicit approval.
5. For app availability alerts, both worker templates passed validation.
   Verify cutoff, deduplication, recovery and actual delivery with the approved
   Meta template in an isolated test flow.
   Roll out the API and frontend check-ins before enabling the independent
   worker schedule.
6. For access enforcement, prepare and test a candidate with enforcement
   enabled while production stays on the current version. Preseed and
   verify the approved numbers in the production database before moving the
   public alias. After cutover, reconcile unapproved existing tokens.
   Follow the AWS runbook for rollout.
