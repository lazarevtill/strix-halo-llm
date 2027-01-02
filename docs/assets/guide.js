"use strict";
const menu = document.getElementById("menu");
const primary = document.getElementById("primary");
function closeMenu() {
  menu.setAttribute("aria-expanded", "false");
}
menu.hidden = false;
menu.addEventListener("click", () => {
  menu.setAttribute("aria-expanded", menu.getAttribute("aria-expanded") !== "true");
});
primary.addEventListener("click", closeMenu);
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
    closeMenu();
    menu.focus();
  }
});

const search = document.getElementById("search");
document.addEventListener("keydown", event => {
  if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey ||
      event.target.closest("input,select,textarea,[contenteditable]")) return;
  event.preventDefault();
  closeMenu();
  if (search) search.focus();
  else location.href = "/#search";
});

function recipeMatch(guide, query, terms) {
  const hits = [];
  for (const section of guide.sections) {
    const title = section.title.toLowerCase();
    const body = section.text.toLowerCase();
    if (!terms.every(term => title.includes(term) || body.includes(term))) continue;
    const position = body.indexOf(query);
    let score = title === query ? 6 : title.includes(query) ? 5 :
      terms.every(term => title.includes(term)) ? 4 :
      position >= 0 && body.split(/[^a-z0-9_-]+/).includes(query) ? 3 : position >= 0 ? 2 : 1;
    // Prefer usage in a call over a passing mention in a table.
    if (score <= 3 && position >= 0) {
      if (/^\w+$/.test(query) && (body.includes(query + "(") || body.includes(", " + query))) score += 0.5;
      else score += 0.25 / (position + 1);
    }
    const index = position < 0 ? Math.max(0, body.indexOf(terms[0])) : position;
    const start = index > 60 ? body.lastIndexOf(" ", index - 40) + 1 : 0;
    const excerpt = section.text.slice(start, start + 160);
    const end = start + excerpt.length < body.length;
    hits.push({ score, title: section.title, url: section.url,
      text: (start ? "…" : "") + (end ? excerpt.replace(/\s+\S*$/, "") + "…" : excerpt) });
  }
  if (hits.length) {
    const [best, ...more] = hits.sort((a, b) => b.score - a.score);
    return { ...best, more };
  }
  if (terms.every(term => guide.terms.includes(term))) {
    return { score: 0, title: guide.title, url: guide.url, text: guide.description };
  }
}

