# Internal Eval UI

Open `/eval` for conversation monitoring and simulation. Choose a known user
or paste a child user ID, then select up to 90 UTC days. Usage is grouped by
intake day and is integrated in the same view as conversation-day scores.
Opening a day shows the status, score and usage of each conversation, together
with the saved daily decision and WhatsApp submission state.

## App Access

Open **App Access** from the top bar. Add parent phone numbers in the left
panel and view or remove approvals in the right panel. The screen uses
the existing Eval Basic Auth and requires a MongoDB replica set. Israeli
local numbers and their international equivalents share one approval.
Removing a number ends access for all devices associated with that number.
Reapproval requires a fresh WhatsApp code. Saved scores and account history
remain available to Eval.

The list can be prepared with `SAFE_MIND_PHONE_ALLOWLIST_ENABLED=false`.
Only numbers you add are approved. The tab shows how many active devices
belong to unapproved numbers. Once enforcement is enabled, use **Revoke
unapproved devices** to invalidate their existing tokens. App access is
already blocked for them while this action is pending.

For conversation simulation, use synthetic CSV or JSON with `timestamp,transcript`
and preview the count and dates before running. Choose direct Luna for small
groups of immediate requests or Batch for a saved run that can be reopened.
Both paths use the same scorer and build a historical timeline after results
settle. Run the conversation worker to collect Batch results locally. A direct
run can resume with the same dataset if the browser closed before all groups
were sent. Test WhatsApp delivery is a separate action on a simulated alert day.
