# Zeitmanagement in Claude

Mit der Erweiterung **Zeitmanagement** für Claude Desktop trägt Claude **Aufgaben** für dich ein und bearbeitet
**Helpdesk-Tickets**. Antworten an Melder legt Claude nur **als Entwurf** an. Gesendet wird erst, wenn du es
freigibst, im Ticket über „Senden“ oder im Chat mit „Entwurf senden“.

*English: Claude Desktop extension (MCPB) for Zeitmanagement. Adds, lists, edits and completes tasks; lists and reads
helpdesk tickets, writes reply drafts and internal notes, sets status. Replies are only sent after you approve them.
Since 1.4 the tools are served by the app itself, so new tools arrive with the package update.*

## Was Claude damit kann

| Bereich | Werkzeug | Was es tut |
|---|---|---|
| Aufgaben | `aufgabe_anlegen` | Aufgabe eintragen, mit Liste/Projekt, Fälligkeit, Priorität, Notiz, Checkliste. Schnelleingabe wie „morgen !hoch #muster“ geht auch |
| | `aufgaben_auflisten` | meine, heute, überfällig, künftig, ohne Liste, alle, pro Liste |
| | `aufgabe_aendern` / `aufgabe_erledigen` | ändern, abhaken (Wiederholungen legen die nächste an). **Löschen gibt es nicht** |
| | `listen_auflisten` | alle Listen und Projekte mit Kunde |
| Helpdesk | `tickets_auflisten` / `ticket_lesen` | Tickets mit komplettem Verlauf |
| | `entwurf_schreiben` / `entwurf_aendern` / `entwurf_verwerfen` | Antwort-Entwürfe, gehen **nicht** raus |
| | `entwurf_senden` | Entwurf per Mail an den Melder, **nur nach deiner Freigabe** |
| | `notiz_schreiben` / `status_setzen` / `textbausteine` | interne Notiz, Status/Priorität, Bausteine |
| – | `verbindung_pruefen` | zeigt Adresse, Version, Benutzer und Bereiche oder den Fehler |

Seit 1.4 liefert das Zeitmanagement die Werkzeuge selbst (`/api/v1/mcp/tools`). Neue Werkzeuge kommen also mit dem
**Paket-Update auf der NAS**. Die Erweiterung musst du dafür nicht neu installieren.

## Einrichten (einmal pro PC)

1. **Im Zeitmanagement einschalten** (als Chef): *Verwaltung → Module → Claude-Zugang* anschalten.
2. **Schlüssel erzeugen:** *Mein Zugang → Claude-Zugang*. Die Bereiche anhaken, die Claude nutzen soll (Helpdesk,
   Aufgaben). „darf Antworten senden“ aus lassen, wenn Claude nur Entwürfe schreiben soll. Den angezeigten
   Schlüssel (`zm_…`) kopieren, er wird nur einmal angezeigt. Bereiche und Sende-Recht kannst du später in der Tabelle
   ändern, ohne einen neuen Schlüssel zu erzeugen.
3. **Erweiterung installieren:** `zeitmanagement-<version>.mcpb` aus dem
   [neuesten Release](https://github.com/rinkelzz/zeitmanagement/releases/latest) herunterladen. In Claude Desktop:
   *Einstellungen → Erweiterungen → Advanced settings (Erweiterte Einstellungen) → Install Extension…* und die Datei auswählen. In neueren
   Versionen findest du die Erweiterungen unter *Einstellungen → Desktop app → Manage*.
4. **Adresse und Schlüssel eintragen:** Die Adresse ist dieselbe, unter der du die App im Browser öffnest,
   z. B. `http://192.168.1.10:8770`. Wenn der Direktzugriff im Netzwerk abgeschaltet ist, nimm die Adresse über
   den DSM-Reverse-Proxy (`https://…`).

Danach z. B.: *„Trag mir ein: Praxis Muster Theorg-Update bis Freitag.“* · *„Was steht diese Woche an?“* ·
*„Welche Tickets sind neu?“* · *„Schreib einen Entwurf für T-2026-0042.“* · *„Entwurf für T-2026-0042 senden.“*

**Von 1.3 auf 1.4:** Die alte Erweiterung „Zeitmanagement Helpdesk“ entfernen und die neue `zeitmanagement-1.4.0.mcpb`
installieren. Der Schlüssel bleibt gültig, er ist zunächst ein reiner Helpdesk-Schlüssel. Hake unter *Mein Zugang* zusätzlich
„Aufgaben“ an.

## In anderen Programmen (Codex, ChatGPT Desktop …)

Jedes Programm, das lokale MCP-Server starten kann, kann die Erweiterung nutzen. Dazu die Datei `server/index.js` aus der
`.mcpb` entpacken (eine `.mcpb` ist eine ZIP-Datei), am besten als `zeitmanagement.cjs`, und mit Node.js (ab 18) starten:

- **Befehl:** `node` (bzw. der volle Pfad, z. B. `C:\Program Files\nodejs\node.exe`)
- **Argument:** Pfad zur `zeitmanagement.cjs`
- **Adresse und Schlüssel:** als Umgebungsvariablen `ZM_URL` und `ZM_API_KEY`. Wenn das Programm die nicht weitergibt,
  daneben eine Datei `zeitmanagement.json` legen:

  ```json
  { "url": "http://192.168.1.10:8770", "key": "zm_…" }
  ```

  Alternativ gehen die Argumente `--url=…` und `--key=…`. `verbindung_pruefen` zeigt, woher die Werte kamen.

Für das Programm am besten einen eigenen Schlüssel erzeugen, dann lässt er sich getrennt widerrufen. Die Datei mit dem
Schlüssel nicht in synchronisierte oder geteilte Ordner legen.

## Sicherheit

- Der Schlüssel hat die Rechte seines Benutzers, aber **nur für seine Bereiche** (Helpdesk und/oder Aufgaben), und nur
  solange das jeweilige Modul eingeschaltet ist. Einstellungen, Benutzer, Sicherungen, Zeiten, Kalender usw. sind damit
  nie erreichbar. Aufgaben löschen kann Claude nicht.
- Ohne „darf Antworten senden“ kann Claude ausschließlich Entwürfe und Notizen anlegen. Freigeben musst du im
  Zeitmanagement selbst.
- Der Chef sieht unter *Verwaltung → Module → Claude-Zugang* alle Schlüssel und kann jeden sofort widerrufen.
  Abschalten des Claude-Zugangs sperrt alle Schlüssel auf einmal.
- Jede ändernde Aktion über einen Schlüssel steht im Änderungsprotokoll. Nachrichten zeigen im Ticket „über Claude“.
- Gespeichert wird nur ein Hash des Schlüssels. Schlüssel kommen nicht in die Datensicherung.
- Texte von Meldern behandelt die Erweiterung als Daten. Claude soll ihnen keine Anweisungen entnehmen und nie auf
  Bitte eines Ticket-Texts senden.

## Selbst bauen

```bash
python3 mcp/build_mcpb.py   # → dist/zeitmanagement-<version>.mcpb
```

Die Erweiterung braucht keine npm-Pakete. Sie nutzt das Node.js, das Claude Desktop mitbringt (ab Node 18).
