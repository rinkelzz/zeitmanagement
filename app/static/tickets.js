"use strict";
// Helpdesk: Ticketliste, Ticketansicht mit Verlauf, Antworten, Anhängen und Stoppuhr; Verwaltung der Formular-Links.
// Nutzt die Hilfen aus app.js ($, $$, api, url, authHeaders, esc, state, isTeam, isAdmin, okMsg, downloadFile, store, modOn)
// und die Stoppuhr aus times.js (TM, startTimer, stopTimer, elapsed, hmsStr, hmStr).

const TK = { view: null, projectId: null, categoryId: null, cats: [], snippets: null, q: "", list: [], counts: {}, projects: [], people: [], open: null, detail: null,
             replyKind: "reply", pending: [], onSite: false, tick: null, thumbs: {} };
const TK_VIEWS = { inbox: "Unzugeordnet", new: "Neu", mine: "Mir zugewiesen", open: "Alle offenen", wait: "Wartet auf Rückmeldung", done: "Erledigt" };
const TK_ICON = { new: "", mine: "👤 ", open: "📋 ", wait: "⏳ ", done: "✓ " };
const TK_SRC = { form: "📝 Formular", manual: "✍️ Von Hand", mail: "✉️ E-Mail", portal: "👤 Portal", app: "🧩 App-Hilfe" };
const TK_STATUS = { new: "Neu", open: "In Arbeit", wait: "Wartet", done: "Erledigt" };
const TK_PRIO = { 1: "Dringend", 2: "Hoch", 3: "Normal" };

function tkAge(iso) {
  if (!iso) return "";
  const min = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (min < 1) return "gerade eben";
  if (min < 60) return `vor ${min} Min.`;
  if (min < 24 * 60) return `vor ${Math.round(min / 60)} Std.`;
  if (min < 48 * 60) return "gestern";
  if (min < 7 * 24 * 60) return `vor ${Math.round(min / 1440)} Tagen`;
  return deDate(iso.slice(0, 10)).slice(0, 6);
}
const tkHm = (sec) => `${Math.floor(sec / 3600)}:${p2(Math.floor(sec / 60) % 60)}`;
const tkTimes = () => modOn("times");
const tkBoss = () => isAdmin() || !isTeam();

// ---------- Liste ----------
async function loadTickets() {
  if (TK.view == null && TK.projectId == null) {
    const saved = store.get("tkView") || "";
    if (saved.startsWith("p:")) TK.projectId = Number(saved.slice(2)); else TK.view = TK_VIEWS[saved] ? saved : (isTeam() ? "mine" : "open");
  }
  if (TK.view === "mine" && !isTeam()) TK.view = "open";
  if (TK.view === "inbox" && !tkBoss()) TK.view = "open";
  if (tkBoss() && TK.imapOn == null) { try { TK.imapOn = (await api("helpdesk/imap")).enabled; } catch (e) { TK.imapOn = false; } }
  const [projects, people, cats] = await Promise.all([api("projects"), api("people").catch(() => []), api("helpdesk/categories").catch(() => [])]);
  TK.cats = cats;
  TK.projects = projects.filter(p => p.kind === "project" && !p.archived);
  TK.people = people;
  if (TK.projectId != null && !TK.projects.find(p => p.id === TK.projectId)) { TK.projectId = null; TK.view = "open"; }
  const want = Number(store.get("ticket") || 0);
  if (want) await openTicket(want); else { showListView(); await refreshTickets(); }
}

async function refreshTickets() {
  $("tkErr").textContent = "";
  if (TK.view === "inbox" && TK.projectId == null && TK.categoryId == null) {
    try { const [items, counts] = await Promise.all([api("helpdesk/inbox"), api("tickets/counts")]); TK.inbox = items; TK.counts = counts; }
    catch (e) { $("tkErr").textContent = e.message; TK.inbox = []; }
    setTicketBadge(TK.counts); renderTkSide(); renderInbox(); return;
  }
  const p = new URLSearchParams();
  if (TK.projectId != null) { p.set("project_id", TK.projectId); p.set("view", "open"); }
  else if (TK.categoryId != null) { p.set("category_id", TK.categoryId); p.set("view", "open"); }
  else p.set("view", TK.view);
  if (TK.q) p.set("q", TK.q);
  try {
    const [list, counts] = await Promise.all([api("tickets?" + p), api("tickets/counts")]);
    TK.list = list; TK.counts = counts;
  } catch (e) { $("tkErr").textContent = e.message; }
  setTicketBadge(TK.counts);
  renderTkSide(); renderTkList();
}

function setTicketBadge(c) {
  const n = ((c && c.new) || 0) + ((c && c.inbox) || 0);
  $("tkBadge").textContent = n; $("tkBadge").classList.toggle("hidden", !n);
}
async function refreshTicketBadge() {
  if (!modOn("helpdesk")) { $("tkBadge").classList.add("hidden"); return; }
  try { setTicketBadge(await api("tickets/counts")); } catch (e) { /* egal */ }
}

function renderTkSide() {
  const c = TK.counts || {}, per = c.projects || {};
  const views = ["new"].concat(isTeam() ? ["mine"] : []).concat(["open", "wait", "done"]);
  const link = (key, label, n, warn, pre = "") => `<a data-tnav="${key}" class="${(TK.projectId == null && TK.categoryId == null && TK.view === key) || TK.projectId === key ? "on" : ""}">` +
    `${pre}${label}${n ? `<span class="n ${warn ? "warn" : ""}">${n}</span>` : ""}</a>`;
  let h = "<h4>Tickets</h4>" + views.map(v => link(v, TK_VIEWS[v], v === "done" ? 0 : c[v], v === "new" && c.new > 0,
    v === "new" ? '<span class="dot"></span>' : TK_ICON[v])).join("");
  if (tkBoss() && (c.inbox || TK.view === "inbox" || TK.imapOn)) h += link("inbox", "Unzugeordnet", c.inbox, c.inbox > 0, "📥 ");
  h += "<h4>Projekte</h4>";
  let last;
  TK.projects.forEach(pj => {
    const cust = pj.customer || "Ohne Kunde";
    if (cust !== last) { h += `<div class="cust">${esc(cust)}</div>`; last = cust; }
    const x = per[String(pj.id)] || {};
    h += `<a data-tnav="${pj.id}" class="${TK.projectId === pj.id ? "on" : ""}"><span class="sq" style="background:${esc(pj.color)}"></span>${esc(pj.name)}` +
         (x.open ? `<span class="n ${x.urgent ? "warn" : ""}">${x.open}</span>` : "") + "</a>";
  });
  if (!TK.projects.length) h += '<div class="cust">Noch keine Projekte – unter Aufgaben anlegen.</div>';
  if (TK.cats.length) {
    const cc = c.categories || {};
    h += "<h4>Kategorien</h4>" + TK.cats.map(k => `<a data-tnav="c${k.id}" class="${TK.categoryId === k.id ? "on" : ""}"><span class="sq" style="background:${esc(k.color)};border-radius:50%"></span>${esc(k.name)}` +
      (cc[String(k.id)] ? `<span class="n">${cc[String(k.id)]}</span>` : "") + "</a>").join("") +
      `<a data-tnav="c0" class="${TK.categoryId === 0 ? "on" : ""}"><span class="sq" style="border:1px dashed var(--muted);border-radius:50%"></span>ohne Kategorie${cc["0"] ? `<span class="n">${cc["0"]}</span>` : ""}</a>`;
  }
  $("tkSide").innerHTML = h;
  $$("#tkSide [data-tnav]").forEach(a => a.onclick = () => tkNav(a.dataset.tnav));
  $("tkViewSel").innerHTML = (tkBoss() && (c.inbox || TK.imapOn) ? `<option value="inbox" ${TK.view === "inbox" && TK.projectId == null ? "selected" : ""}>📥 Unzugeordnet${c.inbox ? " (" + c.inbox + ")" : ""}</option>` : "") + views.map(v => `<option value="${v}" ${TK.projectId == null && TK.view === v ? "selected" : ""}>${TK_VIEWS[v]}${c[v] && v !== "done" ? " (" + c[v] + ")" : ""}</option>`).join("") +
    TK.projects.map(pj => `<option value="${pj.id}" ${TK.projectId === pj.id ? "selected" : ""}>${esc((pj.customer ? pj.customer + " · " : "") + pj.name)}</option>`).join("");
}

function tkNav(key) {
  TK.categoryId = null;
  if (/^\d+$/.test(String(key))) { TK.projectId = Number(key); store.set("tkView", "p:" + key); }
  else if (/^c\d+$/.test(String(key))) { TK.projectId = null; TK.categoryId = Number(String(key).slice(1)); }
  else { TK.projectId = null; TK.view = key; store.set("tkView", key); }
  refreshTickets();
}

