EVAL_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Safe Mind Pipeline Eval</title>
  <script crossorigin src="https://unpkg.com/react@18/umd/react.production.min.js"></script>
  <script crossorigin src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js"></script>
  <style>
    :root {
      --bg: #eef2f5;
      --surface: #ffffff;
      --surface-soft: #f8fafb;
      --ink: #18212f;
      --muted: #667085;
      --line: #d8dee6;
      --accent: #16745f;
      --accent-strong: #0d5c4a;
      --warn: #a76000;
      --danger: #b4232a;
      --code: #111827;
      --shadow: 0 18px 45px rgba(24, 33, 47, 0.08);
    }
    * { box-sizing: border-box; }
    html, body, #root { min-height: 100%; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.45;
    }
    button, input, select, textarea { font: inherit; }
    button {
      border: 0;
      border-radius: 8px;
      background: var(--accent);
      color: #fff;
      min-height: 40px;
      padding: 0 14px;
      font-weight: 750;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      white-space: nowrap;
    }
    button:hover { background: var(--accent-strong); }
    button:disabled { opacity: 0.55; cursor: wait; }
    input, select, textarea {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fff;
      color: var(--ink);
      outline: none;
    }
    input, select { height: 38px; padding: 0 10px; }
    textarea {
      min-height: 176px;
      max-height: 38vh;
      resize: vertical;
      padding: 11px;
      direction: rtl;
      text-align: right;
    }
    input:focus, select:focus, textarea:focus {
      border-color: rgba(22, 116, 95, 0.8);
      box-shadow: 0 0 0 3px rgba(22, 116, 95, 0.12);
    }
    .app-shell {
      min-height: 100vh;
      display: grid;
      grid-template-rows: auto 1fr;
    }
    .topbar {
      background: rgba(255, 255, 255, 0.94);
      border-bottom: 1px solid var(--line);
      backdrop-filter: blur(14px);
      position: sticky;
      top: 0;
      z-index: 5;
    }
    .topbar-inner {
      max-width: 1680px;
      margin: 0 auto;
      padding: 14px 18px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 18px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
      min-width: 0;
    }
    .brand-mark {
      width: 36px;
      height: 36px;
      border-radius: 8px;
      background: #143d35;
      color: #d7f7e9;
      display: grid;
      place-items: center;
      font-weight: 850;
      flex: 0 0 auto;
    }
    h1, h2, h3, p { margin: 0; }
    h1 { font-size: 20px; letter-spacing: 0; }
    h2 { font-size: 15px; letter-spacing: 0; }
    h3 { font-size: 13px; letter-spacing: 0; }
    .subtle { color: var(--muted); font-size: 13px; }
    .layout {
      width: 100%;
      max-width: 1680px;
      margin: 0 auto;
      padding: 14px;
      display: grid;
      grid-template-columns: minmax(330px, 390px) minmax(0, 1fr);
      gap: 14px;
      min-height: calc(100vh - 65px);
    }
    .sidebar, .workspace {
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 8px;
      box-shadow: var(--shadow);
      min-width: 0;
    }
    .sidebar {
      align-self: start;
      position: sticky;
      top: 80px;
      max-height: calc(100vh - 94px);
      overflow: auto;
    }
    .sidebar-section {
      padding: 14px;
      display: grid;
      gap: 10px;
    }
    .sidebar-section + .sidebar-section { border-top: 1px solid var(--line); }
    .sidebar-section-run {
      background: linear-gradient(180deg, #f2fbf7 0%, #ffffff 38%);
      border-left: 4px solid var(--accent);
    }
    .sidebar-section-dashboard {
      background: linear-gradient(180deg, #f5f7ff 0%, #ffffff 42%);
      border-left: 4px solid #4f66b0;
    }
    .section-head {
      display: flex;
      align-items: start;
      justify-content: space-between;
      gap: 10px;
    }
    .field { display: grid; gap: 5px; }
    .field label, .label {
      color: #344054;
      font-size: 12px;
      font-weight: 760;
    }
    .grid-2 {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 90px;
      gap: 8px;
    }
    .dataset-meta-grid {
      display: grid;
      grid-template-columns: 92px minmax(0, 1fr);
      gap: 8px;
    }
    .dataset-textarea {
      min-height: 118px;
      max-height: 26vh;
      direction: ltr;
      text-align: left;
      font-family: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace;
      font-size: 12px;
      line-height: 1.4;
    }
    .prompt-card {
      position: relative;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #eef0f2;
      overflow: hidden;
    }
    .prompt-code {
      margin: 0;
      max-height: 210px;
      overflow: auto;
      padding: 38px 12px 12px;
      background: transparent;
      color: #111827;
      border-radius: 0;
      font-family: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace;
      font-size: 12px;
      line-height: 1.55;
      direction: ltr;
      text-align: left;
      white-space: pre-wrap;
      word-break: normal;
    }
    .prompt-copy-btn {
      position: absolute;
      top: 8px;
      right: 8px;
      min-height: 28px;
      border: 1px solid #c7ccd3;
      background: #fff;
      color: #344054;
      padding: 0 9px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 780;
      box-shadow: 0 1px 2px rgba(24, 33, 47, 0.08);
    }
    .prompt-copy-btn:hover {
      background: #f8fafb;
      color: #18212f;
    }
    .switch-list { display: grid; gap: 6px; }
    .switch {
      display: flex;
      align-items: center;
      gap: 9px;
      min-height: 34px;
      color: #344054;
      font-size: 13px;
      font-weight: 650;
    }
    .switch input {
      width: 18px;
      height: 18px;
      accent-color: var(--accent);
      flex: 0 0 auto;
    }
    .hint {
      border: 1px solid #b8dacd;
      background: #f1fbf7;
      color: #164b3b;
      border-radius: 8px;
      padding: 10px;
      font-size: 12px;
    }
    .hint strong { display: block; margin-bottom: 2px; color: #0e372d; }
    .hint-dashboard {
      border-color: #c5ccef;
      background: #f4f6ff;
      color: #344078;
    }
    .hint-dashboard strong { color: #27315f; }
    .error {
      margin: 0 14px 14px;
      border: 1px solid #efb4b8;
      background: #fff5f5;
      color: var(--danger);
      border-radius: 8px;
      padding: 10px;
      font-size: 12px;
      direction: ltr;
      white-space: pre-wrap;
    }
    .workspace {
      min-height: 0;
      overflow: hidden;
      display: grid;
      grid-template-rows: auto minmax(0, 1fr);
    }
    .workspace-head {
      padding: 14px;
      border-bottom: 1px solid var(--line);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      background: var(--surface-soft);
    }
    .workspace-actions {
      display: flex;
      align-items: center;
      justify-content: end;
      gap: 8px;
      flex-wrap: wrap;
    }
    .tabs {
      display: inline-grid;
      grid-auto-flow: column;
      gap: 3px;
      padding: 3px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fff;
    }
    .tab {
      border: 0;
      background: transparent;
      color: var(--muted);
      min-height: 32px;
      padding: 0 12px;
      border-radius: 6px;
      font-size: 13px;
    }
    .tab:hover { background: #eef2f5; color: var(--ink); }
    .tab-active, .tab-active:hover { background: var(--ink); color: #fff; }
    .tab-dashboard.tab-active, .tab-dashboard.tab-active:hover { background: #4f66b0; color: #fff; }
    .tab-run.tab-active, .tab-run.tab-active:hover { background: var(--accent); color: #fff; }
    .tab-dashboard:not(.tab-active) { color: #4f66b0; }
    .tab-run:not(.tab-active) { color: var(--accent); }
    .button-run { background: var(--accent); }
    .button-run:hover { background: var(--accent-strong); }
    .button-dashboard { background: #4f66b0; }
    .button-dashboard:hover { background: #3d508f; }
    .button-export {
      min-height: 32px;
      padding: 0 10px;
      border-radius: 6px;
      background: #217346;
      font-size: 12px;
    }
    .button-export:hover { background: #185c37; }
    .content {
      min-height: 0;
      overflow: auto;
      padding: 14px;
      display: grid;
      align-content: start;
      gap: 14px;
    }
    .loading-state {
      min-height: 420px;
      display: grid;
      place-items: center;
      border: 1px solid var(--line);
      border-radius: 8px;
      background:
        radial-gradient(circle at 50% 38%, rgba(22, 116, 95, 0.08), transparent 28%),
        #fbfcfd;
    }
    .loading-card {
      display: grid;
      justify-items: center;
      gap: 14px;
      color: #344054;
      text-align: center;
      padding: 26px;
      width: min(520px, 100%);
    }
    .signal-loader {
      position: relative;
      width: 112px;
      height: 112px;
    }
    .signal-loader-ring {
      position: absolute;
      inset: 0;
      border: 2px solid rgba(22, 116, 95, 0.14);
      border-top-color: var(--accent);
      border-radius: 999px;
      animation: spin 1.15s linear infinite;
    }
    .signal-loader-ring:nth-child(2) {
      inset: 16px;
      border-top-color: #4f66b0;
      animation-duration: 1.75s;
      animation-direction: reverse;
    }
    .signal-loader-dot {
      position: absolute;
      left: 50%;
      top: 50%;
      width: 14px;
      height: 14px;
      border-radius: 999px;
      background: var(--accent);
      transform: translate(-50%, -50%);
      animation: pulse 1.25s ease-in-out infinite;
    }
    .loading-title {
      font-size: 17px;
      font-weight: 820;
      color: var(--ink);
    }
    .loading-subtitle {
      color: var(--muted);
      font-size: 13px;
      max-width: 420px;
    }
    .progress-panel {
      width: min(440px, 100%);
      display: grid;
      gap: 8px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fff;
      padding: 12px;
      text-align: left;
    }
    .progress-meta {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      color: #344054;
      font-size: 12px;
      font-weight: 760;
    }
    .progress-count {
      color: var(--ink);
      font-size: 14px;
      font-weight: 840;
    }
    .progress-track {
      height: 10px;
      overflow: hidden;
      border-radius: 999px;
      background: #e9eef3;
    }
    .progress-fill {
      height: 100%;
      border-radius: inherit;
      background: linear-gradient(90deg, var(--accent), #4f66b0);
      transition: width 220ms ease;
    }
    .progress-stage {
      color: var(--muted);
      font-size: 12px;
      overflow-wrap: anywhere;
    }
    @keyframes spin {
      to { transform: rotate(360deg); }
    }
    @keyframes pulse {
      0%, 100% { box-shadow: 0 0 0 0 rgba(22, 116, 95, 0.28); }
      50% { box-shadow: 0 0 0 18px rgba(22, 116, 95, 0); }
    }
    .pill-row { display: flex; flex-wrap: wrap; gap: 7px; }
    .pill, .badge {
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      border-radius: 999px;
      border: 1px solid var(--line);
      background: #fff;
      color: #475467;
      padding: 2px 8px;
      font-size: 12px;
      font-weight: 720;
      white-space: nowrap;
    }
    .badge-ok { color: #16745f; border-color: #b8dacd; background: #f1fbf7; }
    .badge-warn { color: var(--warn); border-color: #efcf8f; background: #fff8e8; }
    .badge-alert { color: var(--danger); border-color: #efb4b8; background: #fff5f5; }
    .metric-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(120px, 1fr));
      gap: 10px;
    }
    .conversation-summary { container-type: inline-size; }
    .app-access-layout { grid-template-columns: 1fr; }
    .app-access-nav { align-self: center; flex: 0 0 auto; }
    .app-access-grid {
      display: grid;
      grid-template-columns: minmax(0, 2fr) minmax(0, 3fr);
      gap: 14px;
    }
    .app-access-panel { min-width: 0; margin: 0; }
    .app-access-form { display: flex; flex-wrap: wrap; align-items: end; gap: 10px; margin-top: 12px; }
    .app-access-form .field { flex: 1 1 200px; }
    .app-access-list { padding: 0; list-style: none; }
    .app-access-list li {
      display: flex; justify-content: space-between; align-items: center; gap: 12px;
      padding: 8px 0; border-top: 1px solid var(--line);
    }
    .app-access-remove { background: #fff; color: var(--danger); border: 1px solid var(--line); }
    .app-access-remove:hover { background: #fff5f5; }
    .metric-grid.conversation-summary-grid { grid-template-columns: repeat(6, minmax(0, 1fr)); }
    .conversation-summary-grid > .metric { grid-column: span 2; }
    .conversation-summary-grid > .metric:nth-last-child(-n+2) { grid-column: span 3; }
    @container (min-width: 700px) {
      .metric-grid.conversation-summary-grid { grid-template-columns: repeat(5, minmax(0, 1fr)); }
      .conversation-summary-grid > .metric { grid-column: auto; }
      .conversation-summary-grid > .metric:nth-last-child(-n+2) { grid-column: auto; }
    }
    .metric, .stage, .message-card, .empty {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fff;
    }
    .metric { padding: 11px; min-height: 74px; }
    .metric-label {
      color: var(--muted);
      font-size: 11px;
      font-weight: 780;
      margin-bottom: 5px;
    }
    .metric-value {
      font-size: 21px;
      font-weight: 820;
      word-break: break-word;
    }
    .metric-value .score-list { margin-top: 2px; }
    .score-list {
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
      align-items: center;
    }
    .score-chip {
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #f8fafb;
      padding: 2px 7px;
      color: #102033;
      font-size: 12px;
      font-weight: 760;
      white-space: nowrap;
    }
    .panel-block {
      display: grid;
      gap: 10px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface-soft);
      padding: 12px;
    }
    .timeline-wrap {
      border: 1px solid var(--line);
      border-radius: 8px;
      overflow: hidden;
      background: #fff;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
      table-layout: fixed;
    }
    th, td {
      padding: 8px 9px;
      border-bottom: 1px solid var(--line);
      text-align: left;
      white-space: normal;
    }
    th {
      position: sticky;
      top: 0;
      z-index: 1;
      background: #f8fafb;
      color: var(--muted);
      text-transform: uppercase;
      font-size: 11px;
      letter-spacing: 0;
    }
    tr:last-child td { border-bottom: 0; }
    tbody tr:not(.detail-row) {
      cursor: pointer;
      transition: background-color 120ms ease, box-shadow 120ms ease;
    }
    tbody tr:not(.detail-row):hover { box-shadow: inset 3px 0 0 var(--accent); }
    .row-selected { box-shadow: inset 3px 0 0 var(--accent); }
    .row-baseline { background: #edf6ff; }
    .row-deviation { background: #fff7ed; }
    .row-push { background: #fff0f1; }
    .eval-disclosure { margin-block: 8px; }
    .eval-disclosure summary, .eval-conversation summary { cursor: pointer; }
    .eval-conversation.score-history-row { display: block; }
    .eval-conversation summary {
      display: grid;
      grid-template-columns: auto minmax(0, 1fr) auto;
      align-items: center;
      gap: 5px 8px;
      list-style: none;
      direction: ltr;
    }
    .eval-conversation summary::-webkit-details-marker { display: none; }
    .eval-conversation summary::before { content: "▸"; grid-column: 1; grid-row: 1; }
    .eval-conversation[open] summary::before { content: "▾"; }
    .eval-conversation-identity, .eval-conversation-status {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }
    .eval-conversation-identity { grid-column: 2; grid-row: 1; }
    .eval-conversation-status { grid-column: 3; grid-row: 1; justify-self: end; justify-content: end; }
    .eval-conversation-scores { grid-column: 1 / -1; grid-row: 2; }
    .eval-conversation .score-history-text { direction: ltr; text-align: left; }
    .eval-wrap { overflow-wrap: anywhere; }
    .eval-timeline-scroll { overflow-x: auto; }
    .eval-conversation-timeline { min-width: 655px; }
    .eval-conversation-timeline .eval-day-status { width: 145px; text-align: right; }
    .detail-row { background: #fbfcfd; }
    .detail-cell {
      padding: 0;
      border-bottom: 1px solid var(--line);
    }
    .detail-panel {
      background: #fbfcfd;
      padding: 12px;
      display: grid;
      gap: 10px;
    }
    .detail-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }
    .detail-head h3 {
      margin: 0;
      font-size: 15px;
    }
    .detail-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
      align-items: start;
    }
    .detail-card {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fff;
      padding: 10px;
      min-width: 0;
    }
    .detail-card-wide { grid-column: 1 / -1; }
    .score-history {
      display: grid;
      gap: 7px;
      max-height: 186px;
      overflow: auto;
      padding-right: 2px;
    }
    .score-history-row {
      display: grid;
      grid-template-columns: 74px minmax(0, 1fr);
      gap: 8px;
      align-items: start;
      padding: 7px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fbfcfd;
    }
    .score-history-label {
      border: 1px solid #c7ccd3;
      border-radius: 6px;
      background: #fff;
      color: var(--muted);
      font-size: 11px;
      font-weight: 820;
      line-height: 1.3;
      min-height: 28px;
      padding: 0 8px;
      cursor: pointer;
    }
    .score-history-label:hover,
    .score-history-label-active {
      background: #eef2f5;
      color: var(--ink);
    }
    .score-history-text {
      grid-column: 1 / -1;
      border-top: 1px solid var(--line);
      margin-top: 2px;
      padding-top: 7px;
      color: #102033;
      font-size: 13px;
      line-height: 1.45;
      direction: rtl;
      text-align: right;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
    }
    .eval-deviation-metrics { margin-block-start: 8px; }
    .decision-summary {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 10px;
    }
    .decision-stat {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #f8fafb;
      padding: 8px;
      min-width: 0;
    }
    .decision-stat-label {
      color: var(--muted);
      font-size: 10px;
      font-weight: 780;
      text-transform: uppercase;
      letter-spacing: 0;
    }
    .decision-stat-value {
      color: var(--ink);
      font-size: 15px;
      font-weight: 840;
      margin-top: 2px;
      overflow-wrap: anywhere;
    }
    .change-list {
      display: grid;
      gap: 6px;
    }
    .change-row {
      display: grid;
      grid-template-columns: minmax(72px, 1fr) repeat(3, minmax(58px, auto));
      align-items: center;
      gap: 8px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fff;
      padding: 7px 8px;
    }
    .change-label {
      color: #102033;
      font-size: 12px;
      font-weight: 820;
    }
    .change-value {
      color: #344054;
      font-size: 12px;
      font-weight: 720;
      text-align: right;
      white-space: nowrap;
    }
    .change-delta {
      border-radius: 999px;
      padding: 2px 7px;
      font-weight: 840;
      text-align: center;
    }
    .change-up {
      color: var(--danger);
      background: #fff5f5;
      border: 1px solid #efb4b8;
    }
    .change-down {
      color: #16745f;
      background: #f1fbf7;
      border: 1px solid #b8dacd;
    }
    .change-flat {
      color: #475467;
      background: #f8fafb;
      border: 1px solid var(--line);
    }
    .reason-note {
      margin-top: 10px;
      border-top: 1px solid var(--line);
      padding-top: 9px;
      color: #475467;
      font-size: 12px;
      line-height: 1.45;
      max-height: 58px;
      overflow: auto;
      direction: rtl;
      text-align: right;
    }
    .detail-value {
      color: #102033;
      font-size: 13px;
      line-height: 1.45;
      overflow-wrap: anywhere;
    }
    .flow { display: grid; gap: 10px; }
    .stage-head {
      padding: 9px 11px;
      border-bottom: 1px solid var(--line);
      background: var(--surface-soft);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .stage-body {
      padding: 10px;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 10px;
    }
    .message-card { overflow: hidden; min-width: 0; }
    .message-card-head {
      padding: 8px 10px;
      border-bottom: 1px solid var(--line);
      background: #fbfcfd;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .message-card-body { padding: 10px; display: grid; gap: 9px; }
    .split { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .message-text {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #f8fafb;
      padding: 9px;
      direction: rtl;
      text-align: right;
      font-size: 13px;
    }
    .box-title {
      color: var(--muted);
      font-size: 11px;
      font-weight: 780;
      margin-bottom: 5px;
    }
    pre {
      margin: 0;
      overflow: auto;
      max-height: 270px;
      background: var(--code);
      color: #f3f7fb;
      border-radius: 8px;
      padding: 10px;
      font-family: "Cascadia Code", Consolas, monospace;
      font-size: 11px;
      line-height: 1.45;
      white-space: pre-wrap;
      word-break: break-word;
      direction: ltr;
      text-align: left;
    }
    .empty {
      padding: 28px;
      color: var(--muted);
      text-align: center;
      border-style: dashed;
    }
    @media (max-width: 1050px) {
      .layout { grid-template-columns: 1fr; }
      .sidebar { position: static; max-height: none; }
    }
    @media (max-width: 720px) {
      .topbar-inner, .workspace-head { align-items: stretch; flex-direction: column; }
      .app-access-nav { align-self: flex-end; }
      .app-access-grid { grid-template-columns: 1fr; }
      .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .detail-grid { grid-template-columns: 1fr; }
      .split, .grid-2, .dataset-meta-grid { grid-template-columns: 1fr; }
      .tabs { grid-auto-flow: row; }
    }
  </style>
</head>
<body>
  <div id="root"></div>
  <script src="/eval/assets/dashboard.js"></script>
  <script>
    const h = React.createElement;
    const { useState } = React;
    function EvalShell({ activeView, setActiveView, canExport, exportCurrentView, sidebar, error, content }) {
      const managingAccess = activeView === "access";
      return h("div", { className: "app-shell" },
        h("header", { className: "topbar" },
          h("div", { className: "topbar-inner" },
            h("div", { className: "brand" },
              h("div", { className: "brand-mark" }, "SM"),
              h("div", null,
                h("h1", null, "Safe Mind Pipeline Eval"),
                h("p", { className: "subtle" },
                  "Dataset simulation for historical monitoring, daily flags, and parent-alert decisions."
                )
              )
            ),
            h("div", { className: "tabs app-access-nav" },
              h(TabButton, { active: managingAccess, tone: "dashboard", onClick: () => setActiveView("access") }, "App Access")
            )
          )
        ),
        h("main", { className: managingAccess ? "layout app-access-layout" : "layout" },
          !managingAccess && h("aside", { className: "sidebar" }, sidebar,
            error ? h("div", { className: "error", role: "alert" }, error) : null
          ),
          h("section", { className: "workspace" },
            h("div", { className: "workspace-head" },
              h("div", null,
                h("h2", null, managingAccess ? "App Access"
                  : activeView === "dashboard" ? "Alert Dashboard" : "Dataset Run"),
                !managingAccess && h("p", { className: "subtle" },
                  "Fixed baseline, daily drift, gate decisions, and alert delivery status.")
              ),
              h("div", { className: "workspace-actions" },
                !managingAccess && h("button", { type: "button", className: "button-export", disabled: !canExport,
                  onClick: exportCurrentView }, "Export Excel"),
                h("div", { className: "tabs" },
                  h(TabButton, { active: activeView === "dashboard", tone: "dashboard", onClick: () => setActiveView("dashboard") }, "Dashboard"),
                  h(TabButton, { active: activeView === "summary", tone: "run", onClick: () => setActiveView("summary") }, "Run")
                )
              )
            ),
            h("div", { className: "content" }, content)
          )
        )
      );
    }

    function downloadExcelFile(filename, sections) {
      const html = [
        "<html xmlns:o=\\"urn:schemas-microsoft-com:office:office\\" xmlns:x=\\"urn:schemas-microsoft-com:office:excel\\" xmlns=\\"http://www.w3.org/TR/REC-html40\\">",
        "<head><meta charset=\\"utf-8\\"><style>table{border-collapse:collapse;margin-bottom:24px;}th,td{border:1px solid #b7c0ce;padding:6px 8px;mso-number-format:'\\\\@';white-space:normal;vertical-align:top;}th{background:#edf2f7;font-weight:700;}h2{font-family:Arial,sans-serif;font-size:16px;}</style></head>",
        "<body>",
        ...sections.flatMap((section) => [
          `<h2>${escapeHtml(section.title)}</h2>`,
          tableHtml(section.rows)
        ]),
        "</body></html>"
      ].join("");
      const blob = new Blob(["\\ufeff", html], { type: "application/vnd.ms-excel;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    }

    function tableHtml(rows) {
      return `<table>${rows.map((row, index) => {
        const tag = index === 0 ? "th" : "td";
        return `<tr>${row.map((cell) => `<${tag}>${excelCellHtml(cell)}</${tag}>`).join("")}</tr>`;
      }).join("")}</table>`;
    }

    function excelCellHtml(value) {
      return escapeHtml(value).replace(/\\r?\\n/g, "<br style=\\"mso-data-placement:same-cell;\\">");
    }

    function escapeHtml(value) {
      return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    }

    function DashboardControls(props) {
      return h("div", { className: "sidebar-section sidebar-section-dashboard" },
        h("div", { className: "section-head" },
          h("div", null,
            h("h2", null, "Alert Dashboard"),
            h("p", { className: "subtle" }, "Load the last 30 days for any stored child user.")
          )
        ),
        h("div", { className: "hint hint-dashboard" },
          h("strong", null, "How to monitor"),
          "Choose a user or paste a child user ID. Leave Timeline start empty to end the range on their latest conversation day."
        ),
        h(Field, { label: "Known users in local DB" },
          h("select", {
            id: "known-user",
            value: props.childUserId,
            onChange: (event) => {
              props.setChildUserId(event.target.value);
              props.setStartDay("");
            }
          },
            h("option", { value: "" }, "No user selected"),
            props.knownUsers.map((userId) => h("option", { key: userId, value: userId },
              props.userLabels?.[userId] || userId))
          )
        ),
        h(Field, { label: "Child user ID" },
          h("input", {
            id: "uid",
            type: "text",
            value: props.childUserId,
            placeholder: "Paste or select a user ID",
            onChange: (event) => props.setChildUserId(event.target.value)
          })
        ),
        h("div", { className: "grid-2" },
          h(Field, { label: "Timeline start" },
            h("input", {
              type: "date",
              value: props.startDay,
              onChange: (event) => props.setStartDay(event.target.value)
            })
          ),
          h(Field, { label: "Days" },
            h("input", {
              type: "number",
              min: "1",
              max: "90",
              value: props.timelineDays,
              onChange: (event) => props.setTimelineDays(Number(event.target.value))
            })
          )
        ),
        h("button", { type: "button", className: "button-dashboard", disabled: props.loadingTimeline, onClick: () => props.loadTimeline() },
          props.loadingTimeline ? "Loading..." : "Load Dashboard"
        )
      );
    }

    function PipelineControls(props) {
      const promptText = props.conversationPrompt;
      const [promptCopied, setPromptCopied] = useState(false);

      async function handleCopyPrompt() {
        await copyText(promptText);
        setPromptCopied(true);
        window.setTimeout(() => setPromptCopied(false), 1400);
      }

      return h("div", { className: "sidebar-section sidebar-section-run" },
        h("div", { className: "section-head" },
          h("div", null,
            h("h2", null, "Dataset Simulation"),
            h("p", { className: "subtle" }, "Score synthetic conversations and replay the historical timeline.")
          )
        ),
        h(Field, { label: "Wanted alert days" },
          h("input", {
            type: "text",
            value: props.alertDays,
            placeholder: "2026-01-17, 2026-01-24",
            onChange: (event) => props.setAlertDays(event.target.value)
          })
        ),
        h("div", { className: "hint" },
          h("strong", null, "Generate a dataset with AI"),
          "Select CSV or JSON before copying the prompt. Paste only the generated data into Historical dataset."
        ),
        h("div", { className: "field" },
          h("label", null, "Prompt to copy"),
          h("div", { className: "prompt-card" },
            h("button", {
              type: "button",
              className: "prompt-copy-btn",
              onClick: handleCopyPrompt
            }, promptCopied ? "Copied" : "Copy"),
            h("pre", { className: "prompt-code" }, promptText)
          )
        ),
        h("div", { className: "dataset-meta-grid" },
          h(Field, { label: "Format" },
            h("select", {
              value: props.datasetFormat,
              onChange: (event) => props.setDatasetFormat(event.target.value)
            },
              h("option", { value: "csv" }, "CSV"),
              h("option", { value: "json" }, "JSON")
            )
          ),
          h(Field, { label: "Processing" },
            h("select", { value: props.mode, onChange: (event) => props.setMode(event.target.value) },
              h("option", { value: "direct" }, "Luna direct"),
              h("option", { value: "batch" }, "OpenAI Batch")
            )
          )
        ),
        h("div", { className: "hint" },
          h("strong", null, "Dataset format"),
          "Use timestamp and transcript for each conversation. Use ISO 8601 UTC timestamps and non-empty transcripts of up to 10,000 characters."
        ),
        h(Field, { label: "Historical dataset" },
          h("textarea", {
            className: "dataset-textarea",
            value: props.datasetText,
            onChange: (event) => props.setDatasetText(event.target.value)
          })
        ),
        props.preview && h("p", { className: "subtle", role: "status" }, props.preview),
        h(Field, { label: "WhatsApp test number", inputId: "eval-test-phone" },
          h("input", {
            id: "eval-test-phone", type: "tel", dir: "ltr", placeholder: "+972…",
            value: props.testPhone, onChange: (event) => props.setTestPhone(event.target.value)
          })
        ),
        h("button", { type: "button", className: "button-run", disabled: props.loadingRun, onClick: props.runEval },
          props.loadingRun ? "Running..." : props.runLabel || "Run Dataset"
        ),
        props.testDelivery,
        props.recentRuns
      );
    }

    function LoadingState({ title, subtitle }) {
      return h("div", { className: "loading-state" },
        h("div", { className: "loading-card" },
          h("div", { className: "signal-loader", "aria-hidden": "true" },
            h("div", { className: "signal-loader-ring" }),
            h("div", { className: "signal-loader-ring" }),
            h("div", { className: "signal-loader-dot" })
          ),
          h("div", { className: "loading-title" }, title),
          h("div", { className: "loading-subtitle" }, subtitle)
        )
      );
    }

    async function copyText(value) {
      try {
        await navigator.clipboard.writeText(value);
      } catch (_) {
        return;
      }
    }

    function DetailCard({ title, children, wide = false }) {
      return h("div", { className: `detail-card${wide ? " detail-card-wide" : ""}` },
        h("div", { className: "box-title" }, title),
        children
      );
    }

    function Field({ label, inputId, children }) {
      return h("div", { className: "field" }, h("label", { htmlFor: inputId }, label), children);
    }

    function TabButton({ active, tone, onClick, children }) {
      return h("button", { type: "button", className: `tab tab-${tone || "default"}${active ? " tab-active" : ""}`, onClick }, children);
    }

    function Pill({ label }) {
      return h("span", { className: "pill" }, label);
    }

    function Badge({ tone, children }) {
      return h("span", { className: `badge${tone ? ` badge-${tone}` : ""}` }, children);
    }

    function Metric({ label, value }) {
      return h("div", { className: "metric" },
        h("div", { className: "metric-label" }, label),
        h("div", { className: "metric-value" }, value ?? "n/a")
      );
    }

    function ScoreList({ scores }) {
      if (!scores) return h("span", { className: "detail-value" }, "n/a");
      return h("div", { className: "score-list" },
        metricDefinitions()
          .filter((metric) => scores[metric.key] !== undefined && scores[metric.key] !== null)
          .map((metric) => h("span", { key: metric.key, className: "score-chip" }, `${metric.short}: ${Number(scores[metric.key]).toFixed(1)}`))
      );
    }

    function metricDefinitions() {
      return [
        { key: "positive_emotion", short: "pos", label: "Positive" },
        { key: "negative_emotion", short: "neg", label: "Negative" },
        { key: "loneliness", short: "lonely", label: "Loneliness" },
        { key: "anxiety_stress", short: "stress", label: "Stress" },
        { key: "hopelessness", short: "hope", label: "Hopelessness" },
        { key: "self_worth_low", short: "worth", label: "Low worth" },
        { key: "risk", short: "risk", label: "Risk" }
      ];
    }

    const EvalApp = window.createConversationEval({
      React, h, EvalShell, PipelineControls, DashboardControls, LoadingState, Badge, Pill, Metric,
      DetailCard, ScoreList, Field, downloadExcelFile, metricDefinitions
    });
    ReactDOM.createRoot(document.getElementById("root")).render(h(EvalApp));
  </script>
</body>
</html>
"""
