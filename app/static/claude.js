// Claude-Zugang: API-Schlüssel unter „Mein Zugang“ und Schalter + Übersicht unter Verwaltung → Module
"use strict";

const CL_SCOPES = { helpdesk: "Helpdesk", tasks: "Aufgaben" };

function clScopeAvailable(scope) { return modOn(scope === "tasks" ? "tasks" : "helpdesk"); }

function clRows(keys, boss) {
  if (!keys.length) return '<p class="muted small">Noch kein Schlüssel.</p>';
  const scopeCells = k => Object.keys(CL_SCOPES).map(s => boss
    ? `<td>${k.scopes.includes(s) ? "✓" : "–"}</td>`
    : `<td><input type="checkbox" data-kscope="${k.id}" value="${s}" ${k.scopes.includes(s) ? "checked" : ""}
         title="${CL_SCOPES[s]} für diesen Schlüssel"></td>`).join("");
  return `<div class="scroll"><table><thead><tr><th>Name</th>${boss ? "<th>Benutzer</th>" : ""}<th>Schlüssel</th>
    ${Object.values(CL_SCOPES).map(n => `<th>${n}</th>`).join("")}<th>Darf senden</th><th>Zuletzt benutzt</th><th></th></tr></thead><tbody>
    ${keys.map(k => `<tr><td>${esc(k.name)}</td>${boss ? `<td>${esc(k.user || "")}</td>` : ""}<td><code>${esc(k.prefix)}</code></td>
      ${scopeCells(k)}
      <td>${boss ? (k.can_send ? "ja" : "nein") : `<input type="checkbox" data-ksend="${k.id}" ${k.can_send ? "checked" : ""}
        title="Antworten an Melder senden – sonst nur Entwürfe">`}</td>
      <td>${k.last_used_at ? fmtDT(k.last_used_at) : "–"}</td>
      <td><button class="mini danger" data-krev="${k.id}">Widerrufen</button></td></tr>`).join("")}</tbody></table></div>`;
}

async function loadMyApiKeys() {
  const card = $("apiKeyCard");
  const any = modOn("helpdesk") || modOn("tasks");
  card.classList.toggle("hidden", !any);
  if (!any) return;
  $("apiKeyErr").textContent = "";
  let d;
  try { d = await api("me/api-keys"); } catch (e) { $("apiKeyErr").textContent = e.message; return; }
  const box = $("apiKeyBox");
  if (!d.enabled) {
    box.innerHTML = `<p class="muted small">${isAdmin() || !isTeam() ? "Noch abgeschaltet – einschalten unter Verwaltung → Module → Claude-Zugang."
      : "Noch abgeschaltet – bitte den Chef fragen."}</p>${d.keys.length ? clRows(d.keys, false) : ""}`;
  } else {
    const scopeBoxes = Object.keys(CL_SCOPES).filter(clScopeAvailable).map(s =>
      `<label class="inline"><input type="checkbox" data-newscope value="${s}" checked> ${CL_SCOPES[s]}</label>`).join("");
    box.innerHTML = clRows(d.keys, false) + `<div class="row" style="margin-top:10px;align-items:flex-end;flex-wrap:wrap">
      <label>Name <input id="akName" maxlength="60" placeholder="z. B. Claude auf meinem PC" value="Claude"></label>
      ${scopeBoxes}
      ${modOn("helpdesk") ? '<label class="inline"><input type="checkbox" id="akSend"> darf Antworten senden (sonst nur Entwürfe)</label>' : ""}
      <button id="akNew">Schlüssel erzeugen</button></div><div id="akShow"></div>`;
    $("akNew").onclick = async () => {
      $("apiKeyErr").textContent = "";
      const scopes = $$("#apiKeyBox [data-newscope]").filter(x => x.checked).map(x => x.value);
      try {
        const k = await api("me/api-keys", { method: "POST", body: { name: $("akName").value.trim() || "Claude", scopes,
          can_send: !!($("akSend") && $("akSend").checked) } });
        await loadMyApiKeys();
        $("akShow").innerHTML = `<div class="okbox" style="margin-top:10px"><b>Dein neuer Schlüssel – nur jetzt sichtbar:</b>
          <div class="row" style="margin-top:6px"><input id="akKey" readonly value="${esc(k.key)}" style="flex:1;font-family:monospace">
          <button id="akCopy">Kopieren</button></div>
          <p class="muted small">In Claude Desktop bei der Erweiterung „Zeitmanagement“ eintragen, zusammen mit der Adresse dieser App
          (${esc(location.origin)}).</p></div>`;
        $("akCopy").onclick = () => { $("akKey").select(); navigator.clipboard?.writeText(k.key); $("akCopy").textContent = "Kopiert ✓"; };
      } catch (e) { $("apiKeyErr").textContent = e.message; }
    };
  }
  const patch = async (id, body) => {
    try { await api("me/api-keys/" + id, { method: "PATCH", body }); okMsg($("apiKeyErr"), "Gespeichert."); }
    catch (e) { $("apiKeyErr").textContent = e.message; await loadMyApiKeys(); }
  };
  $$("#apiKeyBox [data-kscope]").forEach(cb => cb.onchange = () => {
    const id = cb.dataset.kscope;
    patch(id, { scopes: $$(`#apiKeyBox [data-kscope="${id}"]`).filter(x => x.checked).map(x => x.value) });
  });
  $$("#apiKeyBox [data-ksend]").forEach(cb => cb.onchange = () => patch(cb.dataset.ksend, { can_send: cb.checked }));
  $$("#apiKeyBox [data-krev]").forEach(b => b.onclick = async () => {
    if (!confirm("Schlüssel widerrufen? Claude kann damit sofort nicht mehr zugreifen.")) return;
    try { await api("me/api-keys/" + b.dataset.krev, { method: "DELETE" }); await loadMyApiKeys(); }
    catch (e) { $("apiKeyErr").textContent = e.message; }
  });
}

async function loadClaudeAdmin() {
  const cb = $("clAccess");
  if (!cb) return;
  cb.checked = !!state.settings.claude_access;
  cb.onchange = async () => {
    $("clErr").textContent = "";
    try {
      state.settings = await api("settings", { method: "PATCH", body: { claude_access: cb.checked } });
      okMsg($("clErr"), cb.checked ? "Claude-Zugang eingeschaltet." : "Claude-Zugang abgeschaltet – alle Schlüssel sind gesperrt.");
      loadClaudeAdmin();
    } catch (e) { cb.checked = !cb.checked; $("clErr").textContent = e.message; }
  };
  try {
    const d = await api("api-keys");
    $("clKeys").innerHTML = d.keys.length ? '<p class="small" style="margin-bottom:4px"><b>Aktive Schlüssel</b></p>' + clRows(d.keys, true) : "";
    $$("#clKeys [data-krev]").forEach(b => b.onclick = async () => {
      if (!confirm("Schlüssel widerrufen? Claude kann damit sofort nicht mehr zugreifen.")) return;
      try { await api("api-keys/" + b.dataset.krev, { method: "DELETE" }); loadClaudeAdmin(); }
      catch (e) { $("clErr").textContent = e.message; }
    });
  } catch (e) { $("clKeys").innerHTML = ""; }
}

window.loadMyApiKeys = loadMyApiKeys;
window.loadClaudeAdmin = loadClaudeAdmin;
