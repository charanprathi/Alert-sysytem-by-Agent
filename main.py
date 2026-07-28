import imaplib
import email
import time
import requests
import json
import smtplib
import os
import sqlite3
from email.header import decode_header
from email.mime.text import MIMEText
from datetime import datetime
from twilio.rest import Client
from dotenv import load_dotenv

# Load credentials from .env file
if os.name == "nt":
    BASE_DIR = "C:\\emergency_monitor"
else:
    BASE_DIR = os.path.expanduser("~/emergency_monitor")

load_dotenv(os.path.join(BASE_DIR, ".env"))

GMAIL_USER           = os.getenv("GMAIL_USER")
GMAIL_PASSWORD       = os.getenv("GMAIL_PASSWORD")
TWILIO_ACCOUNT_SID   = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN    = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_FROM = os.getenv("TWILIO_WHATSAPP_FROM")
TO_WHATSAPP_NUMBER   = os.getenv("TO_WHATSAPP_NUMBER")
GEMINI_API_KEY       = os.getenv("GEMINI_API_KEY")
GEMINI_URL           = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"

CHECK_INTERVAL = 10

LOG_FILE = os.path.join(BASE_DIR, "alerts_log.txt")
DB_FILE  = os.path.join(BASE_DIR, "alerts.db")

IGNORED_SENDERS = [
    "no-reply@accounts.google.com",
    "noreply@google.com",
    "accounts.google.com"
]

try:
    twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
    twilio_client.region = "us1"
    twilio_client.edge = "ashburn"
except Exception as e:
    print(f"\n❌ [CRITICAL ERROR] Failed to configure Twilio Client: {e}")
    exit(1)

def init_db():
    os.makedirs(BASE_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            sender TEXT,
            subject TEXT,
            urgency TEXT,
            reason TEXT,
            preview TEXT,
            is_emergency INTEGER DEFAULT 1,
            whatsapp_sent INTEGER DEFAULT 0
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS email_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            sender TEXT,
            subject TEXT,
            is_emergency INTEGER DEFAULT 0,
            reason TEXT
        )
    """)
    conn.commit()
    conn.close()

def save_alert_to_db(sender, subject, urgency, reason, preview, whatsapp_sent):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        INSERT INTO alerts (timestamp, sender, subject, urgency, reason, preview, is_emergency, whatsapp_sent)
        VALUES (?, ?, ?, ?, ?, ?, 1, ?)
    """, (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), sender, subject, urgency, reason, preview, int(whatsapp_sent)))
    conn.commit()
    conn.close()

def save_email_log(sender, subject, is_emergency, reason):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        INSERT INTO email_log (timestamp, sender, subject, is_emergency, reason)
        VALUES (?, ?, ?, ?, ?)
    """, (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), sender, subject, int(is_emergency), reason))
    conn.commit()
    conn.close()

seen_ids = set()

def log_alert(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"\n[{timestamp}]\n{message}\n{'-'*50}\n")
        print(f"[📝] Logged to file")
    except Exception as e:
        print(f"[⚠️] Failed to write to log file: {e}")

def send_whatsapp(message):
    try:
        msg = twilio_client.messages.create(
            body=message,
            from_=TWILIO_WHATSAPP_FROM,
            to=TO_WHATSAPP_NUMBER
        )
        print(f"[✅] WhatsApp alert sent! SID: {msg.sid}")
        return True
    except Exception as e:
        print(f"[❌] Twilio API failure: {e}")
        return False

def auto_reply(to_email, original_subject):
    try:
        msg = MIMEText(
            "This is an automated response.\n\n"
            "Your email has been flagged as an EMERGENCY and an alert has been pushed.\n"
            "Someone will respond to you as soon as possible.\n\n"
            "-- Emergency Monitor System"
        )
        msg["Subject"] = f"Re: {original_subject} [Alert Received]"
        msg["From"] = GMAIL_USER
        msg["To"] = to_email
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(GMAIL_USER, GMAIL_PASSWORD)
            smtp.sendmail(GMAIL_USER, to_email, msg.as_string())
        print(f"[📤] Auto-reply sent to {to_email}")
    except Exception as e:
        print(f"[❌] Auto-reply error: {e}")

def ask_gemini(subject, body, sender):
    prompt = f"""You are an emergency email detector. Analyze this email and decide if it is a genuine emergency that needs immediate human attention.

From: {sender}
Subject: {subject}
Body: {body[:500]}

Reply with ONLY a JSON object in this exact format:
{{"is_emergency": true or false, "reason": "brief reason", "urgency": "high/medium/low"}}

