"""Opt-in automatic Helpdesk replies. Use handbook word fingerprints for local search."""
import re
import http.client

from . import assistant_hook as hook, helpdesk as hd

PAUSE = "Channa pausiert. Persönliche Bearbeitung angefordert."
PAUSE_PATTERN = "Channa pausiert.%"
TIM = "Danke für deinen Hinweis. Ich habe um persönliche Unterstützung gebeten."
CHECK = "Ich habe deine Frage zur persönlichen Prüfung weitergegeben."


def current(text):
    return re.split(r"(?im)^(?:>|von:|from:|am .+ schrieb|--\s*$|du kannst jederzeit .*?persönlich)", text)[0].lower()


def handover(text, name=""):
    for line in re.split(r"[.!?\n]", current(text)):
        if name and re.search(r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)", line) and re.search(
                r"einschalt|informier|übernehm|sprech|kontakt|dazuhol|bitte|weiterleit|übergeb", line) and not re.search(
                r"\b(?:nicht|kein\w*)\b", line):
            return True
        if re.search(r"\b(?:nicht|kein\w*)\s+(?:an\s+)?tim\b|\btim\s+(?:bitte\s+)?nicht\b", line):
            continue
        if re.search(r"\btim\b|\b(?:menschen?|menschlichen?|rückruf|zurückrufen|weiterleiten|eskalieren)\b", line):
            return True
        if re.search(r"persönlich\w*|mitarbeiter\w*|support|ansprechpartner\w*|jemand\w*|berater\w*", line) and re.search(
                r"sprech|kontakt|übernehm|einschalt|verbinde|dazuhol|zuschalt|bitte|anruf|übergeb|melden|weitergeb", line):
            return True
    return False


def query(text):
    # Compare fingerprints only against the local handbook vocabulary. Never send raw tickets.
    import hashlib
    text = re.sub(r"\S*(?:@|https?://|www\.)\S*|(?:name|telefon|adresse|versichertennummer)\s*:.*", " ", current(text))
    words = re.findall(r"\b[a-zäöüß]{2,45}\b", text)
    if not words or len(words) > 90:
        return ""
    return "kb1:" + ".".join(hashlib.sha256(w.encode()).hexdigest()[:16] for w in words)


def trusted_source(source, category):
    name = category.strip().upper()
    if not name or not isinstance(source, str) or any(c in name for c in "/\\"):
        return False
    return (source.startswith((f"{name}-Hilfe/", f"02 Software/{name}/"))
            and "\\" not in source and all(part not in ("", ".", "..") for part in source.split("/")))


def decide(text, target, category=""):
    if handover(text):
        return TIM, True
    encoded = query(text)
    if not target or not encoded:
        return CHECK, True
    try:
        answer = hook.ask_n8n(target, encoded)
        body = answer["text"].strip()
        if answer["status"] == "tim":
            return TIM, True
        if (answer["status"] == "klar" and trusted_source(answer["source"], category)
                and 0 < len(body) <= 1500 and not re.search(r"https?://|@|passwort|patientendaten|www\.", body, re.I)):
            return body.replace("**", ""), False
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
        pass
    return CHECK, True


