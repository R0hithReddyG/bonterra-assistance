import * as api from "./api.js";
import { money, toCents, toCsv, when } from "./format.js";

const ROLES = { case_worker: "Case worker", program_manager: "Program manager", finance: "Finance" };
const STAGES = [
  { status: "Pending", title: "Waiting for a decision", role: "program_manager" },
  { status: "Approved", title: "Waiting for payment", role: "finance" },
  { status: "Paid", title: "Paid" },
  { status: "Rejected", title: "Rejected" },
];
const ACTIONS = {
  reject_assistance_request: { label: "Reject", done: "Rejected", detail: () => "The money in the fund is not touched.", reason: true },
  approve_assistance_request: {
    label: "Approve", done: "Approved",
    detail: (fund) => `This reserves the full amount in ${fund.name}, which has ${money(fund.available_cents)} available now.`,
  },
  record_payment: { label: "Record payment", done: "Payment recorded", detail: () => "This marks the full amount as paid. No real money moves." },
};
const TOOLS_FOR = { Pending: ["reject_assistance_request", "approve_assistance_request"], Approved: ["record_payment"] };
const VERBS = { submit: ["Submitted", "submit"], approve: ["Approved", "approve"], reject: ["Rejected", "reject"], pay: ["Paid", "pay"] };
const REFUSALS = {
  FORBIDDEN: "not allowed for this role", NOT_FOUND: "no such record",
  INVALID_STATE: "the request was not at that step", INSUFFICIENT_FUNDS: "not enough money in the fund",
};
const REFRESH_MS = 10_000;

const $ = (selector) => document.querySelector(selector);
const dialog = $("dialog");
let me; // who is signed in
let data; // what the server last said: people, funds, requests, activity
let offline = false; // whether the last refresh failed, so that is said once and cleared when it works again
let filter = { text: "", status: "" };

/** Build an element. Children go in as text, never as HTML, so nothing typed into a request can run here. */
function el(tag, properties = {}, ...children) {
  const element = Object.assign(document.createElement(tag), properties);
  element.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return element;
}

const person = (id) => data.people.find((one) => one.id === id)?.name ?? id;
const fund = (id) => data.funds.find((one) => one.fund_id === id);
const staff = (id) => me.colleagues[id] ?? id;
const count = (number, one, many) => (number === 1 ? `1 ${one}` : `${number} ${many}`);

// ---------- Talking to the server ----------

async function load() {
  const [people, funds, requests, activity] = await Promise.all(
    ["list_participants", "list_funds", "list_assistance_requests", "list_activity"].map((name) => api.tool(name)),
  );
  return { people, funds, requests, activity };
}

function say(text, error = false, focus = true) {
  const notice = $("#notice");
  notice.textContent = text;
  notice.classList.toggle("error", error);
  notice.hidden = !text;
  if (text && focus) notice.focus();
}

/** Do one thing, show what the server now holds either way, then say what happened. */
async function act(name, args, done) {
  let refusal;
  await api.tool(name, args).catch((error) => { refusal = error; });
  if (refusal && !(refusal instanceof api.Refusal)) return report(refusal);
  if (refusal?.code === "UNAUTHENTICATED") return report(refusal);
  try {
    data = await load();
  } catch (error) {
    return report(error);
  }
  await redraw();
  const status = data.requests.find(({ id }) => id === args.request_id)?.status;
  const why = refusal?.code === "INVALID_STATE" ? `someone has already dealt with this request. It is ${status}.` : refusal?.message;
  say(refusal ? `Not done: ${why}` : done, Boolean(refusal));
  return !refusal;
}

function report(error, focus) {
  if (error.code === "UNAUTHENTICATED") showSignIn("Your session has ended. Please sign in again.");
  else if (error instanceof api.Refusal) say(error.message, true);
  else say("Cannot reach Community Bridge. Check your connection, then reload the page to see what was saved.", true, focus);
  return false;
}

