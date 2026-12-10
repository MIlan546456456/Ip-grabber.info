
import os
import json
import datetime
import logging
import ipaddress

import requests
from flask import Flask, request, render_template_string, jsonify

app = Flask(__name__)
app.logger.setLevel(logging.INFO)

def get_webhook():
    value = os.getenv("DISCORD_WEBHOOK_URL")
    if not value:
        value = os.getenv("WEBHOOK_URL")
    return value.strip() if value else None


PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>System Diagnostics</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            background: #17191f;
            color: white;
            display: grid;
            place-items: center;
            min-height: 100vh;
            margin: 0;
        }
        main {
            background: #242832;
            padding: 30px;
            border-radius: 12px;
            max-width: 420px;
            text-align: center;
        }
        button {
            background: #5865f2;
            color: white;
            border: 0;
            padding: 13px 22px;
            border-radius: 7px;
            cursor: pointer;
        }
        button:disabled {
            opacity: 0.6;
        }
        #status {
            margin-top: 18px;
        }
    </style>
</head>
<body>
<main>
    <h2>System Diagnostics</h2>
    <p>
        This page submits browser diagnostics and
        approximate network location to the administrator.
    </p>
    <p>Nothing is submitted until you give consent.</p>

    <button id="send" onclick="sendDiagnostics()">
        Agree and send diagnostics
    </button>

    <p id="status"></p>
</main>

<script>
async function sendDiagnostics() {
    const button = document.getElementById("send");
    const status = document.getElementById("status");

    button.disabled = true;
    status.textContent = "Sending...";

    const diagnostics = {
        timestamp: new Date().toISOString(),
        user_agent: navigator.userAgent,
        language: navigator.language,
        platform: navigator.platform,
        timezone:
            Intl.DateTimeFormat().resolvedOptions().timeZone,
        screen: screen.width + "x" + screen.height,
        viewport: innerWidth + "x" + innerHeight,
        referrer: document.referrer
    };

    try {
        const response = await fetch("/diagnostics", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(diagnostics)
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Request failed");
        }

        status.textContent = "Diagnostics sent successfully.";
    } catch (error) {
        status.textContent = "Failed: " + error.message;
        button.disabled = false;
    }
}
</script>
</body>
</html>
"""


@app.route("/", methods=["GET"])
def index():
    return render_template_string(PAGE)


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "online",
        "webhook_configured": bool(get_webhook())
    })


@app.route("/diagnostics", methods=["POST"])
def diagnostics():
    webhook = get_webhook()

    if not webhook:
        app.logger.error(
            "Neither DISCORD_WEBHOOK_URL nor WEBHOOK_URL is configured"
        )
        return jsonify({
            "error": "Webhook environment variable is missing"
        }), 500

    # Only accept a valid visitor-provided diagnostics payload.
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid payload"}), 400

    # This is the connection address visible to the server.
    remote_ip = request.remote_addr
    try:
        ipaddress.ip_address(remote_ip)
    except (ValueError, TypeError):
        remote_ip = None

    geo = {}

    if remote_ip:
        try:
            lookup = requests.get(
                f"https://ipapi.co/{remote_ip}/json/",
                timeout=10
            )
            lookup.raise_for_status()
            geo = lookup.json()

            if geo.get("error"):
                geo = {}

        except requests.RequestException:
            app.logger.exception("Geolocation lookup failed")

    report = {
        "timestamp": datetime.datetime.now(
            datetime.timezone.utc
        ).isoformat(),
        "country": geo.get("country_name"),
        "region": geo.get("region"),
        "city": geo.get("city"),
        "timezone": geo.get("timezone"),
        "browser_diagnostics": data
    }

    payload = {
        "embeds": [{
            "title": "Consented Browser Diagnostics",
            "color": 5793266,
            "description": (
                "```json\n"
                + json.dumps(report, indent=2)[:3800]
                + "\n```"
            )
        }]
    }

    try:
        response = requests.post(
            webhook,
            json=payload,
            timeout=15
        )
        response.raise_for_status()

    except requests.RequestException:
        app.logger.exception("Webhook delivery failed")
        return jsonify({
            "error": "Webhook delivery failed"
        }), 502

    return jsonify({"status": "sent"}), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))

    app.logger.info(
        "Webhook configured: %s",
        bool(get_webhook())
    )

    app.run(
        host="0.0.0.0",
        port=port
    )