function tkRow(t) {
  const prio = t.priority < 3 ? `<span class="prio p${t.priority}">${TK_PRIO[t.priority]}</span>` : "";
  const tm = t.minutes || t.running ? hmStr(t.minutes) : "–";
  const play = tkTimes() && t.status !== "done"
    ? `<button class="play ${t.running ? "run" : ""}" data-tplay="${t.id}" title="${t.running ? "Stoppuhr anhalten" : "Stoppuhr starten"}">${t.running ? "■" : "▶"}</button>` : "";
  return `<div class="ticket ${t.unread ? "unread" : ""} ${t.running ? "isrun" : ""}">
    <div class="body" data-topen="${t.id}"><div class="t">${esc(t.title)}</div>
      <div class="meta"><span class="tnr">${esc(t.number)}</span>${prio}${t.category ? `<span class="ctag" style="--c:${esc(t.category_color)}">${esc(t.category)}</span>` : ""}<span class="ptag"><i style="background:${esc(t.project_color)}"></i>${esc(t.project)}</span>
        ${t.requester_name ? `<span>${esc(t.requester_name)}</span>` : ""}<span>${TK_SRC[t.source] || ""}</span>
        ${t.drafts ? `<span class="draftchip" title="Antwort-Entwurf wartet auf Freigabe">✎ Entwurf</span>` : ""}${t.files ? `<span>📎 ${t.files}</span>` : ""}${isTeam() && t.assignee && TK.view !== "mine" ? `<span>→ ${esc(t.assignee)}</span>` : ""}
        <span>${t.status === "done" ? "erledigt " + tkAge(t.done_at) : tkAge(t.created_at)}</span></div></div>
    <span class="st ${t.status}">${TK_STATUS[t.status]}</span>
    <div class="right">${tkTimes() ? `<span class="tm">${tm}</span>` : ""}${play}</div></div>`;
}

function renderTkList() {
  const pj = TK.projectId != null ? TK.projects.find(p => p.id === TK.projectId) : null;
  const cat = TK.categoryId != null ? (TK.cats.find(k => k.id === TK.categoryId) || { name: "ohne Kategorie", color: "transparent" }) : null;
  $("tkTitle").innerHTML = cat ? `<span class="ctag" style="--c:${esc(cat.color)}">${esc(cat.name)}</span>` : pj ? `<span class="ptag"><i style="background:${esc(pj.color)}"></i>${esc(pj.name)}</span>` +
    (pj.customer ? ` <span class="muted small">${esc(pj.customer)}</span>` : "") : esc(TK_VIEWS[TK.view] || "Tickets");
  const list = TK.list;
  if (!list.length) {
    $("tkList").innerHTML = `<div class="emptylist">${TK.q ? "Nichts gefunden." : TK.view === "done" ? "Noch nichts erledigt." :
      "Keine offenen Tickets 🎉" + (isAdmin() ? '<br><span class="small">Meldeformulare richtest du unter Verwaltung → Helpdesk ein.</span>' : "")}</div>`;
    return;
  }
  let h = "";
  if (["open", "mine"].includes(TK.view) || TK.projectId != null || TK.categoryId != null) {
    for (const st of ["new", "open", "wait"]) {
      const g = list.filter(t => t.status === st);
      if (g.length) h += `<div class="group">${st === "wait" ? "Wartet auf Rückmeldung" : TK_STATUS[st]} · ${g.length}</div>` + g.map(tkRow).join("");
    }
  } else h = list.map(tkRow).join("");
  $("tkList").innerHTML = h;
  $$("#tkList [data-topen]").forEach(el => el.onclick = () => openTicket(Number(el.dataset.topen)));
  $$("#tkList [data-tplay]").forEach(b => b.onclick = async (ev) => {
    ev.stopPropagation();
    const t = TK.list.find(x => x.id === Number(b.dataset.tplay));
    try { if (t.running) await stopTimer(); else await startTimer({ ticket_id: t.id }); await refreshTickets(); }
    catch (e) { $("tkErr").textContent = e.message; }
  });
}

// ---------- Posteingang „unzugeordnet“ ----------
function renderInbox() {
  $("tkTitle").textContent = "📥 Unzugeordnete Mails";
  const items = TK.inbox || [];
  if (!items.length) {
    $("tkList").innerHTML = `<div class="emptylist">Keine unzugeordneten Mails.<br><span class="small">Mails von Absendern ohne Projekt landen hier –
      unter Verwaltung → Helpdesk legst du die Absender-Domains fest.</span></div>`;
    return;
  }
  const opts = TK.projects.map(p => `<option value="${p.id}">${esc((p.customer ? p.customer + " · " : "") + p.name)}</option>`).join("");
  $("tkList").innerHTML = items.map(m => `<div class="inmail" data-in="${m.id}">
    <div class="row" style="justify-content:space-between"><div><b>${esc(m.subject || "(ohne Betreff)")}</b>
      <div class="meta"><span>✉️ ${esc(m.from_name ? m.from_name + " <" + m.from_email + ">" : m.from_email || "ohne Absender")}</span><span>${fmtDT(m.received_at)}</span>
        ${m.files.length ? `<span>📎 ${m.files.length}</span>` : ""}</div></div></div>
    <div class="reason">${esc(m.reason)}</div>
    ${m.body ? `<details><summary class="small">Text anzeigen</summary><p class="mailbody">${esc(m.body)}</p></details>` : ""}
    ${m.files.length ? `<div class="files">${m.files.map(f => `<button type="button" class="file" data-infile="${m.id}/${f.id}" title="${esc(f.name)} herunterladen">
      <span class="th ${f.mime === "application/pdf" ? "pdf" : ""}">${f.mime === "application/pdf" ? "PDF" : "🖼"}</span><span>${esc(f.name)}<small>${fmtSize(f.size)}</small></span></button>`).join("")}</div>` : ""}
    ${m.skipped ? `<div class="muted small">Nicht übernommen: ${esc(m.skipped)}</div>` : ""}
    <div class="row" style="margin-top:8px">
      ${m.from_email ? `<select data-inproj aria-label="Projekt">${opts}</select>
      ${m.domain ? `<label class="inline small"><input type="checkbox" data-inremember checked> ${esc(FREEMAIL_JS.includes(m.domain) ? m.from_email : m.domain)} künftig diesem Projekt zuordnen</label>` : ""}
      <button class="primary" data-inassign>Ticket anlegen</button>` : ""}
      <button class="danger" data-indiscard>Verwerfen</button></div></div>`).join("");
  $$("[data-in]").forEach(box => {
    const id = Number(box.dataset.in);
    const q = (s) => box.querySelector(s);
    if (q("[data-inassign]")) q("[data-inassign]").onclick = async () => {
      $("tkErr").textContent = "";
      try {
        const r = await api(`helpdesk/inbox/${id}/assign`, { method: "POST",
          body: { project_id: Number(q("[data-inproj]").value), remember: !!(q("[data-inremember]") && q("[data-inremember]").checked) } });
        await refreshTickets();
        okMsg($("tkErr"), `${r.ticket.number} angelegt` + (r.remembered ? ` – ${r.remembered} wird künftig automatisch zugeordnet.` : "."));
      } catch (e) { $("tkErr").textContent = e.message; }
    };
    q("[data-indiscard]").onclick = async () => {
      if (!confirm("Diese Mail verwerfen? Sie bleibt im Postfach (Erledigt-Ordner), wird aber kein Ticket.")) return;
      try { await api(`helpdesk/inbox/${id}/discard`, { method: "POST" }); await refreshTickets(); } catch (e) { $("tkErr").textContent = e.message; }
    };
  });
  $$("[data-infile]").forEach(b => b.onclick = () => {
    const [iid, fid] = b.dataset.infile.split("/");
    downloadFile(`api/v1/helpdesk/inbox/${iid}/files/${fid}`, "datei").catch(e => { $("tkErr").textContent = e.message; });
  });
}
const FREEMAIL_JS = ["gmail.com", "googlemail.com", "gmx.de", "gmx.net", "web.de", "t-online.de", "outlook.com", "outlook.de", "hotmail.com",
  "hotmail.de", "live.de", "yahoo.com", "yahoo.de", "icloud.com", "me.com", "aol.com", "freenet.de", "posteo.de", "mail.de"];

