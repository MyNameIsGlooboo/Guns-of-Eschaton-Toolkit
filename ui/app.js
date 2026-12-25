"use strict";

const $ = (id) => document.getElementById(id);
let data = null;
let stamp = ""; // of the save files shown on screen
let changes = emptyChanges();
let loadSeq = 0; // only the newest load may draw
let userLoads = 0; // loads the player asked for, still running
let redraw = false; // new art is waiting to be shown
let gameRunning = false;
let reviewing = false; // a review or save is in progress
let hasSlots = true;
let gameFound = true;
let tab = "inventory";
let unsaved = false; // what the app window was last told
let theme = ""; // the game art files the page is styled with
let artVersion = 0; // raised when icons are re-extracted, so the page fetches them again
let liveMemory = null;

const iconUrl = (name) => `game/icons/${name}?${artVersion}`;

// A white symbol cut from one of the game's icon sheets; art.css draws it.
function glyph(sheet, n) {
  const node = el("span", { className: "glyph " + sheet, ariaHidden: "true" });
  const side = sheet === "stats" ? 4 : 8;
  node.style.setProperty("--x", (n % side) / (side - 1) * 100 + "%");
  node.style.setProperty("--y", Math.floor(n / side) / (side - 1) * 100 + "%");
  return node;
}
const CATEGORY_GLYPHS = { Bullets: 6, Consumables: 0, "Key items": 1, Codex: 7, Guns: 9, Clothing: 11 };
const STAT_GLYPHS = { HP: ["stats", 0], Stamina: ["stats", 1], Powder: ["stats", 2], EstusHP: ["stats", 0], EstusPowder: ["stats", 2], EstusLevel: ["cats", 0] };
const CHEAT_GLYPHS = { god: 0, stamina: 1, powder: 2, items: 4, speed: 5, carry: 3, loot: 15, fly: 6 };

function applyTheme(names) {
  if (!names || names.join(" ") === theme) return;
  theme = names.join(" ");
  document.documentElement.dataset.art = theme;
  if (names.includes("logo.png")) $("logo").replaceChildren(el("img", { src: "game/theme/logo.png", alt: "Guns of Eschaton" }));
}

// A yes or no question in the toolkit's own style. The page keeps running behind it.
function ask(title, text, action, cancel = "Cancel") {
  if ($("ask").open || $("dialog").open || $("diff").open) return Promise.resolve(false);
  $("ask-title").textContent = title;
  $("ask-text").textContent = text;
  $("ask-ok").textContent = action;
  $("ask-cancel").textContent = cancel;
  $("ask").returnValue = "";
  $("ask").showModal();
  return new Promise((done) => $("ask").addEventListener("close", () => done($("ask").returnValue === "ok"), { once: true }));
}

const TITLES = { inventory: "Inventory", character: "Character", backups: "Backups", cheats: "Live cheats", graphics: "Settings" };

function drawMast() {
  $("mast").dataset.scene = tab;
  setText("page-title", TITLES[tab]);
  const carried = data ? data.items.filter((i) => i.amount > 0).length : 0;
  const level = data?.stats.find((s) => s.key === "HeroLevel")?.value;
  setText("summary", tab === "backups" ? "A backup is made before every save."
    : tab === "cheats" ? "While the game is running."
    : tab === "graphics" ? "Kept every time you play."
    : !data ? "" : tab === "character" ? (level ? `Level ${level}` : "") : `${carried} items carried`);
  const memory = tab === "graphics" ? null : tab === "cheats" ? liveMemory : data?.memory;
  $("mast-memory").hidden = memory === null || memory === undefined;
  if (!$("mast-memory").hidden) {
    const text = Number(memory).toLocaleString("en-US");
    if ($("mast-memory").querySelector("b").textContent !== text) $("mast-memory").querySelector("b").textContent = text;
  }
}

function emptyChanges() { return { memory: null, stats: {}, weapons: {}, items: {}, add: {} }; }

async function api(name, ...args) {
  if (window.pywebview && window.pywebview.api) return window.pywebview.api[name](...args);
  const res = await fetch("/api/" + name, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(args) });
  return res.json();
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

let infoTimer = 0;

function toast(id, text) {
  $(id).querySelector("span").textContent = text;
  $(id).hidden = !text;
}

// A passing message. It never removes an error.
function note(text) {
  toast("info", text);
  clearTimeout(infoTimer);
  if (text) infoTimer = setTimeout(() => toast("info", ""), 8000);
}

// The answer to something the player did: replaces what is shown. Errors stay until dismissed.
function say(text, error = false) {
  toast("error", error ? text : "");
  note(error ? "" : text);
}

function payload() {
  return { ...changes, add: Object.values(changes.add) };
}

function changeCount() {
  return (changes.memory === null ? 0 : 1) + ["stats", "weapons", "items", "add"].reduce((t, k) => t + Object.keys(changes[k]).length, 0);
}

const changesText = (n) => n + (n === 1 ? " change" : " changes");

function pending() {
  const n = changeCount();
  $("bar").hidden = n === 0;
  $("count").textContent = changesText(n) + " not saved yet" + (gameRunning ? ". Quit the game to save." : "");
  $("review").disabled = gameRunning || reviewing;
  $("discard").disabled = reviewing;
  if (unsaved !== n > 0) { // the app window asks before closing
    unsaved = n > 0;
    api("set_unsaved", unsaved);
  }
}

