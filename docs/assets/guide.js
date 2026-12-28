"use strict";
const search = document.getElementById("search");
document.addEventListener("keydown", event => {
  if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey ||
      event.target.closest("input,select,textarea,[contenteditable]")) return;
  event.preventDefault();
  if (search) search.focus();
  else location.href = "/#search";
});

if (search) {
  const slots = document.getElementById("slots");
  const windowSize = document.getElementById("window");
  const reserve = document.getElementById("reserve");
  function updatePlan() {
    const size = Number(windowSize.value);
    for (const option of reserve.options) option.disabled = Number(option.value) >= size;
    if (Number(reserve.value) >= size) reserve.value = "2048";
    const input = size - Number(reserve.value);
    document.getElementById("room").textContent = input.toLocaleString("en-US");
    document.getElementById("pool").textContent = (size * Number(slots.value)).toLocaleString("en-US");
    const lanes = document.getElementById("lanes");
    lanes.style.setProperty("--portion", (100 * input / size) + "%");
    Array.from(lanes.children).forEach((row, i) => { row.hidden = i >= Number(slots.value); });
  }
  for (const control of [slots, windowSize, reserve]) control.addEventListener("change", updatePlan);
  updatePlan();

  const entries = Array.from(document.querySelectorAll(".entry"));
  const groups = Array.from(document.querySelectorAll(".group"));
  const status = document.getElementById("status");
  let scope = "titles and keywords";
  function filter() {
    const terms = search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    let count = 0;
    for (const item of entries) {
      const text = (item.textContent + " " + item.dataset.terms).toLowerCase();
      item.hidden = !terms.every(word => text.includes(word));
      if (!item.hidden) count++;
    }
    for (const group of groups) group.hidden = !group.querySelector(".entry:not([hidden])");
    status.textContent = !terms.length ? "" : count ?
      count + (count === 1 ? " guide" : " guides") + " matching " + scope + "." :
      "No matches in " + scope + ". Try a shorter flag or clear the search.";
  }
  search.addEventListener("input", filter);
  search.addEventListener("keydown", event => {
    if (event.key === "Escape") { search.value = ""; filter(); }
    if (event.key === "Enter") entries.find(item => !item.hidden)?.click();
  });
  if (location.hash === "#search") search.focus();
  window.addEventListener("hashchange", () => { if (location.hash === "#search") search.focus(); });
  filter();
  fetch("/search.json").then(response => response.json()).then(guides => {
    const index = new Map(guides.map(guide => [guide.url, guide.text]));
    for (const entry of entries) entry.dataset.terms += " " + (index.get(entry.pathname) || "");
    scope = "full text";
    filter();
  }).catch(() => { /* The static directory still contains titles, summaries and keywords. */ });
}

const toc = document.getElementById("toc");
if (toc) {
  for (const heading of document.querySelectorAll("article h2[id]")) {
    const link = document.createElement("a");
    link.href = "#" + heading.id;
    link.textContent = heading.textContent;
    toc.append(link);
  }
}