function plainText(text) {
  const entities = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'" };
  return text.replace(/&(?:amp|lt|gt|quot|#39);/g, value => entities[value]);
}

if (search) {
  const serverOS = document.getElementById("server-os");
  const slots = document.getElementById("slots");
  const windowSize = document.getElementById("window");
  const reserve = document.getElementById("reserve");
  const generated = document.getElementById("generated");
  const decode = document.getElementById("decode");
  const ttft = document.getElementById("ttft");
  const measurements = [generated, decode, ttft];
  const settings = [serverOS, slots, windowSize, reserve].filter(Boolean);
  for (const control of [...settings, ...measurements]) control.disabled = false;
  const rates = ["slot-rate", "total-rate", "wall-rate"].map(id => document.getElementById(id));
  const replyTime = document.getElementById("reply-time");
  const rateFormat = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  function updateSpeed() {
    if (measurements.some(field => !field.validity.valid)) {
      for (const rate of rates) rate.textContent = "N/A";
      replyTime.textContent = "Enter all three values to calculate TPS.";
      return;
    }
    const total = generated.valueAsNumber / decode.valueAsNumber;
    const perSlot = total / Number(slots.value);
    const wall = generated.valueAsNumber / (decode.valueAsNumber + ttft.valueAsNumber);
    [perSlot, total, wall].forEach((rate, i) => {
      rates[i].textContent = rate < 0.01 ? "<0.01" : rateFormat.format(rate);
    });
    const tokens = Number(reserve.value);
    const seconds = Math.round(tokens / perSlot);
    if (!Number.isSafeInteger(seconds)) {
      replyTime.textContent = "The estimated reply time is too large to display.";
      return;
    }
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor(seconds / 60) % 60;
    const parts = [hours && hours + "h", minutes && minutes + "m", seconds % 60 && seconds % 60 + "s"];
    const duration = seconds ? "about " + parts.filter(Boolean).join(" ") : "under 1s";
    replyTime.textContent = "At equal rates, " + tokens.toLocaleString("en-US") +
      " tokens per slot take " + duration + " to generate. Changing the reserve keeps the measured rates.";
  }
  for (const field of measurements) {
    field.addEventListener("input", updateSpeed);
    field.addEventListener("blur", () => {
      if (!field.validity.valid) {
        replyTime.textContent = field.labels[0].textContent.trim() + ". " + field.validationMessage;
      }
    });
  }
  const runs = new Map();
  let previousRun;
  function updatePlan() {
    const key = [serverOS?.value, slots.value, windowSize.value].join("/");
    if (previousRun && previousRun !== key) {
      runs.set(previousRun, measurements.map(field => field.value));
      const saved = runs.get(key);
      measurements.forEach((field, i) => { field.value = saved ? saved[i] : ""; });
    }
    previousRun = key;
    const size = Number(windowSize.value);
    for (const option of reserve.options) option.disabled = Number(option.value) >= size;
    if (Number(reserve.value) >= size) reserve.value = "2048";
    const input = size - Number(reserve.value);
    document.getElementById("room").textContent = input.toLocaleString("en-US");
    document.getElementById("pool").textContent = (size * Number(slots.value)).toLocaleString("en-US");
    const lanes = document.getElementById("lanes");
    lanes.style.setProperty("--portion", (100 * input / size) + "%");
    Array.from(lanes.children).forEach((row, i) => { row.hidden = i >= Number(slots.value); });
    updateSpeed();
  }
  for (const control of settings) control.addEventListener("change", updatePlan);
  updatePlan();

  const guides = Array.from(document.querySelectorAll(".entry"), entry => ({
    url: entry.pathname, title: entry.querySelector("strong").textContent,
    platform: entry.querySelector("small b")?.textContent, description: entry.querySelector("small").textContent, category: entry.closest(".group").querySelector("h3").textContent,
    terms: (entry.textContent + " " + entry.dataset.terms).toLowerCase(), sections: []
  }));
  const groups = Array.from(document.querySelectorAll(".group"));
  const status = document.getElementById("status");
  const matches = document.getElementById("matches");
  let scope = "titles and keywords";
  function filter() {
    const query = search.value.trim().toLowerCase();
    matches.replaceChildren();
    matches.hidden = !query;
    for (const group of groups) group.hidden = !!query;
    if (!query) { status.textContent = ""; return; }
    const terms = query.split(/\s+/);
    const hits = [];
    for (const guide of guides) {
      const hit = (query === "ttft" && recipeMatch(guide, "time to first token", ["time to first token"])) ||
        recipeMatch(guide, query, terms);
      if (hit) hits.push({ ...hit, source: hit.score ? guide.title : guide.category, platform: guide.platform });
    }
    for (const hit of hits.sort((a, b) => b.score - a.score)) {
      const link = document.createElement("a");
      link.className = "entry";
      link.href = hit.url;
      const source = document.createElement("span");
      source.textContent = hit.source;
      const body = document.createElement("span");
      const title = document.createElement("strong");
      title.textContent = hit.title;
      const excerpt = document.createElement("small");
      excerpt.textContent = hit.score && hit.platform ? hit.platform + " · " + hit.text : hit.text;
      body.append(title, excerpt);
      link.append(source, body);
      matches.append(link);
      if (hit.more?.length) {
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        const count = hit.more.length;
        summary.textContent = count + (count === 1 ? " more section in " : " more sections in ") + hit.source;
        details.append(summary);
        for (const section of hit.more) {
          const extra = document.createElement("a");
          extra.href = section.url;
          extra.textContent = section.title;
          details.append(extra);
        }
        matches.append(details);
      }
    }
    status.textContent = hits.length ?
      hits.length + (hits.length === 1 ? " guide" : " guides") + " matching " + scope + ". Enter opens the first match." :
      "No matches in " + scope + ". Try a shorter flag or clear the search.";
  }
  search.disabled = false;
  search.addEventListener("input", filter);
  search.addEventListener("keydown", event => {
    if (event.isComposing) return;
    if (event.key === "Escape") { search.value = ""; filter(); }
    if (event.key === "Enter") matches.firstElementChild?.click();
  });
  if (location.hash === "#search") search.focus();
  window.addEventListener("hashchange", () => { if (location.hash === "#search") search.focus(); });
  filter();
  fetch("/search.json").then(response => response.json()).then(data => {
    const index = new Map(data.map(item => [item.url, item]));
    for (const guide of guides) {
      const item = index.get(guide.url);
      if (!item) continue;
      guide.terms += " " + plainText(item.text).toLowerCase();
      // Only allow fragments on the matching guide from the static directory.
      for (const section of item.sections || []) {
        if (typeof section.url !== "string" || !section.url.startsWith(guide.url + "#") ||
            !/^[\w-]+$/.test(section.url.slice(guide.url.length + 1))) continue;
        guide.sections.push({ url: section.url, title: plainText(section.title), text: plainText(section.text) });
      }
    }
    scope = "full text";
    filter();
  }).catch(() => { /* The static directory still contains titles, summaries and keywords. */ });
}

const gallery = document.getElementById("choose-a-chart");
const chartIndex = gallery || document.getElementById("read-the-benchmark-charts");
if (chartIndex) {
  fetch("/assets/charts/data.json").then(response => response.json()).then(data => {
    const filters = document.createElement("div");
    filters.className = "chart-filters";
    const platform = document.createElement("label");
    platform.textContent = "Platform and scope";
    const scope = document.createElement("select");
    scope.id = "chart-platform";
    scope.add(new Option("All measurements", ""));
    const choices = Object.entries(data).sort((a, b) => a[1].title.localeCompare(b[1].title, "en"));
    for (const [key, chart] of choices) {
      if (!/^[a-z0-9-]+$/.test(key) || !/^\/(RESULTS|SCHEDULING|CONTROLS)\.html#[\w-]+$/.test(chart.url) ||
          !chart.platform_label || !chart.goal || !chart.why) return;
    }
    for (const label of [...new Set(choices.map(([, chart]) => chart.platform_label))].sort()) {
      const count = choices.filter(([, chart]) => chart.platform_label === label).length;
      scope.add(new Option(label + " (" + count + ")", label));
    }
    platform.append(scope);
    const picker = document.createElement("label");
    picker.className = "chart-picker";
    picker.textContent = "Compare measurements";
    const select = document.createElement("select");
    function fillChoices() {
      select.replaceChildren(new Option("Choose an experiment", ""));
      const groups = new Map();
      for (const [key, chart] of choices) {
        if (scope.value && scope.value !== chart.platform_label) continue;
        if (!groups.has(chart.topic)) {
          const group = document.createElement("optgroup");
          group.label = chart.topic;
          groups.set(chart.topic, group);
          select.append(group);
        }
        groups.get(chart.topic).append(new Option(chart.title, key));
      }
    }
    fillChoices();
    scope.addEventListener("change", () => {
      const key = select.value;
      fillChoices();
      select.value = key && (!scope.value || data[key].platform_label === scope.value) ? key : select.options[1].value;
      select.dispatchEvent(new Event("change"));
    });
    picker.append(select);
    filters.append(platform, picker);
    const view = document.createElement("div");
    view.className = "chart-view";
    view.hidden = true;
    const note = document.createElement("p");
    note.className = "chart-note";
    note.setAttribute("role", "status");
    const original = document.createElement("a");
    original.className = "chart-original";
    const image = document.createElement("img");
    image.alt = "";
    original.append(image);
    const link = document.createElement("a");
    link.textContent = "Link to this chart";
    const permalink = key => "/CHARTS.html?chart=" + key + "#choose-a-chart";
    const table = document.createElement("table");
    table.className = "comparison";
    table.hidden = true;
    table.tabIndex = 0;
    const number = new Intl.NumberFormat("en-US", { maximumFractionDigits: 12 });
    const percent = new Intl.NumberFormat("en-US", { style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2 });
    select.addEventListener("change", () => {
      const key = select.value;
      const chart = data[key];
      view.hidden = table.hidden = !chart;
      if (!chart) return;
      original.href = image.src = "/assets/charts/" + key + ".svg";
      original.setAttribute("aria-label", "Open full SVG for " + chart.title);
      link.href = permalink(key);
      note.textContent = chart.note;
      table.replaceChildren();
      const caption = table.createCaption();
      const goal = document.createElement("strong");
      goal.textContent = chart.goal;
      caption.append(chart.platform_label + " · " + chart.title + " (" + chart.unit + "). ", goal, ". " + chart.why + " ");
      const finding = document.createElement("a");
      finding.href = chart.url;
      finding.textContent = "Read the finding";
      caption.append(finding, " · ", link);
      const header = table.createTHead().insertRow();
      for (const label of ["Input", ...chart.labels, "Change"]) {
        const cell = document.createElement("th");
        cell.scope = "col";
        cell.textContent = label;
        header.append(cell);
      }
      const body = table.createTBody();
      for (const [input, control, candidate] of chart.rows) {
        const row = body.insertRow();
        const name = document.createElement("th");
        name.scope = "row";
        name.textContent = input;
        row.append(name);
        row.insertCell().textContent = number.format(control);
        row.insertCell().textContent = number.format(candidate);
        row.insertCell().textContent = control ? percent.format((candidate - control) / control) : "Unchanged";
      }
    });
    view.append(note, original, table);
    chartIndex.nextElementSibling.after(filters, view);
    if (gallery) {
      const show = key => {
        if (scope.value && data[key].platform_label !== scope.value) {
          scope.value = "";
          fillChoices();
        }
        select.value = key;
        select.dispatchEvent(new Event("change"));
      };
      for (const anchor of document.querySelectorAll('article li a[href*="assets/charts/"]')) {
        const key = anchor.pathname.split("/").pop().replace(/\.svg$/, "");
        if (!Object.hasOwn(data, key)) continue;
        anchor.href = permalink(key);
        anchor.addEventListener("click", event => {
          if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          show(key);
          select.focus({ preventScroll: true });
          chartIndex.scrollIntoView();
        });
      }
      const key = new URLSearchParams(location.search).get("chart");
      show(Object.hasOwn(data, key) ? key : "expert-rows");
      select.addEventListener("change", () => {
        history.replaceState(null, "", select.value ? permalink(select.value) : "/CHARTS.html#choose-a-chart");
      });
      if (location.hash === "#choose-a-chart") chartIndex.scrollIntoView();
    }
  }).catch(() => { /* The decision table, charts and JSON link remain available offline. */ });
}

const toc = document.getElementById("toc");
if (toc) {
  const toggle = document.getElementById("toc-toggle");
  const contents = document.createElement("div");
  contents.className = "contents";
  toggle.parentElement.append(contents);
  contents.append(toggle, toc);
  const headings = Array.from(document.querySelectorAll("article h2[id], article h3[id]"));
  for (const heading of headings) {
    const link = document.createElement("a");
    link.href = "#" + heading.id;
    link.textContent = heading.textContent;
    if (heading.tagName === "H3") link.className = "subheading";
    link.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      toggle.setAttribute("aria-expanded", "false");
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
    });
    toc.append(link);
  }
  toggle.hidden = !toc.childElementCount;
  toggle.addEventListener("click", () => {
    toggle.setAttribute("aria-expanded", toggle.getAttribute("aria-expanded") !== "true");
    if (toggle.getAttribute("aria-expanded") === "true" &&
        innerHeight - toggle.getBoundingClientRect().bottom < 2 * toggle.offsetHeight) {
      toggle.scrollIntoView({ block: "start" });
    }
    fitContents();
    revealCurrent();
  });
  contents.addEventListener("keydown", event => {
    if (event.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
      toggle.setAttribute("aria-expanded", "false");
      toggle.focus();
    }
  });
  contents.addEventListener("focusout", event => {
    if (event.relatedTarget && !contents.contains(event.relatedTarget)) toggle.setAttribute("aria-expanded", "false");
  });
  let current;
  function fitContents() {
    if (toggle.getAttribute("aria-expanded") === "true") {
      toc.style.setProperty("--toc-top", toggle.getBoundingClientRect().bottom + "px");
    }
  }
  function revealCurrent() {
    if (!current || !toc.clientHeight || toc.contains(document.activeElement)) return;
    const bounds = toc.getBoundingClientRect();
    const row = current.getBoundingClientRect();
    if (row.top < bounds.top) toc.scrollTop += row.top - bounds.top;
    else if (row.bottom > bounds.bottom) toc.scrollTop += row.bottom - bounds.bottom;
  }
  function markSection() {
    fitContents();
    const top = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) + 1;
    let index = headings.findLastIndex(heading => heading.getBoundingClientRect().top <= top);
    // Short final sections cannot scroll all the way to the top.
    if (Math.ceil(scrollY + innerHeight) >= document.documentElement.scrollHeight) {
      const target = headings.findIndex(heading => heading.id === location.hash.slice(1));
      index = target >= index ? target : headings.length - 1;
    }
    const link = toc.children[index];
    if (link === current) return;
    current?.removeAttribute("aria-current");
    current = link;
    current?.setAttribute("aria-current", "location");
    revealCurrent();
  }
  window.addEventListener("scroll", markSection, { passive: true });
  window.addEventListener("hashchange", markSection);
  window.addEventListener("resize", markSection);
  window.addEventListener("load", markSection);
  markSection();
}
