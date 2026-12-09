# SafeMind AWS Production Prep

This folder contains templates for the first AWS production deployment.

If the deployment target is Lambda, use:

- Amazon ECR stores the SafeMind Lambda container image.
- AWS Lambda runs the FastAPI API through `safe_mind.lambda_handler.handler`.
- Lambda Function URL or API Gateway exposes HTTPS traffic.
- EventBridge Scheduler invokes `safe_mind.lambda_finalizer.handler`.
- AWS Secrets Manager stores runtime secrets.
- MongoDB Atlas remains the production signal database.

The ECS/Fargate alternative remains available:

- Amazon ECR stores the SafeMind container image.
- Amazon ECS on AWS Fargate runs the FastAPI API container.
- An Application Load Balancer exposes HTTPS traffic to ECS.
- AWS Secrets Manager stores runtime secrets.
- Amazon CloudWatch Logs receives API and finalizer logs.
- Amazon EventBridge Scheduler runs the daily finalizer as a separate ECS task.
- MongoDB Atlas remains the production signal database.

These files are templates. Replace:

- `<account-id>`
- `<region>`
- `<image-tag>`
- role ARNs
- subnet/security-group values when creating the ECS service and scheduler target

Do not commit filled secret values.

## Files

- `ecs-task-definition.api.json`: long-running API task definition.
- `ecs-task-definition.finalizer.json`: one-shot daily finalization task definition.
- `lambda-api-function.template.json`: Lambda API function template.
- `lambda-finalizer-function.template.json`: Lambda finalizer function template.
- `conversation-worker.yaml`: conversation Lambda worker and its EventBridge schedule.
- `conversation-worker.production-parameters.json`: delivery settings for the planned production worker release.
- `app-ping-worker.yaml`: app availability Lambda worker and its EventBridge schedule.

## Lambda release candidate

Build and verify the image locally before publishing it:

```powershell
docker buildx build --load --platform linux/amd64 --provenance=false -f Dockerfile.lambda -t safe-mind-api:release-candidate .
docker run --rm --entrypoint python safe-mind-api:release-candidate -c "from importlib import import_module; assert all(callable(import_module(f'safe_mind.{name}').handler) for name in ('lambda_handler', 'lambda_conversations', 'lambda_app_ping', 'lambda_finalizer'))"
```

Record the current API image digest and configuration before the rollout. Use an
immutable image digest for the API and both new workers. Keep existing Lambda environment
variables when adding the Batch settings. The public gateway forwards requests to
FastAPI. Internal callers of `POST /v1/ingest/messages` in production must send the
existing server-side integration bearer token.

If uploading an updated public Lambda base layer fails, the release can
reuse the current production Python 3.12 image as a base. Build from the
repository root with `-f deploy/aws/Dockerfile.lambda-reuse` and pass the
previous resolved image URI as `--build-arg RUNTIME_IMAGE=...`. Verify the
result independently before publishing its digest.

## Parent-phone access rollout

For the first public release, preseed the approved numbers and enable
`SAFE_MIND_PHONE_ALLOWLIST_ENABLED=true` before public cutover. Keep API
Gateway on the currently deployed immutable Lambda version via a production
alias while preparing the candidate. Scope permission for the qualified
alias to the existing HTTP API. Test the old public path after pinning it.

Publish the candidate with enforcement already enabled and the same MongoDB
replica set and existing API credentials. Through a direct Lambda invocation
of the candidate version, call the Basic Auth-protected **App Access** API
to add the manually approved numbers. Use the production database and check
that the normalized set matches the approved list exactly. Keep numbers and
credentials out of the repository, command history, and logs. Confirm
unapproved registration returns `403` before OTP delivery. Only then move
the production alias to the verified candidate.

After cutover, confirm approved registration works, unapproved registration
returns `403`, and unapproved existing tokens return `401`. In **App
Access**, run **Revoke unapproved devices** to invalidate those tokens in
MongoDB and reset their availability monitoring. Previously accepted work
can still finish. A rollback to a version without App Access would reopen
registration unless access is separately blocked. Disabling enforcement
does not restore revoked tokens.