// ---------- neues Ticket ----------
function tkPeopleOpts(sel, projectId, withNone) {
  const pj = TK.projects.find(p => p.id === projectId);
  const ids = pj && pj.member_ids && pj.member_ids.length ? pj.member_ids : null;
  const list = TK.people.filter(u => !isTeam() || !ids || ids.includes(u.id) || u.is_admin || u.id === sel);
  return (withNone ? `<option value="0">– niemand –</option>` : "") +
    list.map(u => `<option value="${u.id}" ${u.id === sel ? "selected" : ""}>${esc(u.display_name)}</option>`).join("");
}
function showNewTicket() {
  const box = $("tkNew");
  if (!box.classList.contains("hidden")) { box.classList.add("hidden"); return; }
  if (!TK.projects.length) { $("tkErr").textContent = "Zuerst ein Projekt anlegen (unter Aufgaben)."; return; }
  const pid = TK.projectId || TK.projects[0].id;
  box.innerHTML = `<div class="tform" style="display:grid;gap:10px">
    <div class="row"><label style="flex:1">Projekt <select id="ntkProject">${TK.projects.map(p => `<option value="${p.id}" ${p.id === pid ? "selected" : ""}>${esc((p.customer ? p.customer + " · " : "") + p.name)}</option>`).join("")}</select></label>
      <label>Priorität <select id="ntkPrio"><option value="3">Normal</option><option value="2">Hoch</option><option value="1">Dringend</option></select></label>
      ${TK.cats.length ? `<label>Kategorie <select id="ntkCat"><option value="">–</option>${TK.cats.map(k => `<option value="${k.id}">${esc(k.name)}</option>`).join("")}</select></label>` : ""}
      <label class="teamOnly">Bearbeiter <select id="ntkWho">${tkPeopleOpts(state.me.id, pid, true)}</select></label></div>
    <label>Worum geht es? <input id="ntkTitle" maxlength="200" placeholder="z. B. Drucker Empfang druckt nicht"></label>
    <label>Beschreibung <textarea id="ntkBody" maxlength="20000" style="min-height:80px"></textarea></label>
    <div class="row"><label>Melder <input id="ntkName" maxlength="100" placeholder="Name (optional)"></label>
      <label>E-Mail <input id="ntkMail" maxlength="200" placeholder="für Antworten per Mail"></label>
      <label>Telefon <input id="ntkPhone" maxlength="50"></label></div>
    <div class="row"><button class="primary" id="ntkSave">Ticket anlegen</button><button id="ntkCancel">Abbrechen</button>
      <span class="muted small">Ohne Melder-Adresse ist es ein internes Ticket (nur Notizen).</span></div></div>`;
  box.classList.remove("hidden");
  applyMode();
  $("ntkProject").onchange = () => { $("ntkWho").innerHTML = tkPeopleOpts(state.me.id, Number($("ntkProject").value), true); };
  $("ntkCancel").onclick = () => box.classList.add("hidden");
  $("ntkSave").onclick = async () => {
    $("tkErr").textContent = "";
    try {
      const t = await api("tickets", { method: "POST", body: {
        project_id: Number($("ntkProject").value), title: $("ntkTitle").value.trim(), body: $("ntkBody").value,
        priority: Number($("ntkPrio").value), category_id: $("ntkCat") && $("ntkCat").value ? Number($("ntkCat").value) : null, assignee_id: isTeam() ? (Number($("ntkWho").value) || null) : null,
        requester_name: $("ntkName").value.trim(), requester_email: $("ntkMail").value.trim(), requester_phone: $("ntkPhone").value.trim() } });
      box.classList.add("hidden");
      await openTicket(t.id);
    } catch (e) { $("tkErr").textContent = e.message; }
  };
  $("ntkTitle").focus();
}

// ---------- Ticketansicht ----------
function showListView() {
  TK.open = null; TK.detail = null; clearInterval(TK.tick);
  store.set("ticket", "");
  $("tkListView").classList.remove("hidden"); $("tkDetailView").classList.add("hidden");
  if (state.tab === "tickets") history.replaceState(null, "", "#tickets");
}

async function openTicket(id) {
  try { TK.detail = await api("tickets/" + id); }
  catch (e) { store.set("ticket", ""); showListView(); await refreshTickets(); $("tkErr").textContent = e.message; return; }
  if (TK.open !== id) { TK.pending = []; TK.replyKind = TK.detail.requester_email ? "reply" : "note"; TK.onSite = false; }
  TK.open = id;
  store.set("ticket", String(id));
  history.replaceState(null, "", "#tickets/" + id);
  $("tkListView").classList.add("hidden"); $("tkDetailView").classList.remove("hidden");
  renderTicket();
  window.scrollTo(0, 0);
  refreshTicketBadge();
}

function tkFileChip(f, removable) {
  const pdf = f.mime === "application/pdf";
  const thumb = TK.thumbs[f.id];
  return `<button type="button" class="file" data-tfile="${f.id}" title="${esc(f.name)} herunterladen">
    <span class="th ${pdf ? "pdf" : ""}" ${thumb ? `style="background-image:url('${thumb}')"` : ""} ${!pdf ? `data-thumb="${f.id}"` : ""}>${pdf ? "PDF" : thumb ? "" : "🖼"}</span>
    <span>${esc(f.name)}<small>${fmtSize(f.size)}</small></span>${removable ? `<span data-tdel="${f.id}" title="entfernen" style="margin-left:6px">✕</span>` : ""}</button>`;
}