// A number box that records its value in `changes` only while it differs from the save.
function numberBox(original, current, min, max, label, record, lowest = "") {
  const input = el("input", { type: "number", min, max, value: current ?? original, ariaLabel: label });
  input.classList.toggle("wide", max > 9999);
  input.classList.toggle("changed", current !== undefined && current !== null);
  input.addEventListener("change", () => {
    let v = Math.round(Number(input.value));
    let hint = "";
    // an emptied box goes back to the save's value, even one outside the limits
    if (input.value === "" || Number.isNaN(v) || v === original) v = original;
    else if (v > max) { v = max; hint = `Highest is ${max}.`; }
    else if (v < min) { v = min; hint = lowest || `Lowest is ${min}.`; }
    input.value = v;
    const box = input.closest(".card")?.querySelector(".hint");
    if (box) box.textContent = hint;
    record(v === original ? null : v);
    input.classList.toggle("changed", v !== original);
    pending();
  });
  return el("span", { className: "field" }, input, el("small", { className: "was", textContent: "was " + original }));
}

const keep = (map, key) => (v) => { if (v === null) delete map[key]; else map[key] = v; };

function card(title, note, control, cls = "", icon = null, tags = []) {
  const picture = icon ? [el("img", { src: iconUrl(icon), alt: "", loading: "lazy" })] : [];
  return el("div", { className: "card " + cls, title: note }, ...picture,
    el("div", { className: "text" }, title, ...tags.map((t) => el("span", { className: "tag", textContent: t })),
      el("small", { className: "note", textContent: note }), el("small", { className: "hint", ariaLive: "polite" })), control);
}

const CATEGORY_ORDER = ["Bullets", "Consumables", "Throwables and traps", "Flasks", "Guns", "Gun mods", "Enchantments",
  "Melee", "Clothing", "Talismans", "Gris-gris", "Prayers", "Abilities", "Recollections", "Tools", "Medallion photos",
  "Other", "Key items", "Codex", "Story"];
const rank = (c) => (CATEGORY_ORDER.indexOf(c) + 1 || CATEGORY_ORDER.indexOf("Other") + 1);

const FILLABLE = ["Bullets", "Consumables", "Throwables and traps"];
const FILL = 99;

// raises what you own to FILL; nothing is lowered, and nothing is saved before the review
function fillButton(group) {
  const button = el("button", { className: "fill", textContent: `Fill to ${FILL}`, ariaLabel: `Fill ${group} to ${FILL}` });
  button.addEventListener("click", () => {
    for (const item of data.items) {
      if (item.category === group && item.amount > 0 && (changes.items[item.id] ?? item.amount) < FILL) changes.items[item.id] = FILL;
    }
    renderItems();
    pending();
  });
  return button;
}

// for items you either own or not: a yes/no button instead of a number
function ownedButton(original, current, label, record, locked) {
  const button = el("button", { type: "button", className: "owned", ariaLabel: label, disabled: locked });
  button.title = locked ? "Equipped. Unequip it in game to remove it." : "";
  let value = current ?? original;
  const draw = () => {
    button.textContent = value ? "Owned" : "No";
    button.setAttribute("aria-pressed", String(Boolean(value)));
    button.classList.toggle("changed", value !== original);
  };
  button.addEventListener("click", () => {
    value = value ? 0 : 1;
    record(value === original ? null : value);
    draw();
    pending();
  });
  draw();
  return el("span", { className: "field" }, button);
}

function renderItems() {
  const query = $("search").value.trim().toLowerCase();
  const showMissing = $("missing").checked;
  const matches = (i) => (i.name + " " + i.row).toLowerCase().includes(query);
  const unowned = data.addable.map((i) => ({ ...i, amount: 0, addable: true }));
  const owned = (i) => i.amount > 0 || i.id in changes.items;
  let items = data.items.filter((i) => showMissing || owned(i));
  if (showMissing) items = items.concat(unowned);
  items = items.filter(matches);
  items.sort((a, b) => rank(a.category) - rank(b.category) || a.name.localeCompare(b.name));

  const root = $("items");
  root.replaceChildren();
  let group = null, grid = null, count = null;
  for (const item of items) {
    if (item.category !== group) {
      group = item.category;
      grid = el("div", { className: "grid" });
      const warn = item.risky ? el("small", { className: "warn", textContent: "Changing these can break quests or story progress." }) : "";
      count = el("span", { className: "count" });
      const symbol = group in CATEGORY_GLYPHS ? [glyph("cats", CATEGORY_GLYPHS[group])] : [];
      const guns = group === "Guns" && items.some((i) => i.category === "Guns" && i.icon);
      const heading = el("h3", {}, ...symbol, group, count);
      heading.dataset.name = group;
      if (FILLABLE.includes(group)) heading.append(fillButton(group));
      root.append(el("div", { className: guns ? "group guns" : "group" }, heading, warn, grid));
    }
    count.textContent = Number(count.textContent) + 1;
    const record = item.addable
      ? (v) => { if (v === null) delete changes.add[item.id]; else changes.add[item.id] = { table: item.table, row: item.row, amount: v }; }
      : keep(changes.items, item.id);
    const current = item.addable ? changes.add[item.id]?.amount : changes.items[item.id];
    const box = item.single && item.amount <= 1
      ? ownedButton(item.amount, current, "Own " + item.name, record, Boolean(item.equipped))
      : numberBox(item.amount, current, item.equipped ? 1 : 0, data.amountMax, "Amount of " + item.name, record,
        item.equipped ? "Equipped, so the lowest is 1. Unequip it in game to remove it." : "");
    const tags = item.equipped ? ["Equipped"] : item.amount === 0 ? ["Not owned"] : [];
    const made = card(item.name, item.description, box, item.amount === 0 ? "none" : "", item.icon, tags);
    if (!item.icon && item.category in CATEGORY_GLYPHS) made.prepend(glyph("cats", CATEGORY_GLYPHS[item.category]));
    grid.append(made);
  }

  renderCategories();

  // what the current filters hide, with a way out
  const hidden = showMissing ? 0 : data.items.filter((i) => !owned(i) && matches(i)).length + unowned.filter(matches).length;
  const button = (text, act) => {
    const b = el("button", { textContent: text });
    b.addEventListener("click", () => { act(); renderItems(); $("search").focus(); });
    return b;
  };
  const showAll = () => { $("missing").checked = true; };
  if (!items.length) {
    root.append(el("p", { textContent: showMissing ? "No items match. " : "No items you own match. " }));
    if (hidden) root.lastChild.append(button(`Show ${hidden} you don't own`, showAll), " ");
    if (query) root.lastChild.append(button("Clear search", () => { $("search").value = ""; }));
  } else if (hidden && query) {
    root.append(el("p", { textContent: `${hidden} more among items you don't own. ` }, button("Show", showAll)));
  }
}

