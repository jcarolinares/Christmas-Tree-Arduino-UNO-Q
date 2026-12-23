const $ = id => document.getElementById(id);
const hex = a => "0x" + a.toString(16).toUpperCase().padStart(2, "0");
const ROWS = 5, POSITIONS = 15, W = 12, H = 8, PX = 10;
const LED_ON = getComputedStyle(document.documentElement).getPropertyValue("--led").trim();

let state = null;
let catalog = null;
let selected = null; // position (1-15) being edited, or null for the whole tree

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
}

let toastTimer = null;
function toast(msg) {
  $("toast").textContent = msg;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 6000);
}

// Every action answers with the new state, or with an error to show
async function api(path, params = {}) {
  try {
    const query = new URLSearchParams(params).toString();
    const res = await fetch(path + (query ? "?" + query : ""));
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    if (data.ok === false) toast(data.error || "That didn't work");
    if (data.addresses) { state = data; render(); }
    return data;
  } catch (e) {
    $("status").textContent = "Lost connection to the tree";
    return null;
  }
}

// ---- drawing matrices: 24 hex digits, one byte per column, bit 0 = top
function drawMatrix(canvas, cols) {
  if (canvas.dataset.cols === cols) return;
  canvas.dataset.cols = cols;
  const g = canvas.getContext("2d");
  g.clearRect(0, 0, canvas.width, canvas.height);
  for (let x = 0; x < W; x++) {
    const b = parseInt(cols.substr(x * 2, 2), 16);
    for (let y = 0; y < H; y++) {
      g.fillStyle = b >> y & 1 ? LED_ON : "#1d2430";
      g.fillRect(x * PX + 1, y * PX + 1, PX - 2, PX - 2);
    }
  }
}

function newCanvas() {
  const c = document.createElement("canvas");
  c.width = W * PX;
  c.height = H * PX;
  return c;
}

const matrixEls = [];
function buildTree() {
  // Drawn from the top; position 1 is at the bottom and 15 the top
  for (let r = 1; r <= ROWS; r++) {
    let pos = POSITIONS + 1 - r * (r + 1) / 2;
    const row = document.createElement("div");
    row.className = "tree-row";
    for (let i = 0; i < r; i++, pos++) {
      const el = document.createElement("button");
      const p = pos;
      el.className = "matrix";
      el.append(newCanvas());
      el.insertAdjacentHTML("beforeend", `<span class="pos">${p}</span>`);
      el.addEventListener("click", () => clickMatrix(p));
      row.append(el);
      matrixEls[p - 1] = el;
    }
    $("tree").append(row);
  }
}

function clickMatrix(p) {
  if (state && state.numbering) { giveNumber(p); return; }
  selected = selected === p ? null : p;
  if (selected && $("tab-animations").hidden && $("tab-setup").hidden) openTab("animations");
  render();
}

function followTree() {
  const source = new EventSource("/live");
  source.onmessage = e => matrixEls.forEach((el, i) => drawMatrix(el.firstChild, e.data.substr(i * W * 2, W * 2)));
}

// ---- previews
const previews = [];
function buildCatalog() {
  $("scenes").innerHTML = "";
  for (const [key, s] of [["mix", { name: "A different one on each" }], ...Object.entries(catalog.scenes)]) {
    const b = document.createElement("button");
    b.dataset.show = key === "mix" ? "mix" : "scene:" + key;
    b.textContent = s.name;
    b.addEventListener("click", () => { selected = null; api("/show", { show: b.dataset.show }); });
    $("scenes").append(b);
  }
  const mix = document.createElement("button");
  mix.textContent = "Shuffle";
  mix.addEventListener("click", () => { selected = null; api("/shuffle"); });
  $("scenes").append(mix);

  $("tiles").innerHTML = "";
  previews.length = 0;
  for (const [key, tile] of Object.entries(catalog.tiles)) {
    const b = document.createElement("button");
    b.className = "tile";
    b.dataset.tile = key;
    const c = newCanvas();
    b.append(c, tile.name);
    b.addEventListener("click", () => selected
      ? api("/mix", { position: selected, name: key })
      : api("/show", { show: "tile:" + key }));
    $("tiles").append(b);
    previews.push([c, tile.frames]);
  }
  const chosen = state ? state.voice_song : "";
  $("voice-song").innerHTML = `<option value="">A random one</option>` +
    Object.entries(catalog.songs).map(([key, name]) => `<option value="${esc(key)}">${esc(name)}</option>`).join("");
  $("voice-song").value = chosen;
  $("songs").innerHTML = "";
  for (const [key, name] of Object.entries(catalog.songs)) {
    const li = document.createElement("li");
    li.dataset.song = key;
    li.innerHTML = `<span>${esc(name)}</span>${catalog.imported.includes(key) ? `<button data-remove aria-label="Remove ${esc(name)}">Remove</button>` : ""}<button></button>`;
    const remove = li.querySelector("[data-remove]");
    if (remove) remove.addEventListener("click", async () => {
      const data = await api("/song/remove", { song: key });
      if (data && data.ok) loadCatalog();
    });
    li.lastChild.addEventListener("click", () => state.playing === key ? api("/song/stop") : api("/song/play", { song: key }));
    $("songs").append(li);
  }
}