/** Pick up other people's changes, without disturbing someone who is typing or deciding. */
async function refresh() {
  if (!me || document.hidden || dialog.open) return;
  try {
    const latest = await load();
    if (offline) say("");
    offline = false;
    if (!me || dialog.open || JSON.stringify(latest) === JSON.stringify(data)) return;
    data = latest;
    draw();
  } catch (error) {
    if (!offline) report(error, false);
    offline = !(error instanceof api.Refusal);
  }
}

// ---------- Actions ----------

function ask(action, request) {
  const { label, detail, reason } = ACTIONS[action];
  const input = dialog.querySelector("input");
  $("#question").textContent = `${label}: ${money(request.amount_cents)} for ${person(request.participant_id)}?`;
  dialog.querySelector("p").textContent = `${detail(fund(request.fund_id))} It cannot be undone.`;
  dialog.querySelector(".primary").textContent = label;
  input.parentElement.hidden = !reason;
  input.required = Boolean(reason);
  input.value = "";
  dialog.returnValue = ""; // Escape would otherwise keep the previous answer
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.onclose = () => resolve(dialog.returnValue === "yes" && (reason ? { reason: input.value } : {}));
  });
}

function buttons(request) {
  const stage = STAGES.find(({ status }) => status === request.status);
  if (stage.role !== me.role) return null;
  const who = `${money(request.amount_cents)} for ${person(request.participant_id)}`;
  return el("div", { className: "actions" }, ...TOOLS_FOR[request.status].map((action, index, all) =>
    el("button", {
      className: index === all.length - 1 ? "primary" : "",
      ariaLabel: `${ACTIONS[action].label}: ${who}`,
      onclick: async () => {
        const answer = await ask(action, request);
        if (answer) act(action, { request_id: request.id, ...answer }, `${ACTIONS[action].done}: ${who}.`);
      },
    }, ACTIONS[action].label)));
}

// ---------- Pieces ----------

const link = (request) => el("a", { href: `#/requests/${request.id}` }, person(request.participant_id));
const badge = (status) => el("span", { className: `badge ${status}` }, status);

function lastStep(request) {
  if (request.paid_at) return `Paid by ${staff(request.paid_by)}, ${when(request.paid_at)}`;
  if (request.decided_at) return `${request.status} by ${staff(request.decided_by)}, ${when(request.decided_at)}`;
  return `Submitted by ${staff(request.created_by)}, ${when(request.created_at)}`;
}

/** A fund drawn from its own requests: one block for each, as wide as its share of the money. */
function fundCard(one, detailed) {
  const spent = data.requests.filter((r) => r.fund_id === one.fund_id && ["Paid", "Approved"].includes(r.status))
    .sort((a, b) => (b.status === "Paid") - (a.status === "Paid") || a.id - b.id);
  const waiting = data.requests.filter((r) => r.fund_id === one.fund_id && r.status === "Pending");
  const asked = waiting.reduce((sum, r) => sum + r.amount_cents, 0);
  const row = (name, cents, key) => el("div", {}, el("dt", { className: key ?? "" }, name), el("dd", {}, money(cents)));
  const block = (r) => {
    const label = `${person(r.participant_id)}, ${money(r.amount_cents)}, ${r.status === "Paid" ? "paid" : "reserved"}`;
    return el("a", { href: `#/requests/${r.id}`, className: r.status, title: label, ariaLabel: label, style: `flex-grow:${r.amount_cents}` });
  };
  return el("section", { className: "fund" },
    el(detailed ? "h2" : "h3", {}, one.name),
    el("p", {}, el("span", { className: "amount" }, money(one.available_cents)), " available"),
    el("div", { className: "strip" }, ...spent.map(block),
      one.available_cents > 0 && el("i", { style: `flex-grow:${one.available_cents}` })),
    el("dl", {}, row("Paid", one.paid_cents, "Paid"), row("Reserved", one.committed_cents, "Approved"), row("Total in fund", one.allocation_cents)),
    waiting.length > 0 && el("p", { className: "small" },
      `${count(waiting.length, "request is", "requests are")} waiting, asking for ${money(asked)}`,
      asked > one.available_cents ? ". That is more than is available." : "."));
}

