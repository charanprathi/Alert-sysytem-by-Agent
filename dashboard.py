"""
Emergency Monitor — Web Dashboard with Login Protection
"""
import sqlite3
import os
from flask import Flask, render_template, jsonify, request, redirect, url_for, session
from datetime import datetime, date
import os as _os

if _os.name == "nt":
    BASE_DIR = "C:\\emergency_monitor"
else:
    BASE_DIR = _os.path.expanduser("~/emergency_monitor")

DB_FILE = os.path.join(BASE_DIR, "alerts.db")

app = Flask(__name__)

DASHBOARD_USERNAME = "admin"
DASHBOARD_PASSWORD = "admin2026"
app.secret_key = "em3rg3ncy_s3cr3t_k3y_ch4ng3_th1s"

def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db_if_missing():
    os.makedirs(BASE_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL, sender TEXT, subject TEXT, urgency TEXT, reason TEXT, preview TEXT, is_emergency INTEGER DEFAULT 1, whatsapp_sent INTEGER DEFAULT 0, location TEXT, maps_link TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS email_log (id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL, sender TEXT, subject TEXT, is_emergency INTEGER DEFAULT 0, reason TEXT)""")
    # Migration for existing databases created before location tracking was added.
    for column in ("location", "maps_link"):
        try:
            c.execute(f"ALTER TABLE alerts ADD COLUMN {column} TEXT")
        except sqlite3.OperationalError:
            pass  # column already exists
    conn.commit()
    conn.close()

@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if request.form.get("username") == DASHBOARD_USERNAME and request.form.get("password") == DASHBOARD_PASSWORD:
            session["logged_in"] = True
            return redirect(url_for("dashboard"))
        else:
            error = "Invalid username or password. Try again."
    return render_template("login.html", error=error)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
def dashboard():
    if not session.get("logged_in"):
        return redirect(url_for("login"))
    conn = get_db()
    alerts = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 200").fetchall()
    total_alerts = conn.execute("SELECT COUNT(*) as c FROM alerts").fetchone()["c"]
    total_checked = conn.execute("SELECT COUNT(*) as c FROM email_log").fetchone()["c"]
    today_str = date.today().strftime("%Y-%m-%d")
    today_alerts = conn.execute("SELECT COUNT(*) as c FROM alerts WHERE timestamp LIKE ?", (f"{today_str}%",)).fetchone()["c"]
    high_urgency = conn.execute("SELECT COUNT(*) as c FROM alerts WHERE urgency = 'high'").fetchone()["c"]
    conn.close()
    return render_template("dashboard.html", alerts=alerts, total_alerts=total_alerts, total_checked=total_checked, today_alerts=today_alerts, high_urgency=high_urgency, now=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

@app.route("/api/alerts")
def api_alerts():
    if not session.get("logged_in"):
        return jsonify({"error": "Unauthorized"}), 401
    conn = get_db()
    alerts = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 200").fetchall()
    conn.close()
    return jsonify([dict(row) for row in alerts])

if __name__ == "__main__":
    init_db_if_missing()
    print("=" * 55)
    print("🌐 Emergency Monitor Dashboard")
    print("=" * 55)
    app.run(host="0.0.0.0", port=5000, debug=False)