let previewFrame = 0;
setInterval(() => {
  if ($("tab-animations").hidden || document.hidden) return;
  previewFrame++;
  for (const [c, frames] of previews) drawMatrix(c, frames[previewFrame % frames.length]);
}, 100);

// ---- rendering the state
function showName(show) {
  if (show === "mix") return "A different animation on each matrix";
  const [kind, key] = show.split(":");
  return (kind === "scene" ? catalog.scenes : catalog.tiles)[key].name;
}

// Don't move a control the user is touching
function setValue(el, value) {
  if (document.activeElement === el || el.dataset.busy) return;
  if (el.type === "checkbox") el.checked = value; else el.value = value;
}

function render() {
  if (!state || !catalog) return;
  const s = state;
  const onTree = s.addresses.filter(a => s.matrices.includes(a)).length;
  $("status").textContent = !s.bridge ? "The board's microcontroller isn't answering"
    : s.numbering ? `Set-up: ${s.numbered.filter(Boolean).length} of ${POSITIONS} matrices have a number`
    : `${onTree} of ${POSITIONS} matrices · buzzer ${s.buzzer ? "ready" : "not found"} · buttons ${s.buttons ? "ready" : "not found"}`;
  $("now").textContent = s.numbering || s.numbers ? "Showing position numbers"
    : !s.on && s.show === "scene:santa_ride" ? showName(s.show)
    : s.on ? showName(s.show) + (s.playing ? ` · ♪ ${catalog.songs[s.playing]}` : "") : "Lights are off";
  $("lights").textContent = s.on ? "Lights off" : "Lights on";

  matrixEls.forEach((el, i) => {
    const missing = s.numbering ? !s.numbered[i] : !s.matrices.includes(s.addresses[i]);
    el.classList.toggle("missing", missing);
    el.classList.toggle("waiting", s.numbering && s.given === i + 1);
    el.classList.toggle("selected", selected === i + 1);
    el.setAttribute("aria-label", `Position ${i + 1}, ${hex(s.addresses[i])}, ${missing ? "not connected" : "connected"}`);
    el.title = `Position ${i + 1} · ${hex(s.addresses[i])}${missing ? " · not connected" : ""}`;
  });

  $("tree").classList.toggle("from-right", s.first_side === "right");
  setValue($("first-side"), s.first_side);
  setValue($("auto"), s.auto);
  setValue($("auto-sec"), s.auto_sec);
  setValue($("speed"), s.speed);
  $("speed-val").textContent = `${$("speed").value}%`;
  setValue($("greeting"), s.greeting);
  setValue($("listening"), s.listening);
  setValue($("voice-action"), s.voice_action);
  setValue($("voice-song"), s.voice_song);
  setValue($("voice-santa"), s.voice_santa ? "1" : "0");
  $("voice-surprise").hidden = s.voice_action !== "surprise";
  setValue($("confidence"), s.confidence);
  $("confidence-val").textContent = `${$("confidence").value}%`;
  setValue($("numbers"), s.numbers);
  $("heard").textContent = s.heard ? `Heard ${s.heard} ${s.heard === 1 ? "time" : "times"} since the app started.` : "Not heard yet since the app started.";

  renderTarget(s);
  document.querySelectorAll("[data-show]").forEach(b => b.setAttribute("aria-pressed", s.show === b.dataset.show));
  document.querySelectorAll("[data-tile]").forEach(b => b.setAttribute("aria-pressed",
    selected ? s.mix[selected - 1] === b.dataset.tile : s.show === "tile:" + b.dataset.tile));

  $("buzzer-note").textContent = s.buzzer ? "" : "Connect a Modulino Buzzer to hear the songs, then scan again in Set up.";
  document.querySelectorAll("#songs li").forEach(li => {
    const playing = s.playing === li.dataset.song;
    li.classList.toggle("playing", playing);
    li.lastChild.textContent = playing ? "Stop" : "Play";
    li.lastChild.setAttribute("aria-label", `${playing ? "Stop" : "Play"} ${catalog.songs[li.dataset.song]}`);
  });
  renderGuide(s);
  renderDevices(s);
}