function timeline(entries, withRequest) {
  return el("ol", { className: "timeline" }, ...entries.map((entry) => {
    const ok = entry.result === "done";
    const request = data.requests.find(({ id }) => id === entry.request_id);
    return el("li", { className: ok ? "" : "refused" },
      el("p", {}, el("strong", {}, staff(entry.staff_id)),
        ok ? ` ${VERBS[entry.action][0].toLowerCase()} ` : ` tried to ${VERBS[entry.action][1]} `,
        withRequest && request ? el("a", { href: `#/requests/${request.id}` }, `${money(request.amount_cents)} for ${person(request.participant_id)}`)
          : withRequest ? "a request" : "it",
        ok ? "" : ` and was refused: ${REFUSALS[entry.result] ?? "not accepted"}`),
      el("small", {}, when(entry.at)));
  }));
}

// ---------- New request ----------

/** Built once for each visit, so a refresh never clears what someone has typed. */
let newRequest;
function newRequestForm() {
  if (newRequest) return newRequest;
  const amount = el("input", { name: "amount", inputMode: "decimal", placeholder: "300.00", required: true, autocomplete: "off" });
  amount.oninput = () => amount.setCustomValidity(toCents(amount.value) ? "" : "Enter an amount such as 300 or 300.50");
  const button = el("button", { className: "primary" }, "Submit request");
  const form = el("form", { className: "new" },
    el("label", {}, "Person", el("select", { name: "participant_id", required: true }, ...data.people.map(({ id, name }) => new Option(name, id)))),
    el("label", {}, "Fund", el("select", { name: "fund_id", required: true }, ...data.funds.map((f) => new Option(f.name, f.fund_id)))),
    el("label", {}, "What it is for", el("input", { name: "purpose", maxLength: 200, required: true, pattern: ".*\\S.*", title: "Say what the money is for", autocomplete: "off" })),
    el("label", {}, "Amount in dollars", amount), button);
  form.onsubmit = async (event) => {
    event.preventDefault();
    const { amount: typed, ...rest } = Object.fromEntries(new FormData(form));
    button.disabled = true; // a double click must not submit two requests
    const sent = await act("create_assistance_request", { ...rest, amount_cents: toCents(typed) },
      `Submitted: ${money(toCents(typed))} for ${person(rest.participant_id)}. It now waits for a program manager.`);
    button.disabled = false;
    if (sent) form.reset();
  };
  newRequest = el("section", { className: "sheet case_worker" }, el("h2", {}, "New request"), form);
  return newRequest;
}

// ---------- Views: each returns [title, ...content] ----------

function workView() {
  const having = (...statuses) => data.requests.filter(({ status }) => statuses.includes(status));
  const mine = { program_manager: having("Pending"), finance: having("Approved"), case_worker: having("Pending", "Approved") }[me.role].length;
  const title = {
    program_manager: mine ? `${count(mine, "request needs", "requests need")} your decision` : "Nothing needs your decision",
    finance: mine ? `${count(mine, "approved request", "approved requests")} to pay` : "Nothing to pay right now",
    case_worker: mine ? `${count(mine, "request", "requests")} in progress` : "No requests in progress",
  }[me.role];
  const open = STAGES.filter(({ role }) => role).toSorted((a, b) => (b.role === me.role) - (a.role === me.role));
  const sheets = [...open, ...STAGES.filter(({ role }) => !role)].map((stage) => {
    const all = having(stage.status), shown = stage.role ? all : all.slice(0, 3);
    return all.length > 0 && el("section", { className: `sheet ${stage.status}` },
      el("h2", {}, stage.title, el("span", {}, all.length)),
      el("ul", {}, ...shown.map((request) => {
        const item = el("li", {},
          el("div", {}, el("strong", {}, link(request)), el("p", {}, request.purpose),
            el("small", {}, `${fund(request.fund_id).name}. ${lastStep(request)}`)),
          el("span", { className: "amount" }, money(request.amount_cents)), buttons(request));
        item.style.viewTransitionName = `request-${request.id}`; // lets the slip travel between sheets
        return item;
      })),
      all.length > shown.length && el("a", { className: "more", href: "#/requests", onclick: () => { filter = { text: "", status: stage.status }; } }, `See all ${all.length}`));
  });
  return [title, el("div", { className: "columns" },
    el("div", { className: "stack" }, me.role === "case_worker" && newRequestForm(), ...sheets,
      !data.requests.length && el("p", {}, "No requests yet. A case worker submits the first one.")),
    el("aside", { ariaLabel: "Funds" }, ...data.funds.map((one) => fundCard(one))))];
}

