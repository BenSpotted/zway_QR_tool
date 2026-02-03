# Developer Documentation

Technical documentation for the Z-Wave SmartStart Batch Provisioning Tool. This guide covers architecture, APIs, code structure, and modification guidance.

## Table of Contents
- [Project Overview](#project-overview)
- [Architecture](#architecture)
- [Code Structure](#code-structure)
- [Z-Way API Integration](#z-way-api-integration)
- [SmartStart QR Code Format](#smartstart-qr-code-format)
- [Audio Feedback System](#audio-feedback-system)
- [Visual Feedback System](#visual-feedback-system)
- [Web Manager](#web-manager)
- [Expert UI Integration](#expert-ui-integration)
- [Dependencies](#dependencies)
- [Modification Guide](#modification-guide)
- [Deployment Guide](#deployment-guide)
- [Troubleshooting Development](#troubleshooting-development)

---

## Project Overview

### Files

| File | Purpose | Lines |
|------|---------|-------|
| `zway_qr_scanner.py` | Main scanner with camera, QR detection, provisioning, audio/visual feedback | ~600 |
| `web_manager.py` | Web-based device manager with Flask-like HTTP server | ~480 |
| `requirements.txt` | Python dependencies | 3 |
| `README.md` | User documentation | ~200 |
| `DEVELOPER.md` | Technical documentation (this file) | ~600 |

### Key Features Implemented

1. **QR Code Scanning** - OpenCV camera capture + pyzbar QR detection
2. **Auto-Provisioning** - Automatic submission to Z-Way API
3. **Audio Feedback** - macOS system sounds for success/duplicate/failure
4. **Visual Feedback** - Color-coded bounding boxes with labels
5. **Grace Period** - 2-second delay before showing "already provisioned"
6. **Web Manager** - Browser UI for device management
7. **Expert UI Button** - Integration with Z-Way's web interface

---

## Architecture

### System Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           User's Mac                                     │
│  ┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐   │
│  │  QR Scanner     │     │  Web Manager    │     │    Browser      │   │
│  │  (Camera App)   │────▶│  (HTTP :8888)   │◀────│                 │   │
│  └────────┬────────┘     └────────┬────────┘     └────────┬────────┘   │
│           │                       │                       │            │
│           │              ┌────────┴────────┐              │            │
│           │              │  Z-Way API      │              │            │
│           └─────────────▶│  (HTTP calls)   │◀─────────────┘            │
│                          └────────┬────────┘                           │
└──────────────────────────────────┼─────────────────────────────────────┘
                                   │
                                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                        Raspberry Pi (Z-Way)                              │
│  ┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐   │
│  │  Z-Way Server   │     │  Expert UI      │     │  SmartStart     │   │
│  │  :8083          │────▶│  /expert/       │     │  Provisioning   │   │
│  └─────────────────┘     └─────────────────┘     └─────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
```

### Data Flow - QR Scanning

```
Camera Frame → Grayscale → pyzbar.decode() → QR Data
                                                │
                                                ▼
                                    is_smartstart_qr()?
                                    (starts with "90", len >= 52)
                                                │
                              ┌─────────────────┼─────────────────┐
                              ▼                 ▼                 ▼
                          New Code         Already in         Not SmartStart
                              │            provisioned_codes       │
                              ▼                 │                  ▼
                    Auto-provision?             ▼               Ignore
                              │           Play duplicate        (cyan box)
                              ▼           sound + orange box
                    Z-Way API call
                              │
                    ┌─────────┴─────────┐
                    ▼                   ▼
                Success              Failure
                    │                   │
                    ▼                   ▼
            Play success sound    Play failure sound
            Add to provisioned_codes
            Show green "OK" box
            (2 sec grace period)
```

---

## Code Structure

### `zway_qr_scanner.py`

#### Imports (lines 1-22)

```python
import argparse          # CLI argument parsing
import os               # File paths
import subprocess       # Sound playback (afplay)
import sys              # Platform detection
import time             # Timing/cooldowns
import webbrowser       # Open browser on quit
import tkinter as tk    # (legacy, not currently used)
from urllib.parse import quote  # URL encoding

import cv2              # Camera capture, image processing
import requests         # HTTP API calls
from pyzbar import pyzbar  # QR code decoding
```

#### Classes

**`ZWayProvisioner`** (lines ~25-120)

Handles all Z-Way API communication.

| Method | Purpose |
|--------|---------|
| `__init__(host, username, password)` | Initialize, authenticate if credentials provided |
| `_authenticate(username, password)` | POST to `/ZAutomation/api/v1/login`, store session |
| `provision_qr(qr_data)` | Call `controller.NodeProvisioningQRAdd()` |
| `remove_dsk(dsk)` | Call `controller.NodeProvisioningQRRemove()` |
| `list_provisioned()` | Get DSK list from `/ZWaveAPI/Data/0` |

**`QRScanner`** (lines ~125-235)

Handles camera and QR detection.

| Method | Purpose |
|--------|---------|
| `__init__(camera_index)` | Store camera index |
| `start()` | Open camera, set 1280x720, enable autofocus |
| `stop()` | Release camera, destroy windows |
| `scan_frame(frame)` | Detect QR codes, return data + details for drawing |
| `read_frame()` | Capture single frame |

#### Sound Functions (lines ~246-270)

```python
def play_success_sound():
    """Glass.aiff - pleasant chime for successful provision"""
    subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"], ...)

def play_duplicate_sound():
    """Basso.aiff - deep tone for already provisioned"""
    subprocess.Popen(["afplay", "/System/Library/Sounds/Basso.aiff"], ...)

def play_failure_sound():
    """Sosumi.aiff - alert for provisioning failure"""
    subprocess.Popen(["afplay", "/System/Library/Sounds/Sosumi.aiff"], ...)
```

#### Validation Functions (lines ~275-320)

```python
def is_smartstart_qr(data: str) -> bool:
    """Check if QR data is SmartStart format (starts with "90", len >= 52)"""

def parse_smartstart_qr(data: str) -> dict:
    """Extract prefix, checksum, version, DSK preview from QR data"""
```

#### Main Scanner Loop (lines ~325-470)

`run_scanner()` contains the main loop:

1. Read frame from camera
2. Detect QR codes with pyzbar
3. Draw bounding boxes with appropriate colors
4. Check if code is in `provisioned_codes`
5. Handle grace period (2 seconds after successful provision)
6. Auto-provision if enabled
7. Play appropriate sounds
8. Display status text
9. Handle keyboard input (Q=quit, SPACE=provision, C=clear)

Key variables:
- `provisioned_codes` - Set of QR codes provisioned this session
- `last_detected` - Last detected QR code (for cooldown)
- `last_sound_for` - Last code we played a sound for (prevent repeats)
- `last_provision_time` - When last successful provision happened
- `provision_grace_period` - 2.0 seconds before showing "already provisioned"

#### CLI Functions (lines ~475-600)

- `list_cameras()` - Enumerate cameras 0-9
- `preview_cameras()` - Show live preview of each camera
- `list_provisioned_devices()` - Print DSK list
- `delete_provisioned_device()` - Delete single DSK
- `delete_all_provisioned_devices()` - Delete all with confirmation
- `main()` - Argument parsing and entry point

---

### `web_manager.py`

#### Structure

```python
class ZWayProvisioner:      # Same as scanner, handles Z-Way API
class RequestHandler:        # HTTP request handler
    def do_GET(self):       # Handle GET requests
    def do_POST(self):      # Handle POST requests
    def serve_main_page():  # Render HTML with device list
    def handle_delete():    # Delete selected DSKs
    def handle_delete_all(): # Delete all DSKs
    def handle_scan():      # Launch QR scanner subprocess

def get_html_template():    # Generate HTML with CSS and JavaScript
def main():                 # Start HTTP server on port 8888
```

#### Endpoints

| Method | Path | Action |
|--------|------|--------|
| GET | `/` | Serve main page with device list |
| GET | `/delete-all` | Delete all devices, redirect to `/` |
| GET | `/scan` | Launch QR scanner, redirect to `/` |
| POST | `/delete` | Delete selected DSKs (form data) |

#### HTML Template Features

- Responsive table with device list
- Checkbox selection for bulk operations
- Toolbar buttons: Expert UI, Scan QR Codes, Refresh, Select All, etc.
- JavaScript for form submission and confirmations
- CSS styling with blue theme

---

## Z-Way API Integration

### Authentication

```http
POST /ZAutomation/api/v1/login
Content-Type: application/json

{"login": "admin", "password": "N0name99"}
```

Response:
```json
{"data": {"sid": "abc123...", "id": 1, "role": 1, "name": "admin"}}
```

Session ID used in header:
```http
ZWAYSession: abc123...
```

### SmartStart Provisioning

**CRITICAL: Use `/ZWaveAPI/Run/` NOT `/JS/Run/`**

#### Add Device

```http
GET /ZWaveAPI/Run/controller.NodeProvisioningQRAdd("<qr_code>")
ZWAYSession: <sid>
```

Returns: `null` on success

#### Remove Device

```http
GET /ZWaveAPI/Run/controller.NodeProvisioningQRRemove("<dsk>")
ZWAYSession: <sid>
```

Input format: `XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX`

#### List Devices

```http
GET /ZWaveAPI/Data/0
ZWAYSession: <sid>
```

Parse: `response["controller"]["data"]["smartStart"]["dskProvisioningList"]`

### API Summary

| Action | Endpoint | Input |
|--------|----------|-------|
| Add | `controller.NodeProvisioningQRAdd("<qr>")` | Full QR code starting with "90" |
| Remove | `controller.NodeProvisioningQRRemove("<dsk>")` | DSK format |
| List | `/ZWaveAPI/Data/0` | N/A |

---

## SmartStart QR Code Format

### Structure

```
90 XXX YY ZZZZ...
│  │   │  └── TLV-encoded data
│  │   └───── Version (2 digits)
│  └───────── Checksum (3 digits)
└──────────── Prefix (always "90")
```

### Example

```
9001540011312863046644034244645537249513523055211606001004354015360220011220000400007064070803003
```

- `90` - S2 prefix
- `015` - Checksum
- `40` - Version
- Rest - TLV data with DSK

### DSK Format

16-byte unique identifier displayed as:
```
XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX
```

First 5 digits = PIN (often on device label)

---

## Audio Feedback System

### macOS Implementation

Uses `afplay` command to play system sounds asynchronously:

```python
subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
```

### Sound Mapping

| Event | Sound File | Description |
|-------|------------|-------------|
| Successful provision | `Glass.aiff` | Pleasant chime |
| Already provisioned | `Basso.aiff` | Deep tone |
| Provisioning failed | `Sosumi.aiff` | Alert sound |

### Sound Trigger Logic

1. **Success sound**: Plays once when `provisioner.provision_qr()` returns True
2. **Duplicate sound**: Plays when QR in `provisioned_codes` AND `last_sound_for != qr_data` AND not in grace period
3. **Failure sound**: Plays when `provisioner.provision_qr()` returns False

### Adding Windows Support

```python
def play_success_sound():
    if sys.platform == "darwin":
        subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"], ...)
    elif sys.platform == "win32":
        import winsound
        winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
```

---

## Visual Feedback System

### Bounding Box Colors

| Color (BGR) | Meaning | Label |
|-------------|---------|-------|
| `(0, 255, 0)` Green | New SmartStart code | "SmartStart QR" |
| `(0, 255, 0)` Green | Just provisioned (grace period) | "SmartStart QR - OK" |
| `(0, 165, 255)` Orange | Already provisioned | "ALREADY PROVISIONED" |
| `(255, 255, 0)` Cyan | Non-SmartStart QR | "QR Code" |

### Grace Period

After successful provisioning, a 2-second grace period shows green "OK" status before switching to orange "ALREADY PROVISIONED":

```python
provision_grace_period = 2.0
in_grace_period = (time.time() - last_provision_time) < provision_grace_period

if data in provisioned_codes and not in_grace_period:
    # Orange box
elif is_smartstart_qr(data):
    # Green box
```

### Drawing Logic

```python
# In main loop, after scan_frame():
for qr_info in qr_details:
    data = qr_info["data"]
    points = qr_info["polygon"]
    x, y, w, h = qr_info["rect"]

    # Determine color and label based on status
    if data in provisioned_codes and not in_grace_period:
        box_color = (0, 165, 255)  # Orange
        label = "ALREADY PROVISIONED"
    elif is_smartstart_qr(data):
        box_color = (0, 255, 0)  # Green
        label = "SmartStart QR - OK" if data in provisioned_codes else "SmartStart QR"
    else:
        box_color = (255, 255, 0)  # Cyan
        label = "QR Code"

    # Draw bounding box
    pts = [(p.x, p.y) for p in points]
    for i in range(4):
        cv2.line(annotated_frame, pts[i], pts[(i + 1) % 4], box_color, 3)

    # Draw label
    cv2.putText(annotated_frame, label, (x, y - 10), ...)
```

---

## Web Manager

### Starting the Server

```python
# In web_manager.py main():
server_address = ('', 8888)
httpd = HTTPServer(server_address, RequestHandler)
webbrowser.open("http://localhost:8888")
httpd.serve_forever()
```

### Launching Scanner from Web

```python
def handle_scan(self):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    scanner_script = os.path.join(script_dir, "zway_qr_scanner.py")
    venv_python = os.path.join(script_dir, "venv", "bin", "python")

    cmd_parts = [venv_python, scanner_script, "-c", "0"]
    # Add credentials from scanner_config global

    subprocess.Popen(cmd_parts, cwd=script_dir,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True)
```

### Auto-Refresh on Scanner Quit

When the scanner quits (press Q), it opens the web manager URL:

```python
# In zway_qr_scanner.py run_scanner() finally block:
webbrowser.open("http://localhost:8888")
```

---

## Expert UI Integration

### Button Location

Added to `/opt/z-way-server/htdocs/expert/index.html` before the Print button:

```html
<!-- SmartStart Manager -->
<li class="navibar-divider"></li>
<li class="navibar-item">
    <a class="navibar-item-root" href="http://localhost:8888" title="Batch SmartStart Device Manager">
        <i class="fa fa-qrcode"></i> <span class="main-nav-name">Batch SmartStart</span>
    </a>
</li>
```

### Installation Command

```bash
sudo sed -i 's|<!-- Print -->|<!-- SmartStart Manager -->\n                    <li class="navibar-divider"></li>\n                    <li class="navibar-item">\n                        <a class="navibar-item-root" href="http://localhost:8888" title="Batch SmartStart Device Manager">\n                            <i class="fa fa-qrcode"></i> <span class="main-nav-name">Batch SmartStart</span>\n                        </a>\n                    </li>\n\n                    <!-- Print -->|' /opt/z-way-server/htdocs/expert/index.html
```

---

## Dependencies

### requirements.txt

```
opencv-python>=4.8.0
pyzbar>=0.1.9
requests>=2.28.0
```

### System Dependencies

| Platform | Dependency | Installation |
|----------|------------|--------------|
| Mac | zbar | `brew install zbar` |
| Mac | Camera permission | System Settings > Privacy & Security > Camera |
| Windows | VC++ Redistributable | Download from Microsoft |

---

## Modification Guide

### Adding a New Sound

1. Add function in sound functions section:
```python
def play_new_sound():
    if sys.platform == "darwin":
        subprocess.Popen(["afplay", "/System/Library/Sounds/Ping.aiff"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
```

2. Call it at appropriate location in `run_scanner()`

### Changing Bounding Box Colors

Modify the color assignment in the main loop:
```python
if data in provisioned_codes and not in_grace_period:
    box_color = (0, 0, 255)  # Red instead of orange (BGR format)
```

### Changing Grace Period

```python
provision_grace_period = 3.0  # Change from 2.0 to 3.0 seconds
```

### Adding New Web Manager Button

In `get_html_template()`:
```python
<button class="btn-success" onclick="myFunction()">New Button</button>
```

Add JavaScript function and endpoint handler.

### Changing Default Z-Way Host

In argument parsers:
```python
parser.add_argument("--host", default="http://NEW_IP:8083", ...)
```

---

## Deployment Guide

### Fresh Mac Installation

```bash
# 1. Install Homebrew (if not installed)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# 2. Install zbar
brew install zbar

# 3. Copy project files
mkdir -p ~/projects/zway_QR_tool
cp -r /path/to/source/* ~/projects/zway_QR_tool/

# 4. Create virtual environment
cd ~/projects/zway_QR_tool
python3 -m venv venv
source venv/bin/activate

# 5. Install dependencies
pip install -r requirements.txt

# 6. Update default host if needed
# Edit zway_qr_scanner.py and web_manager.py default --host values

# 7. Test
python zway_qr_scanner.py -u admin -p 'password' --test
```

### Fresh Z-Way Installation

```bash
# 1. SSH into Raspberry Pi
ssh ces@<ZWAY_IP>

# 2. Backup Expert UI
sudo cp /opt/z-way-server/htdocs/expert/index.html \
        /opt/z-way-server/htdocs/expert/index.html.backup

# 3. Add Batch SmartStart button
sudo sed -i 's|<!-- Print -->|<!-- SmartStart Manager -->\n                    <li class="navibar-divider"></li>\n                    <li class="navibar-item">\n                        <a class="navibar-item-root" href="http://localhost:8888" title="Batch SmartStart Device Manager">\n                            <i class="fa fa-qrcode"></i> <span class="main-nav-name">Batch SmartStart</span>\n                        </a>\n                    </li>\n\n                    <!-- Print -->|' /opt/z-way-server/htdocs/expert/index.html

# 4. Verify
grep "Batch SmartStart" /opt/z-way-server/htdocs/expert/index.html
```

---

## Troubleshooting Development

### Testing Z-Way API Directly

```bash
# Get session ID
SID=$(curl -s -X POST 'http://192.168.50.40:8083/ZAutomation/api/v1/login' \
  -H 'Content-Type: application/json' \
  -d '{"login":"admin","password":"N0name99"}' | \
  python3 -c 'import sys,json; print(json.load(sys.stdin)["data"]["sid"])')

# List provisioned devices
curl -s "http://192.168.50.40:8083/ZWaveAPI/Data/0" \
  -H "Cookie: ZWAYSession=$SID" | \
  python3 -c "import sys,json; d=json.load(sys.stdin); \
  [print(k) for k in d['controller']['data']['smartStart']['dskProvisioningList'].keys() if '-' in k]"

# Delete all provisioned devices
for dsk in $(curl -s "http://192.168.50.40:8083/ZWaveAPI/Data/0" \
  -H "Cookie: ZWAYSession=$SID" | \
  python3 -c "import sys,json; d=json.load(sys.stdin); \
  [print(k) for k in d['controller']['data']['smartStart']['dskProvisioningList'].keys() if '-' in k]"); do
    curl "http://192.168.50.40:8083/ZWaveAPI/Run/controller.NodeProvisioningQRRemove(\"$dsk\")" \
      -H "Cookie: ZWAYSession=$SID"
done
```

### Common Errors

| Error | Cause | Solution |
|-------|-------|----------|
| `TypeError: undefined is not a function` | Using `/JS/Run/` | Change to `/ZWaveAPI/Run/` |
| `HTTP 401` | Auth failed | Re-authenticate, check credentials |
| `HTTP 500` | Invalid QR format | Verify QR starts with "90" |
| `Camera failed to open` | Permission/wrong index | Grant permission, try `-c 0/1/2` |
| `No module named 'cv2'` | venv not activated | Run `source venv/bin/activate` |
| Port 8888 in use | Web manager already running | `lsof -ti :8888 \| xargs kill -9` |

### Debug Mode

Add print statements:
```python
print(f"[DEBUG] QR detected: {qr_data[:50]}...")
print(f"[DEBUG] provisioned_codes: {provisioned_codes}")
print(f"[DEBUG] in_grace_period: {in_grace_period}")
```
