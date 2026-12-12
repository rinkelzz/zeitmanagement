# Zeitmanagement-Helpdesk in Claude

Mit der Erweiterung **Zeitmanagement Helpdesk** kann Claude Desktop die Tickets deines Zeitmanagements lesen
und Antworten **als Entwurf** anlegen. Gesendet wird erst, wenn du es freigibst, im Ticket über den Knopf „Senden“
oder im Chat mit „Entwurf senden“.

*English: Claude Desktop extension (MCPB) for the Zeitmanagement helpdesk. Lists and reads tickets, writes reply
drafts and internal notes, sets status. Replies are only sent after you approve them.*

## Was Claude damit kann

| Werkzeug | Was es tut |
|---|---|
| `tickets_auflisten` | neue, eigene, offene, wartende, erledigte oder alle Tickets, mit Suche |
| `ticket_lesen` | Ticket mit komplettem Verlauf, auch Notizen und Entwürfe |
| `entwurf_schreiben` / `entwurf_aendern` / `entwurf_verwerfen` | Antwort-Entwürfe, gehen **nicht** raus |
| `entwurf_senden` | Entwurf per Mail an den Melder, **nur nach deiner Freigabe** |
| `notiz_schreiben` | interne Notiz, nur fürs Team |
| `status_setzen` | Status oder Priorität |
| `textbausteine` | deine Textbausteine als Vorlage |

## Einrichten (einmal pro PC)

1. **Im Zeitmanagement einschalten** (ab Version 1.3.0, als Chef): *Verwaltung → Helpdesk → Einstellungen →
   Claude-Zugang* anhaken und speichern.
2. **Schlüssel erzeugen:** *Mein Zugang → Claude-Zugang → Schlüssel erzeugen*. Lass „darf Antworten senden“
   aus, wenn Claude nur Entwürfe schreiben soll. Den angezeigten Schlüssel (`zm_…`) kopieren, denn er wird nur einmal
   angezeigt.
3. **Erweiterung installieren:** `zeitmanagement-<version>.mcpb` aus dem
   [neuesten Release](https://github.com/rinkelzz/zeitmanagement/releases/latest) herunterladen und doppelt
   anklicken. Alternativ in Claude Desktop unter *Einstellungen → Erweiterungen* die Datei hineinziehen.
4. **Adresse und Schlüssel eintragen:** Die Adresse ist dieselbe, unter der du die App im Browser öffnest,
   z. B. `http://192.168.1.10:8770`. Wenn der Direktzugriff im Netzwerk abgeschaltet ist, nimm die Adresse über
   den DSM-Reverse-Proxy (`https://…`).

Danach z. B. fragen: *„Welche Tickets sind neu?“* · *„Lies T-2026-0042 und schreib einen Antwortentwurf.“* ·
*„Entwurf für T-2026-0042 senden.“*

## Sicherheit

- Der Schlüssel hat die Rechte seines Benutzers, aber **nur für den Helpdesk**. Einstellungen, Benutzer,
  Sicherungen, Aufgaben, Zeiten usw. sind damit nicht erreichbar.
- Ohne „darf Antworten senden“ kann Claude ausschließlich Entwürfe und Notizen anlegen. Freigeben musst du im
  Zeitmanagement selbst.
- Der Chef sieht unter *Verwaltung → Helpdesk → Einstellungen* alle Schlüssel und kann jeden sofort widerrufen.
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