// the list at the side only scrolls to a category; nothing is hidden
function renderCategories() {
  $("cats").replaceChildren(...[...$("items").querySelectorAll(".group h3")].map((heading) => {
    const name = heading.dataset.name;
    const b = el("button", { type: "button", textContent: name });
    b.addEventListener("click", () => heading.scrollIntoView({ behavior: "smooth", block: "start" }));
    return b;
  }));
}

function renderCharacter() {
  const stats = $("stats");
  const memory = card("Memory", "The currency you spend on levels and shops.",
    numberBox(data.memory, changes.memory, 0, data.memoryMax, "Memory", (v) => { changes.memory = v; }), "stat");
  const coin = el("span", { className: "glyph memory", ariaHidden: "true" });
  memory.prepend(coin);
  stats.replaceChildren(memory);
  for (const s of data.stats) {
    const row = card(s.label, "Now " + s.value,
      numberBox(s.value, changes.stats[s.key], s.min, s.max, s.label, keep(changes.stats, s.key)), "stat");
    if (s.key === "HeroLevel") row.prepend(el("span", { className: "glyph level", ariaHidden: "true" }));
    else if (s.key in STAT_GLYPHS) row.prepend(glyph(...STAT_GLYPHS[s.key]));
    stats.append(row);
  }
  setText("hero-level", String(data.stats.find((s) => s.key === "HeroLevel")?.value ?? ""));
  $("upgrades").hidden = !data.weapons.length;
  $("upgrades").classList.toggle("guns", data.weapons.some((w) => w.icon));
  $("weapons").replaceChildren(...data.weapons.map((w) => card(w.name, "Upgrade level, now " + w.value,
    numberBox(w.value, changes.weapons[w.tag], 0, w.max, "Level of " + w.name, keep(changes.weapons, w.tag)), "", w.icon)));
}

// never redraw under the player's hands
const busy = () => $("dialog").open || $("diff").open || $("ask").open || document.activeElement?.type === "number";

// keepChanges: show the save again without dropping edits. auto: nobody asked for this load.
async function load(keepChanges = false, auto = false) {
  const slot = $("slot").value;
  if (!keepChanges || (data && String(data.slot) !== slot)) { changes = emptyChanges(); pending(); keepChanges = false; }
  if (slot === "") return;
  const seq = ++loadSeq;
  if (!auto) userLoads++;
  try {
    // taken before reading: a write during the read is then noticed next time
    const seen = stampOf(await api("status"), slot);
    if (seq !== loadSeq) return;
    const res = await api("load", Number(slot));
    if (seq !== loadSeq || (auto && busy())) return;
    if (res.error) {
      if (auto) return; // the game may be halfway through writing; try again later
      data = null; stamp = ""; $("items").replaceChildren(); $("stats").replaceChildren(); $("weapons").replaceChildren();
      return say(res.error, true);
    }
    data = res;
    stamp = seen;
    redraw = false;
    if (keepChanges) rebaseChanges();
    renderItems();
    renderCharacter();
    drawMast();
    if (tab === "backups") showBackups();
  } finally {
    if (!auto) userLoads--;
  }
}

// Unsaved edits of items the game has since added or removed move to the right list.
function rebaseChanges() {
  const owned = new Set(data.items.map((i) => i.id));
  for (const [id, add] of Object.entries(changes.add)) {
    if (owned.has(id)) { changes.items[id] = add.amount; delete changes.add[id]; }
  }
  for (const id of Object.keys(changes.items)) if (!owned.has(id)) delete changes.items[id];
  pending();
}

function stampOf(status, slot = $("slot").value) {
  return status.slots?.find((s) => String(s.slot) === slot)?.stamp ?? "";
}