function setHtml(el, html) {
  if (el.dataset.html === html) return false;
  el.dataset.html = html;
  el.innerHTML = html;
  return true;
}

function renderTarget(s) {
  setHtml($("target"), selected
    ? `<span>Choosing for <strong>matrix ${selected}</strong></span><button data-act="all">Choose for the whole tree</button>`
    : `<span>Choosing for the <strong>whole tree</strong>. Click a matrix to change only that one.</span>`);
}
$("target").addEventListener("click", e => {
  if (e.target.dataset.act === "all") { selected = null; render(); }
});

// Where a position is, in words: "bottom row, 2nd from the left". Counted from the side where number 1 is
function place(p) {
  const rows = ["bottom row", "2nd row from the bottom", "3rd row from the bottom", "4th row from the bottom"];
  if (p === POSITIONS) return "the top of the tree";
  let row = 0, first = 1;
  while (p >= first + ROWS - row) { first += ROWS - row; row++; }
  const n = p - first + 1, size = ROWS - row;
  const [start, end] = state.first_side === "right" ? ["right", "left"] : ["left", "right"];
  const side = n === 1 ? `first on the ${start}` : n === size ? `last on the ${end}` : `${["", "", "2nd", "3rd", "4th"][n]} from the ${start}`;
  return `${rows[row]}, ${side}`;
}

const giveNumber = n => api("/number", { number: n });

