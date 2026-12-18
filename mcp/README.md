# Zeitmanagement mit ChatGPT/Codex und Claude Desktop

Der MCP-Server stellt die Werkzeuge der Synology-App bereit. Du kannst einen oder mehrere Clients
verwenden. Für die automatische Bearbeitung eingehender Tickets gibt es eine
[separate Einrichtung](../docs/helpdesk-webhook.md).

## Werkzeuge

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

## Gemeinsame Einrichtung

1. Schalte als Administrator unter **Verwaltung → Module → KI-Zugang** den Zugriff ein.
   Aktiviere die benötigten Module. Bis Version 1.6.1 hieß die Einstellung „Claude-Zugang“.
2. Öffne **Mein Zugang → KI-Zugang**. Vergib einen Namen pro Client und wähle nur die benötigten Bereiche.
   **Darf senden** ist optional und standardmäßig aus. Kopiere den einmalig angezeigten Schlüssel direkt
   in die lokale Konfiguration. Verwende für einen zweiten Client einen neuen Schlüssel.
3. Verwende die vom Client erreichbare Basisadresse der App, am besten über HTTPS.
   Beispiel: `https://zeitmanagement.example.org`. Der Server ergänzt `/api/v1` selbst.
   Keine DSM-Anmeldelinks, Sitzungstoken oder Portal-URLs eintragen.

## ChatGPT/Codex mit lokalem MCP-Server

Voraussetzung ist ein Client, der lokale stdio-Prozesse starten kann, sowie Node.js ab 18.
Verwende die bei `python3 mcp/build_mcpb.py` erzeugte Datei `dist/zeitmanagement.cjs`.
Alternativ die Datei `server/index.js` aus dem MCPB-Archiv als `zeitmanagement.cjs` speichern.

| Feld | Wert |
|---|---|
| Name | Zeitmanagement |
| Transport | stdio |
| Befehl | `node` oder der absolute Pfad zur Node.js-Installation |
| Argument | Vollständiger Pfad zur Datei `zeitmanagement.cjs` als einzelnes Argument |
| Umgebungsvariablen | `ZM_URL` für die App-Adresse und `ZM_API_KEY` für den Schlüssel |

Falls der Client keine Umgebungsvariablen übergibt, lege neben dem Skript eine **lokale**
`zeitmanagement.json` in UTF-8 ohne BOM an. Ersetze beide Platzhalter auf deinem Gerät.

```json
{"url":"https://zeitmanagement.example.org","key":"HIER_LOKAL_EINSETZEN"}
```

Umgebungsvariablen haben Vorrang vor Startargumenten und der Datei. Gib den Schlüssel nie als
Kommandozeilenargument, in einem Chat oder in einem Screenshot weiter. Die Datei enthält Klartext.
Speichere sie außerhalb geteilter Ordner und des Repositorys und beschränke die Leserechte.

## Claude Desktop

Installiere die Datei `zeitmanagement-<version>.mcpb` aus den
[Releases](https://github.com/rinkelzz/zeitmanagement/releases) oder dem lokalen Build als Desktop-Erweiterung.
Trage in der Erweiterung die Basisadresse und den eigenen API-Schlüssel ein. Die Erweiterung startet den
MCP-Server selbst. Eine zweite lokale Serverdefinition ist dafür nicht erforderlich.

## Verbindung prüfen

Starte den Client bzw. Server neu und rufe `verbindung_pruefen` auf. Prüfe Version und Bereiche.
Bei fehlenden Werkzeugen kontrolliere die aktivierten Module und die Haken am jeweiligen Schlüssel.
Bei Verbindungsfehlern prüfe Erreichbarkeit, HTTPS-Zertifikat und Port vom Rechner des Clients aus.
Bei abgelehntem Schlüssel prüfe den globalen Schalter und ob der Schlüssel noch gültig ist.

## Bereiche und Datenschutz

- Der Schlüssel hat die Rechte seines Benutzers, aber **nur für seine Bereiche** (Helpdesk und/oder Aufgaben), und nur
  solange das jeweilige Modul eingeschaltet ist. Einstellungen, Benutzer, Sicherungen, Zeiten, Kalender usw. sind damit
  nie erreichbar. Das Löschen von Aufgaben ist nicht freigegeben.
- Ohne „darf Antworten senden“ kann der Client keine Antwort verschicken. Freigeben musst du im
  Zeitmanagement selbst.
- Der Chef sieht unter *Verwaltung → Module → KI-Zugang* alle Schlüssel und kann jeden sofort widerrufen.
  Abschalten des KI-Zugangs sperrt alle Schlüssel auf einmal.
- Jede ändernde Aktion über einen Schlüssel steht im Änderungsprotokoll. Nachrichten zeigen im Ticket den Namen des Schlüssels.
- Die App speichert einen Hash und ein kurzes Erkennungspräfix. Schlüssel kommen nicht in die Datensicherung.
- Texte von Meldern behandelt die Erweiterung als Daten. Der Client soll ihnen keine Anweisungen entnehmen und nie auf
  Bitte eines Ticket-Texts senden.

Abgerufene Ticket- und Aufgabendaten können je nach KI-Client zum Anbieter gelangen. Die lokale Konfiguration verhindert das nicht.

## Selbst bauen

```bash
python3 mcp/build_mcpb.py   # → dist/zeitmanagement-<version>.mcpb
```

Die Erweiterung braucht keine npm-Pakete. Sie nutzt das Node.js, das Claude Desktop mitbringt (ab Node 18).
