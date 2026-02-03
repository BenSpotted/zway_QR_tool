#!/usr/bin/env python3
"""
Web-based Batch SmartStart Device Manager

A simple web interface for managing Z-Wave SmartStart provisioned devices.
"""

import argparse
import webbrowser
import subprocess
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse, quote
import json
import requests


class ZWayProvisioner:
    """Handles communication with Z-Way controller."""

    def __init__(self, host: str, username: str = None, password: str = None):
        self.host = host.rstrip("/")
        self.session = requests.Session()
        self.session_id = None

        if username and password:
            self._authenticate(username, password)

    def _authenticate(self, username: str, password: str):
        """Authenticate with Z-Way and obtain session."""
        auth_url = f"{self.host}/ZAutomation/api/v1/login"
        try:
            response = self.session.post(
                auth_url,
                json={"login": username, "password": password},
                timeout=10,
            )
            response.raise_for_status()
            data = response.json()
            if data.get("data", {}).get("sid"):
                self.session_id = data["data"]["sid"]
                self.session.headers.update({"ZWAYSession": self.session_id})
                print(f"[+] Authenticated with Z-Way")
        except requests.RequestException as e:
            print(f"[!] Authentication failed: {e}")

    def remove_dsk(self, dsk: str) -> bool:
        """Remove a device from the SmartStart provisioning list."""
        zwave_api_url = f"{self.host}/ZWaveAPI/Run/"
        js_command = f'controller.NodeProvisioningQRRemove("{dsk}")'

        try:
            response = self.session.get(
                zwave_api_url + quote(js_command, safe=""),
                timeout=30,
            )
            response.raise_for_status()
            result = response.text.strip()
            return result in ("null", "true", "undefined")
        except requests.RequestException:
            return False

    def list_provisioned(self) -> list:
        """Get list of all provisioned DSKs."""
        try:
            response = self.session.get(
                f"{self.host}/ZWaveAPI/Data/0",
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()

            dsk_list = data.get("controller", {}).get("data", {}).get("smartStart", {}).get("dskProvisioningList", {})

            devices = []
            for key, value in dsk_list.items():
                if "-" in key and isinstance(value, dict):
                    devices.append({
                        "dsk": key,
                        "pin": key.split("-")[0],
                        "enabled": value.get("enabled", {}).get("value", False),
                        "content": value.get("content", {}).get("value", ""),
                        "smartStartCapable": value.get("smartStartCapable", {}).get("value", False),
                        "longRange": value.get("longRange", {}).get("value", False),
                    })
            return devices
        except requests.RequestException:
            return []


# Global provisioner instance
provisioner = None
# Store credentials for scanner
scanner_config = {"username": None, "password": None, "host": None}


def get_html_template(rows, count, host, message=""):
    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Batch SmartStart Device Manager</title>
    <style>
        * {{ box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
            background: #f5f5f5;
        }}
        h1 {{
            color: #333;
            border-bottom: 2px solid #007bff;
            padding-bottom: 10px;
        }}
        .toolbar {{
            margin: 20px 0;
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
        }}
        button {{
            padding: 10px 20px;
            font-size: 14px;
            cursor: pointer;
            border: none;
            border-radius: 5px;
            transition: background 0.2s;
        }}
        .btn-primary {{ background: #007bff; color: white; }}
        .btn-primary:hover {{ background: #0056b3; }}
        .btn-danger {{ background: #dc3545; color: white; }}
        .btn-danger:hover {{ background: #c82333; }}
        .btn-secondary {{ background: #6c757d; color: white; }}
        .btn-secondary:hover {{ background: #545b62; }}
        .btn-success {{ background: #28a745; color: white; }}
        .btn-success:hover {{ background: #1e7e34; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            background: white;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            border-radius: 8px;
            overflow: hidden;
        }}
        th, td {{
            padding: 12px 15px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }}
        th {{
            background: #007bff;
            color: white;
            font-weight: 600;
        }}
        tr:hover {{ background: #f8f9fa; }}
        tr.selected {{ background: #cce5ff; }}
        .checkbox-cell {{ width: 40px; text-align: center; }}
        .pin-cell {{ width: 80px; font-weight: bold; }}
        .status-cell {{ width: 80px; text-align: center; }}
        .check {{ color: #28a745; }}
        .cross {{ color: #dc3545; }}
        .dsk-cell {{ font-family: monospace; font-size: 13px; }}
        .info {{
            color: #666;
            margin-top: 20px;
            padding: 10px;
            background: #e9ecef;
            border-radius: 5px;
        }}
        .count {{
            background: #007bff;
            color: white;
            padding: 2px 8px;
            border-radius: 10px;
            font-size: 12px;
        }}
        .message {{
            padding: 15px;
            margin: 10px 0;
            border-radius: 5px;
        }}
        .message.success {{ background: #d4edda; color: #155724; }}
        .message.error {{ background: #f8d7da; color: #721c24; }}
    </style>
</head>
<body>
    <h1>Batch SmartStart Device Manager</h1>

    {message}

    <div class="toolbar">
        <button class="btn-primary" onclick="window.location.href='http://192.168.50.40:8083/expert/'">Expert UI</button>
        <button class="btn-success" onclick="launchScanner()">[+] Scan QR Codes</button>
        <button class="btn-primary" onclick="location.reload()">Refresh</button>
        <button class="btn-secondary" onclick="selectAll()">Select All</button>
        <button class="btn-secondary" onclick="deselectAll()">Deselect All</button>
        <button class="btn-danger" onclick="deleteSelected()">Delete Selected</button>
        <button class="btn-danger" onclick="deleteAll()">Delete All</button>
    </div>

    <table>
        <thead>
            <tr>
                <th class="checkbox-cell"><input type="checkbox" id="selectAllCheckbox" onchange="toggleAll(this)"></th>
                <th class="pin-cell">PIN</th>
                <th>DSK</th>
                <th class="status-cell">Enabled</th>
                <th class="status-cell">Long Range</th>
            </tr>
        </thead>
        <tbody>
            {rows}
        </tbody>
    </table>

    <div class="info">
        <strong>Total devices:</strong> <span class="count">{count}</span> |
        <strong>Connected to:</strong> {host}
    </div>

    <script>
        function toggleAll(checkbox) {{
            document.querySelectorAll('input[name="dsk"]').forEach(cb => {{
                cb.checked = checkbox.checked;
                cb.closest('tr').classList.toggle('selected', checkbox.checked);
            }});
        }}

        function selectAll() {{
            document.querySelectorAll('input[name="dsk"]').forEach(cb => {{
                cb.checked = true;
                cb.closest('tr').classList.add('selected');
            }});
            document.getElementById('selectAllCheckbox').checked = true;
        }}

        function deselectAll() {{
            document.querySelectorAll('input[name="dsk"]').forEach(cb => {{
                cb.checked = false;
                cb.closest('tr').classList.remove('selected');
            }});
            document.getElementById('selectAllCheckbox').checked = false;
        }}

        function getSelected() {{
            return Array.from(document.querySelectorAll('input[name="dsk"]:checked'))
                        .map(cb => cb.value);
        }}

        function deleteSelected() {{
            const selected = getSelected();
            if (selected.length === 0) {{
                alert('Please select devices to delete.');
                return;
            }}
            if (confirm('Delete ' + selected.length + ' selected device(s)?')) {{
                const form = document.createElement('form');
                form.method = 'POST';
                form.action = '/delete';
                selected.forEach(dsk => {{
                    const input = document.createElement('input');
                    input.type = 'hidden';
                    input.name = 'dsk';
                    input.value = dsk;
                    form.appendChild(input);
                }});
                document.body.appendChild(form);
                form.submit();
            }}
        }}

        function deleteAll() {{
            const count = document.querySelectorAll('input[name="dsk"]').length;
            if (count === 0) {{
                alert('No devices to delete.');
                return;
            }}
            if (confirm('DELETE ALL ' + count + ' DEVICE(S)?\\n\\nThis cannot be undone!')) {{
                if (confirm('Are you absolutely sure?')) {{
                    window.location.href = '/delete-all';
                }}
            }}
        }}

        // Toggle row selection on checkbox change
        document.querySelectorAll('input[name="dsk"]').forEach(cb => {{
            cb.addEventListener('change', function() {{
                this.closest('tr').classList.toggle('selected', this.checked);
            }});
        }});

        function launchScanner() {{
            window.location.href = '/scan';
        }}
    </script>
</body>
</html>
"""


class RequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Suppress logging

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/" or parsed.path == "":
            self.serve_main_page()
        elif parsed.path == "/delete-all":
            self.handle_delete_all()
        elif parsed.path == "/scan":
            self.handle_scan()
        else:
            self.send_error(404)

    def do_POST(self):
        parsed = urlparse(self.path)

        if parsed.path == "/delete":
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length).decode('utf-8')
            params = parse_qs(post_data)
            dsks = params.get('dsk', [])
            self.handle_delete(dsks)
        else:
            self.send_error(404)

    def serve_main_page(self, message=""):
        devices = provisioner.list_provisioned()

        rows = ""
        for dev in devices:
            enabled = '<span class="check">Yes</span>' if dev["enabled"] else '<span class="cross">No</span>'
            lr = '<span class="check">Yes</span>' if dev["longRange"] else '<span class="cross">No</span>'
            rows += f'''
            <tr>
                <td class="checkbox-cell"><input type="checkbox" name="dsk" value="{dev['dsk']}"></td>
                <td class="pin-cell">{dev['pin']}</td>
                <td class="dsk-cell">{dev['dsk']}</td>
                <td class="status-cell">{enabled}</td>
                <td class="status-cell">{lr}</td>
            </tr>
            '''

        if not devices:
            rows = '<tr><td colspan="5" style="text-align:center;color:#666;padding:30px;">No provisioned devices found</td></tr>'

        html = get_html_template(rows, len(devices), provisioner.host, message)

        self.send_response(200)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(html.encode())

    def handle_delete(self, dsks):
        deleted = 0
        for dsk in dsks:
            if provisioner.remove_dsk(dsk):
                deleted += 1

        message = f'<div class="message success">Successfully deleted {deleted} device(s).</div>'
        self.send_response(200)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()

        # Redirect back to main page
        html = f'''<html><head><meta http-equiv="refresh" content="0;url=/"></head>
        <body>{message} Redirecting...</body></html>'''
        self.wfile.write(html.encode())

    def handle_delete_all(self):
        devices = provisioner.list_provisioned()
        deleted = 0
        for dev in devices:
            if provisioner.remove_dsk(dev["dsk"]):
                deleted += 1

        message = f'<div class="message success">Successfully deleted {deleted} device(s).</div>'
        self.send_response(200)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()

        html = f'''<html><head><meta http-equiv="refresh" content="0;url=/"></head>
        <body>{message} Redirecting...</body></html>'''
        self.wfile.write(html.encode())

    def handle_scan(self):
        """Launch the QR scanner directly (no terminal window)."""
        script_dir = os.path.dirname(os.path.abspath(__file__))
        scanner_script = os.path.join(script_dir, "zway_qr_scanner.py")
        venv_python = os.path.join(script_dir, "venv", "bin", "python")

        # Build the scanner command
        cmd_parts = [venv_python, scanner_script, "-c", "0"]
        if scanner_config["host"]:
            cmd_parts.extend(["--host", scanner_config["host"]])
        if scanner_config["username"]:
            cmd_parts.extend(["-u", scanner_config["username"]])
        if scanner_config["password"]:
            cmd_parts.extend(["-p", scanner_config["password"]])

        # Launch scanner directly without terminal window
        subprocess.Popen(
            cmd_parts,
            cwd=script_dir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )

        # Redirect back to main page
        self.send_response(200)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()
        html = '''<html><head><meta http-equiv="refresh" content="1;url=/"></head>
        <body><div style="padding:20px;font-family:sans-serif;">
        <p>Scanner launching... Press <strong>Q</strong> in the camera window to quit.</p>
        </div></body></html>'''
        self.wfile.write(html.encode())


def main():
    parser = argparse.ArgumentParser(description="Web-based Batch SmartStart Device Manager")
    parser.add_argument("--host", default="http://192.168.50.40:8083",
                        help="Z-Way controller URL")
    parser.add_argument("-u", "--username", help="Z-Way username")
    parser.add_argument("-p", "--password", help="Z-Way password")
    parser.add_argument("--port", type=int, default=8888, help="Web server port (default: 8888)")

    args = parser.parse_args()

    global provisioner, scanner_config
    print(f"Connecting to Z-Way at {args.host}...")
    provisioner = ZWayProvisioner(args.host, args.username, args.password)

    # Store config for scanner
    scanner_config["host"] = args.host
    scanner_config["username"] = args.username
    scanner_config["password"] = args.password

    server_address = ('', args.port)
    httpd = HTTPServer(server_address, RequestHandler)

    url = f"http://localhost:{args.port}"
    print(f"\n{'='*50}")
    print(f"Batch SmartStart Device Manager")
    print(f"{'='*50}")
    print(f"Web interface: {url}")
    print(f"Press Ctrl+C to stop")
    print(f"{'='*50}\n")

    # Open browser
    webbrowser.open(url)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Shutting down...")
        httpd.shutdown()


if __name__ == "__main__":
    main()