function renderGuide(s) {
  const left = s.numbered.map((ok, i) => ok ? 0 : i + 1).filter(Boolean);
  const next = left[0];
  const pad = `<div class="pad">${s.numbered.map((ok, i) => {
    const n = i + 1, now = s.given === n;
    return `<button data-number="${n}" class="${now ? "now-given" : ok ? "done" : n === next ? "next" : ""}" aria-label="Number ${n}${ok ? ", already given" : ""}">${n}${ok ? "<small>✓</small>" : ""}</button>`;
  }).join("")}</div>`;
  const step = (n, title, text) => `<p class="step">Step ${n} of 3</p><h3>${title}</h3>${text}`;
  let body;
  if (!s.numbering) {
    const ready = s.addresses.map((a, i) => s.matrices.includes(a) ? i + 1 : 0).filter(Boolean);
    const missing = s.addresses.map((a, i) => s.matrices.includes(a) ? 0 : i + 1).filter(Boolean);
    const allDone = !left.length;
    body = `${ready.length === POSITIONS ? '<p class="ready">All 15 matrices are connected and working.</p>'
      : allDone ? `<h3>Now connect all 15 together</h3><p>Put each number in its place on the tree.</p><p>${ready.length ? `Working: <strong>${ready.join(", ")}</strong>` : "None connected yet"}.<br>Still missing: <strong>${missing.join(", ")}</strong>.</p>`
      : `<p>Every matrix needs its own number. New ones all start the same, so they copy each other until you number them.</p>
         <p>You'll connect them <strong>one at a time, alone</strong>, and press the number you want. ${left.length < POSITIONS ? `${POSITIONS - left.length} already have one.` : ""}</p>`}
      <div class="row"><button class="${allDone ? "" : "primary"}" data-act="start">${allDone ? "Number a matrix again" : left.length < POSITIONS ? "Continue numbering" : "Start numbering"}</button>
      ${left.length < POSITIONS ? '<button data-act="restart">Forget all numbers and start over</button>' : ""}</div>
      <p class="note">Do several matrices show the same number? Start numbering again to fix them.</p>`;
  } else {
    if (s.matrices.length > 1) {
      body = step(1, "Too many matrices connected", "<p>Unplug matrices until <strong>only one</strong> is left. The buzzer and buttons can stay.</p>");
    } else if (!s.matrices.length) {
      body = left.length
        ? step(1, "Connect one matrix, alone", "<p>Only <strong>one</strong>. All the other matrices stay unplugged, including the ones you've already numbered. The buzzer and buttons can stay.</p><p class=\"waiting-line\">Waiting for a matrix…</p>")
        : `<p class="ready">All 15 matrices have a number.</p><p>Press Finish, then connect them all together.</p>`;
    } else if (!s.given) {
      body = step(2, "Press the number for this matrix", `<p>The matrix is showing a <strong>?</strong>. If more than one shows it, unplug the others first.</p>${pad}
        ${next ? `<p class="note">Next free number: ${next} (${place(next)}).</p>` : ""}`);
    } else {
      body = step(3, `This matrix is now number ${s.given}`, `<p>1. Write <strong>${s.given}</strong> on the back. Its place: ${place(s.given)}.<br>2. <strong>Unplug it.</strong><br>3. ${left.length ? "Connect the next matrix, alone." : "That was the last one. Press Finish."}</p>
        <details><summary>Wrong number?</summary><p>Press the right one:</p>${pad}</details>`);
    }
    body += `<div class="row"><button data-act="stop"${left.length ? "" : ' class="primary"'}>${left.length ? "Stop, continue later" : "Finish"}</button></div>`;
  }
  setHtml($("guide"), body);
}
$("guide").addEventListener("click", async e => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.number) {
    $("guide").querySelectorAll("button").forEach(x => { x.disabled = true; });
    await giveNumber(b.dataset.number);
    $("guide").querySelectorAll("button").forEach(x => { x.disabled = false; });
  }
  if (b.dataset.act === "start") api("/numbering", { on: 1 });
  if (b.dataset.act === "stop") api("/numbering", { on: 0 });
  if (b.dataset.act === "restart") api("/numbering/restart");
});

function addressNote(s, n) {
  if (s.matrices.includes(n)) return " (in use)";
  const pos = s.addresses.indexOf(n) + 1;
  return pos ? ` (number ${pos})` : "";
}

// Rebuilt only when something changed, so it never wipes what the user is typing
function renderDevices(s) {
  const rows = s.matrices.map(a => {
    const pos = s.addresses.indexOf(a) + 1;
    return `<div class="device" data-addr="${a}">
      <span class="addr">${hex(a)}${pos ? ` <small>number ${pos}</small>` : ""}</span>
      <div class="controls">
        <button data-act="identify">Identify</button>
        <label class="switch"><input type="checkbox" data-act="flip"${pos && s.flipped[pos - 1] ? " checked" : ""}${pos ? "" : " disabled"}> Upside down</label>
        <select class="pick-addr" data-act="pick" aria-label="New address for ${hex(a)}">
          <option value="">New address…</option>
          ${Array.from({ length: POSITIONS }, (_, i) => 0x51 + i).map(n =>
            `<option value="${n}"${s.matrices.includes(n) ? " disabled" : ""}>${hex(n)}${addressNote(s, n)}</option>`).join("")}
          <option value="57"${s.matrices.includes(0x39) ? " disabled" : ""}>0x39 (factory)</option>
          <option value="other">Type another…</option>
        </select>
        <input class="new-addr" placeholder="0x20" aria-label="Type the new address for ${hex(a)}" maxlength="4" hidden>
        <button data-act="change" disabled>Change</button>
      </div></div>`;
  }).join("");
  setHtml($("devices"), rows || "<p>No matrices found. Check the cable from the board to the first one.</p>");
}

$("devices").addEventListener("click", async e => {
  const row = e.target.closest(".device");
  if (!row) return;
  const addr = Number(row.dataset.addr);
  if (e.target.dataset.act === "identify") api("/identify", { addr });
  if (e.target.dataset.act === "change") {
    const pick = row.querySelector(".pick-addr").value;
    const text = row.querySelector(".new-addr").value.trim().replace(/^0x/i, "");
    const next = pick !== "other" ? Number(pick) : /^[0-9a-f]{1,2}$/i.test(text) ? parseInt(text, 16) : NaN;
    if (!(next >= 0x08 && next <= 0x77)) { toast("Type an address between 0x08 and 0x77, such as 0x20"); return; }
    e.target.disabled = true;
    const data = await api("/set_address", { cur: addr, new: next });
    e.target.disabled = false;
    if (data && data.ok) toast(`${hex(addr)} is now ${hex(next)}`);
  }
});
$("devices").addEventListener("change", e => {
  const row = e.target.closest(".device");
  const addr = Number(row.dataset.addr);
  if (e.target.dataset.act === "pick") {
    row.querySelector(".new-addr").hidden = e.target.value !== "other";
    row.querySelector("[data-act=change]").disabled = !e.target.value;
  }
  if (e.target.dataset.act === "flip") api("/flip", { position: state.addresses.indexOf(addr) + 1, on: e.target.checked ? 1 : 0 });
});

// ---- controls
function openTab(name) {
  document.querySelectorAll("nav button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach(t => { t.hidden = t.id !== "tab-" + name; });
}
document.querySelectorAll("nav button").forEach(b => b.addEventListener("click", () => openTab(b.dataset.tab)));

function slider(id, send) {
  let timer = null;
  $(id).addEventListener("input", () => {
    $(id).dataset.busy = "1";
    $(id + "-val").textContent = `${$(id).value}%`;
    clearTimeout(timer);
    timer = setTimeout(async () => { await send(); delete $(id).dataset.busy; }, 250);
  });
}
const sendVoice = () => api("/voice", { listening: $("listening").checked ? 1 : 0, confidence: $("confidence").value, action: $("voice-action").value, song: $("voice-song").value, santa: $("voice-santa").value });
const sendAuto = () => api("/auto", { on: $("auto").checked ? 1 : 0, sec: $("auto-sec").value || 20 });

slider("speed", () => api("/speed", { value: $("speed").value }));
slider("confidence", sendVoice);
$("listening").addEventListener("change", sendVoice);
$("voice-action").addEventListener("change", sendVoice);
$("voice-song").addEventListener("change", sendVoice);
$("voice-santa").addEventListener("change", sendVoice);
$("auto").addEventListener("change", sendAuto);
$("auto-sec").addEventListener("change", sendAuto);
$("lights").addEventListener("click", () => api("/lights", { on: state && state.on ? 0 : 1 }));
$("surprise").addEventListener("click", () => api("/surprise"));
$("voice-test").addEventListener("click", () => api("/voice/test"));
$("first-side").addEventListener("change", async () => {
  await api("/first_side", { side: $("first-side").value });
  loadCatalog(); // the previews face the other way
});
$("rescan").addEventListener("click", () => api("/scan"));
$("numbers").addEventListener("change", () => api("/numbers", { on: $("numbers").checked ? 1 : 0 }));
$("greeting-form").addEventListener("submit", async e => {
  e.preventDefault();
  $("greeting").blur();
  const data = await api("/greeting", { text: $("greeting").value });
  if (data && data.ok) { toast("Message saved"); loadCatalog(); }
});

$("import-form").addEventListener("submit", async e => {
  e.preventDefault();
  const data = await api("/song/import", { rtttl: $("import-text").value, name: $("import-name").value });
  if (!data || !data.ok) return;
  $("import-form").reset();
  await loadCatalog();
  toast(`${data.name} added`);
});

async function loadCatalog() {
  try {
    catalog = await (await fetch("/catalog")).json();
    buildCatalog();
    render();
  } catch (e) {
    setTimeout(loadCatalog, 2000);
  }
}

buildTree();
loadCatalog();
followTree();
api("/state");
setInterval(() => { if (!document.hidden) api("/state"); }, 1000);
