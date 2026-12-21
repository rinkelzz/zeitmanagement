# Änderungen

Alle nennenswerten Änderungen an diesem Projekt. Versionen nach [Semantic Versioning](https://semver.org/lang/de/).

## [1.7.4]

- Unter Verwaltung → Helpdesk den Bereich für Channa auswählen und speichern. Bis zur Auswahl bleiben automatische Antworten und Entwürfe pausiert.

## [1.7.3]

- Channa berücksichtigt nur Tickets in einem fest vorgegebenen Bereich des freigegebenen Projekts. Alle anderen Bereiche, fehlende Zuordnungen und Webseitenprojekte bleiben manuell.

## [1.7.2]

- Der optionale Vorschaudienst erhält einen eigenen, widerrufbaren Projektzugang. Die bisherige Testanbindung bleibt getrennt.
- Bei aktivierter Verbindung erhält der Dienst den gefilterten Betreff und die letzte Anfrage offener Webseitenaufträge. Freitext kann persönliche Angaben enthalten. Anhänge und Absenderfelder werden nicht übermittelt.
- Geprüfte Vorschauen öffnen im Kundenportal direkt unter dem jeweiligen PR-Pfad. Unklare Änderungen lassen sich zur manuellen Prüfung zurückgeben. Eine automatische Live-Veröffentlichung erfolgt nicht.
- Der Test für Ticketzeiten berücksichtigt den lokalen Buchungstag auch kurz nach Mitternacht.

## [1.7.1]

- Im Kundenportal stehen für Webseitenprojekte zwei Bereiche zur Wahl. „Webseitenänderung“ legt einen Auftrag an. „Allgemeine IT-Fragen“ erstellt nur ein Supportticket.
- Nur hinterlegte Kontakte können über das Portal Anfragen für ihre Webseite stellen. Freigaberechte lassen sich getrennt vergeben.
- Der Helpdesk protokolliert Vorschauen und Freigaben pro Version. Neue Rückmeldungen machen bisherige Freigaben ungültig.
- Der optionale Pilot verarbeitet nur unterstützte Änderungen im Testprojekt. Eine automatische Live-Veröffentlichung ist nicht enthalten.

## [1.6.2]

- Gemeinsamer KI-Zugang und getrennte Einrichtungshilfen für ChatGPT/Codex und Claude Desktop.
- Der lokale Build erzeugt zusätzlich zur Desktop-Erweiterung ein eigenständiges CJS-Skript.
- Verbindungsdiagnose ohne Benutzernamen, Serveradresse, Dateipfad und Schlüsselpräfix.
- Neutrale Begrüßung und lokal konfigurierbare Ansprechperson im Helpdesk. Bestehende API-Schlüssel bleiben gültig.

## [1.6.1]

- Handbuchsuche über Wortfingerabdrücke und persönliche Übergabe bei Unsicherheit.

## [1.6.0]

- Optionale projektbezogene Helpdesk-Automatik mit separatem Dienst und Admin-Kopie. Datenbankschema 15.

## [1.5.2] – 2026-12-14

### Geändert
- Doku, Beispiele, Tests und Screenshots enthalten keine echten Kundendaten mehr: Beispielnamen statt Kunden, Namen in
  Screenshots verpixelt. Obsidian-Wissen 1.0.2 mit neutralen Beispielen in den Einstellungen. Funktional unverändert.

## [1.5.1] – 2026-12-14

### Geändert
- **Öffentliches Meldeformular:** Unter dem Firmennamen steht jetzt „Support-Anfrage“ statt „Meldung für Kunde · Projekt“.
  Interne Projekt- und Kundennamen gehen nicht mehr ans Formular, auch nicht über die API (`/api/v1/public/form/…`).
  So ist klar: Die Meldung geht an deinen Helpdesk, nicht an den Kunden.

## [1.5.0] – 2026-12-14

### Neu
- **Bereiche pro Formular:** Unter *Verwaltung → Helpdesk → Formulare* hat jedes Formular einen Knopf „Bereiche“. Dort
  hakst du an, welche Kategorien das Formular anbietet, und legst pro Kategorie fest, **in welches Projekt** die Meldung
  geht. Beispiel: Ein Formular für Praxis Muster mit „IT“ → *Muster IT*, „Software“ → *Muster Software* und „Webseite“ →
  *Muster Webseite*. Der Kunde hat nur einen Link, die Tickets landen trotzdem getrennt.
- Hat ein Formular eigene Bereiche, ist die Auswahl **Pflicht** („Bitte wählen …“). Ohne eigene Bereiche bleibt alles wie
  bisher: alle Kategorien, freiwillig, alles ins Projekt des Formulars.
- **Melder-Portal:** Neue Meldungen nutzen dieselben Bereiche und dieselbe Weiterleitung. Projekte, in die ein Formular
  weiterleitet, erscheinen dort als ein Eintrag (z. B. „Muster“ statt drei Projekten).
- Kein Ziel-Projekt gewählt oder Ziel-Projekt archiviert: Die Meldung landet im Projekt des Formulars. Eine archivierte
  Kategorie verschwindet aus dem Formular. Bearbeiter ist weiterhin der des Formulars.

### Technik
- Neue Tabelle `ticket_form_categories` (Migration 14). API: `PUT /api/v1/helpdesk/forms/{id}` mit `routes`,
  `GET /api/v1/public/form/{token}` liefert `category_required`.

## [1.4.3] – 2026-12-14

### Neu
- Die Claude-Erweiterung läuft auch in anderen Programmen mit lokalem MCP, zum Beispiel Codex oder ChatGPT Desktop.
  Gibt das Programm die Umgebungsvariablen nicht weiter, liest sie Adresse und Schlüssel aus Argumenten
  (`--url=… --key=…`) oder aus einer Datei `zeitmanagement.json` neben der Server-Datei. `verbindung_pruefen`
  zeigt, woher Adresse und Schlüssel kamen. Die App selbst ist unverändert.

## [1.4.2] – 2026-12-14

### Behoben
- Claude-Erweiterung: Der API-Schlüssel wird großzügiger gelesen (Anführungszeichen, Leerzeichen, „Bearer “ oder
  „ZM_API_KEY=“ davor werden entfernt). `verbindung_pruefen` sagt jetzt genau, was mit dem eingetragenen Schlüssel nicht
  stimmt, ohne ihn preiszugeben: fehlt, beginnt nicht mit `zm_`, falsche Länge oder Platzhalter, den Claude Desktop nicht
  ersetzt hat. Die App selbst ist unverändert.

## [1.4.1] – 2026-12-14

### Behoben
- **Claude-Erweiterungen starteten in Claude Desktop nicht** („Request timed out“): Claude Desktop lädt die Erweiterung über
  seinen eingebauten Node so, dass die Startprüfung `require.main === module` nicht zutraf. Der Server hat deshalb nie auf
  `initialize` geantwortet. Betrifft `zeitmanagement-1.4.0.mcpb` (auch schon 1.3.0) und `obsidian-wissen-1.0.0.mcpb`.
  Neu: `zeitmanagement-1.4.1.mcpb` und `obsidian-wissen-1.0.1.mcpb`. Die App selbst ist unverändert, ein Update des Pakets
  ist nicht nötig.

### Neu
- **Obsidian-Wissen 1.0.0**, eine zweite Claude-Desktop-Erweiterung (`obsidian-wissen-1.0.1.mcpb`, Ordner `mcp-obsidian/`).
  Claude kann damit freigegebene Ordner eines Obsidian-Vaults durchsuchen (Notizen und PDFs) und lesen und nach Freigabe
  neue Notizen in einem Schreib-Ordner anlegen. Überschrieben oder gelöscht wird nie etwas. Mit Vorlage für ein
  Claude-Projekt „Helpdesk“. Der Release-Workflow baut die Erweiterung mit.

## [1.4.0] – 2026-12-14

### Neu
- **Aufgaben über Claude:** Claude kann Aufgaben eintragen (`aufgabe_anlegen`, auch mit Schnelleingabe), auflisten
  (meine, heute, überfällig, künftig, ohne Liste, pro Liste), ändern und abhaken. Dazu kommt `listen_auflisten`, um die
  passende Liste oder das Kundenprojekt zu finden. Löschen kann Claude nicht.
- **Schlüssel mit Bereichen:** Beim Anlegen „Helpdesk“ und/oder „Aufgaben“ anhaken. Bereiche und Sende-Recht lassen sich
  in der Tabelle unter *Mein Zugang* nachträglich ändern, der Schlüssel bleibt derselbe. Bestehende Schlüssel sind reine
  Helpdesk-Schlüssel.
- **Werkzeuge kommen von der App:** `GET /api/v1/mcp/tools` und `POST /api/v1/mcp/call` (nur mit API-Schlüssel). Die
  Erweiterung `zeitmanagement-1.4.0.mcpb` reicht nur noch durch. Neue Werkzeuge kommen künftig mit dem Paket-Update,
  ohne die Erweiterung neu zu installieren. Neues Werkzeug `verbindung_pruefen` zeigt Version, Benutzer und Bereiche oder den Fehler.

### Geändert
- Der Schalter **Claude-Zugang** steht jetzt unter *Verwaltung → Module* (vorher Helpdesk-Einstellungen), mit Übersicht
  aller Schlüssel. Claude-Zugang geht damit auch ohne Helpdesk-Modul.
- Die Erweiterung heißt jetzt „Zeitmanagement“. Beim Umstieg von 1.3 die alte Erweiterung „Zeitmanagement Helpdesk“
  entfernen und die neue installieren. Die alte funktioniert mit 1.4 weiter, kennt aber keine Aufgaben.

### Sicherheit
- Ein Bereich gilt nur, solange sein Modul eingeschaltet ist. Jeder ändernde Werkzeug-Aufruf steht mit Werkzeugname im
  Änderungsprotokoll.

## [1.3.0] – 2026-12-12

### Neu
- **Claude-Anbindung:** Erweiterung **Zeitmanagement Helpdesk** für Claude Desktop (`zeitmanagement-1.3.0.mcpb` im Release,
  Anleitung in [mcp/README.md](mcp/README.md)). Claude kann Tickets auflisten und lesen, Antwort-Entwürfe anlegen, ändern
  und verwerfen, interne Notizen schreiben, Status und Priorität setzen und Textbausteine lesen. Die Erweiterung braucht
  keine npm-Pakete, sie läuft mit dem Node.js von Claude Desktop.
- **API-Schlüssel** unter *Mein Zugang → Claude-Zugang*: erzeugen (wird nur einmal angezeigt), Übersicht mit „zuletzt benutzt“,
  widerrufen. Der Chef schaltet die Funktion unter *Verwaltung → Helpdesk → Einstellungen → Claude-Zugang* ein (Standard: aus),
  sieht dort alle Schlüssel und kann jeden widerrufen.
- **Antwort-Entwürfe:** neue Nachrichtenart „Entwurf“. Entwürfe gehen nicht an den Melder und erscheinen weder im
  Melder-Portal noch im Ticket-Bericht. Im Ticket gibt es dafür die Knöpfe *Senden*, *Senden + Erledigt*, *Bearbeiten* und
  *Verwerfen*. Die Ticketliste zeigt „✎ Entwurf“. Nachrichten über einen Schlüssel tragen den Hinweis „über Claude“.
- API: `POST /api/v1/tickets/{id}/messages` mit `kind: "draft"`, `PATCH`/`DELETE /api/v1/tickets/{id}/messages/{mid}`
  (nur Entwürfe), `POST /api/v1/tickets/{id}/messages/{mid}/send`. Anmeldung mit `Authorization: Bearer zm_…`.

### Sicherheit
- Ein Schlüssel gilt nur für eine feste Liste von Helpdesk-Endpunkten. Verwaltung, Benutzer, Sicherungen, Einstellungen,
  Aufgaben, Zeiten usw. antworten mit 403, auch beim Chef. Senden an Melder geht nur mit dem Recht „darf Antworten senden“.
  Am Ticket darf ein Schlüssel nur Status, Priorität, Kategorie und Bearbeiter ändern, nicht die Melder-Adresse.
- Gespeichert wird nur der SHA-256-Hash. Schlüssel kommen nicht in die Datensicherung und bleiben beim Wiederherstellen
  erhalten. Jeder ändernde Aufruf über einen Schlüssel steht im Änderungsprotokoll.

## [1.2.1] – 2026-12-06

### Behoben
- Fehlermeldungen beim Versand (z. B. Testmail, IMAP-Abruf) kamen nur als „Fehler 502“ an: der Webserver von DSM ersetzt
  5xx-Antworten durch eine eigene Seite. Solche Fehler kommen jetzt als 400 mit dem echten Grund
  (z. B. „Anmeldung am Mailserver fehlgeschlagen“).

## [1.2.0] – 2026-12-04

### Neu
- **🐞 Problem melden** (unten auf der Seite): öffnet ein GitHub-Issue, in dem App-, DSM- und Python-Version sowie
  das Design schon eingetragen sind. Neue Issue-Vorlagen „Fehler melden“ und „Idee oder Wunsch“ mit Hinweis, keine
  persönlichen Daten einzutragen; Kunden werden aufs Support-Portal verwiesen.
- **Hilfe in anderen Apps:** Das Meldeformular lässt sich in die Hilfe-Seite anderer Apps einbetten (iframe).
  Einschalten unter *Verwaltung → Helpdesk → Einstellungen*. Mit `?embed=1` erscheint es ohne Kopf- und Fußzeile,
  mit `&app=…&v=…&dsm=…&design=…` zeigt es die Systeminfo sichtbar an (abwählbar) und schickt sie mit. Solche Tickets
  bekommen den Eingang „Hilfe in der App“, App-Name und Systeminfo stehen in den Ticket-Details. Die Höhe meldet das
  Formular per `postMessage` an die einbettende Seite.
- **Öffentliche Melder-Adresse** (z. B. `https://support.meinedomain.de`): Formular-Links und Links in Mails zeigen
  dorthin. Über genau diese Adresse sind nur Meldeformular und Melder-Portal erreichbar – Anmeldung, Verwaltung,
  API und Paketquelle antworten dort mit 404.
- **Reverse Proxy im Heimnetz** unter *Verwaltung → System*: IP-Adresse eines Proxys auf einem anderen Gerät
  (z. B. Nginx Proxy Manager) eintragen. Nur von dort wird die echte Absenderadresse übernommen – wichtig für die
  Sperre nach Fehlversuchen, die Begrenzung im Meldeformular und die Paketquelle. Gilt sofort, ohne Neustart.

### Sicherheit
- Einbetten bleibt aus, solange es nicht eingeschaltet ist. Auch dann gilt es nur für das öffentliche Formular;
  Portal, Anmeldung und Verwaltung bleiben gegen Einbetten geschützt.
- Systeminfo aus der App wird geprüft (Länge, erlaubte Zeichen) und nur als Text angezeigt.

### Behoben
- `opentelemetry-api` 1.46 (kommt mit neuem FastAPI) brach jede Anfrage – wird über `constraints.txt` ausgeschlossen.

## [1.1.0] – 2026-12-03

### Neu
- **Erreichbarkeit** unter *Verwaltung → System*: „Direkt im Netzwerk erreichbar (`http://NAS:8770`)“ lässt sich
  abschalten. Dann geht es nur noch über das DSM-Fenster und den Reverse Proxy von DSM mit `https://` – Passwörter
  (auch die von DSM-Konten) laufen nie unverschlüsselt durchs Heimnetz. Die App startet nach dem Umschalten selbst neu.
  Neue Installationen sind nur noch über die NAS selbst erreichbar; bestehende bleiben wie bisher erreichbar,
  Admins sehen dann einen gelben Hinweis.

### Sicherheit
- **Schutz vor Clickjacking:** Seiten und API-Antworten dürfen nur noch von der App selbst in einen Rahmen geladen
  werden (`frame-ancestors 'self'`, `X-Frame-Options`). Das DSM-Fenster läuft über `app.cgi` und ist nicht betroffen.
- **DSM-Fenster (`app.cgi`):** ändernde Anfragen von fremden Webseiten (`Sec-Fetch-Site`/`Origin`) werden abgelehnt –
  zusätzlich zum CSRF-Schutz (SynoToken) von DSM.

## [1.0.2] – 2026-12-03

### Neu
- **Zentrale Paketquelle `https://paket.lapalutschi.de`** – jedes Release landet zusätzlich dort (per FTPS aus GitHub
  Actions). Eine Quelle für alle Lapalutschi-Apps: Im Paket-Zentrum sind sie unter *Community* zu sehen und
  lassen sich dort auch neu installieren. Der Hinweis unter *Updates* empfiehlt jetzt diese Quelle; die
  eingebaute Paketquelle `http://127.0.0.1:8770/spk` bleibt als Variante ohne Internet erhalten.

## [1.0.1] – 2026-11-09

### Sicherheit (aus einem externen Review)
- **Schlüssel für das DSM-Fenster nur noch für den Paketbenutzer lesbar (0600):** `app.cgi` läuft als Paketbenutzer
  (auf einer NAS mit DSM 7 geprüft). Andere lokale Benutzer der NAS können sich damit nicht mehr gegenüber 127.0.0.1
  als beliebiger DSM-Benutzer ausgeben.
- **CSRF-Schutz:** Der Header `X-Forwarded-Host` zählt nicht mehr als eigene Adresse – er ließe sich je nach Proxy vom
  Browser aus setzen. Es zählen nur der `Host`-Header und die eingetragene öffentliche Adresse. Wer die App hinter einem
  Reverse Proxy betreibt, der `Host` nicht durchreicht, trägt die öffentliche Adresse in der Verwaltung ein.
- **Sitzungen laufen nach 7 statt 30 Tagen ab** (änderbar über `ZM_SESSION_DAYS`).
- **Sicherungen enthalten keine Browser-Sitzungen mehr.** Nach dem Wiederherstellen bleiben angemeldete Benutzer
  trotzdem angemeldet.
  Auch die Anmeldungen im Melder-Portal werden nicht mitgesichert.

## [1.0.0] – 2026-11-05

### Neu
- **Kategorien für Tickets** (eine gemeinsame Liste, Verwaltung → Helpdesk): Name, Farbe, Reihenfolge, archivieren.
  Vorbelegt mit Drucker, Netzwerk/WLAN, E-Mail, Software, Hardware, Sonstiges. Am Ticket als Auswahl, in der Liste als
  farbiges Schild, in der Seitenleiste als Filter (mit „ohne Kategorie“). Melder wählen im Formular und im Portal
  optional einen „Bereich“ („Weiß ich nicht“ ist Standard).
- **Textbausteine** für Antworten und Notizen: gemeinsame (Chef, Verwaltung → Helpdesk) und persönliche (jeder unter
  „Mein Zugang“). Knopf „📋 Baustein“ mit Suche im Antwortfeld; Platzhalter `{name}`, `{nummer}`, `{titel}`,
  `{bearbeiter}`, `{firma}` werden beim Einfügen ersetzt – der Text bleibt vor dem Senden änderbar.
- **Zeit pro Ticket in der Auswertung:** neue Gruppierung „Ticket“ und Filter „Kategorie“; Ticketnummer in CSV, Excel
  und PDF der Buchungen.
- **Helpdesk-Kennzahlen** (Chef, Auswertung): neu, erledigt, offen, Ø Reaktionszeit (Eingang → erste Antwort/Notiz),
  Ø Lösungszeit, Ø Zeit pro Ticket – aufgeteilt nach Kunde/Projekt, Kategorie, Quelle und Monat; als CSV.
- **Ticket-Bericht als PDF** (Knopf „PDF“ in der Ticketansicht): Logo, Eckdaten, Verlauf mit Anhangsnamen, gebuchte Zeiten
  mit Summe – z. B. als Anlage zur Rechnung. Interne Notizen nur auf Wunsch.

### Geändert
- Auswertungs-Export (Excel/CSV) hat eine zusätzliche Spalte „Ticket“.

### Technik
- Datenbank-Schema Version 10 (Kategorien, Textbausteine, Zeitpunkt der ersten Reaktion – bei bestehenden Tickets aus
  dem Verlauf nachgetragen).

## [0.9.0] – 2026-11-05

### Neu
- **Melder-Portal** unter `…/portal` (Verwaltung → Helpdesk → „Melder-Portal“ einschalten): Melder melden sich mit
  einem **Anmelde-Link per Mail** an – ohne Passwort, 30 Minuten gültig, nur einmal nutzbar, danach 30 Tage angemeldet.
- **Meine Tickets:** nur die eigenen (mit der eigenen Adresse), mit Status und letzter Änderung.
- **Ticketansicht für Melder:** eigene Meldungen und die Antworten des Supports mit Anhängen – **interne Notizen,
  Systemeinträge und Zeiten sieht der Melder nie**. Antworten mit Bildschirmfotos/PDF, „✓ Problem gelöst“ schließt das
  Ticket, „Problem besteht noch“ öffnet es wieder. Antworten und Wiederöffnen schicken dem Bearbeiter einen Hinweis.
- **Neues Problem melden** im Portal – das Projekt ergibt sich aus der Adresse (bei mehreren zur Auswahl).
- **Statuslink in jeder Mail** an den Melder („Ticket ansehen und antworten“): öffnet genau dieses eine Ticket ohne
  Anmeldung. In der Ticketansicht lässt er sich kopieren und **erneuern** (der alte gilt dann nicht mehr).
- Neue Quelle „Portal“ in der Ticketliste; Antworten des Melders per Mail und per Portal laufen über denselben Weg.

### Geändert
- Das Portal ist nach dem Update **aus**. Ohne eingetragene öffentliche Adresse (Einstellungen) gibt es keine Links in Mails.

### Sicherheit
- Anmelde-Links und Sitzungen nur als SHA-256-Hash gespeichert; die Antwort auf „Link schicken“ ist immer gleich
  (keine Prüfung, welche Adressen bekannt sind). Höchstens 3 Links pro Adresse und 10 pro Absender in 15 Minuten.
  Der Schlüssel steht nur im Teil nach `#` der Adresse und landet so nicht in Server- oder Proxy-Protokollen.
- Portal-Sitzung mit eigenem Cookie (HttpOnly, SameSite=Lax), getrennt von den Mitarbeiter-Konten.
- Statuslinks per HMAC-SHA-256 aus einem zufälligen Schlüssel der Installation, Ticket-ID und Salz pro Ticket.
- Dateien im Portal nur zu eigenen Nachrichten (30 Minuten lang, höchstens 5), Typ am Inhalt geprüft; Download nur von
  Dateien an Meldungen und Antworten, nie von internen Notizen.

### Technik
- Datenbank-Schema Version 9 (Anmelde-Links, Portal-Sitzungen, Salz für Statuslinks).

## [0.8.0] – 2026-11-05

### Neu
- **Meldungen per E-Mail-Postfach (IMAP):** Die App ruft ein Postfach (z. B. `support@…`) alle 1–60 Minuten ab
  (Standard 2) und macht aus neuen Mails Tickets – mit Eingangsbestätigung und Hinweis an den Bearbeiter wie beim
  Formular. Einstellungen, „Verbindung testen“, „Jetzt abrufen“ und Stand des letzten Abrufs unter Verwaltung → Helpdesk.
- **Zuordnung zum Projekt:** zuerst ein Melder, der schon einmal gemeldet hat, dann die neuen **Absender-Domains pro
  Projekt** (z. B. `praxis-muster.de`; bei Freemail wie gmx.de die einzelne Adresse).
- **Posteingang „Unzugeordnet“** (nur Chef) in der Ticket-Seitenleiste: Mails ohne passendes Projekt mit Text, Anhängen
  und Grund. Projekt wählen → „Ticket anlegen“, auf Wunsch wird die Domain dabei fürs nächste Mal gemerkt; oder „Verwerfen“.
- **Antworten per Mail landen im Ticket:** über `[#T-2026-0042]` im Betreff oder die Antwort auf unsere letzte Mail
  (In-Reply-To). Der zitierte alte Text wird abgeschnitten. Ein wartendes oder erledigtes Ticket ist danach wieder
  „In Arbeit“, der Bearbeiter bekommt einen Hinweis. Anhängen dürfen nur der Melder, seine Domain oder die
  Absender-Domains des Projekts – alle anderen landen im Posteingang.
- Verarbeitete Mails wandern in den Ordner **„Zeitmanagement/Erledigt“** (wird angelegt; Trennzeichen des Servers
  wird beachtet, ohne MOVE-Unterstützung per Kopieren + Löschen). Jede Mail wird nur einmal verarbeitet.
- Anhänge aus Mails wie beim Formular: PNG, JPG, PDF bis 10 MB, höchstens 5 – was fehlt, steht im Verlauf.
- Der Zähler am Reiter „Tickets“ zählt jetzt auch unzugeordnete Mails mit.

### Sicherheit
- Abwesenheitsnotizen, Rückläufer, Newsletter, Zustellberichte und Mails von der eigenen Adresse werden ignoriert
  (keine Mail-Schleifen). Höchstens 10 neue Tickets pro Absender und Stunde, der Rest geht in den Posteingang.
- Mails über 25 MB werden nicht geladen; sie bleiben im Postfach und erscheinen als Hinweis.
- HTML-Mails werden in Text umgewandelt (ohne Skripte, Styles, Bilder). Nur verschlüsselte Verbindungen (SSL oder STARTTLS).
- Das Postfach-Passwort wird wie das SMTP-Passwort **nicht** in Sicherungen gespeichert.

### Technik
- Datenbank-Schema Version 8 (Posteingang, verarbeitete Mails, Absender-Domains, Message-ID der letzten Mail je Ticket).
- Nur Standardbibliothek (`imaplib`, `email`) – keine neue Abhängigkeit.

## [0.7.0] – 2026-11-05

### Neu
- **Helpdesk** als neuer Reiter „Tickets“: Mitarbeiter deiner Kunden (oder im eigenen Betrieb) melden Probleme über ein
  **öffentliches Meldeformular**, du arbeitest sie als Tickets ab. Ticketnummern wie `T-2026-0042`, die Zählung beginnt
  jedes Jahr neu.
- **Meldeformular pro Projekt** mit eigenem, geheimem Link (Verwaltung → Helpdesk): Name, E-Mail, Telefon, Betreff,
  Beschreibung, Dringlichkeit („Arbeit steht still“) und bis zu 5 **Anhänge** (PNG, JPG, PDF, je 10 MB). Hinweis
  über dem Absenden-Knopf (z. B. „Bitte keine Patientendaten“) und optional Link zu Datenschutzhinweisen.
  „Neuer Link“ macht den alten ungültig, „Abschalten“ legt das Formular still.
- **Ticketliste** mit Ansichten Neu, Mir zugewiesen, Alle offenen, Wartet auf Rückmeldung, Erledigt und nach Projekt
  (gruppiert nach Kunde), Suche nach Nummer, Titel oder Melder, Zähler für neue Tickets am Reiter.
- **Ticketansicht** mit Verlauf: Meldung, **Antworten an den Melder per Mail** (mit Anhängen), **interne Notizen**,
  Statuswechsel und Mails als Einträge. Status, Priorität, Bearbeiter und Projekt direkt änderbar, „Senden + Erledigt“
  in einem Schritt. Tickets lassen sich auch von Hand anlegen (z. B. nach einem Anruf).
- **Zeit pro Ticket:** Stoppuhr direkt am Ticket (in Liste und Ansicht) – gebucht wird auf das Projekt des Tickets, mit
  „vor Ort“. Ein neues Ticket ist beim Start automatisch „in Arbeit“ und gehört dir. Die Ticketnummer steht in der
  Kopfzeile, unter Zeiten und in der Buchung; nachgetragene Zeiten können ebenfalls ein Ticket haben.
- **Mails:** Eingangsbestätigung mit Ticketnummer, Antworten, „erledigt“ – einzeln abschaltbar. Neue Meldungen gehen
  als Hinweis-Mail an den Bearbeiter des Formulars (sonst an den Chef), dringende mit „DRINGEND“ im Betreff. Alle
  Mails tragen die Kennung `[#T-…]` im Betreff und `Auto-Submitted`, damit Abwesenheitsnotizen keine Schleifen bauen.
  Schlägt eine Mail fehl, steht das im Verlauf – das Ticket bleibt gespeichert.
- **Aufbewahrung:** Erledigte Tickets werden nach einer einstellbaren Frist (3–36 Monate, Standard 12, oder nie) samt
  Verlauf und Anhängen gelöscht. Gebuchte Zeiten bleiben, die Ticketnummer wandert in ihre Notiz.
- **Module an- und abschaltbar** (Verwaltung → Module): Aufgaben, Projektzeiten, Kalender, Dienstplan und Helpdesk.
  Ein abgeschaltetes Modul verschwindet aus Menü, Kalender, Abo und Mails, die Schnittstelle antwortet mit 403 – die
  Daten bleiben erhalten. So lässt sich die App z. B. nur als Helpdesk oder nur als Dienstplan nutzen.
- Änderungsprotokoll mit dem neuen Bereich „Helpdesk“.

### Geändert
- Der Helpdesk ist nach dem Update **abgeschaltet** und muss unter Verwaltung → Module eingeschaltet werden – ein
  Update schaltet also kein öffentliches Formular frei.
- Sieben Reiter: Abstände in der Kopfzeile etwas enger, der Stoppuhr-Text verschwindet auf mittelgroßen Bildschirmen.

### Sicherheit
- Meldeformular: höchstens 5 Meldungen pro Absenderadresse und 20 pro Formular in 15 Minuten, verstecktes Feld gegen
  Spam-Programme, Link wird bei abgeschaltetem Modul oder Formular zu 404.
- Anhänge: Typ wird am **Inhalt** geprüft (SVG/HTML abgelehnt), Dateiname bereinigt, Größe schon beim Empfang begrenzt.
  Hochladen nur 30 Minuten nach dem Absenden mit dem Schlüssel aus der Antwort. Download nur angemeldet, immer als
  Anhang mit `nosniff` und `Content-Security-Policy: sandbox`.
- Mitarbeiter sehen nur Tickets ihrer Projekte, Löschen und Helpdesk-Verwaltung nur der Chef.

### Technik
- Datenbank-Schema Version 7 (Tickets, Verlauf, Anhänge, Formulare; `ticket_id` an Zeitbuchungen). Anhänge liegen in
  der Datenbank und sind damit in jeder Sicherung enthalten.
- DSM-Fenster: Anfragen bis 11 MB (für Anhänge).

## [0.6.0] – 2026-11-05

### Neu
- **Dienstplan** als neuer Reiter: Wochenraster Mitarbeiter × Montag–Sonntag mit Stundensumme pro Person und
  **Besetzung** pro Tag. Der Chef trägt per Klick eine Schichtart ein oder eigene Zeiten mit Pause und Notiz;
  geteilte Dienste sind möglich, Überschneidungen (auch über Mitternacht) werden abgelehnt.
- **Schichtarten** unter Verwaltung → Dienstplan: Frühdienst, Spätdienst, Nachtdienst, Urlaub, Krank und Frei sind
  voreingestellt; Name, Kürzel, Zeiten, Pause und Farbe änderbar, eigene anlegen, archivieren. Geplante Wochen
  behalten ihre Werte, auch wenn eine Schichtart später geändert wird.
- **Vorwoche übernehmen** kopiert alle Schichten der letzten Woche.
- **Veröffentlichen:** Entwürfe sehen nur der Chef; nach dem Veröffentlichen das ganze Team. Auf Wunsch bekommt jede
  Person ihre Schichten der Woche per Mail. „Zurücknehmen“ blendet die Woche wieder aus.
- **Wochenplan als PDF** im Querformat mit Firmenname, Logo, Farben, Stunden, Besetzung und Legende.
- Eigene veröffentlichte **Schichten im Kalender** und im **Kalender-Abo** (iCal).
- Festlegen, **wer im Dienstplan steht** (z. B. den Chef ausblenden); am Handy zusätzlich „Meine Woche“.
- Änderungsprotokoll mit dem neuen Bereich „Dienstplan“.

### Geändert
- Die Kopfzeile bleibt mit sechs Reitern und laufender Stoppuhr auch auf kleineren Bildschirmen einzeilig.

### Technik
- Datenbank-Schema Version 6 (Schichtarten, Schichten, veröffentlichte Wochen, „im Dienstplan“ je Benutzer).
- PDF-Erzeugung kann jetzt auch Querformat.

## [0.5.0] – 2026-11-05

### Neu
- **Kalender** mit Monats-, Wochen- und Tagesansicht (am Handy startet er in der Tagesansicht). Termine per Klick ins
  Raster anlegen, mit Uhrzeit oder ganztägig, mehrtägig, mit Ort, Projekt (Farbe) und Notiz; überlappende Termine
  stehen nebeneinander, eine rote Linie zeigt die aktuelle Uhrzeit.
- **Serientermine:** täglich, werktags, wöchentlich, alle 2 Wochen, monatlich, alle 3 Monate, jährlich – optional mit
  Enddatum. Einzelne Termine einer Serie löschen („Nur diesen Termin“) oder die ganze Serie. Uhrzeiten bleiben über
  die Sommer-/Winterzeit hinweg gleich.
- **Aufgaben im Kalender:** fällige Aufgaben erscheinen gestrichelt (mit Uhrzeit im Raster), abschaltbar.
- **Teilnehmer (Team):** Termine sind für die anlegende Person, die Teilnehmer und den Chef sichtbar.
- **Kalender-Abo (iCal) fürs Handy:** persönlicher geheimer Link unter „Mein Zugang“ – für iPhone, Outlook und Google
  Kalender. Mit Serien (RRULE), ausgefallenen Terminen, Zeitzone, Ort, Notiz und **Erinnerung** („15 Minuten vorher“),
  auf Wunsch mit fälligen Aufgaben. „Neuen Link erzeugen“ macht den alten sofort ungültig, „Link sperren“ beendet das Abo.
- Änderungsprotokoll mit dem neuen Bereich „Kalender“.

### Technik
- Datenbank-Schema Version 5 (Termine, Teilnehmer, Ausnahmen, Abo-Schlüssel – nur als Hash gespeichert).

## [0.4.0] – 2026-11-05

### Neu
- **Wiederkehrende Aufgaben:** täglich, werktags, wöchentlich, alle 2 Wochen, monatlich, alle 3 Monate, jährlich – im
  Bearbeiten-Feld „Wiederholung“ oder per Schnelleingabe („jeden montag“, „monatlich“, „alle 2 wochen“). Beim Erledigen
  entsteht die nächste Aufgabe mit Priorität, Liste, Zuständigen und Checkliste; der nächste Termin liegt immer nach heute.
- **Checkliste (Unteraufgaben)** in jeder Aufgabe – abhaken, hinzufügen, entfernen; Fortschritt „☑ 1/3“ in der Liste.
- **Erinnerung zu einer Uhrzeit:** Aufgaben mit Uhrzeit („um 14:30“) schicken zu dieser Zeit eine Mail an die Zuständigen.
  Der Zeitplan prüft dafür jetzt jede Minute.
- **Projektbudget** in Stunden mit Verbrauchsbalken im Projekt und in der Auswertung; Warn-Mail an den Chef bei 80 % und 100 %.
- **„Abgerechnet“-Kennzeichen:** In der Auswertung markiert der Chef alle offenen Zeiten der Auswahl oder einzelne
  Buchungen als abgerechnet (mit Vermerk, z. B. Rechnungsnummer) – und kann es zurücknehmen. Abgerechnete Zeiten sind
  gegen Ändern und Löschen gesperrt. Neuer Filter „Abrechnung“ (alle / nicht abgerechnet / abgerechnet), Kennzahlen
  „davon offen“ und „abgerechnet“, Spalten „Abgerechnet“ und „Vermerk“ in Excel und CSV.

### Technik
- Datenbank-Schema Version 4 (Wiederholung, Uhrzeit, Checkliste, Budget, Abrechnung).

## [0.3.0] – 2026-11-05

### Neu
- **Projektzeiten – Stoppuhr:** Projekt (und optional Aufgabe) wählen, Start drücken. Pro Person läuft höchstens eine Uhr;
  wer ein anderes Projekt wählt oder startet, beendet die laufende automatisch. Notiz, Aufgabe und „vor Ort“ lassen sich
  ändern, während die Uhr läuft, der Beginn lässt sich korrigieren. Eine vergessene Uhr wird beim Stoppen auf 24 Stunden gekürzt.
- **▶ an jeder Aufgabe** in einem Projekt startet die Stoppuhr direkt für diese Aufgabe, ■ stoppt sie.
- **Laufende Stoppuhr in der Kopfzeile** – auf jeder Seite sichtbar und mit einem Klick zu stoppen.
- **Nachtragen** mit Datum, von/bis oder Dauer (1:30 oder 1,5), auch über Mitternacht. Der Chef kann für andere nachtragen.
- **Kennzeichen „vor Ort“** für Termine beim Kunden.
- **Wochenansicht** mit Tagessummen, Wochensumme und Bearbeiten/Löschen jeder Buchung; der Chef kann die Woche jeder Person ansehen.
- **Auswertung:** Zeitraum (Woche, Monat, Jahr, frei), Kunde, Projekt, Mitarbeiter; gruppiert nach Kunde → Projekt, Projekt,
  Projekt → Aufgabe, Mitarbeiter → Projekt oder Tag; Summen mit Anteil oder Einzelbuchungen.
- **Export als PDF, Excel und CSV** – mit Firmenname und Logo, PDF mehrseitig, Excel mit Übersicht und Buchungen, alles gegen
  Formel-Injection abgesichert. Exporte stehen im Änderungsprotokoll.
- Buchungen derselben Person dürfen sich nicht überschneiden. Projekte mit gebuchten Zeiten lassen sich nur archivieren, nicht löschen.

### Rechte
- Mitarbeiter buchen nur auf Projekte, in denen sie Mitglied sind, und sehen in Woche und Auswertung nur ihre eigenen Zeiten.
  Der Chef sieht und ändert alle.

### Technik
- Datenbank-Schema Version 3 (Zeitbuchungen). openpyxl (reines Python) für den Excel-Export im Paket.

## [0.2.0] – 2026-11-04

### Neu
- **Aufgaben** mit Fälligkeit, Priorität (hoch, mittel, normal), Notiz und – im Team-Modus – Zuständigen.
  Ansichten: Heute, Überfällig, Demnächst, Meine Aufgaben, Alle offenen, Ohne Liste, Erledigt. Offene Aufgaben
  sind nach „Überfällig / Heute / Demnächst / Ohne Datum“ gruppiert. Abhaken per Klick, Bearbeiten direkt in der Liste.
- **Projekte und Aufgabenlisten:** Projekte gehören optional zu einem Kunden (später das Ziel für Zeitbuchungen),
  Aufgabenlisten sind einfache Sammlungen. Mit Farbe, Mitgliedern, Archivieren und Löschen (nur wenn leer).
  Kunden lassen sich direkt beim Anlegen eines Projekts neu anlegen.
- **Rechte im Team:** Der Chef sieht und darf alles. Mitarbeiter sehen nur ihre Projekte und Listen, ihnen zugewiesene
  Aufgaben und eigene ohne Liste; Listen dürfen sie selbst anlegen, Projekte nicht.
- **Schnelleingabe:** „Backup prüfen morgen !hoch #büro @anna“ – Datum, Priorität, Liste und Zuständige in einer Zeile.
  Was erkannt wurde, zeigt die App schon beim Tippen; Unbekanntes bleibt im Titel.
- **Tägliche Erinnerungs-Mail** mit überfälligen und heute fälligen Aufgaben: Uhrzeit unter Verwaltung → Mail,
  pro Person unter „Mein Zugang“ abschaltbar und sofort testbar. Höchstens eine Mail am Tag, bei Fehlern bis zu
  drei Versuche.
- **Handy:** Ansichten und Listen über ein Auswahlfeld statt der Seitenleiste.
- Änderungsprotokoll mit den neuen Bereichen „Aufgaben“ und „Projekte & Kunden“.

### Technik
- Datenbank-Schema Version 2 (Kunden, Projekte, Mitglieder, Aufgaben, Zuständige, Erinnerungsprotokoll) –
  bestehende Datenbanken werden beim Update automatisch erweitert.

## [0.1.0] – 2026-11-04

Erste Version: das Fundament. Aufgaben (0.2) und Projektzeiten (0.3) folgen.

### Neu
- **Synology-Paket für DSM 7** (noarch – ein Paket für Intel/AMD und ARM), läuft mit dem Python der NAS (3.8 bis 3.13).
- **Installationsassistent:** Betriebsart (nur ich / Team), Admin-Passwort, Firmenname und Port.
- **Betriebsart Einzelperson oder Team**, später umschaltbar. Im Modus Einzelperson gibt es genau ein Konto –
  jeder DSM-Administrator landet darin, Benutzer und Rollen sind ausgeblendet.
- **Eigenes DSM-Fenster mit Single Sign-on** und Anmeldung mit DSM-Konto (inklusive Zwei-Faktor-Code) oder eigenem Konto.
- **Benutzerverwaltung** im Team-Modus: Chef/Admin und Mitarbeiter, anlegen, bearbeiten, deaktivieren;
  DSM-Benutzer werden auf Wunsch beim ersten Öffnen automatisch angelegt.
- **Firmenname und Logo** in Kopfzeile und Anmeldung, **vier Designs** (Klassisch, Synology DSM, Dunkel, Warm & groß),
  pro Person wählbar.
- **Mailserver (SMTP)** mit Testmail – für die Erinnerungen ab Version 0.2.
- **Port änderbar** unter Verwaltung → System: Die App prüft den Port, speichert ihn und startet sich selbst neu.
- **Nächtliche Datensicherung** in den Paketordner und einen freigegebenen Ordner, Wiederherstellen, Herunterladen
  und Löschen per Klick.
- **Updates übers Paket-Zentrum** – die App ist ihre eigene Paketquelle.
- **Änderungsprotokoll** mit Filtern und CSV-Export.
- **Datenbank-Migrationen** über `PRAGMA user_version`, schrittweise und in Transaktionen.

### Sicherheit
- Passwörter mit PBKDF2, Sitzungen als Cookie bzw. Header mit CSRF-Schutz, Login-Sperre pro Adresse und pro Benutzername.
- DSM-Passwortprüfung nur gegen die NAS selbst, ohne Proxy-Variablen und ohne Weiterleitungen.
- Echte Client-IP hinter dem DSM-Reverse-Proxy nur von 127.0.0.1, kein SMTP-Passwort in Sicherungen,
  CSV-Export gegen Formel-Injection geschützt. Details in [SECURITY.md](SECURITY.md).

[1.5.2]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.5.2
[1.5.1]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.5.1
[1.5.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.5.0
[1.4.3]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.4.3
[1.4.2]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.4.2
[1.4.1]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.4.1
[1.4.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.4.0
[1.3.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.3.0
[1.2.1]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.2.1
[1.2.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.2.0
[1.1.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.1.0
[1.0.2]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.0.2
[1.0.1]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.0.1
[1.0.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v1.0.0
[0.9.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v0.9.0
[0.8.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v0.8.0
[0.7.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v0.7.0
[0.6.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v0.6.0
[0.5.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v0.5.0
[0.4.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v0.4.0
[0.3.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v0.3.0
[0.2.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v0.2.0
[0.1.0]: https://github.com/rinkelzz/zeitmanagement/releases/tag/v0.1.0
