"use strict";

(() => {
  const h = React.createElement;
  const {useEffect, useRef, useState} = React;
  const scenario = window.safeMindScenario;
  const ADMIN = "/admin/api";
  const RUNS = ADMIN + "/eval/runs";
  const labels = {
    active: "פעיל", disconnected: "מנותק", new: "חדש", completed: "קיבלה ציון",
    failed: "נכשלה", skipped: "דולגה", queued: "בתור", pending: "ממתינה", submitting: "נשלחת",
    open: "פתוח", waiting: "ממתין", finalized: "הושלם", incomplete: "לא שלם",
    history_only: "היסטוריה בלבד", empty: "אין שיחות", sent: "התקבלה אצל הספק",
    sending: "בשליחה", review: "דורש בדיקה", ready: "ממתינה לשליחה",
  };
  const metrics = {
    positive_emotion: "רגש חיובי", negative_emotion: "רגש שלילי", loneliness: "בדידות",
    anxiety_stress: "חרדה ומתח", hopelessness: "חוסר תקווה", self_worth_low: "ערך עצמי נמוך", risk: "סיכון",
  };
  const dayStatusLabels = {normal: "תקין", flagged: "דגל", alert: "התרעה", baseline: "קו בסיס"};
  const numbers = new Intl.NumberFormat("he-IL", {maximumFractionDigits: 2});
  const percentages = new Intl.NumberFormat("he-IL", {style: "percent"});
  const dollars = new Intl.NumberFormat("en-US", {
    style: "currency", currency: "USD", minimumFractionDigits: 4, maximumFractionDigits: 8,
  });
  const dateTime = new Intl.DateTimeFormat("he-IL", {
    dateStyle: "short", timeStyle: "short", timeZone: "Asia/Jerusalem",
  });
  const today = () => new Date().toISOString().slice(0, 10);
  const value = (text) => h("bdi", {dir: "ltr"}, text);
  const number = (n) => n == null ? "לא זמין" : value(numbers.format(n));
  const usd = (amount) => amount == null ? "—" : value(dollars.format(amount));
  function usageCost(totals) {
    const missing = totals.missing_usage + totals.unpriced_attempts;
    if (totals.attempts <= missing) return usd(null);
    return h(React.Fragment, null, usd(totals.estimated_usd),
      (missing > 0 || totals.awaiting_usage > 0) && " · אומדן חלקי");
  }
  function normalizeTestPhone(input) {
    let phone = input.replace(/[\s().-]/g, "");
    if (/^0[2-9][0-9]{7,8}$/.test(phone)) phone = "+972" + phone.slice(1);
    else if (phone.startsWith("00")) phone = "+" + phone.slice(2);
    else if (phone.startsWith("972")) phone = "+" + phone;
    return /^\+[1-9][0-9]{7,14}$/.test(phone) ? phone : null;
  }
  const when = (n) => {
    if (!n) return "לא זמין";
    const timezone = /(?:Z|[+-]\d{2}:\d{2})$/i.test(n);
    return value(dateTime.format(new Date(timezone ? n : n + "Z")));
  };
  const section = (children, props = {}) => h("section", {...props, className: "panel stack " + (props.className || "")}, children);
  const badge = (status) => h("span", {className: "badge " + status}, labels[status] || status);
  const notice = (error) => error && h("p", {className: "inline-error", role: "alert"}, error);
  const empty = (message) => h("p", {className: "empty-message"}, message);
  const loading = () => h("p", {className: "skeleton", role: "status"}, "טוען נתונים…");
  const heading = (title, description, action) => h("header", {className: "bar"},
    h("div", {className: "stack tight"}, h("h1", null, title),
      description && h("p", {className: "muted"}, description)), action);
  const input = (title, props) => h("label", null, title, h("input", props));
  const select = (title, opts, props) => h("label", null, title,
    h("span", {className: "select-control"}, h("select", props,
      opts.map(([key, label]) => h("option", {key, value: key}, label)))));
  const set = (setter) => (event) => setter(event.target.value);
  const button = (title, handler, props = {}) => h("button", {type: "button", onClick: handler, ...props}, title);
  const iconPaths = {
    plus: "M12 5v14M5 12h14",
    edit: "m15 5 4 4M4 20l4-.8L20 7l-4-4L4.8 15Z",
    filter: "M4 6h16l-6 7v5l-4 2v-7Z",
    scores: "M4 4v16h16M8 16v-4m5 4V8m5 8v-6",
    chat: "M20 15a2 2 0 0 1-2 2H9l-5 4V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2Z M8 10h8m-8 3h5",
    wait: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM12 6v6l4 2",
    fail: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM9 9l6 6m0-6-6 6",
    menu: "M4 6h16M4 12h16M4 18h16",
    check: "m5 12 4 4L19 6",
    whatsapp: "M20.5 11.5a8.5 8.5 0 0 1-12.2 7.7L4 20l.9-4.1a8.5 8.5 0 1 1 15.6-4.4ZM8 8c.3-.6 1-.7 1.3 0l.8 1.5c.2.4-.4.8-.7 1.1.7 1.3 1.7 2.3 3 2.9.3-.3.7-1 1.1-.8l1.6.8c.6.3.5.9 0 1.4-1 1.1-3.4.1-5.2-1.7C8 11.5 7 9.1 8 8Z",
    search: "M21 21l-4.4-4.4M19 11a8 8 0 1 1-16 0 8 8 0 0 1 16 0Z",
    copy: "M8 8h11a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2V8Zm8-3V4a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1v11a1 1 0 0 0 1 1h1",
    link: "M10 13a4 4 0 0 0 6 .4l4-4a4 4 0 0 0-5.7-5.7l-2.3 2.3M14 11a4 4 0 0 0-6-.4l-4 4a4 4 0 0 0 5.7 5.7l2.3-2.3",
    exit: "M10 20H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h5m6 3 5 5-5 5m5-5H9",
    complete: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM8 12l2.5 2.5L16 9",
  };
  function Icon({name}) {
    return h("svg", {className: "line-icon", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
      strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true, focusable: "false"},
      h("path", {d: iconPaths[name]}));
  }
  function IconButton({name, label, onClick, variant = "secondary", buttonRef, ...props}) {
    return h("span", {className: "icon-action"},
      button(h(Icon, {name}), onClick,
        {className: "icon-button " + variant, "aria-label": label, ref: buttonRef, ...props}),
      h("span", {className: "icon-hint", "aria-hidden": true}, label));
  }
  const iconLabel = (name, label) => h("span", {className: "icon-label", title: label},
    h(Icon, {name}), h("span", {className: "visually-hidden"}, label));
  function CountIcons({counts, className}) {
    const visible = counts.filter(([count]) => count > 0);
    return visible.length > 0 && h("ul", {className: className + " line-list"},
      visible.map(([count, label, icon]) => h("li", {key: label, className: "count-icon " + icon, title: label},
        h(Icon, {name: icon}), number(count), h("span", {className: "visually-hidden"}, " " + label))));
  }
  const stats = (entries, className = "") => h("dl", {className: "stats " + className},
    entries.map(([label, detail, icon]) => h("div", {key: label},
      h("dt", null, icon ? iconLabel(icon, label) : label), h("dd", null, detail))));

  function Logo() {
    return h("span", {className: "brand-logo"},
      h("img", {src: "/admin/assets/safemind-logo.png", alt: "SafeMind", width: 2000, height: 2000}));
  }

  async function request(url, options = {}) {
    const {body, method = body === undefined ? "GET" : "POST", auth = true} = options;
    const response = await fetch(url, {
      method, cache: "no-store",
      ...(body === undefined ? {} : {headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 401 && auth) window.dispatchEvent(new Event("team-session-ended"));
      const detail = typeof data.detail === "string" ? data.detail : "הבקשה לא הושלמה. אפשר לנסות שוב.";
      throw Error(detail);
    }
    return data;
  }

  function useResource(path, interval) {
    const [state, setState] = useState({data: null, error: ""});
    const [refresh, setRefresh] = useState(0);
    useEffect(() => {
      if (!path) return;
      let active = true;
      let busy = false;
      async function load() {
        if (busy) return;
        busy = true;
        try {
          const data = await request(path);
          if (active) setState({data, path, error: ""});
        } catch (error) {
          if (active) setState(old => ({data: old.path === path ? old.data : null, path, error: error.message}));
        } finally { busy = false; }
      }
      load();
      const timer = interval && setInterval(() => { if (!document.hidden) load(); }, interval);
      return () => { active = false; if (timer) clearInterval(timer); };
    }, [path, interval, refresh]);
    return {...(state.path === path ? state : {data: null, error: ""}), reload: () => setRefresh(n => n + 1)};
  }

  function Link({href, children, ...props}) {
    return h("a", {
      href, ...props, onClick: (event) => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button !== 0) return;
        event.preventDefault();
        history.pushState(null, "", href);
        window.dispatchEvent(new Event("admin-navigation"));
        window.scrollTo(0, 0);
      },
    }, children);
  }

  function Copy({text, title = "העתקה", icon}) {
    const [status, setStatus] = useState("");
    async function copy() {
      try { await navigator.clipboard.writeText(text); setStatus("הועתק"); }
      catch { setStatus("ההעתקה לא הצליחה. אפשר לסמן ולהעתיק ידנית."); }
    }
    return h(React.Fragment, null, icon ? h(IconButton, {name: icon, label: title, onClick: copy})
      : button(title, copy, {className: "secondary"}), h("span", {role: "status", className: "muted"}, status));
  }

  function Login({onLogin}) {
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    async function submit(event) {
      event.preventDefault();
      setError("");
      setBusy(true);
      const form = new FormData(event.currentTarget);
      try {
        await request(ADMIN + "/session", {auth: false, body: {
          username: form.get("username"), password: form.get("password"),
        }});
        onLogin();
      } catch (err) { setError(err.message); }
      finally { setBusy(false); }
    }
    return h("div", {className: "login"}, h("form", {className: "panel stack", onSubmit: submit},
      h("div", {className: "login-brand"}, h(Logo)),
      h("h1", null, "כניסת צוות"),
      input("שם משתמש", {name: "username", dir: "ltr", autoComplete: "username", required: true, autoFocus: true}),
      input("סיסמה", {name: "password", type: "password", dir: "ltr", autoComplete: "current-password", required: true}),
      notice(error),
      h("button", {disabled: busy}, busy ? "מתחבר…" : "כניסה")));
  }

  function ParentDialog({parent, action, close, done}) {
    const dialog = useRef(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const remove = action === "remove";
    const purge = action === "purge";
    const [confirmation, setConfirmation] = useState("");
    const confirmed = !purge || normalizeTestPhone(confirmation) === parent.phone;
    const edit = action === "edit";
    useEffect(() => { dialog.current.showModal(); }, []);
    async function submit(event) {
      event.preventDefault();
      if (!confirmed || busy) return;
      const data = new FormData(event.currentTarget);
      setBusy(true);
      setError("");
      try {
        const url = ADMIN + "/parents" + (parent ? "/" + parent.id : "");
        if (purge) {
          const result = await request(url + "/purge", {body: {phone: confirmation}});
          done(result);
          return;
        }
        await request(url, remove ? {method: "DELETE"} : {
          method: edit ? "PATCH" : "POST",
          body: {name: data.get("name"), phone: edit ? parent.phone : data.get("phone")},
        });
        done();
      } catch (err) { setError(err.message); }
      finally { setBusy(false); }
    }
    const title = purge ? "מחיקת פרופיל לצמיתות" : remove ? "הסרת גישה" : edit ? "עדכון שם הורה" : "הוספת הורה";
    return h("dialog", {ref: dialog, className: "dialog panel", "aria-labelledby": "dialog-title",
      onCancel: (event) => { event.preventDefault(); if (!busy) close(); }},
      h("form", {className: "stack", onSubmit: submit},
        h("h2", {id: "dialog-title"}, title),
        purge ? h(React.Fragment, null,
          h("p", null, "הפרופיל של ", parent.name || "ההורה", " (", value(parent.phone),
            ") יימחק יחד עם כל המכשירים המשויכים אליו (", number(parent.devices.length),
            "), הציונים, ההתראות והיסטוריית השימוש. לא ניתן לבטל פעולה זו."),
          h("p", {className: "muted"}, "ניקוי קובצי עיבוד פתוחים אצל הספק עשוי להימשך לאחר המחיקה."),
          input("לאישור, הקלידו את מספר הטלפון של ההורה", {type: "tel", dir: "ltr", required: true,
            autoComplete: "off", maxLength: 40, value: confirmation, onChange: set(setConfirmation)}))
        : remove ? h("p", null, "הסרת ", value(parent.phone),
          " תבטל את הגישה של כל המכשירים למערכת. היסטוריית השימוש תישמר.") : h(React.Fragment, null,
          input("שם ההורה", {name: "name", defaultValue: parent?.name || "", required: true, maxLength: 120, autoFocus: true}),
          !edit && input("מספר טלפון", {name: "phone", type: "tel", dir: "ltr", placeholder: "+972…", required: true})),
        notice(error),
        h("div", {className: "actions dialog-actions"},
          button("ביטול", close, {disabled: busy, className: "secondary", autoFocus: remove || purge}),
          h("button", {disabled: busy || !confirmed, className: remove || purge ? "danger-solid" : ""},
            busy ? "שומר…" : purge ? "מחיקה לצמיתות" : remove ? "אישור הסרת גישה" : "שמירה"))));
  }

  function parentStats(parent) {
    return [
      ["פעילות אחרונה", when(parent.last_activity)], ["תאריך הרשמה", when(parent.registered_at)],
      ["שיחות שנקלטו", number(parent.conversations), "chat"],
      ["טוקנים", h(React.Fragment, null, number(parent.tokens), parent.usage_partial && " · כיסוי חלקי")],
      ["עלות משוערת", h(React.Fragment, null, usd(parent.estimated_usd),
        parent.estimated_usd != null && parent.cost_partial && " · אומדן חלקי")],
      ["התראות מגמה שהתקבלו אצל הספק", number(parent.alerts)],
    ];
  }

  function ParentRow({parent, openDialog}) {
    const choose = action => event => {
      event.currentTarget.closest("details").open = false;
      openDialog({action, parent});
    };
    const name = parent.name || "שם הורה חסר";
    const registration = parent.registered_at ? value(
      new Intl.DateTimeFormat("he-IL", {dateStyle: "short", timeZone: "Asia/Jerusalem"})
        .format(new Date(parent.registered_at))) : "—";
    return h("tr", {role: "row"},
      h("td", {className: "parent-identity", role: "cell"},
        h(Link, {href: "/admin/parents/" + parent.id}, name), h("small", null, value(parent.phone))),
      h("td", {className: "parent-status", role: "cell"}, badge(parent.status)),
      h("td", {className: "parent-activity", role: "cell"},
        h("small", {className: "activity-label"}, "פעילות אחרונה "),
        parent.last_activity ? when(parent.last_activity) : "—"),
      h("td", {className: "wide-cell", role: "cell"}, number(parent.conversations)),
      h("td", {className: "wide-cell parent-usage", role: "cell"},
        h("strong", null, parent.tokens == null ? "—" : number(parent.tokens)), h("small", {title: "עלות משוערת בדולרים"}, usd(parent.estimated_usd),
          parent.estimated_usd != null && parent.cost_partial && " · חלקי")),
      h("td", {className: "wide-cell", role: "cell"}, number(parent.alerts)),
      h("td", {className: "wide-cell", role: "cell"}, registration),
      h("td", {className: "parent-actions", role: "cell"},
        h("details", {className: "row-menu", name: "parent-actions", onKeyDown: (event) => {
          if (event.key !== "Escape" || !event.currentTarget.open) return;
          event.currentTarget.open = false;
          event.currentTarget.querySelector("summary").focus();
        }},
          h("summary", {"aria-label": "פעולות עבור " + name}, h("span", {"aria-hidden": true}, "···")),
          h("div", {className: "row-menu-options"},
            button("הסרת גישה", choose("remove"), {className: "plain"}),
            button("מחיקת פרופיל לצמיתות", choose("purge"), {className: "plain danger"})))),
      h("td", {className: "mobile-details", role: "cell"},
        h("details", {className: "disclosure"}, h("summary", null, "נתוני שימוש והרשמה"),
          stats(parentStats(parent).slice(1)))));
  }

  function Dashboard() {
    const parents = useResource(ADMIN + "/parents", 30000);
    const [filter, setFilter] = useState("");
    const [status, setStatus] = useState("");
    const [dialog, setDialog] = useState(null);
    const [deleted, setDeleted] = useState(null);
    const rows = parents.data?.parents || [];
    const search = filter.trim().toLowerCase();
    const matches = rows.filter(row => (!status || row.status === status) && (!search ||
      (row.name || "").toLowerCase().includes(search) || (/[0-9]/.test(search) &&
        (row.phone.replace(/\D/g, "").includes(search.replace(/\D/g, "")) ||
          row.phone.replace(/^\+972/, "0").includes(search.replace(/\D/g, ""))))));
    return h("div", {className: "stack dashboard"},
      heading("דשבורד"),
      deleted && h("p", {role: "status"}, "הפרופיל נמחק.",
        deleted.pending_cleanup > 0 && " ניקוי הקבצים אצל הספק ממשיך ברקע."),
      h("section", {className: "stack", "aria-label": "הורים מורשים"},
        h("div", {className: "parent-filters"},
          h("div", {className: "parent-search"}, h(Icon, {name: "search"}),
            h("input", {type: "search", "aria-label": "חיפוש הורה", placeholder: "שם או מספר טלפון",
              value: filter, onChange: set(setFilter)})),
          select(null, [["", "כל הסטטוסים"], ["active", "פעיל"], ["disconnected", "מנותק"], ["new", "חדש"]],
            {"aria-label": "סטטוס", value: status, onChange: set(setStatus)}),
          h(IconButton, {name: "plus", label: "הוספת הורה", onClick: () => setDialog({action: "add"}), variant: ""})),
        parents.data?.enforcement_enabled === false &&
          h("p", {className: "muted", role: "status"}, "אכיפת רשימת המורשים כבויה בסביבה זו."),
        notice(parents.error),
        parents.data ? (matches.length ? h("table", {className: "parent-table", role: "table", "aria-label": "הורים מורשים"},
          h("thead", {role: "rowgroup"}, h("tr", {role: "row"},
            ["הורה", "סטטוס", "פעילות אחרונה", "שיחות", "שימוש", "התראות", "הרשמה", "פעולות"]
              .map(label => h("th", {role: "columnheader", scope: "col", key: label}, label)))),
          h("tbody", {role: "rowgroup"}, matches.map(parent => h(ParentRow, {
            key: parent.id, parent, openDialog: setDialog,
          }))))
          : empty(rows.length ? "אין הורים שמתאימים לחיפוש." : "עוד אין הורים מורשים. הוסיפו הורה כדי לאפשר הרשמה."))
          : !parents.error && loading()),
      dialog && h(ParentDialog, {...dialog, close: () => setDialog(null),
        done: result => { setDeleted(result || null); setDialog(null); parents.reload(); }}));
  }

  function scoreHeader(prefix = [], cost = false) {
    return h("thead", null, h("tr", null, [...prefix, ...Object.values(metrics)].map(label =>
      h("th", {key: label, scope: "col"}, label)),
    cost && h("th", {scope: "col", className: "conversation-cost", title: "עלות משוערת בדולרים"},
      h("span", {"aria-hidden": true}, "$"), h("span", {className: "visually-hidden"}, "עלות משוערת בדולרים"))));
  }

  function scoreCells(scores, baseline, deviations) {
    return Object.keys(metrics).map(key => {
      const score = scores?.[key];
      const reference = baseline?.[key];
      const delta = score != null && reference != null ? score - reference : null;
      const significant = Object.hasOwn(deviations || {}, key);
      return h("td", {key}, h("strong", null, score == null ? "—" : number(score)),
        delta != null && Math.abs(delta) >= 0.005 && h("small", {
          className: significant ? "score-deviation" : undefined,
        }, value((delta > 0 ? "+" : "") + numbers.format(delta))));
    });
  }

  function ScoreRow({scores, baseline, deviations, label}) {
    return h("table", {className: "score-matrix", "aria-label": label},
      scoreHeader(), h("tbody", null, h("tr", null, scoreCells(scores, baseline, deviations))));
  }

  function ConversationProcessing({event}) {
    return h(React.Fragment, null,
      event.reason && h("p", {className: "muted", dir: "auto"}, event.reason),
      (event.attempts || []).map(attempt => h("p", {className: "muted", key: attempt.attempt},
        "ניסיון ", number(attempt.attempt), " · טוקני קלט ", number(attempt.input_tokens),
        " · פלט ", number(attempt.output_tokens),
        attempt.failure_code && h(React.Fragment, null, " · כשל ",
          value(attempt.failure_stage + " / " + attempt.failure_code),
          attempt.http_status != null && " · HTTP " + attempt.http_status),
        attempt.estimated_usd != null && h(React.Fragment, null, " · עלות משוערת ", usd(attempt.estimated_usd)))));
  }

  function ConversationScoreRows({events}) {
    const [open, setOpen] = useState(null);
    const id = React.useId();
    return h(React.Fragment, null,
      h("p", {className: "conversation-scroll-hint muted"}, "גללו לרוחב לצפייה בכל המדדים."),
      h("div", {className: "conversation-table-scroll", tabIndex: 0, role: "region", "aria-label": "פירוט ציוני שיחות"},
        h("table", {className: "score-matrix conversation-score-table", "aria-label": "ציונים לכל שיחה"},
          scoreHeader(["שיחה", "סטטוס"], true),
          h("tbody", null, events.map(event => {
            const attempts = event.attempts || [];
            const priced = attempts.filter(attempt => attempt.estimated_usd != null);
            const total = priced.length ? priced.reduce((sum, attempt) => sum + attempt.estimated_usd, 0) : null;
            const partial = priced.length > 0 && priced.length < attempts.length;
            const selected = open === event.event_id;
            const detailId = id + "-" + event.event_id;
            const amount = h(React.Fragment, null, usd(total), partial && h("small", null, "חלקי"));
            return h(React.Fragment, {key: event.event_id},
              h("tr", null, h("th", {scope: "row"}, when(event.occurred_at)),
                h("td", null, badge(event.status)), scoreCells(event.scores),
                h("td", {className: "conversation-cost"}, (event.reason || attempts.length)
                  ? button(amount, () => setOpen(selected ? null : event.event_id), {
                      className: "cost-toggle", "aria-expanded": selected, "aria-controls": selected ? detailId : undefined,
                      "aria-label": "פירוט שימוש · " + (total == null ? "אין אומדן" : dollars.format(total)) + (partial ? " · אומדן חלקי" : ""),
                      onKeyDown: (event) => { if (selected && event.key === "Escape") setOpen(null); },
                    }) : amount)),
              selected && h("tr", {className: "conversation-processing", id: detailId},
                h("td", {colSpan: 3 + Object.keys(metrics).length}, h(ConversationProcessing, {event}))));
          })))));
  }

  function DayConversations({conversations, path}) {
    const results = useResource(path);
    const [pages, setPages] = useState([]);
    const [next, setNext] = useState(undefined);
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    async function more() {
      setBusy(true);
      setError("");
      try {
        const data = await request(path + "&cursor=" + encodeURIComponent(next ?? results.data.next_cursor));
        setPages(old => [...old, ...data.conversations]);
        setNext(data.next_cursor);
      } catch (err) { setError(err.message); }
      finally { setBusy(false); }
    }
    const events = conversations || [...(results.data?.conversations || []), ...pages];
    return h(React.Fragment, null,
        notice(results.error || error), path && !results.data && !results.error && loading(),
        events.length > 0 && h(ConversationScoreRows, {events}),
        (next === undefined ? results.data?.next_cursor : next) &&
          button("הצגת שיחות נוספות", more, {className: "secondary", disabled: busy}));
  }

  function dayStatus(day, deviations) {
    if (day.status === "incomplete" && day.coverage) return "low_coverage";
    if (day.status !== "finalized") return day.status;
    if (day.decision?.should_send_push) return "alert";
    if (deviations > 0) return "flagged";
    if (day.is_baseline_day) return "baseline";
    if (day.decision?.reason === "insufficient_baseline" || !day.baseline) return "finalized";
    return day.decision ? "normal" : "finalized";
  }

  function dayChange(deltas) {
    const up = deltas.filter(delta => delta > 0).length;
    const down = deltas.filter(delta => delta < 0).length;
    if (!up && !down) return h(React.Fragment, null,
      h("span", {"aria-hidden": true}, "—"), h("span", {className: "visually-hidden"}, "ללא חריגות"));
    return [
      [up, "↑", "עלייה", "up"], [down, "↓", "ירידה", "down"],
    ].filter(([count]) => count > 0).map(([count, arrow, label, direction]) =>
      h("span", {className: "day-direction " + direction, key: direction, title: label + ": " + count},
        h("bdi", {dir: "ltr", "aria-hidden": true}, arrow + count),
        h("span", {className: "visually-hidden"}, count + (count === 1 ? " מדד ב" : " מדדים ב") + label)));
  }

  function dayCost(usage) {
    if (!usage || usage.attempts <= usage.missing_usage + usage.unpriced_attempts) return usd(null);
    return h(React.Fragment, null, usd(usage.estimated_usd),
      (usage.missing_usage > 0 || usage.unpriced_attempts > 0 || usage.awaiting_usage > 0)
        && h("small", {title: "אומדן חלקי"}, "חלקי"));
  }

  function DayScores({day}) {
    const scores = day.finalized_scores || day.scores;
    const saved = Boolean(day.finalized_scores || day.coverage);
    const missing = day.coverage?.missing || day.incomplete_reasons || {};
    const reasons = {
      processing_failed: "עיבוד נכשל", daily_conversation_limit: "דולג בגלל המכסה",
      missing_at_deadline: "טרם התקבל ציון במועד הסגירה",
    };
    return h(React.Fragment, null,
      Object.keys(missing).length > 0 && h("p", {className: "muted"},
        Object.entries(missing).map(([code, count]) => numbers.format(count) + " " + (reasons[code] || code)).join(" · ")),
      !scores && h("p", {className: "muted"}, "אין ציונים ליום הזה."),
      scores && !saved && h("h4", null, "ממוצע זמני"),
      scores && h(ScoreRow, {scores, label: saved ? "ציונים יומיים שמורים" : "ציונים יומיים זמניים",
        baseline: day.finalized_scores && !day.is_baseline_day ? day.baseline : null, deviations: day.deviations}));
  }

  function DayRows({days, dayConversations}) {
    const [open, setOpen] = useState(null);
    const id = React.useId();
    return h("section", {className: "parent-days", "aria-label": "יומן ימים"},
      h("div", {className: "day-grid day-grid-header", "aria-hidden": true},
        h("span", null, "יום"), h("span", null, "שיחות"),
        h("span", null, "חריגות"), h("span", null, "סטטוס"),
        h("span", {className: "day-cost", title: "עלות יומית משוערת בדולרים"}, "$")),
      h("ul", {className: "line-list"}, [...days].reverse().map(day => {
        const expandable = day.conversations > 0;
        const active = expandable && open?.day === day.day ? open.view : null;
        const deltas = Object.values(day.deviations || {});
        const status = dayStatus(day, deltas.length);
        const panelId = id + "-" + day.day;
        const date = day.day.split("-").reverse().join(".");
        return h("li", {key: day.day},
          h("div", {className: "day-grid parent-day-row" + (active ? " expanded" : ""), "data-day": day.day},
            h("strong", null, value(date)),
            h("span", {className: "day-quantity"}, number(day.conversations),
              h("span", {className: "visually-hidden"}, " שיחות"),
              day.coverage && h("small", {title: "כיסוי ציונים בסגירה"}, " · ",
                value(percentages.format(day.coverage.scored / day.coverage.eligible)))),
            h("span", {className: "day-change"}, expandable && dayChange(deltas)),
            h("span", null, expandable && h("span", {className: "day-status " + status},
              status === "low_coverage" ? "כיסוי נמוך" : dayStatusLabels[status] || labels[status] || status)),
            h("span", {className: "day-cost"}, expandable && h(React.Fragment, null,
              h("span", {className: "visually-hidden"}, "עלות יומית משוערת: "), dayCost(day.usage))),
            expandable && h("div", {className: "day-view-switch", role: "group", "aria-label": "תצוגת יום " + date},
              [["scores", "ציונים", "scores"], ["conversations", "שיחות", "chat"]].map(([view, label, icon]) =>
                h(IconButton, {key: view, name: icon, label, variant: "plain", "aria-expanded": active === view,
                  "aria-controls": active ? panelId : undefined,
                  onClick: () => setOpen(active === view ? null : {day: day.day, view}),
                  onKeyDown: (event) => { if (active && event.key === "Escape") setOpen(null); }})))),
          active && h("section", {className: "parent-day-panel stack tight", id: panelId, "aria-label": "פרטי יום " + date},
            active === "scores" ? h(DayScores, {day}) : h(DayConversations, dayConversations(day))));
      })));
  }

  function ParentOverview({profile}) {
    return h("section", {className: "panel profile-overview", "aria-label": "סקירת הורה"},
      stats(parentStats(profile), "overview-grid"));
  }

  function BaselineScores({baseline, label}) {
    const ready = Boolean(baseline.scores);
    return h("section", {className: "parent-baseline", "aria-label": label},
      h("div", {className: "parent-baseline-heading"},
        h("h3", null, ready ? "ציוני קו הבסיס" : "קו הבסיס עדיין בבנייה"),
        h("span", {className: "muted"}, value(baseline.complete_days + "/" + baseline.required_days), " ימי בייסליין")),
      ready && h(ScoreRow, {scores: baseline.scores, label: "ציוני קו הבסיס"}));
  }

  function ParentProfile({id}) {
    const base = ADMIN + "/parents/" + id;
    const parent = useResource(base);
    const [device, setDevice] = useState("");
    const [start, setStart] = useState(() => scenario.offset(today(), -29));
    const [end, setEnd] = useState(today);
    const [range, setRange] = useState({start, end});
    const [editing, setEditing] = useState(false);
    const current = parent.data?.devices.find(item => item.id === device) || parent.data?.devices[0];
    const params = current && new URLSearchParams({device: current.id, ...range}).toString();
    const timeline = useResource(params && base + "/timeline?" + params);
    if (!parent.data) return notice(parent.error) || loading();
    const profile = parent.data;
    return h("div", {className: "stack parent-profile"},
      h("nav", {className: "profile-back", "aria-label": "מיקום"},
        h(Link, {href: "/admin"}, "דשבורד"), h("span", {"aria-hidden": true}, " / "),
        h("span", {"aria-current": "page"}, "פרטי הורה")),
      h("header", {className: "profile-header"},
        h("div", {className: "profile-identity"}, h("h1", null, profile.name || "שם הורה חסר"),
          h("div", {className: "actions"}, badge(profile.status), h("p", {className: "muted"}, value(profile.phone)))),
        h(IconButton, {name: "edit", label: "עדכון שם", onClick: () => setEditing(true)})),
      h(ParentOverview, {profile}),
      section(h(React.Fragment, null, h("h2", null, "מכשירים ושיחות"),
        current ? h("div", {className: "profile-toolbar"},
          h("form", {className: "profile-controls", onSubmit: (event) => {
            event.preventDefault(); setRange({start, end});
          }},
          select("מכשיר", profile.devices.map((item, i) => [item.id, "מכשיר " + (i + 1) + " · " + (item.active ? "פעיל" : "מנותק")]),
            {value: current.id, onChange: set(setDevice)}),
          input("מתאריך", {type: "date", value: start, onInput: set(setStart), required: true}),
          input("עד תאריך", {type: "date", value: end, onInput: set(setEnd), required: true}),
          h(IconButton, {name: "filter", label: "הצגת טווח", type: "submit"})),
          timeline.data && h("div", {className: "profile-range"},
            h("h3", null, "בטווח הנבחר"),
            stats([["טוקני קלט", number(timeline.data.totals.input_tokens)],
              ["טוקני פלט", number(timeline.data.totals.output_tokens)],
              ["עלות משוערת", usageCost(timeline.data.totals)]], "range-metrics")))
          : empty("עדיין אין מכשירים רשומים."),
        current && h("p", {className: "muted"}, "פעילות אחרונה במכשיר ", when(current.last_activity),
          " · ", number(current.conversations), " שיחות"),
        notice(timeline.error), current && !timeline.data && !timeline.error && loading(),
        timeline.data && h(React.Fragment, null,
          timeline.data.baseline && h(BaselineScores, {baseline: timeline.data.baseline, label: "קו הבסיס של המכשיר"}),
          h(DayRows, {key: params, days: timeline.data.days, dayConversations: day => ({
            path: day.conversations
            ? base + "/day?" + new URLSearchParams({device: current.id, day: day.day}) : null,
          })}))), {className: "profile-activity"}),
      editing && h(ParentDialog, {action: "edit", parent: profile, close: () => setEditing(false),
        done: () => { setEditing(false); parent.reload(); }}));
  }

  function RunsList({runs, error, loading: busy}) {
    const active = runs.filter(run => run.finished < run.count || run.delivery_pending);
    const other = runs.filter(run => !active.includes(run));
    const visible = [...active, ...other];
    return section(h(React.Fragment, null,
      h("h2", null, "הרצות שמורות"),
      notice(error), busy && loading(),
      !visible.length && !busy && !error && empty("עוד אין הרצות שמורות."),
      h("ul", {className: "line-list"}, visible.map(run => h("li", {className: "row", key: run.id},
        h(Link, {href: "/eval#simulation=" + run.id}, run.mode === "batch" ? "Batch" : "Luna ישיר", " · ", when(run.created_at)),
        h("span", {className: "muted"}, number(run.finished), " מתוך ", number(run.count),
          run.finished < run.count ? " · בעיבוד" : run.delivery_pending ? " · מסירה ממתינה" : " · הושלם"))))));
  }

  function RunResult({run}) {
    const expected = run.expected_alert_days || [];
    const actual = run.days.filter(day => day.decision?.should_send_push).map(day => day.day);
    const {finished, totals: usage} = run;
    const failed = run.conversations.filter(item => item.status === "failed").length;
    const complete = finished === run.count;
    const matches = expected.every(day => actual.includes(day)) && actual.every(day => expected.includes(day));
    const comparison = complete ? (matches ? " match" : " mismatch") : "";
    const alertValue = (text) => h("span", {className: "run-alert-value" + comparison}, text);
    const alertEntries = [
      ["ימי התראה צפויים", alertValue(expected.length ? value(expected.join(", ")) : "אין")],
      ["החלטות המנוע", alertValue(complete ? (actual.length ? value(actual.join(", ")) : "אין") : "ממתין לסיום הציונים")],
    ];
    const percentage = Math.floor(100 * finished / run.count);
    const lastDay = run.days.at(-1);
    const hasTokens = usage.attempts > usage.missing_usage;
    const counts = [
      [run.count, "שיחות", "chat"],
      [run.count - finished, "ממתינות", "wait"],
      [failed, "נכשלו", "fail"],
    ];
    const eventsByDay = new Map();
    for (const event of run.conversations) {
      const key = event.occurred_at.slice(0, 10);
      if (!eventsByDay.has(key)) eventsByDay.set(key, []);
      eventsByDay.get(key).push(event);
    }
    return h(React.Fragment, null,
      section(h(React.Fragment, null, h("h2", null, "ממצאי ההרצה"),
        stats([
          ["התקדמות", h(React.Fragment, null,
            h("div", {className: "run-progress"},
              complete ? h("span", {className: "run-complete"}, h(Icon, {name: "complete"}),
                h("span", {className: "visually-hidden"}, "הושלם")) : h("span", {className: "muted"}, "בעיבוד"),
              !complete && h("progress", {className: "progress", value: percentage, max: 100, "aria-label": "התקדמות ההרצה"}),
              h("strong", {role: "status"}, value(percentage + "%"))),
            h(CountIcons, {counts, className: "run-summary-items"}))],
          ...alertEntries,
          ["טוקני קלט", hasTokens ? number(usage.input_tokens) : "—"],
          ["טוקני פלט", hasTokens ? number(usage.output_tokens) : "—"],
          ["עלות משוערת", usageCost(usage)],
        ], "overview-grid"),
        complete && h("span", {className: "visually-hidden"},
          matches ? "התאריכים תואמים" : "יש פער בין התאריכים הצפויים להחלטות המנוע"),
        run.auto_delivery && stats([
          ["WhatsApp", run.delivery_pending ? "המסירה ממתינה" : "בדיקת המסירה הסתיימה"],
          ...(run.delivery_target ? [["יעד הבדיקה", value(run.delivery_target)]] : []),
        ], "overview-values run-delivery")), {className: "run-summary"}),
      lastDay && h(BaselineScores, {label: "קו הבסיס של ההרצה", baseline: {
        scores: lastDay.baseline, complete_days: lastDay.baseline_progress, required_days: lastDay.baseline_goal,
      }}),
      h(DayRows, {days: run.days, dayConversations: day => ({conversations: eventsByDay.get(day.day) || []})}));
  }

  const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;
  function linkedRun() {
    const id = new URLSearchParams(location.hash.slice(1)).get("simulation");
    return id && UUID.test(id) ? id : "";
  }

  function Eval({route}) {
    const [start, setStart] = useState(() => scenario.offset(today(), -17));
    const [expected, setExpected] = useState(() => [scenario.offset(start, 14)]);
    const [day, setDay] = useState("");
    const [kind, setKind] = useState("guided");
    const [data, setData] = useState("");
    const [mode, setMode] = useState("batch");
    const [phone, setPhone] = useState("");
    const [confirmed, setConfirmed] = useState(false);
    const [runId, setRunId] = useState(linkedRun);
    const [openId, setOpenId] = useState("");
    const [review, setReview] = useState(null);
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const active = useRef(runId);
    const recent = useResource(RUNS, 15000);
    const report = useResource(runId ? RUNS + "/" + runId : null, 8000);
    const run = report.data;
    useEffect(() => {
      if (!route.startsWith("/eval")) return;
      const id = linkedRun();
      if (!id) return;
      active.current = id;
      setRunId(id);
    }, [route]);
    let prompt = "", scenarioError = "";
    if (kind === "guided") {
      try { prompt = scenario.prompt(start, expected); }
      catch (err) { scenarioError = err.message; }
    }
    const payload = {format: "json", dataset: data, expected_alert_days: expected,
      scenario_start: kind === "guided" ? start : null};
    function open(id) {
      active.current = id;
      setRunId(id);
      history.pushState(null, "", "/eval#simulation=" + id);
      window.dispatchEvent(new Event("admin-navigation"));
      window.scrollTo(0, 0);
    }
    async function continueRun(id, input, currentMode) {
      let result;
      do {
        result = await request(RUNS + "/" + id + "/continue", {body: input});
        report.reload();
      } while (currentMode === "direct" && result.processed && active.current === id);
    }
    async function preview(event) {
      event.preventDefault();
      setError("");
      setReview(null);
      setBusy(true);
      try { setReview(await request(RUNS + "/preview", {body: payload})); }
      catch (err) { setError(err.message); }
      finally { setBusy(false); }
    }
    async function startRun() {
      setError("");
      setBusy(true);
      try {
        const result = await request(RUNS, {body: {
          ...payload, mode, prepare_only: true, delivery_phone: confirmed ? deliveryPhone : null,
          delivery_confirmed: confirmed,
        }});
        open(result.id);
        setPhone("");
        setConfirmed(false);
        setReview(null);
        recent.reload();
        await continueRun(result.id, payload, mode);
      } catch (err) { setError(err.message); }
      finally { setBusy(false); recent.reload(); }
    }
    async function resume() {
      if (!data.trim()) { setError("הדביקו את ה־Dataset המקורי כדי להמשיך."); return; }
      setError("");
      setBusy(true);
      try { await continueRun(run.id, {format: "json", dataset: data}, run.mode); }
      catch (err) { setError(err.message); }
      finally { setBusy(false); }
    }
    const needsSubmission = run && run.queued > 0;
    const available = recent.data?.auto_delivery_available;
    const deliveryPhone = normalizeTestPhone(phone);
    const consentLabel = "אישור שליחה אוטומטית ב־WhatsApp למספר הזה בהרצה הנוכחית";
    const consentHint = confirmed ? "שליחת בדיקה מאושרת להרצה זו"
      : !available ? "מסירת בדיקה אוטומטית אינה זמינה בסביבה זו."
        : !deliveryPhone ? "הזינו מספר טלפון תקין, למשל 050-1234567."
          : "סמנו את אייקון WhatsApp כדי לאשר שליחה בהרצה זו.";
    const canAddDay = Boolean(day) && !expected.includes(day) && expected.length < 18;
    function clearPreview(setter) {
      return (val) => { setter(val); setReview(null); };
    }
    const showingRun = route.startsWith("/eval#simulation=") && Boolean(linkedRun());
    const showingHistory = route === "/eval#history";
    const tabs = h("div", {className: "eval-toolbar"},
      h("nav", {className: "eval-tabs", "aria-label": "תצוגות Eval"},
        h(Link, {href: "/eval", "aria-current": !showingRun && !showingHistory ? "page" : undefined}, "הרצה חדשה"),
        h(Link, {href: "/eval#history", "aria-current": showingHistory ? "page" : undefined}, "היסטוריית הרצות"),
        showingRun && h(Link, {href: route, "aria-current": "page"}, "תוצאות")),
      showingRun && runId && h("div", {className: "actions run-copy"},
        h(Copy, {text: runId, title: "העתקת מזהה", icon: "copy"}),
        h(Copy, {text: location.origin + "/eval#simulation=" + runId, title: "העתקת קישור", icon: "link"})));
    const historyView = h("div", {className: "stack"},
      h("form", {className: "inline-fields run-search", onSubmit: (event) => {
        event.preventDefault();
        const id = openId.trim();
        if (!UUID.test(id)) { setError("יש להזין מזהה הרצה תקין."); return; }
        setError(""); open(id);
      }}, input("פתיחה לפי Run ID", {value: openId, onChange: set(setOpenId), dir: "ltr", required: true}),
      h(IconButton, {name: "search", label: "פתיחת הרצה", type: "submit"})),
      h(RunsList, {runs: recent.data?.runs || [], error: recent.error, loading: !recent.data && !recent.error}));
    const resultView = h("div", {className: "stack tight"},
      needsSubmission && !busy && section(h(React.Fragment, null,
          h("label", null, "Dataset להמשך", h("textarea", {dir: "ltr", className: "code resume-code",
            value: data, onChange: set(clearPreview(setData)), spellCheck: false})),
          h("div", null, button(run.mode === "batch" ? "הגשת Dataset לספק" : "המשך הרצה",
            resume, {className: "secondary"}))), {className: "run-resume"}),
      !run && !report.error && loading(),
      run && h(RunResult, {run, key: run.id}));
    const newRunView = h("form", {className: "stack eval-form", onSubmit: preview},
      h("div", {className: "eval-settings"},
          select("תרחיש", [["guided", "18 ימים · 54 שיחות"], ["free", "Dataset חופשי"]],
            {value: kind, onChange: (event) => {
              const guided = event.target.value === "guided";
              setExpected(guided && start ? [scenario.offset(start, 14)] : []);
              clearPreview(setKind)(event.target.value);
            }}),
          kind === "guided" && input("תאריך התחלה", {
            type: "date", value: start, required: true,
            onInput: (event) => {
              const next = event.target.value;
              setStart(next); setReview(null);
              if (next && /^\d{4}-\d{2}-\d{2}$/.test(next)) setExpected([scenario.offset(next, 14)]);
            },
          }),
          select("מצב עיבוד", [["batch", "Batch"], ["direct", "Luna ישיר"]], {value: mode, onChange: set(setMode)}),
          h("div", {className: "expected-day-entry"},
            h("label", {htmlFor: "expected-day"}, "יום התראה צפוי"),
            h("div", {className: "compound-field"},
              h("input", {id: "expected-day", type: "date", value: day, onInput: set(setDay)}),
              h(IconButton, {name: "plus", label: "הוספת יום", variant: "plain", disabled: !canAddDay, onClick: () => {
                setExpected([...expected, day].sort());
                setDay(""); setReview(null);
              }}))),
        expected.length > 0 && h("div", {className: "actions expected-days"}, expected.map(item =>
          button(h(React.Fragment, null, value(item), h("span", {"aria-hidden": true}, "×")),
            () => { setExpected(expected.filter(date => date !== item)); setReview(null); },
            {className: "date-chip", key: item, title: "הסרת " + item, "aria-label": "הסרת " + item})))),
      notice(scenarioError),
      h("div", {className: "eval-columns"},
        h("section", {className: "panel stack tight dataset-panel"},
          h("div", {className: "bar"},
            h("h2", null, h("label", {htmlFor: "eval-dataset"}, "Dataset")),
            prompt && h("div", {className: "actions"},
              h(Copy, {text: prompt, title: "העתקת פרומפט", icon: "copy"}),
              button("טעינת דוגמה", () => clearPreview(setData)(scenario.sample(start, expected)), {className: "secondary"}))),
          h("textarea", {id: "eval-dataset", required: true, dir: "ltr", placeholder: '[{"timestamp":"…","transcript":"…"}]',
            className: "code", value: data, onChange: set(clearPreview(setData)), spellCheck: false}),
          prompt && h("details", {className: "disclosure"}, h("summary", null, "הצגת הפרומפט"),
            h("pre", {className: "prompt", dir: "ltr"}, prompt))),
        h("aside", {className: "panel stack tight eval-review"},
          h("section", {className: "stack tight", "aria-label": "בדיקת Dataset"},
            h("p", {"aria-live": "polite", className: review ? undefined : "muted"},
              review ? h(React.Fragment, null, number(review.count), " שיחות · ", number(review.days.length), " ימים")
                : "בדקו את ה־Dataset כדי להציג שיחות לפי יום."),
            h("div", {className: "actions eval-run-actions"},
              h("button", {className: "secondary", disabled: busy || Boolean(scenarioError)}, "בדיקת Dataset"),
              button("הפעלת הרצה", startRun, {
                disabled: busy || !review || review.issues.length > 0 || (confirmed && (!available || !deliveryPhone)),
              })),
            review && h(React.Fragment, null,
              h("details", {className: "disclosure", key: String(review.issues.length), open: review.issues.length > 0},
                h("summary", null, "התפלגות לפי יום"),
                h("ul", {className: "line-list review-days"}, review.days.map(item => h("li", {key: item.day, className: "row"},
                  value(item.day), number(item.count))))),
              review.issues.map((issue, i) => h("p", {key: i, className: "inline-error", role: "alert"}, issue)))),
          h("section", {className: "stack tight divided"},
            h("h3", null, "התראות WhatsApp"),
            available && h("p", {className: "muted"},
              "לאחר אישור והפעלת הרצה, יישלחו הודעות בדיקה עבור הימים שהמנוע יסמן."),
            h("div", {className: "delivery-controls"},
              input("מספר לבדיקה", {type: "tel", dir: "ltr", placeholder: "050-1234567", value: phone,
                disabled: !available || busy, "aria-describedby": "delivery-hint",
                onChange: (event) => { setPhone(event.target.value); setConfirmed(false); }}),
              h("label", {className: "delivery-consent icon-action"},
                h("input", {className: "delivery-toggle", type: "checkbox", checked: confirmed,
                  disabled: !available || !deliveryPhone || busy, "aria-label": consentLabel,
                  "aria-describedby": "delivery-hint",
                  onChange: (event) => setConfirmed(event.target.checked)}),
                h("span", {className: "delivery-icon"}, h(Icon, {name: "whatsapp"}), confirmed && h(Icon, {name: "check"})),
                h("span", {className: "icon-hint", "aria-hidden": true}, consentLabel))),
            h("p", {id: "delivery-hint", role: "status", className: confirmed ? "delivery-enabled" : "muted"}, consentHint)))));
    return h("div", {className: "stack eval-page"}, heading("Eval"), tabs,
      notice(error || (showingRun && report.error)),
      showingRun ? resultView : showingHistory ? historyView : newRunView);
  }

  function App() {
    const [auth, setAuth] = useState(null);
    const [menu, setMenu] = useState(false);
    const menuButton = useRef(null);
    const address = () => location.pathname + location.hash;
    const [route, setRoute] = useState(address);
    const [visitEval, setVisitEval] = useState(() => location.pathname === "/eval");
    const [error, setError] = useState("");
    useEffect(() => {
      function ended() { setAuth(false); }
      function navigate() {
        setRoute(address()); setMenu(false);
        if (location.pathname === "/eval") setVisitEval(true);
      }
      const events = {"team-session-ended": ended, "admin-navigation": navigate,
        "popstate": navigate, "hashchange": navigate};
      Object.entries(events).forEach(([name, fn]) => window.addEventListener(name, fn));
      request(ADMIN + "/session").then(() => setAuth(true)).catch(() => setAuth(false));
      return () => Object.entries(events).forEach(([name, fn]) => window.removeEventListener(name, fn));
    }, []);
    if (auth === null) return h("div", {className: "login"}, loading());
    if (!auth) return h(Login, {onLogin: () => { setError(""); setAuth(true); }});
    const isEval = route.startsWith("/eval");
    const parent = /^\/admin\/parents\/([a-f0-9-]+)$/i.exec(route);
    const nav = h("nav", {"aria-label": "ניווט ראשי"},
      h(Link, {href: "/admin", "aria-current": isEval ? undefined : "page"}, "דשבורד"),
      h(Link, {href: "/eval", "aria-current": isEval ? "page" : undefined}, "Eval"));
    function dismissMenu(event) {
      if (menu && event.key === "Escape") {
        setMenu(false);
        menuButton.current?.focus();
      }
    }
    return h("div", {className: "layout"},
      h("header", {className: "mobile-bar"}, h(Logo),
        h(IconButton, {name: "menu", label: "תפריט", onClick: () => setMenu(!menu),
          buttonRef: menuButton, "aria-expanded": menu, "aria-controls": "team-navigation", onKeyDown: dismissMenu})),
      h("aside", {id: "team-navigation", className: "rail" + (menu ? " open" : ""), onKeyDown: dismissMenu},
        h("div", {className: "rail-brand"}, h(Logo)), nav,
        h("div", {className: "logout"}, h(IconButton, {name: "exit", label: "יציאה", variant: "plain", onClick: async () => {
          try { await request(ADMIN + "/session/logout", {body: {}}); setAuth(false); }
          catch (err) { setError(err.message); }
        }}))),
      h("main", null, notice(error),
        !isEval && (parent ? h(ParentProfile, {key: parent[1], id: parent[1]}) : h(Dashboard)),
        visitEval && h("div", {hidden: !isEval}, h(Eval, {route}))));
  }

  ReactDOM.createRoot(document.getElementById("root")).render(h(App));
})();
