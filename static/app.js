const $ = (id) => document.getElementById(id);

const VERDICTS = {
  low: "No strong signs of a scam",
  caution: "Be careful with this one",
  high: "This is likely a scam",
};
const STEPS = ["read_message", "research", "assess"];

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const company = $("company").value.trim();
  const message = $("message").value.trim();
  showError("");
  if (!company && !message) {
    showError("Paste a job message or enter a company name.");
    $("message").focus();
    return;
  }

  setBusy(true);
  $("report").hidden = true;
  showProgress(0);
  $("progress").scrollIntoView({ block: "nearest" });
  try {
    const report = await check(company, message);
    renderReport(report, message);
  } catch (error) {
    // fetch() throws TypeError when the server can't be reached.
    showError(error instanceof TypeError ? "Can't reach the server. Check your connection and try again." : error.message);
  } finally {
    $("progress").hidden = true;
    setBusy(false);
  }
});

$("try-example").addEventListener("click", () => {
  $("message").value = $("example-text").textContent;
  $("company").value = "";
  $("form").requestSubmit();
});

function setBusy(busy) {
  $("submit").disabled = busy;
  $("try-example").disabled = busy;
}

/** Runs a check, updating progress as each step finishes. */
async function check(company, message) {
  const response = await fetch("/analyze/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ company, email_content: message }),
  });
  if (response.status === 429) throw new Error((await response.json()).detail);
  if (!response.ok) throw new Error("The server couldn't run this check. Try again in a minute.");

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) throw new Error("The check stopped before it finished. Try again.");
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const line of lines) {
      const event = JSON.parse(line);
      if (event.type === "error") throw new Error(event.detail);
      if (event.type === "report") return event.report;
      showProgress(STEPS.indexOf(event.step) + 1);
    }
  }
}

function showProgress(current) {
  $("progress").hidden = false;
  STEPS.forEach((step, i) => {
    const item = document.querySelector(`[data-step="${step}"]`);
    item.className = i < current ? "done" : i === current ? "active" : "";
  });
}

function showError(text) {
  $("error").textContent = text;
  $("error").hidden = !text;
}

function renderReport(report, message) {
  $("subject").textContent = report.company || "Company not named";
  $("verdict").textContent = VERDICTS[report.verdict];
  $("report").dataset.verdict = report.verdict;
  $("score-number").textContent = report.scam_score;
  $("fill").style.width = "0";
  $("summary").textContent = report.summary;

  const sources = new Map(report.sources.map((source) => [source.id, source]));
  const finding = (item) => {
    const li = el("li", {}, el("strong", {}, item.title), el("br"), item.detail);
    if (item.sources.length) {
      const links = item.sources.flatMap((id, i) => [i ? ", " : "", link(sources.get(id).url, `source ${id}`)]);
      li.append(" ", el("span", { className: "cites" }, "(", ...links, ")"));
    }
    return li;
  };
  $("findings").replaceChildren(
    ...section("What to do next", "ol.steps", report.next_steps.map((step) => el("li", {}, step))),
    ...section("Red flags", "ul.flags", report.red_flags.map(finding), "None found."),
    ...section("Good signs", "ul.goods", report.good_signs.map(finding)),
    ...section("About this check", "ul", report.notes.map((note) => el("li", {}, note))),
    ...sourceList(report.sources),
  );

  $("marked").hidden = !message;
  $("marked-text").replaceChildren(...highlight(message, report.red_flags.map((flag) => flag.quote)));

  $("report").hidden = false;
  $("report").focus({ preventScroll: true });
  $("report").scrollIntoView();
  $("fill").getBoundingClientRect(); // Commit the zero width so the bar animates from it.
  $("fill").style.width = `${report.scam_score}%`;
}

function sourceList(sources) {
  if (!sources.length) return [];
  const items = sources.map((s) => el("li", { value: s.id }, link(s.url, s.title)));
  return [el("details", {}, el("summary", {}, `See all ${sources.length} web sources`), el("ol", {}, ...items))];
}

/** `list` is a tag with an optional class, such as "ul.flags". */
function section(title, list, items, empty) {
  if (!items.length && !empty) return [];
  const [tag, className = ""] = list.split(".");
  const body = items.length ? el(tag, { className }, ...items) : el("p", {}, empty);
  return [el("section", {}, el("h3", {}, title), body)];
}

/** Splits text into nodes, wrapping every quoted range in <mark>. */
function highlight(text, quotes) {
  const ranges = quotes
    .filter(Boolean)
    .map((quote) => [text.indexOf(quote), quote.length])
    .filter(([start]) => start >= 0)
    .map(([start, length]) => [start, start + length])
    .sort((a, b) => a[0] - b[0]);
  const nodes = [];
  let position = 0;
  for (const [start, end] of ranges) {
    if (end <= position) continue;
    const from = Math.max(start, position);
    nodes.push(text.slice(position, from), el("mark", {}, text.slice(from, end)));
    position = end;
  }
  nodes.push(text.slice(position));
  return nodes;
}

function link(url, text) {
  return el("a", { href: url, target: "_blank", rel: "noopener noreferrer nofollow" }, text);
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}
