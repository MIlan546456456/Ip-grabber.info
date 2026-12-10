
import os
import json
import datetime
import logging
import ipaddress

import requests
from flask import Flask, request, render_template_string, jsonify

app = Flask(__name__)
app.logger.setLevel(logging.INFO)

WEBHOOK_URL = os.environ.get("https://discord.com/api/webhooks/1580391267077066784/RAlBDfQc8goBvgASPDO4A6at9uqE3uTEvEMgmW4WkG_AGYy517miuw9Okkgv5ZWWVT0S")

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
        #status {
            margin-top: 18px;
        }
    </style>
</head>
<body>
<main>
    <h2>System Diagnostics</h2>
    <p>
        This page can submit browser and network diagnostics
        to the site administrator.
    </p>
    <p>Information is sent only after you give consent.</p>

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
    status.textContent = "Sending diagnostics...";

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
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(diagnostics)
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Request failed");
        }

        status.textContent = "Diagnostics successfully sent.";
    } catch (error) {
        status.textContent = "Delivery failed: " + error.message;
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
    return jsonify({"status": "online"})


@app.route("/diagnostics", methods=["POST"])
def diagnostics():
    if not WEBHOOK_URL:
        app.logger.error("DISCORD_WEBHOOK_URL is missing")
        return jsonify({
            "error": "Server webhook is not configured"
        }), 500

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Invalid diagnostics payload"
        }), 400

    # Only use a valid address observed by the server.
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

    # Do not log or expose the webhook URL.
    payload = {
        "embeds": [{
            "title": "Consented Website Diagnostics",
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
            WEBHOOK_URL,
            json=payload,
            timeout=15
        )
        response.raise_for_status()

    except requests.RequestException:
        app.logger.exception("Discord webhook delivery failed")
        return jsonify({
            "error": "Discord delivery failed. Check server logs."
        }), 502

    return jsonify({"status": "sent"}), 200


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