function showSlots(slots) {
  const chosen = $("slot").value;
  const options = slots.map((x) => el("option", { value: x.slot, textContent: `Slot ${x.slot + 1} (saved ${x.modified})` }));
  if (options.map((o) => o.textContent).join() === [...$("slot").options].map((o) => o.textContent).join()) return;
  $("slot").replaceChildren(...options);
  if (slots.some((x) => String(x.slot) === chosen)) $("slot").value = chosen;
  else if (slots.length) $("slot").value = [...slots].sort((a, b) => b.modified.localeCompare(a.modified))[0].slot;
}

function showTab() {
  for (const b of document.querySelectorAll("nav button")) {
    b.classList.toggle("active", b.dataset.tab === tab);
    if (b.dataset.tab === tab) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  }
  const empty = !hasSlots && (tab === "inventory" || tab === "character");
  $("no-save").hidden = !empty;
  for (const name of ["inventory", "character", "cheats", "graphics", "backups"]) $("tab-" + name).hidden = name !== tab || empty;
  $("slotbar").hidden = tab === "cheats" || tab === "graphics";
  $("filters").hidden = tab !== "inventory" || empty;
  $("no-game").hidden = gameFound;
  drawMast();
}

function applyStatus(s) {
  gameRunning = s.gameRunning;
  gameFound = s.gameFound;
  hasSlots = s.slots.length > 0;
  $("version").textContent = "v" + s.version;
  $("running").hidden = !s.gameRunning;
  $("backup-now").disabled = !hasSlots;
  applyTheme(s.theme);
  showSlots(s.slots);
  showTab();
  pending();
}

async function refreshStatus() {
  const s = await api("status");
  if (s.error) return say(s.error, true);
  applyStatus(s);
}

let watching = false;
async function watchSave() {
  if (watching || userLoads) return;
  watching = true;
  try {
    const s = await api("status");
    if (s.error || userLoads) return;
    const located = s.gameFound && !gameFound; // the player started the game and that showed where it is
    applyStatus(s);
    if (located) { loadArt(); redraw = true; }
    if (busy()) return;
    if (data && !s.slots.some((x) => x.slot === data.slot)) {
      say(`Slot ${data.slot + 1} no longer exists.`, true);
      data = null;
      return await load();
    }
    const changed = stampOf(s) !== stamp;
    if (!changed && !redraw) return;
    await load(data !== null, true);
    if (changed && stampOf(s) === stamp) note("The game saved. This page now shows the new save.");
  } finally {
    watching = false;
  }
}

const KINDS = { auto: "Before a save", manual: "Made by you", before_restore: "Before a restore", before_import: "Before installing a shared save", before_delete: "Before a delete" };

async function showSlotList() {
  const s = await api("status");
  if (s.error) return say(s.error, true);
  $("slots").replaceChildren(...s.slots.map((slot) => {
    const name = `Slot ${slot.slot + 1}`;
    const act = (text, run) => {
      const b = el("button", { textContent: text, disabled: s.gameRunning, title: s.gameRunning ? "Quit the game first." : "" });
      b.addEventListener("click", async () => { if (await run()) { await showSlotList(); watchSave(); showBackups(); } });
      return b;
    };
    const copy = act("Duplicate", async () => {
      const r = await api("duplicate_slot", slot.slot);
      say(r.error || "", Boolean(r.error));
      if (!r.error) note(`${name} copied to slot ${r.slot + 1}.`);
      return !r.error;
    });
    const remove = act("Delete", async () => {
      if (!await ask(`Delete ${name}?`, "Its character and world are removed. A backup is made first, so you can restore it below.", "Delete")) return false;
      const r = await api("delete_slot", slot.slot);
      say(r.error || "", Boolean(r.error));
      if (!r.error) { $("all-slots").checked = true; note(`${name} deleted.`); }
      return !r.error;
    });
    return el("tr", {}, el("td", { textContent: name }), el("td", { textContent: slot.modified }),
      el("td", { className: "actions" }, copy, remove));
  }));
}

async function showBackups() {
  const res = await api("backups");
  if (res.error) return say(res.error, true);
  const slot = $("slot").value === "" ? null : Number($("slot").value);
  const all = slot === null || $("all-slots").checked;
  const list = res.backups.filter((b) => all || b.slot === slot);
  $("all-slots-label").hidden = slot === null;
  $("backup-now").textContent = slot === null ? "Back up now" : `Back up slot ${slot + 1} now`;
  $("no-backups").hidden = list.length > 0;
  $("no-backups").textContent = (all ? "No backups yet." : `No backups of slot ${slot + 1} yet.`) + " One is made before every save.";
  const head = el("tr", {}, el("th", { textContent: "Saved at" }), ...(all ? [el("th", { textContent: "Slot" })] : []),
    el("th", { textContent: "Reason" }), el("th", {}, el("span", { className: "hidden-label", textContent: "Action" })));
  $("backups").replaceChildren(...(list.length ? [head] : []), ...list.map((b) => {
    const button = el("button", { textContent: "Restore", disabled: gameRunning, ariaLabel: `Restore slot ${b.slot + 1} from ${b.when}` });
    button.addEventListener("click", async () => {
      const unsavedHere = () => data && b.slot === data.slot && changeCount();
      const lost = unsavedHere() ? " Unsaved changes on this page are dropped." : "";
      if (!await ask(`Restore slot ${b.slot + 1}?`, `The save is replaced with the backup from ${b.when}. The current save is backed up first.${lost}`, "Restore")) return;
      const open = !data || b.slot === data.slot; // the page may have moved on while asking
      const r = await api("restore", b.id);
      if (r.error) return say(r.error, true);
      say("Backup restored.");
      if (open) await load();
      showBackups();
    });
    const changed = el("button", { textContent: "Changes", ariaLabel: `Changes since ${b.when}` });
    changed.addEventListener("click", () => compare(b));
    return el("tr", { className: b.kind }, el("td", {}, b.when, el("small", { textContent: ago(b.when) })),
      ...(all ? [el("td", { textContent: "Slot " + (b.slot + 1) })] : []),
      el("td", { textContent: KINDS[b.kind] || b.kind }), el("td", {}, changed, " ", button));
  }));
}