Consider these as emergencies: accidents, medical issues, someone needing urgent help, disasters, danger to life.
Do NOT consider these as emergencies: promotional emails, newsletters, Google security alerts, spam, routine notifications."""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 200}
    }
    try:
        r = requests.post(GEMINI_URL, json=payload, timeout=15)
        if r.status_code == 200:
            result = r.json()
            text = result["candidates"][0]["content"]["parts"][0]["text"]
            text = text.strip().replace("```json", "").replace("```", "").strip()
            data = json.loads(text)
            return data.get("is_emergency", False), data.get("reason", ""), data.get("urgency", "low")
        else:
            print(f"[⚠️] Gemini error: {r.status_code} — falling back to keywords")
            return None, None, None
    except Exception as e:
        print(f"[⚠️] Gemini exception: {e} — falling back to keywords")
        return None, None, None

def keyword_fallback(subject, body):
    keywords = ["accident", "emergency", "urgent", "call me", "hospital",
                "help me", "critical", "sos", "danger", "injured", "fire",
                "police", "ambulance"]
    text = (subject + " " + body).lower()
    for kw in keywords:
        if kw in text:
            return True, kw
    return False, None

def decode_str(s):
    if s is None:
        return ""
    decoded = decode_header(s)
    result = ""
    for part, enc in decoded:
        if isinstance(part, bytes):
            result += part.decode(enc or "utf-8", errors="ignore")
        else:
            result += part
    return result

def is_ignored_sender(sender):
    sender_lower = sender.lower()
    for ignored in IGNORED_SENDERS:
        if ignored in sender_lower:
            return True
    return False

def get_email_body(msg):
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                try:
                    body += part.get_payload(decode=True).decode("utf-8", errors="ignore")
                except:
                    pass
    else:
        try:
            body = msg.get_payload(decode=True).decode("utf-8", errors="ignore")
        except:
            pass
    return body[:500]

def check_emails():
    global seen_ids
    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(GMAIL_USER, GMAIL_PASSWORD)
        mail.select("inbox")
        status, messages = mail.search(None, "UNSEEN")
        if status != "OK":
            mail.logout()
            return
        email_ids = messages[0].split()
        for eid in email_ids:
            if eid in seen_ids:
                continue
            seen_ids.add(eid)
            status, msg_data = mail.fetch(eid, "(RFC822)")
            if status != "OK":
                continue
            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)
            subject = decode_str(msg.get("Subject", "No Subject"))
            sender  = decode_str(msg.get("From", "Unknown"))
            body    = get_email_body(msg)
            print(f"\n[📧] New email from: {sender}")
            print(f"     Subject: {subject}")
            if is_ignored_sender(sender):
                print(f"[⏭️] Skipping system email")
                continue
            print(f"[🤖] Asking Gemini AI...")
            is_emergency, reason, urgency = ask_gemini(subject, body, sender)
            if is_emergency is None:
                is_emergency, keyword = keyword_fallback(subject, body)
                reason = f"Keyword detected: {keyword}"
                urgency = "high" if is_emergency else "low"
            save_email_log(sender, subject, is_emergency, reason)
            if is_emergency:
                alert = (
                    f"🚨 *EMERGENCY ALERT!* 🚨\n\n"
                    f"*From:* {sender}\n"
                    f"*Subject:* {subject}\n"
                    f"*Urgency:* {urgency.upper()}\n"
                    f"*Reason:* {reason}\n\n"
                    f"Preview:\n{body[:300]}"
                )
                print(f"[🚨] EMERGENCY! Reason: {reason}")
                sent_ok = send_whatsapp(alert)
                log_alert(alert)
                save_alert_to_db(sender, subject, urgency, reason, body[:300], sent_ok)
                sender_email = sender
                if "<" in sender:
                    sender_email = sender.split("<")[1].replace(">", "").strip()
                auto_reply(sender_email, subject)
            else:
                print(f"[✅] NOT an emergency ({reason})")
        mail.logout()
    except Exception as e:
        print(f"[❌] Email check error: {e}")

def main():
    init_db()
    print("=" * 55)
    print("🚨 Emergency Email Monitor Started (AI-Powered)")
    print(f"📧 Monitoring: {GMAIL_USER}")
    print(f"⏱️  Checking every {CHECK_INTERVAL} seconds")
    print(f"🤖 AI: Gemini 2.0 Flash")
    print("=" * 55)
    send_whatsapp(
        "✅ *Emergency Monitor is now RUNNING!*\n"
        "🤖 Powered by Gemini AI\n"
        "⏱️ Checking every 10 seconds\n"
        "System is successfully connected via Twilio."
    )
    while True:
        print(f"\n[🔄] Checking emails at {datetime.now().strftime('%H:%M:%S')}...")
        check_emails()
        print(f"[⏳] Next check in {CHECK_INTERVAL} seconds...")
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