function renderTicket() {
  const t = TK.detail, boss = isAdmin() || !isTeam();
  const filesOf = (mid) => t.attachments.filter(f => f.message_id === mid);
  const author = (m) => m.author || (m.kind === "requester" ? t.requester_name || "Melder" : "");
  let h = `<div class="thead">
    <div class="row small"><a href="#tickets" id="tkBack">← Tickets</a><span class="tnr">${esc(t.number)}</span>
      <span class="muted">${TK_SRC[t.source] || ""} · ${fmtDT(t.created_at)}</span></div>
    <h2 id="tkHeadTitle" title="Zum Ändern klicken">${esc(t.title)}</h2>
    <div class="row">
      <select id="tkStatus" aria-label="Status">${Object.keys(TK_STATUS).map(s => `<option value="${s}" ${s === t.status ? "selected" : ""}>${s === "wait" ? "Wartet auf Rückmeldung" : TK_STATUS[s]}</option>`).join("")}</select>
      <select id="tkPrio" aria-label="Priorität">${[1, 2, 3].map(p => `<option value="${p}" ${p === t.priority ? "selected" : ""}>Priorität: ${TK_PRIO[p]}</option>`).join("")}</select>
      ${TK.cats.length || t.category_id ? `<select id="tkCat" aria-label="Kategorie"><option value="0">Kategorie: –</option>${TK.cats.map(k => `<option value="${k.id}" ${k.id === t.category_id ? "selected" : ""}>${esc(k.name)}</option>`).join("")}
        ${t.category_id && !TK.cats.some(k => k.id === t.category_id) ? `<option value="${t.category_id}" selected>${esc(t.category)} (archiviert)</option>` : ""}</select>` : ""}
      ${isTeam() ? `<select id="tkWho" aria-label="Bearbeiter">${tkPeopleOpts(t.assignee_id, t.project_id, true).replace("– niemand –", "Bearbeiter: niemand")}</select>` : ""}
      ${t.status !== "done" ? '<button id="tkDoneBtn">Erledigt ✓</button>' : '<button id="tkReopen">Wieder öffnen</button>'}
      <button id="tkPdf" title="Ticket-Bericht als PDF – z. B. als Anlage zur Rechnung">PDF</button>
      ${t.can_delete ? '<button class="danger" id="tkDel" title="Ticket mit Verlauf und Anhängen löschen">Löschen</button>' : ""}
    </div></div>`;
  const canReply = !!t.requester_email;
  const firstFilesShown = new Set();
  for (const m of t.messages) {
    const fl = filesOf(m.id);
    fl.forEach(f => firstFilesShown.add(f.id));
    const files = fl.length ? `<div class="files">${fl.map(f => tkFileChip(f)).join("")}</div>` : "";
    if (m.kind === "system") { h += `<div class="sys">⚙ ${esc(m.body)} · ${fmtDT(m.created_at)}</div>`; continue; }
    const req = m.kind === "requester";
    const av = `<span class="av ${req ? "melder" : ""}">${esc(initials(author(m)))}</span>`;
    if (m.kind === "draft") {
      const via = m.via ? ` <span class="via">über ${esc(m.via)}</span>` : "";
      h += `<div class="msg draft">${av}<div><div class="who"><span class="lbl">Entwurf – noch nicht gesendet</span><b>${esc(author(m))}</b>${via}<span>${fmtDT(m.created_at)}</span></div>
        <p data-dbody="${m.id}">${esc(m.body)}</p>${files}
        <div class="bar2 dbar">
          <button class="mini" data-dedit="${m.id}">Bearbeiten</button>
          <button class="mini danger" data-ddel="${m.id}">Verwerfen</button>
          <span style="margin-right:auto"></span>
          <button data-dsend="${m.id}" ${canReply ? "" : 'disabled title="Keine E-Mail-Adresse des Melders hinterlegt"'}>Senden</button>
          ${t.status !== "done" ? `<button class="primary" data-dsend="${m.id}" data-ddone="1" ${canReply ? "" : "disabled"}>Senden + Erledigt</button>` : ""}
        </div></div></div>`;
    } else if (m.kind === "note") {
      h += `<div class="msg note">${av}<div><div class="who"><span class="lbl">Interne Notiz</span><b>${esc(author(m))}</b><span>${fmtDT(m.created_at)}</span></div>
        <p>${esc(m.body)}</p>${files}</div></div>`;
    } else {
      h += `<div class="msg">${av}<div><div class="who"><b>${esc(author(m))}</b><span>${req ? (TK_SRC[t.source] || "").replace(/^\S+\s/, "über ") : "Antwort per Mail"} · ${fmtDT(m.created_at)}</span></div>
        <p>${esc(m.body)}</p>${files}</div></div>`;
    }
  }
  const loose = t.attachments.filter(f => !firstFilesShown.has(f.id) && !TK.pending.some(p => p.id === f.id) && f.message_id == null && f.from_requester);
  if (loose.length) h += `<div class="files" style="margin:10px 0 0 44px">${loose.map(f => tkFileChip(f)).join("")}</div>`;
  const note = TK.replyKind === "note";
  h += `<div class="reply ${note ? "isnote" : ""}">
    <div class="tabs"><button data-rk="reply" class="${!note ? "on" : ""}" ${canReply ? "" : 'disabled title="Keine E-Mail-Adresse des Melders hinterlegt"'}>Antwort an Melder</button>
      <button data-rk="note" class="${note ? "on" : ""}">Interne Notiz</button></div>
    <textarea id="tkText" maxlength="20000" placeholder="${note ? "Notiz – sieht nur das Team" : "Antwort schreiben … geht per Mail an " + esc(t.requester_name || t.requester_email)}"></textarea>
    <div class="pending">${TK.pending.map(f => tkFileChip(f, true)).join("")}</div>
    <div class="bar2">
      <label class="btn mini" style="cursor:pointer">📎 Datei anhängen<input type="file" id="tkFile" multiple accept="image/png,image/jpeg,application/pdf" class="hidden"></label>
      <span class="snipwrap"><button class="mini" id="tkSnipBtn" type="button">📋 Baustein</button><div class="snipmenu hidden" id="tkSnipMenu"></div></span>
      <span class="muted small" style="margin-right:auto">${note ? "nur intern" : canReply ? "geht an " + esc(t.requester_email) + (t.mail_ready ? "" : " – <b>kein Mailserver eingerichtet</b>") : ""}</span>
      <button id="tkSend">${note ? "Notiz speichern" : "Senden"}</button>
      ${t.status !== "done" ? `<button class="primary" id="tkSendDone">${note ? "Speichern" : "Senden"} + Erledigt</button>` : ""}
    </div></div><div class="err" id="tkDErr"></div>`;
  $("tkMain").innerHTML = h;

  // Seitenleiste
  let side = "";
  if (tkTimes()) {
    const mine = TM.running && TM.running.ticket_id === t.id;
    side += `<div class="card"><h3>Zeit</h3>
      <div class="watch ${mine ? "run" : ""}"><div>${mine ? `<span class="pulse" style="display:inline-block;margin-right:6px"></span><span class="small">läuft seit ${timeOf(TM.running.start)}</span>` : '<span class="small muted">Stoppuhr</span>'}<br>
        <b id="tkElapsed">${mine ? hmsStr(elapsed()) : "0:00:00"}</b></div>
        ${t.status === "done" && !mine ? "" : `<button class="big ${mine ? "stop" : "primary"}" id="tkWatch">${mine ? "Stopp" : "Start"}</button>`}</div>
      ${mine ? "" : `<label class="inline small" style="margin-top:10px"><input type="checkbox" id="tkOnSite" ${TK.onSite ? "checked" : ""}> vor Ort</label>`}
      <div style="margin-top:8px">${t.times.map(e => `<div class="bk"><span>${esc(deDate(e.start.slice(0, 10)).slice(0, 6))} · ${timeOf(e.start)}–${e.running ? "läuft" : timeOf(e.end)}${isTeam() ? " · " + esc(e.user_name) : ""}</span>
        <span class="d" ${e.running ? 'style="color:var(--ok)"' : ""}>${tkHm(e.seconds)}</span>${e.note || e.on_site ? `<small>${esc([e.on_site ? "vor Ort" : "", e.note].filter(Boolean).join(" · "))}</small>` : ""}</div>`).join("")}
        ${t.times.length ? `<div class="sum"><span>Summe</span><span>${tkHm(t.seconds)}</span></div>` : '<p class="muted small" style="margin:6px 0 0">Noch keine Zeit gebucht.</p>'}</div>
      <p class="muted small" style="margin:8px 0 0">Wird auf <b>${esc(t.project)}</b> gebucht und erscheint unter Zeiten und Auswertung.</p></div>`;
  }
  side += `<div class="card"><h3>Melder</h3><dl class="kv">
      <dt>Name</dt><dd><input data-req="requester_name" value="${esc(t.requester_name)}" maxlength="100"></dd>
      <dt>E-Mail</dt><dd><input data-req="requester_email" value="${esc(t.requester_email)}" maxlength="200"></dd>
      <dt>Telefon</dt><dd><input data-req="requester_phone" value="${esc(t.requester_phone)}" maxlength="50"></dd></dl></div>
    <div class="card"><h3>Details</h3><dl class="kv">
      <dt>Projekt</dt><dd><select id="tkProject" style="width:100%">${TK.projects.map(p => `<option value="${p.id}" ${p.id === t.project_id ? "selected" : ""}>${esc((p.customer ? p.customer + " · " : "") + p.name)}</option>`).join("")}
        ${TK.projects.some(p => p.id === t.project_id) ? "" : `<option selected>${esc(t.project)}</option>`}</select></dd>
      <dt>Eingang</dt><dd>${esc(t.source_label)}${t.app ? " · " + esc(t.app) : ""}</dd>
      ${t.system && Object.keys(t.system).length ? `<dt>Systeminfo</dt><dd>${[t.system.version ? "Version " + esc(t.system.version) : "",
        t.system.dsm ? "DSM " + esc(t.system.dsm) : "", t.system.design ? "Design " + esc(t.system.design) : ""].filter(Boolean).join("<br>")}</dd>` : ""}
      <dt>Erstellt</dt><dd>${fmtDT(t.created_at)}</dd>
      ${t.done_at ? `<dt>Erledigt</dt><dd>${fmtDT(t.done_at)}</dd>` : ""}
      <dt>Anhänge</dt><dd>${t.attachments.length || "keine"}</dd>
      ${t.portal_link ? `<dt>Statuslink</dt><dd><button class="mini" id="tkLinkCopy" title="Link zu diesem Ticket für den Melder">Kopieren</button>
        <button class="mini" id="tkLinkNew" title="Neuen Link erzeugen – der alte gilt dann nicht mehr">Erneuern</button></dd>` : ""}</dl></div>`;
  $("tkPanel").innerHTML = side;
  bindTicket();
  loadThumbs();
  clearInterval(TK.tick);
  if (TM.running && TM.running.ticket_id === t.id) TK.tick = setInterval(() => { const el = $("tkElapsed"); if (el) el.textContent = hmsStr(elapsed()); }, 1000);
}

async function tkPatch(body) {
  $("tkDErr").textContent = "";
  try { TK.detail = await api("tickets/" + TK.open, { method: "PATCH", body }); renderTicket(); }
  catch (e) { $("tkDErr").textContent = e.message; }
}

