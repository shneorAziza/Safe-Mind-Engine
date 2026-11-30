# SafeMind team console

Open `/admin` for the team console or `/eval` for simulations. The MongoDB
console uses the configured Eval username and password in a login form.
The dashboard groups approved phones and their devices. Open a parent to
review up to 90 UTC days for a device. Usage is grouped by intake day,
while conversation scores are grouped by capture day.

## Reading daily results

The parent profile and Eval results share the same day view. The reference
scores stay above the timeline and remain visible while scrolling. They use
the first ten complete days. A parent device's baseline is independent of
the selected date range. An Eval run builds its own baseline from the run.

Days appear in full-width rows, newest first. Each row shows the date,
conversation count, deviations from the baseline and status. Open a day
to see either its seven daily scores with any flagged deviations or its
individual conversations with scores already visible. Days that are still
being processed can show a provisional average. WhatsApp delivery appears
when a delivery status is available.

## App Access

Use the dashboard to add a parent name and phone or remove access from a
parent row. Israeli local numbers and their international equivalents share
one approval. The parent name is independent of the app's display name.
Removing a number ends access for all devices associated with that number.
Reapproval requires a fresh WhatsApp code. Saved scores and account history
remain available to Eval.

The list can be prepared with `SAFE_MIND_PHONE_ALLOWLIST_ENABLED=false`.
When enforcement is enabled, registration and app tokens require membership
in the list. The legacy authenticated App Access API exposes the
reconciliation action for deployments enabling enforcement.

## Running and reopening Eval

Use the guided 18-day scenario, with three separate JSON conversations per
UTC day, or select the free-form scenario. Use the built-in example or copy
the prompt to generate a synthetic Dataset. Paste a raw JSON array with
`timestamp` and `transcript` for each conversation and review the daily
counts in the preview before running.

Batch continues after submission to the provider. Direct can resume from the
saved run with the same Dataset. Reopen a run from history, by pasting its
Run ID, or from its copied `/eval#simulation=<run-id>` link. Results show
progress, the engine's actual alert days against the expected days, and token
usage and estimated cost when available.

## Sending a WhatsApp test alert

Automatic delivery is off for each new run. To enable it in an isolated test
environment, set `SAFE_MIND_EVAL_AUTO_DELIVERY=true` on the API and set
`EvalAutoDelivery=true` on the conversation worker stack. For local worker
execution use the same environment flag and test sender configuration. Select
and confirm the destination in the run form. The worker makes one automatic
send attempt per day the engine actually flagged for an alert and marks
uncertain outcomes for review. Keep `SendAlerts` at its
existing value to preserve the production trend-delivery setting.
