"use strict";

window.createConversationEval = function ({
  React, h, EvalShell, PipelineControls, DashboardControls, LoadingState, Badge, Pill, Metric,
  DetailCard, ScoreList, Field, downloadExcelFile, metricDefinitions,
}) {
  const { useEffect, useRef, useState } = React;
  const api = "/eval/conversations";
  const simulations = api + "/simulations";
  const sample = [
    "timestamp,transcript",
    '2026-01-01T09:00:00Z,"Child: I enjoyed drawing today. Assistant: What did you draw?"',
    '2026-01-02T09:00:00Z,"Child: I spoke with a friend at lunch. Assistant: How did it go?"',
  ].join("\n");
  const dayLabels = {
    open: ["open", "muted"], waiting: ["waiting to close", "warn"], finalized: ["finalized", "ok"],
    incomplete: ["closed incomplete", "warn"], history_only: ["history only", "muted"], empty: ["no conversations", "muted"],
  };
  const eventLabels = {
    queued: ["queued", "muted"], submitting: ["submitting", "warn"], pending: ["waiting", "warn"],
    completed: ["scored", "ok"], failed: ["failed", "alert"], skipped: ["quota skipped", "warn"],
  };
  const omissionLabels = {
    daily_conversation_limit: "skipped due to quota",
    processing_failed: "processing failed",
    missing_at_deadline: "still missing at closure",
  };
  const deliveryLabels = { ready: "queued for delivery", sending: "sending", sent: "accepted by WhatsApp", review: "needs review" };
  const utcDay = (value) => value?.slice(0, 10);
  const utcTime = (value) => value ? value.slice(0, 16).replace("T", " ") + " UTC" : "—";
  const modelName = (mode) => mode === "batch" ? "OpenAI Batch" : "Luna direct";
  const money = (value) => value == null ? "—" : "$" + value.toFixed(6);
  const tokensKnown = (usage) => usage.attempts > usage.missing_usage;
  const costKnown = (usage) => usage.attempts > usage.missing_usage + usage.unpriced_attempts;
  const addDays = (day, offset) => new Date(Date.parse(day) + offset * 86400000).toISOString().slice(0, 10);
  const newestUsage = (rows) => [...rows].sort((left, right) => right.day.localeCompare(left.day));

  async function request(url, payload) {
    const response = await fetch(url, payload === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : "Request failed (" + response.status + ").");
    }
    return data;
  }

  function conversationPrompt(format, alertDays) {
    const formatInstructions = format === "json" ? [
      "Return a raw JSON array. Each object must have exactly two string fields: timestamp and transcript.",
      "Use JSON escaping for quotes and line breaks inside transcript strings.",
      'Format example: [{"timestamp":"2026-01-01T09:00:00Z","transcript":"Child: Hi.\\nAssistant: Hello."}]',
    ] : [
      "Return raw CSV. The first line must be exactly timestamp,transcript.",
      'Wrap each transcript in double quotes and escape any internal double quote by doubling it ("").',
      'Format example (header followed by one record):\ntimestamp,transcript\n2026-01-01T09:00:00Z,"Child: Hi. Assistant: Hello."',
    ];
    return [
      "Create synthetic Safe Mind conversations. Use no real names or personal data.",
      ...formatInstructions,
      "Paste the raw data directly in your reply. Do not generate a file, spreadsheet, or script.",
      "Use no Markdown code fences, commentary, or extra fields. The format example is illustrative.",
      "Use ISO 8601 UTC timestamps such as 2026-01-01T09:00:00Z. Return 1–100 conversations within a span of at most 90 calendar days in UTC.",
      "Each record is one complete conversation with a non-empty transcript of at most 10,000 characters. Label turns Child and Assistant.",
      "Include at least 10 calm conversation days before any alert day.",
      "For each requested alert day, make at least three metrics consistently deviate for three consecutive days ending on that date.",
      "Use clear, non-graphic descriptions of loneliness, anxiety and hopelessness. Leave calm days between separate streaks.",
      "Requested alert days: " + (alertDays.trim() || "choose one after baseline"),
    ].join("\n\n");
  }

  function runFromHash() {
    const value = new URLSearchParams(location.hash.slice(1)).get("simulation");
    return value && /^[a-f0-9-]{36}$/i.test(value) ? value : "";
  }

  function fetchDay(uid, day, cursor) {
    const params = new URLSearchParams({ child_user_id: uid, day });
    if (cursor) params.set("cursor", cursor);
    return request(api + "/day?" + params);
  }

  function UsageMetrics({ usage, title, modelRows = [] }) {
    const missing = usage.missing_usage + (usage.awaiting_usage || 0);
    return h(React.Fragment, null,
      title && h("h3", null, title),
      h("div", { className: "metric-grid" },
        h(Metric, { label: "Input tokens", value: tokensKnown(usage) ? usage.input_tokens : "—" }),
        h(Metric, { label: "Output tokens", value: tokensKnown(usage) ? usage.output_tokens : "—" }),
        h(Metric, { label: "Cached input", value: tokensKnown(usage) ? usage.cached_input_tokens : "—" }),
        h(Metric, { label: "Estimated cost", value: costKnown(usage) ? money(usage.estimated_usd) : "—" })
      ),
      Boolean(!tokensKnown(usage) || missing || usage.unpriced_attempts) && h("p", { className: "subtle" },
        !tokensKnown(usage) ? "No token usage reported yet. " : "",
        usage.awaiting_usage ? usage.awaiting_usage + " conversations waiting. " : "",
        usage.missing_usage ? usage.missing_usage + " attempts with missing usage. " : "",
        usage.unpriced_attempts ? usage.unpriced_attempts + " attempts without a known price." : ""
      ),
      modelRows.length > 0 && h("details", { className: "eval-disclosure" },
        h("summary", null, "Usage by intake day, model and processing mode"),
        h("ul", null, newestUsage(modelRows).map((row) => h("li", { key: [row.day, row.model, row.mode].join(":") },
          [row.day, row.model, modelName(row.mode), "input " + (tokensKnown(row) ? row.input_tokens : "—"),
            "output " + (tokensKnown(row) ? row.output_tokens : "—"),
            "cached " + (tokensKnown(row) ? row.cached_input_tokens : "—"),
            costKnown(row) ? money(row.estimated_usd) : "cost unavailable"].join(" · "))))
      )
    );
  }

  function decisionText(day, synthetic) {
    if (!day.decision) return "—";
    if (!day.decision.should_send_push) return "hold";
    return synthetic ? "would alert" : "alert";
  }

  function stateBadge(value, labels) {
    const [label, tone] = labels[value] || [value, "muted"];
    return h(Badge, { tone }, label);
  }

  function ConversationHistory({ items }) {
    return h("div", { className: "score-history" },
      items.map((item, index) => h("details", { className: "score-history-row eval-conversation", key: item.event_id },
        h("summary", null,
          h("span", { className: "eval-conversation-identity" },
            h("strong", null, "C" + (index + 1)),
            h("span", null, utcTime(item.occurred_at))
          ),
          h("span", { className: "eval-conversation-status" },
            item.alert_eligible === false && h(Badge, null, "history only"),
            stateBadge(item.status, eventLabels)
          ),
          item.scores && h("div", { className: "eval-conversation-scores" },
            h(ScoreList, { scores: item.scores }))
        ),
        h("div", { className: "score-history-text" },
          h("p", { className: "subtle eval-wrap" }, item.event_id + " · Intake day: " + utcDay(item.received_at)),
          item.attempts.length ? h("ul", null, item.attempts.map((entry) =>
            h("li", { key: entry.attempt }, [
              "Attempt " + entry.attempt, entry.model, modelName(entry.mode),
              "input " + (entry.input_tokens ?? "—"), "output " + (entry.output_tokens ?? "—"),
              "cached " + (entry.cached_input_tokens ?? "—"), money(entry.estimated_usd),
            ].join(" · ")))) : h("p", { className: "subtle" }, "No token usage reported yet.")
        )
      ))
    );
  }

  function TestDelivery({ runId, days, phone, refresh }) {
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const [selected, setSelected] = useState("");
    const day = days.find((value) => value === selected) || days[0];
    return h("div", { className: "eval-disclosure" },
      days.length > 1 && h(Field, { label: "Alert day for the test", inputId: "eval-test-day" },
        h("select", {
          id: "eval-test-day", value: day, disabled: busy, onChange: (event) => setSelected(event.target.value),
        }, days.map((value) => h("option", { key: value, value }, value)))
      ),
      h("button", { type: "button", disabled: busy, onClick: async () => {
        if (!window.confirm("Send a WhatsApp test for " + day + " to " + phone + "?")) return;
        setError("");
        setBusy(true);
        try {
          await request(simulations + "/" + runId + "/test-delivery", { day, phone });
          await refresh();
        } catch (err) {
          setError(err.message);
        } finally {
          setBusy(false);
        }
      } }, "Send test alert · " + day),
      error && h("p", { role: "alert", className: "error" }, error)
    );
  }

  function DeviationChips({ deviations }) {
    const metrics = metricDefinitions().filter(({ key }) => deviations?.[key] != null);
    if (!metrics.length) return null;
    return h("div", { className: "eval-deviation-metrics" },
      h("p", { className: "subtle" }, "Deviations from baseline"),
      h("div", { className: "score-list" }, metrics.map(({ key, short, label }) => {
        const delta = deviations[key];
        return h("span", { key, className: "score-chip", title: label },
          short + ": " + (delta > 0 ? "+" : "") + delta.toFixed(1));
      }))
    );
  }

  function ConversationDay({ day, report, synthetic }) {
    const [page, setPage] = useState(null);
    const [error, setError] = useState("");
    const [loading, setLoading] = useState(false);
    useEffect(() => {
      if (synthetic || !day.conversations) return;
      let active = true;
      setPage(null);
      setError("");
      fetchDay(report.user_id, day.day).then((result) => {
        if (active) setPage(result);
      }).catch((err) => { if (active) setError(err.message); });
      return () => { active = false; };
    }, [synthetic, day, report.user_id]);

    const items = synthetic ? report.conversations.filter((item) => utcDay(item.occurred_at) === day.day)
      : page?.conversations || [];
    const scores = day.finalized_scores || day.scores;
    const metricsTitle = day.finalized_scores
      ? "Daily metrics · " + day.finalized_count + " scored"
      : "Daily metrics" + (scores ? " · provisional (" + day.completed + " scored)" : "");
    return h("section", { className: "detail-panel" },
      h("div", { className: "detail-head" },
        h("h3", null, "Day detail: " + day.day),
        h("div", { className: "pill-row" }, stateBadge(day.status, dayLabels),
          day.late > 0 && h(Badge, null, day.late + " history only"))
      ),
      h("div", { className: "detail-grid" },
        h(DetailCard, { title: metricsTitle }, h(ScoreList, { scores }),
          day.finalized_scores && day.late > 0
            && h("p", { className: "subtle" }, "The finalized average excludes late conversations.")),
        h(DetailCard, { title: "Baseline metrics" }, h(ScoreList, { scores: day.baseline })),
        h(DetailCard, { title: "Decision" },
          h("p", null, "Alert: " + decisionText(day, synthetic)),
          ...Object.entries(day.incomplete_reasons || {}).map(([reason, count]) =>
            h("p", { key: reason, className: "subtle" }, count + " " + omissionLabels[reason])),
          h("p", null, "WhatsApp: " + (deliveryLabels[day.delivery] || "—")),
          h(DeviationChips, { deviations: day.deviations })
        ),
        h(DetailCard, { title: "Conversation score history (" + day.conversations + ")", wide: true },
          items.length ? h(ConversationHistory, { items })
            : h("p", { className: "subtle" }, day.conversations && !error ? "Loading conversations…" : "No conversations."),
          error && h("p", { role: "alert", className: "error" }, error),
          page?.next_cursor && h("button", { type: "button", className: "button-dashboard", disabled: loading,
            onClick: async () => {
              setLoading(true);
              try {
                const next = await fetchDay(report.user_id, day.day, page.next_cursor);
                setPage({ ...next, conversations: [...page.conversations, ...next.conversations] });
              } catch (err) { setError(err.message); }
              finally { setLoading(false); }
            },
          }, loading ? "Loading…" : "Load more conversations")
        ),
        h(DetailCard, { title: "Token usage for this day", wide: true },
          h(UsageMetrics, { usage: day.usage })
        )
      )
    );
  }

  function ConversationTimeline({ report, synthetic }) {
    const [selected, select] = useState(() => [...report.days].reverse().find((day) => day.conversations)?.day);
    const headings = ["Day (UTC)", "Scored / total", "Waiting", "Failed", "Skipped", "Streak", "Alert", "Phase / status"];
    return h(React.Fragment, null,
      h("div", { className: "timeline-wrap eval-timeline-scroll" }, h("table", { className: "eval-conversation-timeline" },
        h("thead", null, h("tr", null, headings.map((label, index) => h("th", {
          key: label, className: index === headings.length - 1 ? "eval-day-status" : undefined,
        }, label)))),
        h("tbody", null, [...report.days].reverse().flatMap((day) => {
          const open = selected === day.day;
          const toggle = () => select(open ? null : day.day);
          const tone = day.decision?.should_send_push ? "row-push"
            : day.decision?.deviations_in_window ? "row-deviation"
            : day.decision && day.baseline_progress < day.baseline_goal ? "row-baseline" : "";
          const row = h("tr", { key: day.day, tabIndex: 0, "aria-expanded": open,
            className: tone + (open ? " row-selected" : ""), onClick: toggle,
            onKeyDown: (event) => {
              if (event.key === "Enter" || event.key === " ") { event.preventDefault(); toggle(); }
            },
          }, h("td", null, day.day),
          h("td", null, day.completed + " / " + day.conversations), h("td", null, day.pending),
          h("td", null, day.failed), h("td", null, day.skipped ?? 0),
          h("td", null, day.decision?.deviations_in_window ?? "—"),
          h("td", null, decisionText(day, synthetic)),
          h("td", { className: "eval-day-status" }, stateBadge(day.status, dayLabels),
            day.decision && h("div", { className: "subtle" },
              day.decision.reason === "insufficient_baseline" ? "baseline" : "monitoring")));
          if (!open) return [row];
          return [row, h("tr", { key: day.day + "-detail", className: "detail-row" },
            h("td", { className: "detail-cell", colSpan: headings.length },
              h(ConversationDay, { day, report, synthetic })
            ))];
        }))
      ))
    );
  }

  function ConversationReport({ report, synthetic }) {
    if (!report) return h("div", { className: "empty" }, synthetic ? "Run a dataset or select a recent run."
      : "Select a user or paste a child user ID, then load the dashboard.");
    const total = (key) => report.days.reduce((sum, day) => sum + (day[key] ?? 0), 0);
    const latest = report.days.filter((day) => day.conversations).at(-1);
    return h(React.Fragment, null,
      h("div", { className: "pill-row" },
        h(Pill, { label: (report.start || report.days[0].day) + " to " + (report.end || report.days.at(-1).day) }),
        h(Pill, { label: report.user_id || report.id }),
        synthetic && h(Pill, { label: modelName(report.mode) })
      ),
      h("div", { className: "panel-block conversation-summary" },
        h("div", { className: "metric-grid conversation-summary-grid" },
          h(Metric, { label: "Conversations scored", value: total("completed") + " / " + total("conversations") }),
          h(Metric, { label: "Waiting", value: total("pending") }),
          h(Metric, { label: "Failed", value: total("failed") }),
          h(Metric, { label: "Skipped", value: total("skipped") }),
          h(Metric, { label: "Baseline days", value: (latest?.baseline_progress || 0) + " / 10" })
        ),
        h("p", { className: "subtle" }, "Daily scores use conversation date; usage totals use intake date (UTC)."),
        h(UsageMetrics, { usage: report.totals, modelRows: report.usage })
      ),
      !latest && h("div", { className: "empty" }, "No conversations in this date range."),
      h(ConversationTimeline, { key: (report.user_id || report.id) + report.days[0].day,
        report, synthetic })
    );
  }

  async function exportReport(report, synthetic) {
    const items = synthetic ? [...report.conversations] : [];
    if (!synthetic) {
      for (const day of report.days.filter((row) => row.conversations)) {
        let cursor;
        do {
          const page = await fetchDay(report.user_id, day.day, cursor);
          items.push(...page.conversations);
          cursor = page.next_cursor;
        } while (cursor);
      }
    }
    items.sort((left, right) => right.occurred_at.localeCompare(left.occurred_at));
    const keys = metricDefinitions().map((metric) => metric.key);
    const labels = keys.flatMap((key) => ["Daily " + key, "Baseline " + key]);
    const id = report.user_id || report.id;
    downloadExcelFile("safemind-" + id + "-" + report.days[0].day + ".xls", [
      { title: "Selection", rows: [["ID", "Start (UTC)", "End (UTC)"], [id, report.days[0].day, report.days.at(-1).day]] },
      { title: "Daily scores", rows: [["Day", "Status", "Conversations", "Scored", "Waiting", "Failed", "Skipped",
        "Finalized count", "Baseline days", "Alert", "Reason", "Incomplete reasons", "WhatsApp", ...labels],
        ...[...report.days].reverse().map((day) => [day.day, day.status, day.conversations, day.completed, day.pending, day.failed,
          day.skipped ?? 0, day.finalized_count, day.baseline_progress, decisionText(day, synthetic), day.decision?.reason,
          Object.entries(day.incomplete_reasons || {}).map(([reason, count]) => count + " " + omissionLabels[reason]).join(", "),
          day.delivery,
          ...keys.flatMap((key) => [(day.finalized_scores || day.scores)?.[key], day.baseline?.[key]])])] },
      { title: "Conversations", rows: [["Event ID", "Conversation time (UTC)", "Intake day (UTC)", "Status", "History only", ...keys],
        ...items.map((item) => [item.event_id, utcTime(item.occurred_at), utcDay(item.received_at), item.status,
          item.alert_eligible === false ? "yes" : "no", ...keys.map((key) => item.scores?.[key])])] },
      { title: "Usage by intake day", rows: [["Day", "Model", "Mode", "Input", "Output", "Cached", "Estimated USD", "Missing usage"],
        ...newestUsage(report.usage).map((row) => [row.day, row.model, row.mode, tokensKnown(row) ? row.input_tokens : null,
          tokensKnown(row) ? row.output_tokens : null, tokensKnown(row) ? row.cached_input_tokens : null,
          costKnown(row) ? row.estimated_usd : null, row.missing_usage])] },
      { title: "Usage by conversation attempt", rows: [["Event ID", "Attempt", "Model", "Mode", "Input", "Output", "Cached", "Estimated USD"],
        ...items.flatMap((item) => item.attempts.map((attempt) => [item.event_id, attempt.attempt, attempt.model,
          attempt.mode, attempt.input_tokens, attempt.output_tokens, attempt.cached_input_tokens, attempt.estimated_usd]))] },
    ]);
  }

  function AppAccess() {
    const endpoint = "/eval/app-access";
    const [access, setAccess] = useState(null);
    const [phone, setPhone] = useState("");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");

    async function update(change, success) {
      setBusy(true);
      setError("");
      setNotice("");
      try {
        if (change) setNotice(success(await change()));
        setAccess(await request(endpoint));
      } catch (err) {
        setError(err.message);
      } finally {
        setBusy(false);
      }
    }

    useEffect(() => { update(); }, []);

    return h("div", { "aria-busy": busy },
      error && h("p", { className: "error", role: "alert" }, error),
      notice && h("p", { className: "hint", role: "status" }, notice),
      access && h("div", { className: "app-access-grid" },
        h("section", { className: "panel-block app-access-panel", "aria-labelledby": "app-access-add" },
          h("h3", { id: "app-access-add" }, "Add a phone number"),
          h("form", { className: "app-access-form", onSubmit: (event) => {
            event.preventDefault();
            if (!busy && phone.trim()) update(
              () => request(endpoint, { phone: phone.trim() }),
              () => { setPhone(""); return "Phone number approved."; },
            );
          } },
            h("label", { className: "field" }, "Parent phone number",
              h("input", { type: "tel", value: phone, maxLength: 40, required: true,
                placeholder: "+972…", onChange: (event) => setPhone(event.target.value) })
            ),
            h("button", { type: "submit", className: "button-run", disabled: busy || !phone.trim() },
              "Approve number")
          )
        ),
        h("section", { className: "panel-block app-access-panel", "aria-labelledby": "app-access-list" },
          h("div", { className: "section-head" },
            h("h3", { id: "app-access-list" }, "Approved phone numbers"),
            h(Badge, { tone: access.enabled ? "ok" : "warn" },
              access.enabled ? "Enforced" : "Enforcement off")
          ),
          h("p", { className: "subtle" },
            access.affectedDevices + " active device(s) are registered to unapproved numbers."),
          access.affectedDevices > 0 && access.enabled &&
            h("button", { type: "button", className: "app-access-remove", disabled: busy, onClick: () => {
              if (window.confirm("Revoke access for all devices registered to unapproved numbers?")) {
                update(() => request(endpoint + "/reconcile", {}),
                  (result) => "Revoked access for " + result.revokedDevices + " device(s).");
              }
            } }, "Revoke unapproved devices"),
          access.phones.length
            ? h("ul", { className: "app-access-list" }, access.phones.map((number) =>
              h("li", { key: number },
                h("bdi", { dir: "ltr" }, number),
                h("button", { type: "button", className: "app-access-remove", disabled: busy, onClick: () => {
                  if (window.confirm("Remove " + number + "? All devices registered to this number will lose access.")) {
                    update(() => request(endpoint + "/remove", { phone: number }),
                      (result) => "Number removed. Revoked access for " + result.revokedDevices + " device(s).");
                  }
                } }, "Remove")
              )
            ))
            : h("p", { className: "subtle" }, "No approved phone numbers yet.")
        )
      )
    );
  }

  return function ConversationEval() {
    const query = new URLSearchParams(location.search);
    const [users, setUsers] = useState([]);
    const [childUserId, setChildUserId] = useState(query.get("child_user_id") || "");
    const [startDay, setStartDay] = useState(query.get("start") || "");
    const [timelineDays, setTimelineDays] = useState(30);
    const [datasetText, setDatasetText] = useState(sample);
    const [datasetFormat, setDatasetFormat] = useState("csv");
    const [alertDays, setAlertDays] = useState("2026-01-17");
    const [mode, setMode] = useState("direct");
    const [testPhone, setTestPhone] = useState("");
    const [activeView, setActiveView] = useState(() => runFromHash() ? "summary" : "dashboard");
    const [report, setReport] = useState(null);
    const [run, setRun] = useState(null);
    const [recent, setRecent] = useState([]);
    const [preview, setPreview] = useState(null);
    const [error, setError] = useState("");
    const [loadingTimeline, setLoadingTimeline] = useState(false);
    const [loadingRun, setLoadingRun] = useState(false);
    const [exporting, setExporting] = useState(false);
    const activeRun = useRef(runFromHash());

    const payload = { dataset: datasetText, format: datasetFormat };
    const approvedPreview = preview?.dataset === datasetText && preview.format === datasetFormat
      && preview.mode === mode ? preview.summary : null;
    const knownUser = users.find((user) => user.id === childUserId.trim().toLowerCase());
    const days = Math.max(1, Math.min(90, Math.trunc(timelineDays) || 30));
    const endDay = startDay ? addDays(startDay, days - 1) : knownUser?.last_day || utcDay(new Date().toISOString());
    const start = startDay || addDays(endDay, 1 - days);

    async function loadTimeline() {
      if (!childUserId.trim()) { setError("Select a user or paste a child user ID."); return; }
      setLoadingTimeline(true);
      setActiveView("dashboard");
      setError("");
      try {
        const filters = new URLSearchParams({ child_user_id: childUserId.trim(), start, end: endDay });
        setReport(await request(api + "/usage/data?" + filters));
      } catch (err) {
        setReport(null);
        setError(err.message);
      } finally {
        setLoadingTimeline(false);
      }
    }

    async function refreshRun(id = activeRun.current) {
      if (!id) return;
      const result = await request(simulations + "/" + id);
      if (activeRun.current === id) setRun(result);
      return result;
    }

    async function openRun(id) {
      if (!id) return;
      if (activeRun.current !== id) setRun(null);
      activeRun.current = id;
      history.replaceState(null, "", "#simulation=" + id);
      setActiveView("summary");
      setError("");
      try { await refreshRun(id); } catch (err) { setError(err.message); }
    }

    async function loadRecent() {
      try { setRecent((await request(simulations)).runs); }
      catch (err) { setError(err.message); }
    }

    useEffect(() => {
      request(api + "/users").then((data) => {
        setUsers(data.users);
        if (data.available) loadRecent();
      }).catch((err) => setError(err.message));
      const onHashChange = () => openRun(runFromHash());
      if (activeRun.current) openRun(activeRun.current);
      window.addEventListener("hashchange", onHashChange);
      return () => window.removeEventListener("hashchange", onHashChange);
    }, []);

    useEffect(() => {
      if (!run || activeView !== "summary" || run.mode !== "batch" || !run.totals.awaiting_usage) return;
      const timer = setInterval(() => {
        if (!document.hidden) refreshRun().catch((err) => setError(err.message));
      }, 15000);
      return () => clearInterval(timer);
    }, [run?.id, run?.mode, run?.totals.awaiting_usage, activeView]);

    async function finishDirect(id, input) {
      let state = await refreshRun(id);
      while (state?.queued && activeRun.current === id) {
        const result = await request(simulations + "/" + id + "/continue", input);
        state = await refreshRun(id);
        if (!result.processed) break;
      }
    }

    async function runEval() {
      setError("");
      if (!datasetText.trim()) { setError("Paste a CSV or JSON dataset first."); return; }
      setLoadingRun(true);
      try {
        if (!approvedPreview) {
          setPreview({ ...payload, mode, summary: await request(simulations + "/preview", payload) });
          return;
        }
        const started = await request(simulations, { ...payload, mode });
        await openRun(started.id);
        if (mode === "direct") await finishDirect(started.id, payload);
        await loadRecent();
      } catch (err) {
        setError(err.message);
      } finally {
        setLoadingRun(false);
      }
    }

    const selected = activeView === "dashboard" ? report : run;
    const isSimulation = activeView === "summary";
    const alertDaysForTest = run?.days.filter((day) => day.decision?.should_send_push && !day.delivery)
      .map((day) => day.day).reverse() || [];
    const testTarget = testPhone.trim();
    const testDelivery = isSimulation && alertDaysForTest.length > 0 && /^\+[1-9][0-9]{7,14}$/.test(testTarget)
      ? h(TestDelivery, { key: run.id, runId: run.id, days: alertDaysForTest, phone: testTarget, refresh: refreshRun })
      : null;
    const controls = h("details", { className: "eval-disclosure" },
      h("summary", null, "Recent runs"),
      h(Field, { label: "Open a saved simulation" }, h("select", {
        value: activeRun.current || "", disabled: loadingRun, onChange: (event) => openRun(event.target.value),
      }, h("option", { value: "" }, "Choose a run"),
      recent.map((item) => h("option", { key: item.id, value: item.id },
        item.start + " · " + modelName(item.mode) + " · " + item.id.slice(0, 8))))),
      run && h("button", { type: "button", disabled: loadingRun, onClick: () => openRun(run.id) }, "Refresh run"),
      run?.mode === "direct" && run.queued > 0 && h("button", {
        type: "button", disabled: loadingRun, onClick: async () => {
          setLoadingRun(true);
          setError("");
          try { await finishDirect(run.id, payload); }
          catch (err) { setError(err.message); }
          finally { setLoadingRun(false); }
        },
      }, "Resume with original dataset")
    );
    const managingAccess = activeView === "access";
    const content = managingAccess ? h(AppAccess) : loadingTimeline && !isSimulation
      ? h(LoadingState, { title: "Loading alert dashboard", subtitle: "Fetching stored conversation days." })
      : h(React.Fragment, null,
        isSimulation && loadingRun && h("div", { className: "hint", role: "status" }, "Processing dataset…"),
        isSimulation && run?.mode === "batch" && run.totals.awaiting_usage > 0
          && h("div", { className: "hint", role: "status" }, "Batch pending. Reopen it later from Recent runs."),
        h(ConversationReport, { report: selected, synthetic: isSimulation })
      );
    return h(EvalShell, {
      activeView, setActiveView, error, content, canExport: !managingAccess && Boolean(selected) && !exporting,
      exportCurrentView: async () => {
        setExporting(true);
        try { await exportReport(selected, isSimulation); }
        catch (err) { setError(err.message); }
        finally { setExporting(false); }
      },
      sidebar: [
        h(PipelineControls, {
          key: "simulation", datasetText, datasetFormat, alertDays, setAlertDays, mode,
          setDatasetText: (value) => { setDatasetText(value); setPreview(null); },
          setDatasetFormat: (value) => { setDatasetFormat(value); setPreview(null); },
          setMode: (value) => { setMode(value); setPreview(null); },
          conversationPrompt: conversationPrompt(datasetFormat, alertDays), loadingRun, runEval,
          testPhone, setTestPhone, testDelivery,
          preview: approvedPreview && (approvedPreview.count + " conversations · " + approvedPreview.start + " to " + approvedPreview.end
            + " · " + modelName(mode) + " (billable)"),
          runLabel: approvedPreview ? "Start Run · " + approvedPreview.count + " conversations" : "Run Dataset",
          recentRuns: controls,
        }),
        h(DashboardControls, {
          key: "monitor", childUserId, setChildUserId, startDay, setStartDay,
          timelineDays, setTimelineDays, loadingTimeline, loadTimeline,
          knownUsers: users.map((user) => user.id),
          userLabels: Object.fromEntries(users.map((user) => [user.id,
            (user.name ? user.name + " · " : "") + user.id])),
        }),
      ],
    });
  };
};
