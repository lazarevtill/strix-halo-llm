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
  let best;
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
    if (best && best.score >= score) continue;
    const index = position < 0 ? Math.max(0, body.indexOf(terms[0])) : position;
    const start = index > 60 ? body.lastIndexOf(" ", index - 40) + 1 : 0;
    const excerpt = section.text.slice(start, start + 160);
    const end = start + excerpt.length < body.length;
    best = { score, title: section.title, url: section.url,
      text: (start ? "…" : "") + (end ? excerpt.replace(/\s+\S*$/, "") + "…" : excerpt) };
  }
  if (best) return best;
  if (terms.every(term => guide.terms.includes(term))) {
    return { score: 0, title: guide.title, url: guide.url, text: guide.description };
  }
}

function plainText(text) {
  const entities = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'" };
  return text.replace(/&(?:amp|lt|gt|quot|#39);/g, value => entities[value]);
}

if (search) {
  const slots = document.getElementById("slots");
  const windowSize = document.getElementById("window");
  const reserve = document.getElementById("reserve");
  const generated = document.getElementById("generated");
  const decode = document.getElementById("decode");
  const ttft = document.getElementById("ttft");
  const measurements = [generated, decode, ttft];
  for (const control of [slots, windowSize, reserve, ...measurements]) control.disabled = false;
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
    const key = slots.value + "/" + windowSize.value;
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
  for (const control of [slots, windowSize, reserve]) control.addEventListener("change", updatePlan);
  updatePlan();

  const guides = Array.from(document.querySelectorAll(".entry"), entry => ({
    url: entry.pathname, title: entry.querySelector("strong").textContent,
    description: entry.querySelector("small").textContent, category: entry.closest(".group").querySelector("h3").textContent,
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
      if (hit) hits.push({ ...hit, source: hit.score ? guide.title : guide.category });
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
      excerpt.textContent = hit.text;
      body.append(title, excerpt);
      link.append(source, body);
      matches.append(link);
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

const toc = document.getElementById("toc");
if (toc) {
  const toggle = document.getElementById("toc-toggle");
  for (const heading of document.querySelectorAll("article h2[id], article h3[id]")) {
    const link = document.createElement("a");
    link.href = "#" + heading.id;
    link.textContent = heading.textContent;
    if (heading.tagName === "H3") link.className = "subheading";
    link.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      toggle.setAttribute("aria-expanded", "false");
      heading.tabIndex = -1;
    });
    toc.append(link);
  }
  toggle.hidden = !toc.childElementCount;
  toggle.addEventListener("click", () => {
    toggle.setAttribute("aria-expanded", toggle.getAttribute("aria-expanded") !== "true");
  });
  toc.parentElement.addEventListener("keydown", event => {
    if (event.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
      toggle.setAttribute("aria-expanded", "false");
      toggle.focus();
    }
  });
  function markSection() {
    for (const link of toc.children) {
      if (link.hash === location.hash) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
  }
  window.addEventListener("hashchange", markSection);
  markSection();
}
