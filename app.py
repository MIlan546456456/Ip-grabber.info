
import os
import json
import datetime
import requests

from flask import Flask, request, render_template_string

app = Flask(__name__)

WEBHOOK_URL = os.environ["https://discord.com/api/webhooks/1580391267077066784/RAlBDfQc8goBvgASPDO4A6at9uqE3uTEvEMgmW4WkG_AGYy517miuw9Okkgv5ZWWVT0S"]

PAGE = """
<!DOCTYPE html>
<html>
<head>
    <title>System Diagnostics</title>
</head>
<body>
    <h2>System Diagnostics</h2>
    <p>This page can send browser and network
    diagnostics to the site administrator.</p>
    <button onclick="sendDiagnostics()">
        Agree and send diagnostics
    </button>

    <script>
    async function sendDiagnostics() {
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

        const response = await fetch("/diagnostics", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(diagnostics)
        });

        alert(response.ok ? "Diagnostics sent." : "Send failed.");
    }
    </script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(PAGE)


@app.route("/diagnostics", methods=["POST"])
def diagnostics():
    data = request.get_json(silent=True) or {}

    # Use the connection address observed by the server.
    ip = request.remote_addr

    try:
        result = requests.get(
            f"https://ipapi.co/{ip}/json/",
            timeout=10
        )
        result.raise_for_status()
        geo = result.json()
    except requests.RequestException:
        geo = {}

    report = {
        "timestamp": datetime.datetime.now(
            datetime.timezone.utc
        ).isoformat(),
        "visitor_ip": ip,
        "country": geo.get("country_name"),
        "region": geo.get("region"),
        "city": geo.get("city"),
        "postal": geo.get("postal"),
        "timezone": geo.get("timezone"),
        "isp": geo.get("org"),
        "browser_diagnostics": data
    }

    payload = {
        "embeds": [{
            "title": "Website Visitor Diagnostics",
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
        return {"error": "Webhook delivery failed"}, 502

    return {"status": "sent"}


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