async function compare(b) {
  const res = await api("compare", b.id);
  if (res.error) return say(res.error, true);
  if ($("ask").open || $("dialog").open || $("diff").open) return;
  $("diff-note").textContent = res.lines.length ? `Slot ${b.slot + 1}: ${b.when} compared with the save now.`
    : "The save is the same as this backup.";
  $("diff-lines").replaceChildren(...res.lines.map((l) => el("tr", {}, el("td", { textContent: l.label }),
    el("td", {}, el("span", { className: "old", textContent: l.old }), el("span", { ariaHidden: "true", textContent: " → " }),
      el("span", { className: "hidden-label", textContent: " to " }), el("b", { textContent: l.new })))));
  $("diff").showModal();
  $("diff-box").scrollTop = 0;
}

$("share-pack").addEventListener("click", async () => {
  if ($("slot").value === "") return;
  const res = await api("export_slot", Number($("slot").value));
  if (res.error) return say(res.error, true);
  say("Packed: " + res.path);
});

$("share-pick").addEventListener("click", async () => {
  const res = await api("pick_shared");
  if (res.error) return say(res.error, true);
  if (!res.ok) return;
  // the open slot; with no save yet, the first one
  const slot = $("slot").value === "" ? 0 : Number($("slot").value);
  const taken = $("slot").value === "" ? "" : ` It replaces slot ${slot + 1}, which is backed up first.`;
  const text = `${res.name}: hero level ${res.level}, ${res.memory} Memory.${taken}`;
  if (!await ask(`Install into slot ${slot + 1}?`, text, "Install")) return;
  const r = await api("install_shared", slot);
  if (r.error) return say(r.error, true);
  say(`Installed into slot ${slot + 1}.`);
  await refreshStatus();
  await load();
  showBackups();
});

function ago(when) {
  const minutes = Math.round((Date.now() - new Date(when.replace(" ", "T"))) / 60000);
  const [n, unit] = minutes < 60 ? [minutes, "minute"] : minutes < 1440 ? [Math.round(minutes / 60), "hour"] : [Math.round(minutes / 1440), "day"];
  return n < 1 ? "just now" : `${n} ${unit}${n === 1 ? "" : "s"} ago`;
}

const clicked = {}; // cheat -> when its box was clicked; the game needs a moment to answer
let working = false; // installing or uninstalling
let pollError = "";

function setText(id, text) { // only on change, so a screen reader is not told twice
  if ($(id).textContent !== text) $(id).textContent = text;
}

function cheatState(s) {
  if (!s.gameFound) return ["Game not found", "Choose the folder where the game is installed."];
  if (s.elsewhere) return ["Installed elsewhere", `Cheats are in ${s.elsewhere}. Uninstall them before installing here.`];
  if (!s.installed) return ["Not installed", "Install the cheats once:"];
  if (!s.healthy) return ["Needs repair", "Some cheat files are missing. Quit the game and click Repair cheats."];
  if (!s.connected) return ["Waiting for the game", "Start the game and load your save. This page connects by itself."];
  return ["Connected", s.hero ? "Cheats are ready." : "Waiting for your character to load."];
}

// "god on" from the mod reads as "God mode on"
function modMessage(s) {
  const m = s.message.match(/^(\w+) (on|off)$/);
  const named = m && s.switches.find((c) => c.key === m[1]);
  return named ? `${named.label} ${m[2]}` : s.message.charAt(0).toUpperCase() + s.message.slice(1);
}

function switchCard(c) {
  const box = el("input", { type: "checkbox", disabled: true, ariaLabel: c.label });
  box.setAttribute("role", "switch");
  box.dataset.key = c.key;
  box.addEventListener("change", async () => {
    clicked[c.key] = Date.now();
    if (!await cheat("set", c.key + "=" + (box.checked ? 1 : 0))) { box.checked = !box.checked; delete clicked[c.key]; }
  });
  const symbol = c.key in CHEAT_GLYPHS ? glyph("stats", CHEAT_GLYPHS[c.key]) : el("span", { className: "glyph memory", ariaHidden: "true" });
  return el("label", { className: "card switch" }, symbol,
    el("div", { className: "text" }, c.label, el("span", { className: "tag", textContent: "Num " + c.hotkey }),
      el("small", { className: "note", textContent: c.note })),
    el("span", { className: "state", ariaHidden: "true" }), box);
}