## Conversation Batch rollout

Use `conversation-worker.yaml` for the separate worker. It starts with the
schedule and WhatsApp delivery disabled. The API and worker use the same ECR
image digest, MongoDB replica set database, and OpenAI project. The API default
`SAFE_MIND_CONVERSATION_MODE=legacy` is the rollout switch. Set
`SAFE_MIND_CONVERSATION_DAILY_LIMIT=50` on the API or use the default.
The Android adapter starts disabled. Set
`SAFE_MIND_CONVERSATION_APP_GROUPING=true` only for the intended rollout.
`SAFE_MIND_CONVERSATION_APP_CONTEXT_TOKENS` defaults to the
[published Luna context window](https://developers.openai.com/api/docs/models/gpt-6-luna)
of 1,050,000. The adapter reserves space for request instructions, schema,
output, and framing and uses a conservative UTF-8 input bound.
When the account has no spare capacity for reserved concurrency, pass
`ReserveConcurrency=false` to both worker stacks. The default reserves one
execution per worker on accounts with sufficient quota.

1. Deploy the worker stack with `CAPABILITY_IAM`, its execution role ARN,
   image digest, and Secrets Manager references. Prepare the MongoDB URI and OpenAI
   key secrets first, and grant the stack deployment identity permission to resolve
   them. Use the environment's actual secret names if they differ from the template
   defaults. Prepare the WhatsApp secrets before enabling delivery. Keep `SendAlerts=false`.
2. Enable the five-minute schedule and configure `SAFE_MIND_CONVERSATION_MODE=batch`
   on a staging API with an isolated MongoDB database and synthetic app users.
   Verify the original auth/ingest contract, status lookup, `429`, and the protected
   conversation report at `/eval`. Confirm Batch input/output/error file
   deletion in the provider project and the absence of transcripts in MongoDB.
   Before enabling Android grouping, verify in both Batch and Direct with
   synthetic Hebrew and English captures. Include a single unit over 10,000
   characters, a payload that exercises the configured split threshold,
   and compare provider-reported token counts and costs with Eval estimates.
   Confirm API Gateway latency and payload limits, replay a partly overlapping
   Android request, and verify that quota skips clear the Android queue and
   leave an incomplete day.
3. Before enabling production, run equivalent synthetic Hebrew and English
   transcripts through the previous analyzer per message and the new analyzer
   once per conversation. Compare provider-reported token cost and alert outcomes
   over at least 10 calm baseline days and a 3-day sustained deviation. Require
   at least 30% lower model cost with the expected alerts and no false alarms.
   Confirm account access to Luna Batch and review provider retention and
   eligibility before processing real conversations.
4. Enable Batch on the intended API after the staging gates pass. Enable
   `SendAlerts` separately when delivery is ready. Track worker summaries in
   CloudWatch, especially `poll_errors`, `oldest_job_seconds`, `incomplete`,
   and `whatsapp_review`. A WhatsApp send with an uncertain result is held for
   manual review instead of automatically retried.
5. To stop new Batch uploads without restarting calibration, change the API to
   `SAFE_MIND_CONVERSATION_MODE=direct` and leave the worker running until all
   earlier Batch results and file deletions are complete. Direct mode uses the
   same Luna request and score history.

If the API image itself must be rolled back, restore the previous digest and its
compatible environment. Keep the conversation worker available for any jobs and
file cleanup still pending from this release.

### Coverage-based day closing

`CoverageEnabled` defaults to `false`. Deploy per-attempt diagnostics with that
value first. Compare coverage and historical alert decisions against stored
scores using `python -m scripts.compare_conversation_coverage --parent-id UUID`
from the repository root with the intended MongoDB environment. This command
only reads MongoDB and uses the alert engine without invoking delivery. Legacy
incomplete days in its comparison use the currently available eligible scores.
Enable `CoverageEnabled=true` on the conversation worker after reviewing the
comparison and checking the new deployment. The setting applies when closing
open days. Disabling it again restores the all-scores rule for future closes.
Closed snapshots remain immutable under both settings.

### Enable trend alerts in the next production release

Use `conversation-worker.production-parameters.json` when preparing the
change set for `safe-mind-prod-conversation-worker`. Also supply the verified
candidate image URI pinned by digest and preserve the existing role, secret
references, database and concurrency settings. The change set should select the
approved Hebrew `safe_mind_parent_alert_v2` template, enable trend delivery and
keep automatic Eval delivery disabled.

When replacing the sender in the same release, set the new Meta Phone Number ID
in `safe-mind/prod/whatsapp-phone-number-id` and use it for
`SAFE_MIND_WHATSAPP_PHONE_NUMBER_ID` in the API release candidate. Set that API
candidate's `SAFE_MIND_WHATSAPP_TEMPLATE_NAME` to the approved trend template so
its Eval test action uses the same wording. Verify OTP from the new sender in
isolation before moving the `prod` alias. Set `WhatsAppPhoneNumberIdSecretVersion` to the
new secret version ID in both worker change sets so they resolve the intended
version during the cutover. Later sender changes must update that parameter.
Review the sender references before executing the change sets, then verify the
effective sender ID in the API alias and both workers. Confirm receipt at the
approved test destination before retiring the old sender from service.

Before executing it, count the `conversation_days` records with
`delivery: "ready"` in the production database. The first enabled worker
invocations can attempt older queued alerts. Review any such alerts before
activation, and verify the intended sender and approved Hebrew trend template.
If there is no dedicated staging environment, verify the candidate image and
complete the mocked flow with synthetic data in an isolated local MongoDB
replica set. Use a single approved test device and destination for live
registration, check-in and delivery checks during the controlled rollout.

After activation, confirm the enabled five-minute schedule passes the JSON
boolean `send_alerts: true`, then monitor `whatsapp_sent` and
`whatsapp_review`. A message ID establishes provider acceptance. Confirm
receipt separately at the approved test destination. To pause trend sending,
restore `SendAlerts=false` with `ScheduleState=ENABLED` so Batch polling
and day finalization continue.

## App availability alerts

Deploy the API image that exposes `POST /v1/app/ping`. Use that digest for
`app-ping-worker.yaml`. Deploy the worker stack with `CAPABILITY_IAM`, the
execution role ARN, MongoDB URI secret, matching database name, and WhatsApp
sender secret references. The schedule defaults to `DISABLED`. This stack can
run independently of conversation processing.

Create and obtain approval for the static Hebrew WhatsApp template
`safe_mind_app_offline` in WhatsApp Manager, or configure the stack with the
approved template name and language. Suggested body:

> שלום, לא התקבל עדכון מאפליקציית SafeMind במכשיר הילד/ה ב־24 השעות האחרונות. מומלץ לבדוק שהאפליקציה פועלת ושהמכשיר מחובר לאינטרנט.

In an isolated staging database, register a synthetic device with an authorized
test destination. Send a ping and check that the worker skips it while fresh.
Backdate its `last_app_ping_at` to at least 24 hours ago, invoke the worker, and
verify a WhatsApp message and the `accepted` state. Invoke again to check for
duplicates, then send a new ping to verify recovery. Manual Lambda invocations
can send real WhatsApp messages even when the schedule is disabled.

Enable the five-minute schedule with `ScheduleState=ENABLED` after staging
verification. The worker handles up to 10 outages per run, oldest first. Monitor
Lambda errors and the `app_ping_worker` review count in CloudWatch. MongoDB
records for the current outage in `app_ping_alert_status=review` require manual
follow-up. Disable the schedule to pause delivery while the API continues to
record check-ins.

## Legacy daily finalizer

For the legacy message path, the finalizer task runs:

```text
python scripts/finalize_previous_day.py --send-alerts
```

Schedule it for `00:05` in the timezone you want to treat as the closed-day boundary.
The current backend computes the previous day in UTC unless `--run-at` or `--target-day`
is explicitly provided.