function bindTicket() {
  const t = TK.detail;
  $("tkBack").onclick = (ev) => { ev.preventDefault(); showListView(); refreshTickets(); };
  $("tkStatus").onchange = () => tkPatch({ status: $("tkStatus").value });
  $("tkPrio").onchange = () => tkPatch({ priority: Number($("tkPrio").value) });
  if ($("tkCat")) $("tkCat").onchange = () => tkPatch({ category_id: Number($("tkCat").value) });
  $("tkPdf").onclick = () => {
    const notes = confirm("Interne Notizen mit in den Bericht aufnehmen?\n\nOK = mit Notizen · Abbrechen = ohne (für den Kunden)");
    downloadFile(`api/v1/tickets/${t.id}/pdf?notes=${notes}`, `ticket_${t.number}.pdf`).catch(e => { $("tkDErr").textContent = e.message; });
  };
  $("tkSnipBtn").onclick = (ev) => { ev.stopPropagation(); toggleSnipMenu(); };
  if ($("tkWho")) $("tkWho").onchange = () => tkPatch({ assignee_id: Number($("tkWho").value) });
  if ($("tkDoneBtn")) $("tkDoneBtn").onclick = () => tkPatch({ status: "done" });
  if ($("tkReopen")) $("tkReopen").onclick = () => tkPatch({ status: "open" });
  if ($("tkDel")) $("tkDel").onclick = async () => {
    if (!confirm(`${t.number} mit Verlauf und Anhängen löschen? Gebuchte Zeiten bleiben erhalten.`)) return;
    try { await api("tickets/" + t.id, { method: "DELETE" }); showListView(); await refreshTickets(); } catch (e) { $("tkDErr").textContent = e.message; }
  };
  $("tkHeadTitle").onclick = () => {
    const v = prompt("Titel des Tickets", t.title);
    if (v && v.trim() && v.trim() !== t.title) tkPatch({ title: v.trim() });
  };
  $("tkProject").onchange = () => {
    if (confirm("Ticket in dieses Projekt verschieben? Nicht abgerechnete Zeiten wandern mit.")) tkPatch({ project_id: Number($("tkProject").value) });
    else $("tkProject").value = t.project_id;
  };
  if ($("tkLinkCopy")) $("tkLinkCopy").onclick = () => {
    try { navigator.clipboard.writeText(t.portal_link); okMsg($("tkDErr"), "Statuslink kopiert."); } catch (e) { prompt("Statuslink:", t.portal_link); }
  };
  if ($("tkLinkNew")) $("tkLinkNew").onclick = async () => {
    if (!confirm("Neuen Statuslink erzeugen? Der Link in bisherigen Mails funktioniert dann nicht mehr.")) return;
    try { TK.detail = await api(`tickets/${t.id}/link`, { method: "POST" }); renderTicket(); okMsg($("tkDErr"), "Neuer Statuslink erzeugt."); }
    catch (e) { $("tkDErr").textContent = e.message; }
  };
  $$("#tkPanel [data-req]").forEach(inp => inp.onchange = () => tkPatch({ [inp.dataset.req]: inp.value.trim() }));
  $$("#tkMain [data-rk]").forEach(b => b.onclick = () => {
    if (b.disabled) return;
    const keep = $("tkText").value; TK.replyKind = b.dataset.rk; renderTicket(); $("tkText").value = keep; $("tkText").focus();
  });
  $$("[data-tfile]").forEach(b => b.onclick = (ev) => {
    if (ev.target.dataset.tdel) return;
    const f = TK.detail.attachments.find(x => x.id === Number(b.dataset.tfile)) || TK.pending.find(x => x.id === Number(b.dataset.tfile));
    downloadFile(`api/v1/tickets/${TK.open}/files/${b.dataset.tfile}`, f ? f.name : "datei").catch(e => { $("tkDErr").textContent = e.message; });
  });
  $$("[data-tdel]").forEach(x => x.onclick = async (ev) => {
    ev.stopPropagation();
    try { await api(`tickets/${TK.open}/files/${x.dataset.tdel}`, { method: "DELETE" }); TK.pending = TK.pending.filter(p => p.id !== Number(x.dataset.tdel)); keepText(renderTicket); }
    catch (e) { $("tkDErr").textContent = e.message; }
  });
  $("tkFile").onchange = () => uploadTicketFiles(Array.from($("tkFile").files));
  $$("[data-dsend]").forEach(b => b.onclick = async () => {
    const done = !!b.dataset.ddone;
    if (!confirm(`Entwurf jetzt per Mail an ${t.requester_email} senden${done ? " und das Ticket erledigen" : ""}?`)) return;
    try {
      TK.detail = await api(`tickets/${t.id}/messages/${b.dataset.dsend}/send`, { method: "POST", body: { done } });
      await keepText(renderTicket);
      okMsg($("tkDErr"), done ? "Gesendet und erledigt." : "Gesendet.");
    } catch (e) { $("tkDErr").textContent = e.message; }
  });
  $$("[data-ddel]").forEach(b => b.onclick = async () => {
    if (!confirm("Entwurf verwerfen?")) return;
    try { TK.detail = await api(`tickets/${t.id}/messages/${b.dataset.ddel}`, { method: "DELETE" }); await keepText(renderTicket); }
    catch (e) { $("tkDErr").textContent = e.message; }
  });
  $$("[data-dedit]").forEach(b => b.onclick = () => {
    const id = b.dataset.dedit, p = $$(`[data-dbody="${id}"]`)[0];
    const m = t.messages.find(x => String(x.id) === id);
    p.outerHTML = `<textarea class="dedit" data-dtext="${id}" maxlength="20000">${esc(m.body)}</textarea>`;
    b.textContent = "Speichern";
    b.onclick = async () => {
      const body = $$(`[data-dtext="${id}"]`)[0].value.trim();
      if (!body) return;
      try { TK.detail = await api(`tickets/${t.id}/messages/${id}`, { method: "PATCH", body: { body } }); await keepText(renderTicket); }
      catch (e) { $("tkDErr").textContent = e.message; }
    };
  });
  $("tkSend").onclick = () => sendMessage(false);
  if ($("tkSendDone")) $("tkSendDone").onclick = () => sendMessage(true);
  if ($("tkOnSite")) $("tkOnSite").onchange = () => { TK.onSite = $("tkOnSite").checked; };
  if ($("tkWatch")) $("tkWatch").onclick = async () => {
    $("tkDErr").textContent = "";
    try {
      if (TM.running && TM.running.ticket_id === t.id) await stopTimer();
      else await startTimer({ ticket_id: t.id, on_site: TK.onSite });
      keepText(() => openTicket(t.id));
    } catch (e) { $("tkDErr").textContent = e.message; }
  };
}

async function keepText(fn) {
  const v = $("tkText") ? $("tkText").value : "";
  await fn();
  if ($("tkText")) $("tkText").value = v;
}

async function uploadTicketFiles(files) {
  $("tkDErr").textContent = "";
  const errs = [];
  for (const f of files) {
    if (f.size > 10 * 1048576) { errs.push(`${f.name}: zu groß (höchstens 10 MB)`); continue; }
    try {
      const res = await fetch(url(`api/v1/tickets/${TK.open}/files?name=${encodeURIComponent(f.name)}`), {
        method: "POST", credentials: "same-origin", cache: "no-store",
        headers: authHeaders({ "Content-Type": "application/octet-stream" }), body: f });
      const d = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Fehler " + res.status);
      TK.pending.push(d);
    } catch (e) { errs.push(`${f.name}: ${e.message}`); }
  }
  await keepText(renderTicket);
  if (errs.length) $("tkDErr").textContent = errs.join(" · ");
}

async function sendMessage(done) {
  const body = $("tkText").value.trim();
  $("tkDErr").textContent = "";
  if (!body) { $("tkDErr").textContent = TK.replyKind === "note" ? "Bitte eine Notiz schreiben." : "Bitte eine Antwort schreiben."; return; }
  try {
    TK.detail = await api(`tickets/${TK.open}/messages`, { method: "POST",
      body: { kind: TK.replyKind, body, file_ids: TK.pending.map(f => f.id), done } });
    TK.pending = [];
    renderTicket();
    if (TK.replyKind === "reply") okMsg($("tkDErr"), done ? "Gesendet und erledigt." : "Gesendet.");
  } catch (e) { $("tkDErr").textContent = e.message; }
}

async function loadThumbs() {
  for (const el of $$("[data-thumb]")) {
    const id = Number(el.dataset.thumb);
    if (TK.thumbs[id]) continue;
    try {
      const res = await fetch(url(`api/v1/tickets/${TK.open}/files/${id}?inline=true`), { credentials: "same-origin", headers: authHeaders() });
      if (!res.ok) continue;
      TK.thumbs[id] = URL.createObjectURL(await res.blob());
      $$(`[data-thumb="${id}"]`).forEach(x => { x.style.backgroundImage = `url('${TK.thumbs[id]}')`; x.textContent = ""; });
    } catch (e) { /* ohne Vorschau */ }
  }
}

// ---------- Textbausteine ----------
function fillPlaceholders(text) {
  const t = TK.detail || {};
  const map = { name: t.requester_name || "", nummer: t.number || "", titel: t.title || "", bearbeiter: (state.me && state.me.display_name) || "",
                firma: (state.branding && state.branding.company_name) || "" };
  return text.replace(/\{(name|nummer|titel|bearbeiter|firma)\}/g, (m, k) => map[k]);
}
async function toggleSnipMenu() {
  const menu = $("tkSnipMenu");
  if (!menu.classList.contains("hidden")) { menu.classList.add("hidden"); return; }
  try { TK.snippets = await api("snippets"); } catch (e) { $("tkDErr").textContent = e.message; return; }
  const draw = (q) => {
    const list = TK.snippets.filter(s => !q || (s.title + " " + s.body).toLowerCase().includes(q.toLowerCase()));
    $("tkSnipList").innerHTML = list.length ? list.map(s => `<button type="button" data-snip="${s.id}"><b>${esc(s.title)}</b>${s.shared ? "" : ' <span class="tag">meins</span>'}
      <small>${esc(s.body.slice(0, 90))}</small></button>`).join("") :
      `<div class="muted small" style="padding:8px">${TK.snippets.length ? "Nichts gefunden." : "Noch keine Bausteine – anlegen unter Verwaltung → Helpdesk (gemeinsam) oder Mein Zugang (eigene)."}</div>`;
    $$("#tkSnipList [data-snip]").forEach(b => b.onclick = () => {
      const s = TK.snippets.find(x => x.id === Number(b.dataset.snip));
      const ta = $("tkText"), text = fillPlaceholders(s.body);
      const pos = ta.selectionStart || ta.value.length;
      ta.value = ta.value.slice(0, pos) + (ta.value && pos && !ta.value.slice(0, pos).endsWith("\n") ? "\n" : "") + text + ta.value.slice(pos);
      menu.classList.add("hidden"); ta.focus();
    });
  };
  menu.innerHTML = '<input id="tkSnipQ" placeholder="Baustein suchen …"><div id="tkSnipList"></div>';
  menu.classList.remove("hidden");
  draw("");
  $("tkSnipQ").oninput = () => draw($("tkSnipQ").value.trim());
  $("tkSnipQ").focus();
}
document.addEventListener("click", (ev) => {
  const m = $("tkSnipMenu");
  if (m && !m.classList.contains("hidden") && !m.contains(ev.target)) m.classList.add("hidden");
});

