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

if (search) {
  const slots = document.getElementById("slots");
  const windowSize = document.getElementById("window");
  const reserve = document.getElementById("reserve");
  const generated = document.getElementById("generated");
  const decode = document.getElementById("decode");
  const ttft = document.getElementById("ttft");
  const measurements = [generated, decode, ttft];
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
      " tokens per slot take " + duration + " to generate.";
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
  function markSection() {
    for (const link of toc.children) {
      if (link.hash === location.hash) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
  }
  window.addEventListener("hashchange", markSection);
  markSection();
}
