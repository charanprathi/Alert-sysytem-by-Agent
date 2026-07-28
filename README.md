# 🚨 Emergency Monitor — AI-Powered Alert System

An AI-powered emergency email monitoring system that watches a Gmail inbox 24/7 and sends instant WhatsApp alerts when an emergency is detected.

## Features
- 📧 Monitors Gmail inbox every 10 seconds via IMAP
- 🤖 Gemini 2.0 Flash AI classifies emails as emergency or not
- 📱 Sends instant WhatsApp alerts via Twilio
- 📤 Auto-replies to the sender confirming the alert
- 🗄️ Logs everything to SQLite database
- 🌐 Live web dashboard with login protection
- 🔒 HTTPS secured with Let's Encrypt
- ⚙️ Runs as systemd service — auto-starts on boot

## Tech Stack
- Python, Flask, SQLite
- AWS EC2 (Ubuntu), Nginx, systemd
- Gemini 2.0 Flash API
- Twilio WhatsApp API
- Let's Encrypt SSL

## Setup
1. Clone the repo
2. Copy `env.example` to `.env` and fill in your credentials
3. Install dependencies: `pip install -r requirements.txt`
4. Run: `python main.py`

## Live Demo
https://emergencydashboard.online

## System Architecture Flow

![Emergency Monitor Flow Architecture](architecture.svg)