function matching() {
  const words = filter.text.toLowerCase().split(/\s+/).filter(Boolean);
  return data.requests.filter((r) => {
    const text = `${r.id} ${person(r.participant_id)} ${r.purpose} ${fund(r.fund_id).name} ${money(r.amount_cents)}`.toLowerCase();
    return (!filter.status || r.status === filter.status) && words.every((word) => text.includes(word));
  });
}

function requestsView() {
  const body = el("tbody"), summary = el("p", { className: "small", role: "status" });
  const fill = () => {
    const rows = matching();
    body.replaceChildren(...rows.map((r) => el("tr", {},
      el("td", {}, r.id), el("th", { scope: "row" }, link(r)), el("td", {}, r.purpose), el("td", {}, fund(r.fund_id).name),
      el("td", { className: "number" }, money(r.amount_cents)), el("td", {}, badge(r.status)))));
    summary.textContent = rows.length ? `Showing ${rows.length} of ${data.requests.length}` : "Nothing matches. Try fewer words or another status.";
  };
  const search = el("input", { type: "search", id: "search", value: filter.text, oninput: () => { filter.text = search.value; fill(); } });
  const status = el("select", { id: "status", onchange: () => { filter.status = status.value; fill(); } },
    new Option("Any status", ""), ...STAGES.map((stage) => new Option(stage.status)));
  status.value = filter.status;
  fill();
  return ["Requests",
    el("div", { className: "filters" }, el("label", {}, "Search", search), el("label", {}, "Status", status), el("button", { onclick: download }, "Download as CSV")),
    summary,
    el("div", { className: "scroll", tabIndex: 0, role: "region", ariaLabel: "Requests" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["No.", "Person", "For", "Fund", "Amount", "Status"].map((name) => el("th", { scope: "col", className: name === "Amount" ? "number" : "" }, name)))), body))];
}