async function showCheats() {
  const s = await api("cheat_status");
  if (s.error) { // the same failure every poll is told once, so Dismiss works
    if (s.error !== pollError) say(s.error, true);
    pollError = s.error;
    return;
  }
  pollError = "";
  const [badge, text] = cheatState(s);
  setText("cheat-badge", badge);
  setText("cheat-text", text);
  $("cheat-steps").hidden = !s.gameFound || s.installed || Boolean(s.elsewhere);
  liveMemory = s.connected ? s.memory : null;
  drawMast();
  $("cheat-strip").classList.toggle("live", s.connected);
  $("cheat-last").textContent = s.connected && s.message ? "Last: " + modMessage(s) : "";
  $("cheat-last").className = s.message.startsWith("error:") ? "warn" : "";
  $("cheat-update").hidden = !s.update;
  $("cheat-choose").hidden = s.gameFound;
  $("cheat-install").textContent = !s.installed ? "Install cheats" : !s.healthy ? "Repair cheats" : "Update cheats";
  $("cheat-install").hidden = !s.gameFound || Boolean(s.elsewhere) || (s.installed && s.healthy && !s.update);
  $("cheat-uninstall").hidden = !s.installed && !s.elsewhere;
  $("cheat-install").disabled = $("cheat-uninstall").disabled = working || gameRunning;
  if (!$("switches").children.length) $("switches").replaceChildren(...s.switches.map(switchCard));
  for (const box of $("switches").querySelectorAll("input")) {
    box.disabled = !s.connected;
    if (Date.now() - (clicked[box.dataset.key] || 0) > 3000) box.checked = s.on.includes(box.dataset.key);
  }
  for (const b of document.querySelectorAll("[data-cheat]")) b.disabled = !s.connected || (b.hasAttribute("data-needs-hero") && !s.hero);
}

async function cheat(command, arg = "") {
  const r = await api("cheat_send", command, arg);
  say(r.error || "", Boolean(r.error));
  return !r.error;
}

const graphicsLabels = {};
let graphics = { values: {}, game: {} }; // what is kept, and what the game has
let drafts = {}; // changes not saved yet; "" means stop keeping that option
let turtleDraft = null; // the volume slider, when moved and not saved

function graphicsRow(option) {
  graphicsLabels[option.name] = option.label;
  const select = el("select", { ariaLabel: option.label },
    el("option", { value: "", textContent: "Game's choice" }),
    ...option.choices.map(([v, label]) => el("option", { value: v, textContent: label })));
  select.dataset.name = option.name;
  select.addEventListener("change", () => {
    drafts[option.name] = select.value;
    if ((graphics.values[option.name] || "") === select.value) delete drafts[option.name];
    drawGraphics();
  });
  return el("label", { className: "card" }, el("div", { className: "text", textContent: option.label }), select);
}

// The game's menu has one choice that sets every quality level; here it fills the same rows.
const QUALITY_ROWS = '#graphics-groups select[data-name^="sg."]:not([data-name="sg.ResolutionQuality"])';

function presetRow(option) {
  const select = el("select", { id: "graphics-preset", ariaLabel: "Graphics quality preset" },
    el("option", { value: "", textContent: "Custom" }),
    ...option.choices.map(([v, label]) => el("option", { value: v, textContent: label })));
  select.addEventListener("change", () => {
    if (!select.value) return drawGraphics();
    for (const row of document.querySelectorAll(QUALITY_ROWS)) {
      drafts[row.dataset.name] = select.value;
      if (graphics.values[row.dataset.name] === select.value) delete drafts[row.dataset.name];
    }
    drawGraphics();
  });
  return el("label", { className: "card" }, el("div", { className: "text", textContent: "Graphics quality preset" }), select);
}

function drawGraphics() {
  const shown = (name) => name in drafts ? drafts[name] || graphics.game[name] || ""
    : graphics.values[name] || graphics.game[name] || "";
  for (const select of document.querySelectorAll("#graphics-groups select[data-name]")) {
    const name = select.dataset.name;
    if (document.activeElement !== select || name in drafts) {
      select.value = shown(name);
      if (select.selectedIndex < 0) select.value = ""; // a value the list does not have
    }
    select.classList.toggle("changed", name in drafts);
    select.closest(".card").classList.toggle("kept", Boolean(graphics.values[name]));
    // borderless always has the monitor's size, so the game locks the list and so does this page
    if (name === "screen.size") {
      select.disabled = shown("screen.mode") === "1";
      select.title = select.disabled ? "Windowed borderless uses your monitor's resolution." : "";
    }
    if (name === "r.VSync") {
      select.disabled = shown("screen.mode") === "2";
      select.title = select.disabled ? "The game has no vertical sync in a window." : "";
    }
  }
  const levels = new Set([...document.querySelectorAll(QUALITY_ROWS)].map((s) => s.value));
  $("graphics-preset").value = levels.size === 1 ? [...levels][0] : "";
  const volume = turtleDraft ?? graphics.turtle ?? 100;
  $("turtle").value = volume;
  $("turtle").classList.toggle("changed", turtleDraft !== null);
  setText("turtle-value", volume + "%");
  for (const button of document.querySelectorAll("[data-window]")) button.disabled = !graphics.connected;
  setText("window-report", !graphics.connected ? "To use these, start the game with the latest script from the Cheats page."
    : (graphics.message || "").startsWith("window:") ? "The game reports " + graphics.message : "");
  const unsaved = Object.keys(drafts).length > 0 || turtleDraft !== null;
  $("graphics-save").disabled = $("graphics-discard").disabled = !unsaved;
  $("graphics-reset").disabled = !unsaved && !Object.keys(graphics.values).length && (graphics.turtle ?? 100) === 100;
}

