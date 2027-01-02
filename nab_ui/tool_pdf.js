// tool_pdf.js — PDF Maker inside NAB: Make / Reorder / Settings.
window.TOOLS = window.TOOLS || {};
(function () {
  const { $, $$, esc, api, on, toast } = C;
  const S = { tab: "make", cfg: null, days: [], running: false, total: 0, el: null,
              path: "", items: [], pdfs: [], dups: [], filter: "all", excluded: new Set() };
  const lines = (t) => t.split("\n").map(s => s.trim()).filter(Boolean);
  const kvLines = (o, sep) => Object.keys(o).map(k => k + sep + (Array.isArray(o[k]) ? o[k].join(", ") : o[k])).join("\n");
  const order = () => S.items.map(i => i.rel);
  const excl = () => [...S.excluded];

  function mount(el) {
    S.el = el;
    el.innerHTML = '<div class="tk pdf"><div class="tk-tabs"><button data-k="make">Make PDFs</button><button data-k="reorder">Reorder</button><button data-k="set">Settings</button></div><div class="tk-body" id="pdBody"></div></div>';
    $$(".tk-tabs button", el).forEach(b => b.onclick = () => go(b.dataset.k));
    on("tool", (ev) => {
      if (ev.tool !== "pdf") return;
      const lg = $("#pdLog"), bar = $("#pdBar"), st = $("#pdSt"); if (!st) return;
      if (ev.ev === "scan") st.textContent = ev.text;
      if (ev.ev === "begin") { S.total = ev.total; st.textContent = "Building " + ev.total + " PDF(s)…"; if (bar) bar.style.width = "2%"; }
      if (ev.ev === "item") { if (bar) bar.style.width = Math.round(ev.n * 100 / ev.total) + "%"; st.textContent = "Progress " + ev.n + "/" + ev.total;
        if (lg) { const d = document.createElement("div"); d.className = "pd-l " + ev.level; d.textContent = (ev.level === "bad" ? "✕ " : ev.level === "warn" ? "! " : "✓ ") + ev.msg; lg.appendChild(d); lg.scrollTop = 1e9; } }
      if (ev.ev === "done") { S.running = false; ["#pdGo", "#pdQuick"].forEach(s2 => { const b = $(s2); if (b) b.disabled = false; });
        if (bar) bar.style.width = ev.total ? "100%" : "0";
        st.textContent = ev.msg || ("✓ " + ev.ok + "/" + ev.total + " done in " + ev.secs + "s");
        if (ev.msg) toast(ev.msg, "warn", 4000); else toast("PDFs ready ✓", "ok", 2500); }
    });
  }
  async function show() { go(S.tab); }
  function go(k) { S.tab = k; $$(".tk-tabs button", S.el).forEach(b => b.classList.toggle("on", b.dataset.k === k));
    (k === "make" ? vMake : k === "reorder" ? vReorder : vSet)(); }

  async function dayPicker() {
    const r = await api("pdf_days"); S.days = r.days || [];
    if (!S.path) S.path = S.days[0] ? S.days[0].path : r.today;
    return `<div class="card"><h4>Which day?</h4><div class="eod-g" id="pdDays">${S.days.length ? S.days.map(d => `<button class="chip${d.path === S.path ? " ok" : ""}" data-p="${esc(d.path)}">${d.label}${d.pdf ? " · PDF ✓" : ""}</button>`).join("") : '<span class="sub">No day folders found under ' + esc(r.base) + "</span>"}</div>
      <div class="field" style="margin-top:10px"><label>Folder</label><input id="pdPath" value="${esc(S.path)}"></div></div>`;
  }
  function bindDays(refresh) {
    $$("#pdDays .chip").forEach(b => b.onclick = () => { S.path = b.dataset.p; $("#pdPath").value = S.path; S.excluded.clear(); refresh(); });
    $("#pdPath").addEventListener("change", () => { S.path = $("#pdPath").value.trim(); S.excluded.clear(); refresh(); });
  }
  async function start(kind, name) {
    const lg = $("#pdLog"); if (lg) lg.innerHTML = "";
    const bar = $("#pdBar"); if (bar) bar.style.width = "0";
    const st = $("#pdSt"); if (st) st.textContent = "Starting…";
    ["#pdGo", "#pdQuick"].forEach(s2 => { const b = $(s2); if (b) b.disabled = true; });
    S.running = true;
    const x = await api(kind, { path: S.path, order: order(), exclude: excl(), name: name || "" });
    if (!x.ok) { toast(x.error, "error", 3500); S.running = false;
      ["#pdGo", "#pdQuick"].forEach(s2 => { const b = $(s2); if (b) b.disabled = false; });
      if (st) st.textContent = x.error; }
  }

  async function vMake() {
    $("#pdBody").innerHTML = await dayPicker() + `
      <div class="card"><div class="tk-foot" style="margin:0">
        <button class="btn pri pd-quick" id="pdQuick">Quick PDF — All Ready</button>
        <button class="btn" id="pdPrev">Preview</button><span class="grow"></span>
        <button class="btn" id="pdOpen">Open folder</button><button class="btn" id="pdGo">Make PDFs</button></div>
        <div class="sub" style="margin-top:8px">Quick PDF builds every category + combined PDF for the day in one click, in newspaper order. Use Reorder to drag pages first.</div></div>
      <div class="card" id="pdPv" style="display:none"></div>
      <div class="pd-prog"><div id="pdBar"></div></div><div id="pdSt" class="sub">Ready.</div><div id="pdLog" class="pd-log"></div>`;
    bindDays(preview);
    $("#pdPrev").onclick = preview;
    $("#pdOpen").onclick = async () => { const x = await api("pdf_open", { path: S.path }); if (!x.ok) toast(x.error, "error", 3000); };
    $("#pdGo").onclick = () => start("pdf_start");
    $("#pdQuick").onclick = () => start("pdf_quick");
    if (S.days.length) preview();
  }
  async function preview() {
    const pv = $("#pdPv"); if (!pv) return;
    const r = await api("pdf_preview", { path: S.path }); pv.style.display = "";
    if (!r.ok) { pv.innerHTML = '<span class="tag bad">' + esc(r.error) + "</span>"; return; }
    pv.innerHTML = r.items.length ? "<h4>" + r.items.length + " PDF(s) will be made</h4>" + r.items.map(i => `<div class="kv" style="grid-template-columns:1fr auto"><span>${esc(i.name)}</span><span class="tag">${i.pages} page${i.pages > 1 ? "s" : ""}</span></div>`).join("") : '<span class="tag warn">Nothing to make here — check the folder, or Categories / Blacklist in Settings.</span>';
  }

  async function vReorder() {
    $("#pdBody").innerHTML = await dayPicker() + `
      <div class="card"><div class="tk-foot" style="margin:0">
        <span id="pdChips">${["all", "blurry", "duplicate", "excluded"].map(f => `<button class="chip${S.filter === f ? " ok" : ""}" data-f="${f}">${f[0].toUpperCase() + f.slice(1)}</button>`).join(" ")}</span>
        <span class="grow"></span><span class="sub" id="pdCount"></span></div>
        <div class="sub" style="margin-top:6px">Drag pages into order. Click ✕ to exclude a page. Save builds only that PDF.</div></div>
      <div id="pdGrid" class="pd-grid"><span class="sub">Scanning…</span></div>
      <div class="card"><h4>Save</h4><div id="pdSaveList"></div>
        <div class="tk-foot"><button class="btn pri" id="pdQuick">Quick PDF — All Ready</button></div></div>
      <div class="pd-prog"><div id="pdBar"></div></div><div id="pdSt" class="sub">Ready.</div><div id="pdLog" class="pd-log"></div>`;
    bindDays(vReorder);
    $$("#pdChips .chip").forEach(b => b.onclick = () => { S.filter = b.dataset.f; drawGrid(); });
    $("#pdQuick").onclick = () => start("pdf_quick");
    const r = await api("pdf_scan", { path: S.path });
    if (!r.ok) { $("#pdGrid").innerHTML = '<span class="tag bad">' + esc(r.error) + "</span>"; return; }
    S.items = r.items; S.pdfs = r.pdfs; S.dups = r.duplicates;
    drawGrid(); drawSave();
  }
  function visible(it) {
    if (S.filter === "blurry") return it.blur_level === "blurry" || it.blur_level === "soft";
    if (S.filter === "duplicate") return it.duplicate;
    if (S.filter === "excluded") return S.excluded.has(it.rel);
    return true;
  }
  function drawGrid() {
    $$("#pdChips .chip").forEach(b => b.classList.toggle("ok", b.dataset.f === S.filter));
    const g = $("#pdGrid"); if (!g) return;
    const dupN = S.items.filter(i => i.duplicate).length;
    const blurN = S.items.filter(i => i.blur_level === "blurry").length;
    $("#pdCount").textContent = S.items.length + " pages · " + dupN + " duplicate · " + blurN + " blurry · " + S.excluded.size + " excluded";
    g.innerHTML = S.items.map((it, idx) => visible(it) ? `
      <div class="pd-cell${S.excluded.has(it.rel) ? " excl" : ""}" draggable="true" data-i="${idx}" title="${esc(it.rel)}">
        <img loading="lazy" src="/thumb?p=${encodeURIComponent(it.path)}&w=160" alt="">
        <div class="pd-badges">${it.duplicate ? '<span class="tag bad">duplicate</span>' : ""}${it.blur_level === "blurry" ? '<span class="tag warn">blurry</span>' : it.blur_level === "soft" ? '<span class="tag">soft</span>' : ""}</div>
        <div class="pd-name">${idx + 1}. ${esc(it.file)}</div>
        <div class="pd-cat">${esc(it.category)}</div>
        <button class="pd-x" data-rel="${esc(it.rel)}" title="Exclude / include">✕</button>
      </div>` : "").join("") || '<span class="sub">No pages match this filter.</span>';
    $$(".pd-cell", g).forEach(cell => {
      cell.ondragstart = (e) => e.dataTransfer.setData("text/plain", cell.dataset.i);
      cell.ondragover = (e) => e.preventDefault();
      cell.ondrop = (e) => { e.preventDefault();
        const from = +e.dataTransfer.getData("text/plain"), to = +cell.dataset.i;
        if (from === to) return;
        const [mv] = S.items.splice(from, 1); S.items.splice(to, 0, mv); drawGrid(); };
    });
    $$(".pd-x", g).forEach(b => b.onclick = () => {
      S.excluded.has(b.dataset.rel) ? S.excluded.delete(b.dataset.rel) : S.excluded.add(b.dataset.rel);
      drawGrid(); });
  }
  function drawSave() {
    const el = $("#pdSaveList"); if (!el) return;
    el.innerHTML = S.pdfs.map(p => `<div class="kv" style="grid-template-columns:1fr auto auto"><span>${esc(p.name)} <span class="sub">(${esc(p.kind)})</span></span><span class="tag">${p.pages} pages</span><button class="btn pd-save1" data-name="${esc(p.name)}">Save PDF</button></div>`).join("");
    $$(".pd-save1", el).forEach(b => b.onclick = () => start("pdf_save_one", b.dataset.name));
  }

  async function vSet() {
    const r = await api("pdf_config"), c = S.cfg = r.cfg;
    $("#pdBody").innerHTML = `<div class="card"><h4>Compression</h4>
      <label class="row"><input type="checkbox" id="cEn" ${c.compress_enabled ? "checked" : ""}> Compress images</label>
      <label class="row"><input type="checkbox" id="cSm" ${c.smart_compression ? "checked" : ""}> Smart (only images over 400 KB)</label>
      <div class="field"><label>Manual quality (when Smart is off): <b id="qV">${c.manual_quality}</b>%</label><input type="range" id="cQ" min="20" max="100" value="${c.manual_quality}"></div>
      <label class="row"><input type="checkbox" id="cOpen" ${c.auto_open ? "checked" : ""}> Open the folder when finished</label></div>
      <div class="card"><h4>Categories to process <span class="sub">(one per line)</span></h4><textarea id="cCat" rows="4">${esc(c.categories_to_process.join("\n"))}</textarea></div>
      <div class="card"><h4>Newspaper order <span class="sub">(top = first page)</span></h4><textarea id="cSort" rows="8">${esc(c.sort_order.join("\n"))}</textarea></div>
      <div class="card"><h4>File names for sub-folders <span class="sub">(Folder = name pattern, {date} is replaced)</span></h4><textarea id="cNames" rows="5">${esc(kvLines(c.custom_names, " = "))}</textarea>
        <div class="field"><label>Default pattern ({folder}, {date})</label><input id="cGen" value="${esc(c.generic_pattern)}"></div></div>
      <div class="card"><h4>Combined PDFs <span class="sub">(Name pattern = Folder, Folder, …)</span></h4><textarea id="cGrp" rows="4">${esc(kvLines(c.combined_groups, " = "))}</textarea>
        <h4 style="margin-top:10px">Only in combined PDF <span class="sub">(no own PDF)</span></h4><textarea id="cGo" rows="2">${esc(c.group_only.join("\n"))}</textarea></div>
      <div class="card"><h4>Skip these folders</h4><textarea id="cBl" rows="3">${esc(c.blacklist.join("\n"))}</textarea></div>
      <div class="tk-foot"><button class="btn" id="cReset">Reset to defaults</button><span class="grow"></span><button class="btn pri" id="cSave">Save settings</button></div>`;
    $("#cQ").oninput = () => $("#qV").textContent = $("#cQ").value;
    $("#cReset").onclick = async () => { if (!confirm("Reset PDF settings to defaults?")) return; await api("pdf_config_reset"); vSet(); toast("Reset ✓", "ok", 1500); };
    $("#cSave").onclick = async () => {
      const parse = (t) => { const o = {}; lines(t).forEach(l => { const i = l.indexOf("="); if (i > 0) o[l.slice(0, i).trim()] = l.slice(i + 1).trim(); }); return o; };
      const names = parse($("#cNames").value), grp = parse($("#cGrp").value); Object.keys(grp).forEach(k => grp[k] = grp[k].split(",").map(s => s.trim()).filter(Boolean));
      const cfg = { compress_enabled: $("#cEn").checked, smart_compression: $("#cSm").checked, manual_quality: +$("#cQ").value, auto_open: $("#cOpen").checked,
        categories_to_process: lines($("#cCat").value), sort_order: lines($("#cSort").value), custom_names: names, generic_pattern: $("#cGen").value.trim() || "{folder} {date}.pdf",
        combined_groups: grp, group_only: lines($("#cGo").value), blacklist: lines($("#cBl").value) };
      const x = await api("pdf_config_save", { cfg }); toast(x.ok ? "Saved ✓" : "Could not save", x.ok ? "ok" : "error", 2000); };
  }
  window.TOOLS.pdf = { mount, show };
})();