function download() {
  const rows = matching().map((r) => [r.id, person(r.participant_id), r.purpose, fund(r.fund_id).name, (r.amount_cents / 100).toFixed(2), r.status, r.reject_reason, `${r.created_at} UTC`]);
  const file = new Blob(["\ufeff", toCsv([["No.", "Person", "For", "Fund", "Amount (USD)", "Status", "Rejection reason", "Submitted"], ...rows])], { type: "text/csv" });
  const url = URL.createObjectURL(file);
  el("a", { href: url, download: "requests.csv" }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function requestView(id) {
  const request = data.requests.find((one) => String(one.id) === id);
  if (!request) return ["No such request", el("p", {}, "It does not exist, or it belongs to another nonprofit. ", el("a", { href: "#/requests" }, "See all requests"))];
  const row = (name, value) => el("div", {}, el("dt", {}, name), el("dd", {}, value));
  return [`${money(request.amount_cents)} for ${person(request.participant_id)}`,
    el("div", { className: "columns" },
      el("div", { className: "stack" },
        el("section", { className: `sheet ${request.status}` },
          el("h2", {}, STAGES.find(({ status }) => status === request.status).title, el("span", {}, `No. ${request.id}`)),
          el("div", { className: "body" }, el("dl", { className: "facts" }, row("For", request.purpose), row("Fund", fund(request.fund_id).name),
            request.reject_reason && row("Why it was rejected", request.reject_reason)), buttons(request))),
        el("section", {}, el("h2", {}, "History"), timeline(data.activity.filter((entry) => entry.request_id === request.id)))),
      el("aside", { ariaLabel: "Fund" }, fundCard(fund(request.fund_id))))];
}

const fundsView = () => ["Funds", el("div", { className: "wide" }, ...data.funds.map((one) => fundCard(one, true)))];

const activityView = () => ["Activity",
  data.activity.length ? timeline(data.activity, true) : el("p", {}, "Nothing has happened yet.")];

// ---------- Drawing ----------

function draw() {
  const active = document.activeElement, caret = active.selectionStart; // before view(), which moves the form
  const [, page, id] = location.hash.split("/");
  const view = { requests: () => (id ? requestView(id) : requestsView()), funds: fundsView, activity: activityView }[page] ?? workView;
  const [title, ...content] = view();
  const key = (element) => element.id || element.ariaLabel || element.hash;
  $("#app h1").textContent = title;
  document.title = `${title} | Community Bridge`;
  $("#view").replaceChildren(...content);
  // A refresh must not take the keyboard away from someone who is using the page.
  if (document.activeElement !== active) {
    const same = active.isConnected ? active : [...$("#view").querySelectorAll("a, button, input, select")].find((one) => key(one) && key(one) === key(active));
    same?.focus({ preventScroll: true });
    if (same?.id === "search") same.setSelectionRange(caret, caret);
  }
  for (const tab of document.querySelectorAll(".tabs a")) {
    tab.ariaCurrent = tab.hash.split("/")[1] === (page ?? "") ? "page" : null;
  }
}

/** After a person's own action, slips travel to their new sheet where the browser can do it, unless the person prefers less motion. */
async function redraw() {
  if (!document.startViewTransition || document.hidden || matchMedia("(prefers-reduced-motion: reduce)").matches) return draw();
  const transition = document.startViewTransition(draw);
  transition.ready.catch(() => {}); // a skipped animation is not a problem
  await transition.updateCallbackDone;
}

function showSignIn(message) {
  me = data = newRequest = undefined;
  filter = { text: "", status: "" };
  if (dialog.open) dialog.close();
  $("#view").replaceChildren();
  $("#app").hidden = true;
  $("#sign-in").hidden = false;
  document.title = "Sign in | Community Bridge";
  $("#sign-in .notice").textContent = message ?? "";
  $("#sign-in .notice").hidden = !message;
  $("#sign-in [name=password]").value = "";
  $("#sign-in [name=staff_id]").focus();
}

async function start() {
  me = await api.me();
  data = await load();
  $("#nonprofit").textContent = me.nonprofit;
  $("#person").textContent = `${me.name}, ${ROLES[me.role].toLowerCase()}`;
  $("#app").className = me.role;
  $("#sign-in").hidden = true;
  $("#app").hidden = false;
  say("");
  draw();
}

$("#sign-in form").onsubmit = async (event) => {
  event.preventDefault();
  const form = event.target, button = form.querySelector("button");
  button.disabled = true;
  try {
    await api.signIn(form.staff_id.value.trim(), form.password.value);
    location.hash = "#/";
    await start();
    $("#app h1").focus();
  } catch (error) {
    showSignIn(error instanceof api.Refusal ? error.message : "Cannot reach Community Bridge. Check your connection and try again.");
  }
  button.disabled = false;
};
$("#sign-out").onclick = () => api.signOut().then(() => showSignIn(), report);
$(".skip").onclick = (event) => { event.preventDefault(); $("#content").focus(); }; // the address holds the view
window.onhashchange = () => {
  if (!me) return;
  say("");
  draw();
  scrollTo(0, 0);
  $("#app h1").focus();
};
setInterval(refresh, REFRESH_MS);
document.onvisibilitychange = refresh;

start().catch((error) => showSignIn(error instanceof api.Refusal ? "" : "Cannot reach Community Bridge. Check your connection, then reload."));