async function saveGraphics(values, volume, done) {
  let r = await api("graphics_save", values);
  if (!r.error && volume !== null) r = await api("turtle_volume", volume);
  if (r.error) return say(r.error, true);
  drafts = {};
  turtleDraft = null;
  graphics.values = values;
  if (volume !== null) graphics.turtle = volume;
  drawGraphics();
  note(done);
}

async function showGraphics() {
  const s = await api("graphics_status");
  if (s.error) return say(s.error, true);
  graphics = s;
  if (!$("graphics-groups").children.length) {
    $("graphics-groups").replaceChildren(...s.groups.flatMap((g) => [el("h3", { textContent: g.title }),
      el("div", { className: "grid" },
        ...(g.title === "Graphics quality" ? [presetRow(g.options[0])] : []), ...g.options.map(graphicsRow))]));
  }
  drawGraphics();
  const ready = s.installed && s.healthy && !s.update;
  setText("graphics-state", !ready ? "These need the toolkit's script in the game. Install or update it on the Cheats page. Your choices are saved now."
    : s.connected ? "The game is running. Saved changes apply in a few seconds." : "Saved changes apply when you play.");
  $("graphics-setup").hidden = ready;
  const failed = s.graphicsFailed.map((n) => graphicsLabels[n] || n);
  $("graphics-failed").hidden = !failed.length;
  setText("graphics-failed", "The game did not take: " + failed.join(", "));
}

$("graphics-save").addEventListener("click", () => {
  const values = { ...graphics.values, ...drafts };
  for (const name in values) if (!values[name]) delete values[name];
  saveGraphics(values, turtleDraft, "Settings saved.");
});
for (const button of document.querySelectorAll("[data-window]")) {
  button.addEventListener("click", async () => {
    const r = await api("window_repair", button.dataset.window);
    if (r.error) return say(r.error, true);
    delete drafts["screen.mode"];
    delete drafts["screen.size"];
    note("Sent to the game.");
    showGraphics();
  });
}
$("turtle").addEventListener("input", () => {
  const value = Number($("turtle").value);
  turtleDraft = value === (graphics.turtle ?? 100) ? null : value;
  drawGraphics();
});
$("graphics-discard").addEventListener("click", () => { drafts = {}; turtleDraft = null; drawGraphics(); });
$("graphics-reset").addEventListener("click", async () => {
  if (await ask("Reset to default?", "The toolkit stops setting any graphics option, and the turtle goes back to full volume. The game keeps the graphics it has now, and you change them in its own menu.", "Reset")) {
    saveGraphics({}, 100, "The toolkit no longer changes your game's settings.");
  }
});

let reviewed = null; // exactly what the dialog shows: {slot, changes}

async function review() {
  if (!data) return;
  reviewing = true;
  pending();
  try {
    await watchSave(); // compare against what the game saved last
    if (gameRunning) return;
    if (!data || $("slot").value !== String(data.slot)) return await load();
    const slot = data.slot;
    const sent = JSON.parse(JSON.stringify(payload()));
    const res = await api("review", slot, sent);
    if (res.error) return say(res.error, true);
    if ($("ask").open || data?.slot !== slot) return;
    reviewed = { slot, changes: sent };
    const value = (l) => l.old === null ? [el("b", { textContent: "Add " + l.new })]
      : l.item && l.new === 0 ? [el("b", { textContent: "Remove" }), ` (had ${l.old})`]
      : [el("span", { className: "old", textContent: l.old }), el("span", { ariaHidden: "true", textContent: " → " }),
        el("span", { className: "hidden-label", textContent: " to " }), el("b", { textContent: l.new })];
    const shown = [...res.lines].sort((a, b) => Boolean(b.risky) - Boolean(a.risky));
    $("lines").replaceChildren(...shown.map((l) => el("tr", {},
      el("td", {}, l.label, ...(l.risky ? [el("span", { className: "tag risky", textContent: "Can break quests" })] : [])),
      el("td", {}, ...value(l)))));
    $("risk-warning").hidden = !res.lines.some((l) => l.risky);
    $("dialog").returnValue = "";
    $("dialog").showModal();
    $("lines-box").scrollTop = 0;
  } finally {
    reviewing = false;
    pending();
  }
}

$("dialog").addEventListener("close", async () => {
  const sent = reviewed;
  reviewed = null;
  if (!sent || $("dialog").returnValue !== "save") return;
  reviewing = true;
  pending();
  try {
    const r = await api("save", sent.slot, sent.changes);
    if (r.error) return say(r.error, true);
    await load();
    say("Saved. A backup of the old save is in Backups.");
  } finally {
    reviewing = false;
    pending();
  }
});