def respond(db, row, cfg):
    tid, mid = row["tid"], row["message_id"]
    def finish():
        db.execute("DELETE FROM helpdesk_events WHERE message_id=?", (mid,))

    def changed():
        return db.execute("""SELECT 1 FROM ticket_messages WHERE ticket_id=? AND
            ((kind='requester' AND id>?) OR (kind='reply' AND (via!='channa' OR id>?))
             OR (kind='system' AND body LIKE ?) OR (kind='draft' AND via!=?))""",
                          (tid, mid, mid, PAUSE_PATTERN, "channa:" + str(mid))).fetchone()

    mark = "channa:" + str(mid)
    pending = db.execute("SELECT * FROM ticket_messages WHERE ticket_id=? AND via=? AND kind='draft'",
                         (tid, mark)).fetchone()
    if changed():
        # A manual draft or a newer message must never suppress a personal request.
        if handover(row["body"], hook.contact(db)) and not db.execute(
                "SELECT 1 FROM ticket_messages WHERE ticket_id=? AND kind='system' AND body LIKE ?", (tid, PAUSE_PATTERN)).fetchone():
            notify(db, row, hook.HANDOVER, True)
            hd.system_message(db, tid, PAUSE)
        finish()
        return
    if not pending:
        question = (row["title"] + "\n" if row["first_message"] else "") + row["body"]
        category = db.execute("""SELECT c.name FROM tickets t JOIN ticket_categories c ON c.id=t.category_id
            WHERE t.id=? AND c.id=? AND c.archived=0""", (tid, hd.get_setting(db, "hd_channa_category_id"))).fetchone()
        if not category:
            finish()
            return
        answer, pause = ((TIM, True) if handover(question, hook.contact(db))
                         else decide(question, cfg.get("n8n"), category["name"]))
        t = hd.load(db, tid)
        if not t or t["status"] == "done" or t["project_id"] != row["project_id"] or changed() or not hook.automatic(db, t["project_id"], tid):
            finish()
            return
        intro = hook.INTRO + "\n\n" if row["first_message"] else ""
        footer = "" if pause else "\n\n" + hook.invitation(db)
        body = intro + answer + footer + "\n\nBitte sende keine Patientendaten oder Zugangsdaten."
        db.execute("""INSERT INTO ticket_messages(ticket_id,kind,author_name,body,created_at,via)
                      VALUES (?,'draft','Channa',?,?,?)""", (tid, body, hd.now_utc_str(), mark))
        pending = db.execute("SELECT * FROM ticket_messages WHERE ticket_id=? AND via=?", (tid, mark)).fetchone()
    body = pending["body"]
    pause = CHECK in body or TIM in body or "zur persönlichen Prüfung an " in body or "um persönliche Unterstützung gebeten." in body
    t = hd.load(db, tid)
    if not hd.valid_email(t["requester_email"]) or hd.get_setting(db, "hd_mail_reply") != "1":
        notify(db, row, "Kein Kundenversand möglich. Entwurf:\n\n" + body, True)
        hd.system_message(db, tid, PAUSE)
        finish()
        return
    hello = "Hallo " + t["requester_name"] + ",\n\n" if t["requester_name"] else "Hallo,\n\n"
    notify(db, row, hello + body, pause)
    t2 = hd.load(db, tid)
    if (changed() or not t2 or t2["status"] == "done" or t2["requester_email"] != t["requester_email"]
            or t2["project_id"] != row["project_id"] or not hook.automatic(db, t2["project_id"], tid)
            or not db.execute("SELECT 1 FROM ticket_messages WHERE id=? AND via=? AND kind='draft' AND body=?",
                              (pending["id"], mark, body)).fetchone()):
        finish()
        return
    # Consume the event before SMTP. Ambiguous failures require human review, never blind retries.
    finish()
    if pause:
        hd.system_message(db, tid, PAUSE)
    if hd._send(db, tid, t["requester_email"], hd.tag(t) + " Re: " + t["title"],
                hello + body + hd._footer(db, t), "Antwort"):
        now = hd.now_utc_str()
        db.execute("UPDATE ticket_messages SET kind='reply',via='channa',created_at=? WHERE id=? AND via=?",
                   (now, pending["id"], mark))
        db.execute("""UPDATE tickets SET first_response_at=COALESCE(first_response_at,?),updated_at=?,
            status=CASE WHEN status='new' THEN 'open' ELSE status END WHERE id=?""", (now, now, tid))
    else:
        hd.system_message(db, tid, "Channa: Kundenversand fehlgeschlagen. Entwurf prüfen.")
        notify(db, row, "Kundenversand fehlgeschlagen. Bitte Entwurf prüfen.", True)


def notify(db, row, body, pause):
    admin = db.execute("SELECT email FROM users WHERE username='admin' AND is_admin=1 AND active=1").fetchone()
    nr = hd.number(row["year"], row["seq"])
    subject = "Bitte persönlich übernehmen" if pause else "Channa – Antwortkopie"
    try:
        if not admin or not hd.valid_email(admin[0] or "") or not hd.mail_ready(db):
            raise hd.MailError("Admin-Adresse oder SMTP fehlt")
        hd.send_mail(db, admin[0], f"[{nr}] {subject}", body, headers={"Auto-Submitted": "auto-generated"})
    except hd.MailError:
        if row["attempts"] == 0:
            hd.system_message(db, row["tid"], "Channa: Admin-Mail fehlgeschlagen. Automatischer Versand gestoppt.")
        raise