function snippetManager(boxId, shared) {
  const box = $(boxId);
  const render = async () => {
    let list = [];
    try { list = (await api("snippets")).filter(s => s.shared === shared); } catch (e) { box.innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
    box.innerHTML = list.map(s => `<details class="snip" data-sid="${s.id}"><summary><b>${esc(s.title)}</b> <span class="muted small">${esc(s.body.slice(0, 80))}</span></summary>
        <div class="snipedit"><input data-st value="${esc(s.title)}" maxlength="80"><textarea data-sb maxlength="5000">${esc(s.body)}</textarea>
        <div class="row"><button class="primary mini" data-ssave>Speichern</button><button class="mini danger" data-sdel>Löschen</button></div></div></details>`).join("") +
      `<details class="snip"><summary>＋ Baustein anlegen</summary><div class="snipedit"><input data-st placeholder="Titel, z. B. Bitte neu starten" maxlength="80">
        <textarea data-sb maxlength="5000" placeholder="Hallo {name},&#10;&#10;…&#10;&#10;Viele Grüße&#10;{bearbeiter}"></textarea>
        <div class="row"><button class="primary mini" data-snew>Anlegen</button></div></div></details><div class="err" data-serr></div>`;
    const err = box.querySelector("[data-serr]");
    box.querySelectorAll("[data-ssave]").forEach(b => b.onclick = async () => {
      const d = b.closest("[data-sid]");
      try { await api("snippets/" + d.dataset.sid, { method: "PATCH", body: { title: d.querySelector("[data-st]").value.trim(), body: d.querySelector("[data-sb]").value.trim() } }); await render(); }
      catch (e) { err.textContent = e.message; }
    });
    box.querySelectorAll("[data-sdel]").forEach(b => b.onclick = async () => {
      if (!confirm("Baustein löschen?")) return;
      try { await api("snippets/" + b.closest("[data-sid]").dataset.sid, { method: "DELETE" }); await render(); } catch (e) { err.textContent = e.message; }
    });
    box.querySelector("[data-snew]").onclick = async (ev) => {
      const d = ev.target.closest(".snipedit");
      try { await api("snippets", { method: "POST", body: { title: d.querySelector("[data-st]").value.trim(), body: d.querySelector("[data-sb]").value.trim(), shared } }); await render(); }
      catch (e) { err.textContent = e.message; }
    };
  };
  return render();
}
async function loadMySnippets() {
  $("snipMineCard").classList.toggle("hidden", !modOn("helpdesk"));
  if (modOn("helpdesk")) await snippetManager("snipMine", false);
}

// ---------- Kategorien (Verwaltung) ----------
async function loadCategoriesAdmin() {
  const list = await api("helpdesk/categories?include_archived=" + $("catShowArch").checked);
  $("catTable").innerHTML = "<thead><tr><th>Name</th><th>Farbe</th><th>Reihenfolge</th><th></th></tr></thead><tbody>" + list.map(k =>
    `<tr class="${k.archived ? "inactive" : ""}" data-cat="${k.id}"><td><input data-cn value="${esc(k.name)}" maxlength="40"></td>
      <td><input type="color" data-cc value="${esc(k.color)}"></td><td><input type="number" data-cs class="w80" value="${k.sort}" min="0" max="999"></td>
      <td><button class="mini" data-ca>${k.archived ? "Wiederherstellen" : "Archivieren"}</button></td></tr>`).join("") + "</tbody>";
  $$("#catTable [data-cat]").forEach(tr => {
    const id = tr.dataset.cat, k = list.find(x => String(x.id) === id);
    const save = async (body) => { $("catErr").textContent = ""; try { await api("helpdesk/categories/" + id, { method: "PATCH", body }); await loadCategoriesAdmin(); } catch (e) { $("catErr").textContent = e.message; } };
    tr.querySelector("[data-cn]").onchange = (ev) => save({ name: ev.target.value.trim() });
    tr.querySelector("[data-cc]").onchange = (ev) => save({ color: ev.target.value });
    tr.querySelector("[data-cs]").onchange = (ev) => save({ sort: Number(ev.target.value) });
    tr.querySelector("[data-ca]").onclick = () => save({ archived: !k.archived });
  });
}
$("catShowArch").onchange = () => loadCategoriesAdmin().catch(e => { $("catErr").textContent = e.message; });
$("catAdd").onclick = async () => {
  $("catErr").textContent = "";
  try { await api("helpdesk/categories", { method: "POST", body: { name: $("catNew").value.trim(), color: $("catNewColor").value } }); $("catNew").value = ""; await loadCategoriesAdmin(); }
  catch (e) { $("catErr").textContent = e.message; }
};

// ---------- Auswertung → Helpdesk-Kennzahlen ----------
async function loadHdStats() {
  const show = modOn("helpdesk") && isAdmin();
  $("hdStatsCard").classList.toggle("hidden", !show);
  if (!show) return;
  const [from, to] = periodRange($("rpPeriod").value);
  $("hdStatsErr").textContent = "";
  let s;
  try { s = await api(`helpdesk/stats?from=${from}&to=${to}`); } catch (e) { $("hdStatsErr").textContent = e.message; return; }
  const dur = (m) => m == null ? "–" : m < 60 ? `${m} min` : m < 2880 ? `${Math.floor(m / 60)}:${p2(m % 60)} h` : `${(m / 1440).toFixed(1).replace(".", ",")} Tage`;
  $("hdStatsPeriod").textContent = `${deDate(from)} – ${deDate(to)}`;
  $("hdStatsTiles").innerHTML = [["Neu", s.created], ["Erledigt", s.done], ["Offen (heute)", s.open_now], ["Ø Reaktion", dur(s.avg_response)],
    ["Ø Lösung", dur(s.avg_solution)], ["Ø Zeit pro Ticket", s.avg_minutes == null ? "–" : hmStr(s.avg_minutes) + " h"]]
    .map(([k, v]) => `<div class="stat"><span class="muted small">${k}</span><b>${v}</b></div>`).join("");
  const table = (title, rows) => `<div><h3>${title}</h3><table><thead><tr><th>${title}</th><th class="num">neu</th><th class="num">erledigt</th>
    <th class="num">Zeit</th><th class="num">Ø Reaktion</th><th class="num">Ø Lösung</th></tr></thead><tbody>${rows.length ? rows.map(r =>
    `<tr><td class="wrap">${esc(r.label)}</td><td class="num">${r.created}</td><td class="num">${r.done}</td><td class="num">${r.minutes ? hmStr(r.minutes) : "–"}</td>
      <td class="num">${dur(r.avg_response)}</td><td class="num">${dur(r.avg_solution)}</td></tr>`).join("") : '<tr><td colspan="6" class="muted">keine Tickets</td></tr>'}</tbody></table></div>`;
  const max = Math.max(1, ...s.by_month.map(m => Math.max(m.created, m.done)));
  $("hdStatsTables").innerHTML = table("Kunde / Projekt", s.by_project) + table("Kategorie", s.by_category) + table("Quelle", s.by_source) +
    `<div><h3>Monate</h3><div class="months">${s.by_month.map(m => `<div class="mon"><div class="bars"><i style="height:${m.created * 100 / max}%" title="neu: ${m.created}"></i>
      <i class="d" style="height:${m.done * 100 / max}%" title="erledigt: ${m.done}"></i></div><small>${esc(m.label)}</small><span>${m.created} / ${m.done}</span></div>`).join("")}</div>
      <p class="muted small">Balken: neu · <span style="color:var(--ok)">erledigt</span></p></div>`;
}
$("hdStatsCsv").onclick = () => {
  const [from, to] = periodRange($("rpPeriod").value);
  downloadFile(`api/v1/helpdesk/stats.csv?from=${from}&to=${to}`, `helpdesk_${from}_${to}.csv`).catch(e => { $("hdStatsErr").textContent = e.message; });
};

// ---------- Verwaltung → Helpdesk ----------
const HD = { forms: [], settings: null };
async function loadHelpdeskAdmin() {
  const [forms, s, im] = await Promise.all([api("helpdesk/forms"), api("helpdesk/settings"), api("helpdesk/imap")]);
  HD.forms = forms.forms; HD.settings = s; fillImap(im);
  loadCategoriesAdmin().catch(e => { $("catErr").textContent = e.message; });
  snippetManager("snipShared", true);
  $("hdUrlWarn").classList.toggle("hidden", forms.public_url_set);
  renderHdForms(); fillHdSettings();
}
function renderHdForms() {
  const people = (state.users || []).filter(u => u.active);
  $("hdForms").innerHTML = `<thead><tr><th>Projekt</th><th>Link</th><th title="Welche Kategorien das Formular anbietet und in welches Projekt sie gehen">Bereiche</th><th>Absender-Domains</th>${isTeam() ? "<th>Bearbeiter</th>" : ""}<th class="num">offen</th><th></th></tr></thead><tbody>` +
    (HD.forms.length ? HD.forms.map(f => {
      const live = f.token && f.active;
      return `<tr class="${live ? "" : "inactive"}"><td><span class="ptag"><i style="background:${esc(f.project_color)}"></i>${esc(f.project)}</span>
        ${f.customer ? `<span class="muted small">${esc(f.customer)}</span>` : ""}</td>
      <td>${live ? `<div class="linkbox"><code title="${esc(f.url)}">${esc(f.url)}</code><button class="mini" data-hcopy="${f.project_id}">Kopieren</button>
        <a class="btn mini" href="${esc(f.url)}" target="_blank" rel="noopener" title="Formular öffnen">↗</a></div>` : '<span class="muted">kein öffentliches Formular</span>'}</td>
      <td>${f.token ? `<button class="mini" data-hcat="${f.project_id}" title="Kategorien und Ziel-Projekte festlegen">${(f.routes || []).length
        ? `${f.routes.length} Bereich${f.routes.length === 1 ? "" : "e"} ✎` : "alle, freiwillig ✎"}</button>` : "—"}</td>
      <td><input data-hsend="${f.project_id}" value="${esc((f.senders || []).join(", "))}" placeholder="z. B. praxis-muster.de" style="width:190px"></td>
      ${isTeam() ? `<td>${f.token ? `<select data-hwho="${f.project_id}"><option value="0">– Chef –</option>${people.map(u => `<option value="${u.id}" ${u.id === f.assignee_id ? "selected" : ""}>${esc(u.display_name)}</option>`).join("")}</select>` : "—"}</td>` : ""}
      <td class="num">${f.open || ""}</td>
      <td class="nowrap">${!f.token ? `<button class="mini primary" data-hon="${f.project_id}">Formular aktivieren</button>` :
        f.active ? `<button class="mini" data-hnew="${f.project_id}">Neuer Link</button> <button class="mini" data-hoff="${f.project_id}">Abschalten</button>` :
        `<button class="mini primary" data-hon="${f.project_id}">Wieder aktivieren</button>`}</td></tr>`;
    }).join("") : `<tr><td colspan="6" class="muted">Noch keine Projekte – unter Aufgaben → Projekte anlegen.</td></tr>`) + "</tbody>";
  const put = async (pid, body) => {
    $("hdFormsErr").textContent = "";
    try { HD.forms = (await api("helpdesk/forms/" + pid, { method: "PUT", body })).forms; renderHdForms(); }
    catch (e) { $("hdFormsErr").textContent = e.message; }
  };
  $$("[data-hon]").forEach(b => b.onclick = () => put(b.dataset.hon, { active: true }));
  $$("[data-hoff]").forEach(b => b.onclick = () => confirm("Formular abschalten? Der Link funktioniert dann nicht mehr.") && put(b.dataset.hoff, { active: false }));
  $$("[data-hnew]").forEach(b => b.onclick = () => confirm("Neuen Link erzeugen? Der alte funktioniert dann nicht mehr – z. B. auf Aushängen.") && put(b.dataset.hnew, { regenerate: true }));
  $$("[data-hwho]").forEach(s => s.onchange = () => put(s.dataset.hwho, { assignee_id: Number(s.value) }));
  $$("[data-hcat]").forEach(b => b.onclick = () => editFormRoutes(Number(b.dataset.hcat), b.closest("tr"), put));
  $$("[data-hsend]").forEach(inp => inp.onchange = async () => {
    $("hdFormsErr").textContent = "";
    try {
      const r = await api("helpdesk/senders/" + inp.dataset.hsend, { method: "PUT", body: { patterns: inp.value.split(/[,;\s]+/).filter(Boolean) } });
      inp.value = r.senders.join(", ");
      const f = HD.forms.find(x => x.project_id === r.project_id); if (f) f.senders = r.senders;
      okMsg($("hdFormsErr"), "Absender-Domains gespeichert.");
    } catch (e) { $("hdFormsErr").textContent = e.message; }
  });
  $$("[data-hcopy]").forEach(b => b.onclick = () => {
    const f = HD.forms.find(x => x.project_id === Number(b.dataset.hcopy));
    try { navigator.clipboard.writeText(f.url); okMsg($("hdFormsErr"), "Link kopiert."); } catch (e) { prompt("Link kopieren:", f.url); }
  });
}
// Bereiche eines Formulars: welche Kategorien es anbietet und in welches Projekt sie gehen (ab 1.5)
async function editFormRoutes(pid, row, put) {
  const open = row.nextElementSibling && row.nextElementSibling.classList.contains("catedit");
  $$("#hdForms tr.catedit").forEach(r => r.remove());
  if (open) return;
  const f = HD.forms.find(x => x.project_id === pid);
  let cats;
  try { cats = await api("helpdesk/categories"); } catch (e) { $("hdFormsErr").textContent = e.message; return; }
  cats = cats.filter(c => !c.archived);
  const routes = new Map((f.routes || []).map(r => [r.category_id, r.project_id]));
  const order = [...(f.routes || []).map(r => r.category_id), ...cats.map(c => c.id).filter(id => !routes.has(id))];
  const byId = new Map(cats.map(c => [c.id, c]));
  const projOpts = sel => `<option value="">${esc(f.project)} (dieses Projekt)</option>` + HD.forms.filter(x => x.project_id !== pid)
    .map(x => `<option value="${x.project_id}" ${x.project_id === sel ? "selected" : ""}>${esc((x.customer ? x.customer + " · " : "") + x.project)}</option>`).join("");
  const tr = document.createElement("tr");
  tr.className = "catedit";
  tr.innerHTML = `<td colspan="${row.children.length}"><div class="catbox">
    <p class="muted small" style="margin:0 0 8px">Angehakte Kategorien erscheinen im Formular von <b>${esc(f.project)}</b> – dann ist die Auswahl Pflicht,
      und die Meldung landet im gewählten Projekt. Nichts angehakt = wie bisher alle Kategorien, freiwillig, alles in ${esc(f.project)}.</p>
    ${cats.length ? order.filter(id => byId.has(id)).map(id => { const c = byId.get(id); return `<div class="row catrow" data-cid="${id}">
      <label class="inline" style="min-width:180px"><input type="checkbox" ${routes.has(id) ? "checked" : ""}>
        <span class="ptag"><i style="background:${esc(c.color)}"></i>${esc(c.name)}</span></label>
      <span class="muted small">→</span><select>${projOpts(routes.get(id))}</select></div>`; }).join("")
      : '<p class="muted">Noch keine Kategorien – unten unter „Kategorien“ anlegen.</p>'}
    <div class="row" style="margin-top:8px"><button class="primary mini" data-csave>Speichern</button><button class="mini" data-cclose>Schließen</button></div>
  </div></td>`;
  row.after(tr);
  tr.querySelector("[data-cclose]").onclick = () => tr.remove();
  tr.querySelector("[data-csave]").onclick = () => {
    const out = [...tr.querySelectorAll(".catrow")].filter(r => r.querySelector("input").checked).map(r => {
      const v = r.querySelector("select").value;
      return { category_id: Number(r.dataset.cid), project_id: v ? Number(v) : null };
    });
    put(pid, { routes: out }).then(() => okMsg($("hdFormsErr"), out.length ? `${out.length} Bereich(e) gespeichert.` : "Formular zeigt wieder alle Kategorien."));
  };
}

function fillHdSettings() {
  $("webConfig").ontoggle = () => { if ($("webConfig").open) loadWebsites(); };
  const s = HD.settings;
  $("hdChannaContact").value = s.channa_contact || "";
  $("hdChanna").checked = !!s.channa;
  $("hdChannaCategory").innerHTML = '<option value="0">Keiner – manuell bearbeiten</option>' +
    s.channa_categories.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join("");
  $("hdChannaCategory").value = String(s.channa_category_id || 0);
  $("channaState").textContent = s.channa && !s.channa_category_id ? "· pausiert (Bereich auswählen)" : s.channa ? "· eingeschaltet" : "· ausgeschaltet";
  $("hdChannaProject").innerHTML = '<option value="">Keine Änderung</option>' + HD.forms.map(f =>
    `<option value="${f.project_id}">${esc(f.project)} – ${esc(f.customer || "")}</option>`).join("");
  $("hdChannaProject").value = String(s.channa_project || "");
  $("hdChannaHost").value = s.channa_host || "";
  $("hdChannaPin").value = s.channa_pin || "";
  $("hdConfirm").checked = s.mail_confirm; $("hdReply").checked = s.mail_reply; $("hdDone").checked = s.mail_done;
  $("hdNotify").checked = s.notify_new; $("hdFiles").checked = s.attachments; $("hdPortal").checked = s.portal;
  $("hdPortalUrl").textContent = s.portal_url || "erst eine öffentliche Adresse eintragen (Einstellungen)";
  $("hdPortalBox").classList.toggle("hidden", !s.portal);
  $("hdHint").value = s.form_hint || ""; $("hdPrivacy").value = s.privacy_url || "";
  $("hdRetention").value = String(s.retention_months);
  $("hdPublicUrl").value = s.public_url || ""; $("hdEmbed").checked = s.form_embed;
}
$("hdSave").onclick = async () => {
  $("hdErr").textContent = "";
  try {
    HD.settings = await api("helpdesk/settings", { method: "PATCH", body: {
      mail_confirm: $("hdConfirm").checked, mail_reply: $("hdReply").checked, mail_done: $("hdDone").checked,
      channa: $("hdChanna").checked,
      channa_contact: $("hdChannaContact").value.trim(),
      channa_category_id: Number($("hdChannaCategory").value),
      channa_project: Number($("hdChannaProject").value),
      channa_host: $("hdChannaHost").value.trim(),
      channa_pin: $("hdChannaPin").value.trim().toLowerCase(),
      notify_new: $("hdNotify").checked, attachments: $("hdFiles").checked, portal: $("hdPortal").checked, form_hint: $("hdHint").value.trim(),
      privacy_url: $("hdPrivacy").value.trim(), retention_months: Number($("hdRetention").value),
      public_url: $("hdPublicUrl").value.trim(), form_embed: $("hdEmbed").checked } });
    fillHdSettings(); okMsg($("hdErr"), "Gespeichert.");
  } catch (e) { $("hdErr").textContent = e.message; }
};

function fillImap(im) {
  HD.imap = im; TK.imapOn = im.enabled;
  $("imOn").checked = im.enabled; $("imHost").value = im.host; $("imPort").value = im.port; $("imSec").value = im.security;
  $("imUser").value = im.user; $("imPw").value = ""; $("imPw").placeholder = im.password_set ? "gespeichert – leer lassen = unverändert" : "";
  $("imFolder").value = im.folder; $("imDone").value = im.done_folder; $("imInterval").value = im.interval;
  $("imState").innerHTML = !im.enabled ? '<span class="muted">aus</span>' :
    im.last_error ? `<span class="err">⚠ ${esc(im.last_error)}</span>` :
    im.last_run ? `<span class="ok">✓ zuletzt abgerufen ${fmtDT(im.last_run)}</span>${im.last_result ? ` <span class="muted">(${esc(imResult(im.last_result))})</span>` : ""}` : '<span class="muted">noch nicht abgerufen</span>';
}
function imResult(s) {
  const de = { ticket: "neu", reply: "Antworten", inbox: "unzugeordnet", ignored: "ignoriert", seen: "schon bekannt", errors: "Fehler" };
  return s.replace(/(\d+) (\w+)/g, (m, n, k) => `${n} ${de[k] || k}`);
}
async function saveImap(extra = {}) {
  const body = { host: $("imHost").value.trim(), port: Number($("imPort").value) || 993, security: $("imSec").value,
                 user: $("imUser").value.trim(), folder: $("imFolder").value.trim() || "INBOX",
                 done_folder: $("imDone").value.trim() || "Zeitmanagement/Erledigt", interval: Number($("imInterval").value) || 2,
                 enabled: $("imOn").checked, ...extra };
  if ($("imPw").value) body.password = $("imPw").value;
  fillImap(await api("helpdesk/imap", { method: "PATCH", body }));
}
$("imSec").onchange = () => { $("imPort").value = $("imSec").value === "ssl" ? 993 : 143; };
$("imSave").onclick = async () => { $("imErr").textContent = ""; try { await saveImap(); okMsg($("imErr"), "Gespeichert."); } catch (e) { $("imErr").textContent = e.message; } };
$("imTest").onclick = async () => {
  $("imErr").textContent = "Teste …";
  try { await saveImap({ enabled: HD.imap ? HD.imap.enabled && $("imOn").checked : false }); okMsg($("imErr"), (await api("helpdesk/imap/test", { method: "POST" })).message); }
  catch (e) { $("imErr").textContent = e.message; }
};
$("imRun").onclick = async () => {
  $("imErr").textContent = "Rufe ab …";
  try { const r = await api("helpdesk/imap/run", { method: "POST" }); fillImap(r.imap);
        okMsg($("imErr"), `Fertig: ${r.result.ticket} neue Tickets, ${r.result.reply} Antworten, ${r.result.inbox} unzugeordnet, ${r.result.ignored} ignoriert.`);
        refreshTicketBadge(); }
  catch (e) { $("imErr").textContent = e.message; }
};

$("hdPortalCopy").onclick = () => { try { navigator.clipboard.writeText($("hdPortalUrl").textContent); okMsg($("hdErr"), "Portal-Adresse kopiert."); } catch (e) { /* egal */ } };

// ---------- Ereignisse ----------
$("tkNewBtn").onclick = showNewTicket;
$("tkViewSel").onchange = () => tkNav($("tkViewSel").value);
let tkSearchT = null;
$("tkSearch").oninput = () => { clearTimeout(tkSearchT); tkSearchT = setTimeout(() => { TK.q = $("tkSearch").value.trim(); refreshTickets(); }, 250); };
setInterval(() => {
  if (!state.me || document.hidden || !modOn("helpdesk")) return;
  if (state.tab === "tickets" && TK.open == null) refreshTickets(); else refreshTicketBadge();
}, 60000);
window.loadTickets = loadTickets;
window.refreshTicketBadge = refreshTicketBadge;
window.loadHelpdeskAdmin = loadHelpdeskAdmin;
window.loadMySnippets = loadMySnippets;
window.loadHdStats = loadHdStats;

async function loadWebsites() {
  const pid = $("webPid"), msg = $("webMsg"), base = "helpdesk/websites";
  const lines = id => $(id).value.split(/[\s,;]+/).filter(Boolean);
  try {
    const data = await api(base);
    const previous = pid.value;
    pid.replaceChildren(new Option("Projekt auswählen", ""));
    HD.forms.forEach(f => pid.add(new Option(f.project + " · " + (f.customer || ""), f.project_id)));
    pid.value = previous;
    pid.onchange = () => {
      const site = data.sites.find(s => s.project_id === +pid.value) || {};
      $("webKey").textContent = "";
      $("webPreviewPair").disabled = $("webPair").disabled = $("webRevoke").disabled = !site.repo;
      async function pair(enable, preview = false) {
        if (preview && !confirm("Der Dienst erhält bereinigte Freitexte aus offenen Webseitenaufträgen dieses Projekts. Diese können persönliche Angaben enthalten. Aktivieren?")) return;
        if (!confirm("Bisherigen Containerschlüssel für " + site.repo + " widerrufen" + (enable ? " und ersetzen?" : "?"))) return;
        try {
          const result = await api(base + "/" + site.project_id + "/pair?enable=" + enable + "&preview_service=" + preview, {method:"POST"});
          if (pid.value === String(site.project_id)) {
            $("webKey").textContent = result.key || "Gesperrt";
            setTimeout(() => { $("webKey").textContent = ""; }, 60000);
          }
        } catch (e) { msg.textContent = e.message; }
      }
      $("webPreviewPair").onclick = () => pair(true, true);
      $("webPair").onclick = () => pair(true);
      $("webRevoke").onclick = () => pair(false);
      $("webRepo").value = site.repo || "";
      $("webDomain").value = site.domain || "";
      $("webPreview").value = site.preview || "";
      $("webContacts").value = (site.contacts || []).join("\n");
      $("webApprovers").value = (site.approvers || []).join("\n");
      $("webSave").disabled = !pid.value;
      $("webJobs").replaceChildren();
      for (const j of data.jobs.filter(j => j.project_id === +pid.value)) {
        const card = document.createElement("fieldset");
        const state = {review:"Manuell prüfen",requested:"Angefordert",revision:"Überarbeitung",preview:"Kundenprüfung",
          approved:"Vom Kunden freigegeben",authorized:"Adminfreigabe erfasst · Veröffentlichung ausstehend"};
        card.innerHTML = '<legend>Auftrag ' + j.ticket_id + ' · ' + state[j.state] + '</legend>' +
          '<p>' + esc(j.requester) + '</p><label>Pull Request<input type="number" min="1"></label>' +
          '<label>Commit (40 Zeichen)<input maxlength="40"></label><label>Änderungen für den Kunden<textarea></textarea></label>' +
          '<button type="button">Geprüfte Vorschau hinterlegen</button>';
        const [pr, sha, changes, save] = card.querySelectorAll("input,textarea,button");
        pr.value = j.pr || ""; sha.value = j.sha || ""; changes.value = j.changes || "";
        async function action(name, body) {
          try {
            await api(base + "/jobs/" + j.ticket_id + "/" + name, {method:"POST",body});
            msg.textContent = "Im Ticket protokolliert.";
            await loadWebsites();
          } catch (e) { msg.textContent = e.message; }
        }
        save.onclick = () => action("preview", {pr:+pr.value,sha:sha.value.trim(),revision:j.revision,changes:changes.value});
        if (j.state === "approved") {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.textContent = "Adminfreigabe für " + j.sha.slice(0,12);
          btn.onclick = () => {
            if (confirm("Freigabe für " + site.repo + " · " + j.sha + " protokollieren? Kein automatischer Upload."))
              action("release", {sha:j.sha,revision:j.revision});
          };
          card.append(btn);
        }
        $("webJobs").append(card);
      }
    };
    pid.onchange();
    $("webSave").onclick = async () => {
      if (!pid.value || !confirm("Dieses Projekt auf bestätigte Portalaufträge beschränken?")) return;
      try {
        await api(base + "/" + pid.value, {method:"PUT",body:{repo:$("webRepo").value.trim(),
          domain:$("webDomain").value.trim().toLowerCase(),preview:$("webPreview").value.trim().toLowerCase(),
          contacts:lines("webContacts"),approvers:lines("webApprovers")}});
        msg.textContent = "Webseitenprojekt gespeichert.";
        await loadWebsites();
      } catch (e) { msg.textContent = e.message; }
    };
  } catch (e) { msg.textContent = e.message; }
}
