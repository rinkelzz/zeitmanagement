# Lokale Ersthilfe im Helpdesk

Ab 1.7.4 unter Verwaltung → Helpdesk → Automatische KI-Antworten einen aktiven Bereich
auswählen und speichern. Das gilt auch nach einem Update und für den Entwurfsbetrieb.
Ohne Auswahl, bei archiviertem Bereich und für Webseitenprojekte bleibt die Bearbeitung manuell.
Für automatische Antworten muss die Quelle zum Bereich passen. Zum Beispiel akzeptiert
der Bereich „Software“ Dateien in `SOFTWARE-Hilfe/` oder `02 Software/SOFTWARE/`.
Die Zuordnung erfolgt über die Kategorie-ID. Eine Umbenennung ändert den erwarteten Quellpfad.

## Optionaler Automatikbetrieb ab 1.6.0

Vor dem Upgrade die Datenbank sichern. Unter Verwaltung → Helpdesk → Automatische KI-Antworten optional einen Namen für die persönliche Übergabe und genau ein aktives Projekt,
die private IPv4-Adresse des Channa-Dienstes und den separat geprüften SHA-256-Fingerabdruck
des TLS-Zertifikats (64 Hex-Zeichen, ohne Doppelpunkte) eintragen. Im Profil des aktiven
Kontos admin die Mailadresse prüfen. Antworten per Mail und die Channa-Freigabe aktivieren.
Ohne zuverlässigen Mailempfang auch den Portalzugang für Rückfragen sicherstellen.

Der Dienst erwartet POST /webhook/channa-entwurf auf Port 8766. Nur die NAS darf diesen
Endpunkt erreichen. Ab 1.6.1 sendet die NAS im Automatikbetrieb Wortfingerabdrücke an den
lokalen Suchdienst (kb1). Diese sind keine Anonymisierung. Der Dienst gleicht sie mit dem
Handbuch ab. Nur bei passenden Quellen und eindeutiger Frage darf er klar zurückgeben.
Ein älterer Dienst versteht kb1 nicht und löst die persönliche Übergabe aus.
Die externe Textgenerierung erhält ausgewählte Handbuchauszüge. Die Antwort muss status,
text und source liefern. Ohne klare Antwort erhält der Administrator die Übergabe.
Jede automatische Antwort wird zuerst als Entwurf gespeichert und dem Administrator vor dem
Kundenversand per SMTP übermittelt. Eine SMTP-Annahme garantiert keine Zustellung.
Eine manuelle Antwort oder persönliche Übergabe unterbricht die Automatik im Ticket.
Durch Deaktivieren des Schalters stoppt die Automatik. Der API-Schlüssel bleibt unabhängig.

Die folgenden manuellen Einstellungen betreffen den separaten Entwurfsmodus.

Die Funktion ist standardmäßig aus. Vor der Installation eine Datensicherung erstellen.
Die App aktualisiert das Datenbankschema auf Version 15. Ältere App-Versionen brauchen zur Rückkehr die Sicherung.

## Einrichtung auf der Test-Synology

1. Im Zeitmanagement das Modul Helpdesk einschalten, ein Testprojekt mit Meldeformular anlegen und die numerische Projekt-ID ermitteln. Bei Kategorien mit Weiterleitung zählt das Zielprojekt.
2. SMTP konfigurieren und die E-Mail-Adresse des aktiven Administratorkontos mit Benutzernamen `admin` prüfen. Der zugewiesene Bearbeiter kann eine andere Person sein.
3. Im Datenordner des Pakets neben `zeitmanagement.db` die Datei `helpdesk-hook.json` in UTF-8 anlegen. Die 42 durch die tatsächliche Projekt-ID ersetzen.

```json
{"projects": [42]}
```

4. Paket neu starten. Der Zeitplaner muss laufen und der App-Port über 127.0.0.1 erreichbar sein. Es ist keine zusätzliche Portfreigabe erforderlich.
5. Mit Testdaten „Bitte persönlich übernehmen“ melden. Im Ticket einen Entwurf von Channa und einen internen SMTP-Vermerk prüfen. Im Admin-Postfach muss zusätzlich zum normalen Hinweis die Mail „[T-…] Bitte persönlich übernehmen“ eintreffen. Danach eine Antwort über das Portal testen. Es darf keine zweite Vorstellung entstehen.
6. Zum Abschalten die Projektliste leeren und neu starten.

## Optionales lokales Sprachmodell

Ohne Modell werden persönliche Anfragen anhand von Formulierungen erkannt. Andere Meldungen gelten vorsichtshalber als unklar. Jede eingehende Meldung löst dann einen internen Hinweis aus. Nur beim ersten Eingang wird ein Entwurf mit einer Standardrückfrage oder einer Bestätigung angelegt.

Für individuelle Entwürfe kann ein bereits installiertes lokales Ollama-Modell auf derselben NAS genutzt werden. Nur ein lokal ausführbares Modell verwenden, den Cloud-Zugriff des Dienstes deaktivieren und den Dienst auf 127.0.0.1:11434 beschränken. Die Hardware muss für das Modell ausreichen. Beispiel mit Platzhalter für den lokal installierten Modellnamen

```json
{"projects": [42], "model": "lokaler-modellname"}
```

Der Dienst erhält bei neuen Tickets Betreff und Nachricht, bei Folgeantworten nur die aktuelle Nachricht. Freitext kann vertrauliche Angaben enthalten. Keine Patientendaten oder Zugangsdaten eintragen. Anhänge, Adressfelder und interne Notizen werden nicht mitgeschickt. Die vorhandenen normalen Helpdesk-Mails können weiterhin Ticketinhalte enthalten. Es besteht kein Zugriff auf dieses ChatGPT-Gespräch oder ein Handbuch.

## Zustellung und Grenzen

Die App speichert die Nachrichten-ID in SQLite und ruft im Hintergrund per HTTP einen mit einem zufälligen Prozessschlüssel geschützten internen Webhook auf. Dafür die App mit einem Serverprozess betreiben. Der Webhook versendet keine Antworten an Melder. Die bisherige Eingangsbestätigung bleibt unverändert. Entwürfe vor dem Versand prüfen. Vorhandene Entwürfe werden nicht überschrieben.

Bei Modellausfall oder ungültiger Ausgabe greift die Standardrückfrage. Bei SMTP-Fehlern erfolgen im Normalfall zwei weitere Versuche nach 15 und 30 Sekunden, danach steht ein Fehler im Ticket. Die Nachricht an den Administrator enthält die Ticketnummer und den Grund ohne Tickettext oder Anhänge. Eine SMTP-Annahme garantiert keinen Posteingang. Bei einem Abbruch nach SMTP-Annahme und vor dem Speichern kann ein Hinweis doppelt eintreffen. Bei deaktiviertem Projekt oder abgeschlossenem Ticket werden anstehende Ereignisse verworfen, sobald der aktive Dienst sie verarbeitet.
