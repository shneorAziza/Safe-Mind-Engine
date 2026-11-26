# SafeMind project workflow

## Start every session

1. Read [docs/AI_AGENT_CONTEXT.md](docs/AI_AGENT_CONTEXT.md) for the architecture,
   engineering rules, privacy boundaries and compatibility requirements.
2. Read [docs/production-readiness.md](docs/production-readiness.md) for the
   current handoff, verification evidence, deployment state and blockers.
3. Check the current worktree and task against both documents before making
   changes. Verify any state that matters to the task and may have changed.

## End every session

1. Update [docs/production-readiness.md](docs/production-readiness.md) with the
   date, relevant changes, verification results, actual deployment state, and
   remaining work or blockers. Keep local, staging and production status
   separate. Preserve valid evidence and label checks that were not run.
2. For read-only sessions, record that implementation and deployment were
   unchanged and include any new findings. Keep the document a current
   handoff by replacing stale entries and avoiding repeated status notes.
3. Update [docs/AI_AGENT_CONTEXT.md](docs/AI_AGENT_CONTEXT.md) when the session
   changes a durable architecture decision or working rule. Keep credentials,
   real transcripts and personal data out of both documents.
