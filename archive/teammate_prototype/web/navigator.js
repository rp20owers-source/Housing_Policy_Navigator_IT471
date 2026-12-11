"use strict";

const pages = ["ask", "warehouse", "evaluation"];
const byId = (id) => document.getElementById(id);

function element(name, value, className) {
  const node = document.createElement(name);
  if (value != null) node.textContent = value;
  if (className) node.className = className;
  return node;
}

async function fetchJSON(path, options) {
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "The request failed.");
  return payload;
}

function sourceList(sources) {
  const list = byId("result-sources");
  list.replaceChildren();
  for (const source of sources) {
    const row = element("li");
    const link = element("a", source.title);
    const url = new URL(source.url);
    if (url.protocol !== "https:") continue;
    link.href = url.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const details = [source.publisher, source.locator];
    if (source.checked_on) details.push(`Checked ${source.checked_on}`);
    row.append(link, element("small", details.filter(Boolean).join(" · ")));
    list.append(row);
  }
  byId("sources-wrap").hidden = !list.children.length;
}

async function submitQuestion(event) {
  event.preventDefault();
  const form = byId("ask-form");
  const button = byId("ask-button");
  const status = byId("ask-status");
  const result = byId("result");
  const useModel = !byId("model-option").hidden && byId("use-model").checked;
  button.disabled = true;
  form.setAttribute("aria-busy", "true");
  result.hidden = true;
  status.textContent = "Checking the available sources…";
  try {
    const data = await fetchJSON("/api/answer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: byId("question").value,
        scope: byId("scope").value,
        use_model: useModel,
        record_demo: byId("record-demo").checked,
      }),
    });
    byId("result-title").textContent = {
      answered: "Answer",
      abstained: "Limited information",
      error: "Answer unavailable",
    }[data.outcome] || "Answer";
    const mode = data.mode === "openai" ? "OpenAI-assisted" : "Source-based";
    byId("result-mode").textContent = data.outcome === "answered" ? mode : "";
    byId("result-answer").textContent = data.answer;
    sourceList(data.sources || []);
    const notices = [];
    if (useModel && data.mode !== "openai" && data.outcome === "answered") {
      notices.push("The answer uses the local sources. OpenAI did not provide a validated selection.");
    }
    const demoNote = {
      recorded: "Topic and outcome recorded in the class demo.",
      topic_missing: "This question had no matching topic for the class demo.",
      unavailable: "The class demo record could not be saved.",
    }[data.demo_status];
    if (demoNote) notices.push(demoNote);
    status.textContent = notices.join(" ");
    result.hidden = false;
    if (!byId("ask").hidden) result.focus();
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
    form.removeAttribute("aria-busy");
  }
}

function tableCard(title, description, rows, columns) {
  const card = element("article", null, "card");
  card.append(element("h2", title), element("p", description));
  if (!rows.length) {
    card.append(element("p", "No rows for this report."));
    return card;
  }
  const wrap = element("div", null, "tablewrap");
  const table = element("table");
  table.setAttribute("aria-label", title);
  const header = table.createTHead().insertRow();
  for (const [label] of columns) {
    const heading = element("th", label);
    heading.scope = "col";
    header.append(heading);
  }
  const body = table.createTBody();
  for (const row of rows) {
    const item = body.insertRow();
    for (const [, read] of columns) {
      item.insertCell().textContent = typeof read === "function" ? read(row) : row[read];
    }
  }
  wrap.append(table);
  card.append(wrap);
  return card;
}

function percentage(value) {
  return value == null ? "Not evaluated" : `${value}%`;
}

async function loadReports() {
  const container = byId("report-tables");
  const events = byId("report-set").value;
  container.replaceChildren(element("p", "Loading SQL reports…"));
  try {
    const report = await fetchJSON(`/api/reports?events=${events}`);
    if (events !== byId("report-set").value) return;
    const demo = events === "demo";
    container.replaceChildren(
      tableCard(
        "Reviewed source coverage",
        `Policy snapshot on ${report.snapshot_date}. The project team can use gaps to prioritize source review. Boston questions also use applicable statewide sources.`,
        report.coverage,
        [
          ["Topic", "topic_name"], ["Jurisdiction", "jurisdiction_name"],
          ["Captured sections", "captured_sections"], ["Source-checked", "source_checked_sections"],
          ["Human-reviewed", "human_reviewed_sections"],
        ],
      ),
      tableCard(
        "Questions without an answer",
        `${demo ? "Recorded class demo events" : "Fictional test events"} from ${report.start_date}. An abstention may be the correct response to an unsupported request.`,
        report.abstentions,
        [
          ["Topic", "topic_name"], ["Total events", "total_events"],
          ["Abstentions", "abstentions"], ["Errors", "errors"],
          ["Abstention rate", (row) => percentage(row.abstention_pct)],
        ],
      ),
      tableCard(
        "Source support",
        demo
          ? "Recorded demo events have no source-support scores."
          : "Fictional evaluation scores. The unsupported rate uses answered events with a completed source-support review.",
        report.source_support,
        [
          ["Topic", "topic_name"], ["Answered", "answered"],
          ["Reviewed", "reviewed_answers"], ["Unreviewed", "unreviewed_answers"],
          ["Unsupported", "unsupported_answers"], ["Unsupported rate", (row) => percentage(row.unsupported_answer_pct)],
        ],
      ),
    );
  } catch (error) {
    if (events === byId("report-set").value) container.replaceChildren(element("p", error.message));
  }
}

async function loadEvaluation() {
  const container = byId("evaluation-tables");
  container.replaceChildren(element("p", "Loading evaluation…"));
  try {
    const run = await fetchJSON("/api/evaluation");
    const title = `${run.passed} of ${run.total} cases passed`;
    container.replaceChildren(tableCard(
      title,
      "The runner used fictional prompts and the local response mode. The checks compare route, scope, and cited records with the case references. Team review is pending.",
      run.results,
      [
        ["Case", "id"], ["Question", "question"], ["Actual outcome", "actual_outcome"],
        ["Result", (row) => row.passed ? "Pass" : "Fail"],
      ],
    ));
  } catch (error) {
    container.replaceChildren(element("p", error.message));
  }
}

function showPage() {
  const target = window.location.hash.slice(1);
  const current = pages.includes(target) ? target : "ask";
  for (const page of pages) byId(page).hidden = page !== current;
  for (const link of document.querySelectorAll("[data-page]")) {
    if (link.dataset.page === current) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (current === "warehouse") loadReports();
  if (current === "evaluation") loadEvaluation();
}

byId("ask-form").addEventListener("submit", submitQuestion);
byId("report-set").addEventListener("change", loadReports);
byId("use-model").addEventListener("change", (event) => {
  byId("model-privacy").hidden = !event.target.checked;
});
for (const example of document.querySelectorAll(".example")) {
  example.addEventListener("click", () => {
    byId("scope").value = example.dataset.scope;
    byId("question").value = example.textContent;
    byId("ask-form").requestSubmit();
  });
}
fetchJSON("/api/settings")
  .then((settings) => { byId("model-option").hidden = !settings.model_available; })
  .catch(() => {});
window.addEventListener("hashchange", showPage);
showPage();