document.querySelectorAll("nav button").forEach((button) => button.addEventListener("click", () => {
  tab = button.dataset.tab;
  showTab();
  window.scrollTo(0, 0);
  if (tab === "backups") { showSlotList(); showBackups(); }
  if (tab === "cheats") showCheats();
  if (tab === "graphics") showGraphics();
}));
$("graphics-setup").addEventListener("click", () => document.querySelector('nav [data-tab="cheats"]').click());
$("dismiss").addEventListener("click", () => toast("error", ""));
$("all-slots").addEventListener("change", showBackups);
document.querySelectorAll("[data-folder]").forEach((b) => b.addEventListener("click", () => api("open_folder", b.dataset.folder)));
document.querySelectorAll("[data-cheat]").forEach((b) => b.addEventListener("click", () => cheat(b.dataset.cheat, b.dataset.arg || "")));
for (const action of ["install", "uninstall"]) {
  const button = $("cheat-" + action);
  button.addEventListener("click", async () => {
    working = true;
    button.disabled = true;
    $("cheat-busy").hidden = false;
    try {
      const r = await api("cheat_" + action);
      const left = r.left?.length ? " Left in the game folder because the toolkit did not make them: " + r.left.join(", ") : "";
      say(r.error || "Done." + left, Boolean(r.error));
    } finally {
      working = false;
      $("cheat-busy").hidden = true;
    }
    showCheats();
  });
}
async function gameChosen() {
  say("Game folder set.");
  await refreshStatus();
  await load(true);
  loadArt();
  showCheats();
}

// Asked at start while the game is not found. Skip leaves the save editor usable.
async function askGame() {
  let text = "The toolkit did not find the game. Choose the folder where it is installed to get item names, "
    + "pictures, every gun and the cheats.";
  while (!gameFound && await ask("Where is Guns of Eschaton?", text, "Choose folder", "Skip")) {
    const r = await api("choose_game");
    if (r.ok && !r.error) return gameChosen();
    if (r.error) text = r.error;
  }
}
document.querySelectorAll(".choose-game").forEach((button) => button.addEventListener("click", async () => {
  const r = await api("choose_game");
  if (r.error) return say(r.error, true);
  if (r.ok) await gameChosen();
}));
$("search").addEventListener("input", () => data && renderItems());
$("missing").addEventListener("change", () => data && renderItems());
$("slot").addEventListener("change", async () => {
  const wanted = $("slot").value;
  if (data && changeCount()) {
    $("slot").value = data.slot; // until the answer, the page still shows this slot
    if (!await ask("Switch slot?", `The unsaved changes of slot ${data.slot + 1} will be dropped.`, "Switch")) return;
    if (![...$("slot").options].some((o) => o.value === wanted)) return;
    $("slot").value = wanted;
  }
  say("");
  load();
});
$("reload").addEventListener("click", async () => {
  say("");
  const found = await api("find_game");
  await refreshStatus();
  await load(true);
  if (found.ok) loadArt();
});
$("discard").addEventListener("click", async () => {
  const n = changeCount();
  if (await ask("Discard changes?", `${changesText(n)} will be dropped.`, "Discard")) load();
});
$("review").addEventListener("click", review);
$("backup-now").addEventListener("click", async () => {
  if ($("slot").value === "") return;
  const slot = Number($("slot").value);
  const r = await api("backup_now", slot);
  if (r.error) return say(r.error, true);
  say(`Slot ${slot + 1} is backed up.`);
  showBackups();
});

// Game art appears as soon as it has been extracted; the page works without it.
async function loadArt() {
  const slow = setTimeout(() => { $("art-loading").hidden = false; }, 400);
  let res;
  try {
    res = await api("art");
  } finally {
    clearTimeout(slow);
    $("art-loading").hidden = true;
  }
  if (res.error) return say("Game art could not be read: " + res.error, true);
  if (res.warning) say(res.warning, true);
  applyTheme(res.theme);
  if (!res.fresh) return;
  artVersion++;
  redraw = true; // the next check draws the icons, when nothing is being typed
  watchSave();
}

let update = null; // the newer release, once GitHub has answered

async function checkUpdate() {
  const res = await api("update_check");
  if (res.error) return;
  $("update-toggle").checked = res.enabled !== false;
  update = res.available ? res : null;
  $("update").hidden = !update;
  if (update) setText("update-text", `Version ${update.latest} is out. You have ${update.current}.`);
}

$("update-notes").addEventListener("click", async () => {
  if (update && await ask(`Version ${update.latest}`, update.notes || "No notes for this release.", "Download")) await api("open_release_page");
});
$("update-download").addEventListener("click", async () => {
  const res = await api("open_release_page");
  if (res.error) say(res.error, true);
});
$("update-skip").addEventListener("click", async () => {
  await api("update_prefs", null, update.latest);
  $("update").hidden = true;
});
$("update-later").addEventListener("click", () => { $("update").hidden = true; });
$("update-toggle").addEventListener("change", async () => {
  const on = $("update-toggle").checked;
  await api("update_prefs", on, null);
  if (on) checkUpdate(); else $("update").hidden = true;
});

async function start() {
  try {
    await refreshStatus();
    await load();
  } finally {
    $("loading").hidden = true;
  }
  loadArt();
  checkUpdate();
  setInterval(() => { if (!$("tab-cheats").hidden) showCheats(); if (!$("tab-graphics").hidden) showGraphics(); }, 1500);
  setInterval(watchSave, 2000);
  window.addEventListener("focus", watchSave);
  askGame();
}
// pywebview adds its API after the page loads. A plain browser (--serve) never does.
let started = false;
function startOnce() { if (!started) { started = true; start(); } }
window.addEventListener("pywebviewready", startOnce);
setTimeout(startOnce, 1500);
