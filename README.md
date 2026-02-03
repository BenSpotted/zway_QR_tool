# Z-Wave SmartStart Batch Provisioning Tool

A complete solution for batch-provisioning Z-Wave SmartStart devices via QR code scanning. Includes a camera-based scanner with audio/visual feedback and a web-based device manager.

**Auto-provisioning is enabled by default** - detected SmartStart QR codes are automatically sent to Z-Way.

## Features

- **QR Code Scanner** - Scan SmartStart QR codes via laptop camera
- **Auto-Provisioning** - Automatically provision detected codes to Z-Way
- **Audio Feedback** - Different sounds for success, duplicate, and failure
- **Visual Indicators** - Color-coded bounding boxes (green=new, orange=already provisioned)
- **Web Device Manager** - Browser-based UI for viewing and deleting provisioned devices
- **Expert UI Integration** - Button added to Z-Way Expert UI for quick access

## Quick Start

```bash
cd /Users/bengarcia/projects/zway_QR_tool
source venv/bin/activate

# Run the QR scanner
python zway_qr_scanner.py -u admin -p 'N0name99' -c 0

# Or run the web manager
python web_manager.py -u admin -p 'N0name99'
```

## Installation

### Mac

```bash
# Install system dependencies
brew install zbar

# Clone/copy project to your location
cd /path/to/zway_QR_tool

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt
```

### Windows

```powershell
# Create virtual environment
cd C:\path\to\zway_QR_tool
python -m venv venv
venv\Scripts\activate

# Install Python dependencies
pip install -r requirements.txt

# pyzbar requires Visual C++ Redistributable
# Download from: https://aka.ms/vs/17/release/vc_redist.x64.exe
```

### Fresh Z-Way Installation

To add the "Batch SmartStart" button to the Expert UI on a new Z-Way installation:

```bash
# SSH into the Raspberry Pi
ssh ces@<ZWAY_IP>

# Backup the original file
sudo cp /opt/z-way-server/htdocs/expert/index.html /opt/z-way-server/htdocs/expert/index.html.backup

# Add the Batch SmartStart button (run as one command)
sudo sed -i 's|<!-- Print -->|<!-- SmartStart Manager -->\n                    <li class="navibar-divider"></li>\n                    <li class="navibar-item">\n                        <a class="navibar-item-root" href="http://localhost:8888" title="Batch SmartStart Device Manager">\n                            <i class="fa fa-qrcode"></i> <span class="main-nav-name">Batch SmartStart</span>\n                        </a>\n                    </li>\n\n                    <!-- Print -->|' /opt/z-way-server/htdocs/expert/index.html
```

## Project Structure

| File | Purpose |
|------|---------|
| `zway_qr_scanner.py` | Main QR scanner with camera, auto-provisioning, audio/visual feedback |
| `web_manager.py` | Web-based device manager (view, delete, launch scanner) |
| `requirements.txt` | Python dependencies |
| `README.md` | User documentation (this file) |
| `DEVELOPER.md` | Technical documentation for modifications |
| `venv/` | Python virtual environment |

## Usage

### QR Code Scanner

```bash
# Basic usage with auto-provisioning (default)
python zway_qr_scanner.py -u admin -p 'N0name99' -c 0

# Manual mode (press SPACE to provision each code)
python zway_qr_scanner.py -u admin -p 'N0name99' -c 0 -m

# Use different camera
python zway_qr_scanner.py -u admin -p 'N0name99' -c 1

# Custom Z-Way host
python zway_qr_scanner.py --host http://192.168.1.100:8083 -u admin -p yourpassword -c 0

# List available cameras
python zway_qr_scanner.py --list-cameras

# Preview cameras to identify which is which
python zway_qr_scanner.py --preview-cameras

# Test Z-Way connection
python zway_qr_scanner.py -u admin -p 'N0name99' --test

# List all provisioned devices
python zway_qr_scanner.py -u admin -p 'N0name99' --list-dsk

# Delete a specific provisioned device
python zway_qr_scanner.py -u admin -p 'N0name99' --delete-dsk "38506-49865-35893-63513-08205-24748-51764-45822"

# Delete ALL provisioned devices (requires confirmation)
python zway_qr_scanner.py -u admin -p 'N0name99' --delete-all
```

### Web Device Manager

```bash
# Start the web manager
python web_manager.py -u admin -p 'N0name99'

# Opens automatically at http://localhost:8888
```

**Web Manager Features:**
- View all provisioned devices with PIN, DSK, and status
- Select and delete individual devices
- Delete all devices at once
- Launch QR scanner directly from the browser
- Quick link back to Z-Way Expert UI

## Scanner Controls

| Key   | Action                                           |
|-------|--------------------------------------------------|
| Q     | Quit the scanner                                 |
| SPACE | Provision detected QR code (manual mode only)    |
| C     | Clear last detection (to re-scan same code)      |

## Audio Feedback

| Sound | Meaning |
|-------|---------|
| Glass (chime) | QR code successfully provisioned |
| Basso (deep tone) | QR code already provisioned |
| Sosumi (alert) | Provisioning failed |

## Visual Indicators

| Bounding Box Color | Label | Meaning |
|-------------------|-------|---------|
| Green | "SmartStart QR" | New code ready to provision |
| Green | "SmartStart QR - OK" | Just provisioned (2 sec grace period) |
| Orange | "ALREADY PROVISIONED" | Code already in provisioning list |
| Cyan | "QR Code" | Non-SmartStart QR code (ignored) |

## Command Line Options

### Scanner (`zway_qr_scanner.py`)

| Option              | Description                                          |
|---------------------|------------------------------------------------------|
| `--host`            | Z-Way controller URL (default: http://192.168.50.40:8083) |
| `-c`, `--camera`    | Camera index (default: 0)                            |
| `-u`, `--username`  | Z-Way username (required)                            |
| `-p`, `--password`  | Z-Way password (required)                            |
| `-m`, `--manual`    | Disable auto-provisioning (require SPACE to provision)|
| `--list-cameras`    | List available cameras and exit                      |
| `--preview-cameras` | Preview each camera to identify which is which       |
| `--test`            | Test Z-Way connection and exit                       |
| `--list-dsk`        | List all provisioned devices and exit                |
| `--delete-dsk DSK`  | Delete a specific DSK from provisioning list         |
| `--delete-all`      | Delete ALL provisioned DSKs (requires confirmation)  |

### Web Manager (`web_manager.py`)

| Option              | Description                                          |
|---------------------|------------------------------------------------------|
| `--host`            | Z-Way controller URL (default: http://192.168.50.40:8083) |
| `-u`, `--username`  | Z-Way username                                       |
| `-p`, `--password`  | Z-Way password                                       |
| `--port`            | Web server port (default: 8888)                      |

## Troubleshooting

### Camera not found
- List available cameras: `python zway_qr_scanner.py --list-cameras`
- Preview cameras: `python zway_qr_scanner.py --preview-cameras`
- Try different camera index: `-c 0`, `-c 1`, `-c 2`
- On Mac, grant camera permission in System Settings > Privacy & Security > Camera

### Wrong camera selected (iPhone/OBS instead of MacBook)
- Use `--preview-cameras` to identify which index is your MacBook camera
- Close OBS or disable its virtual camera
- Disable Continuity Camera: System Settings > General > AirDrop & Handoff

### QR code not detected
- Ensure good lighting
- Hold QR code steady and flat
- Position QR code to fill ~50% of the frame
- Clean camera lens

### Z-Way connection failed
- Verify Z-Way is running and accessible in browser
- Check credentials are correct
- Test with: `python zway_qr_scanner.py -u admin -p 'N0name99' --test`

### No sound on Mac
- Check system volume is not muted
- Sounds use macOS system sounds in `/System/Library/Sounds/`

### Web manager won't start
- Check if port 8888 is already in use: `lsof -i :8888`
- Kill existing process: `lsof -ti :8888 | xargs kill -9`

## Configuration

Default settings for this installation:
- **Z-Way Host**: http://192.168.50.40:8083
- **Username**: admin
- **Password**: N0name99
- **Camera**: 0 (MacBook built-in)
- **Web Manager Port**: 8888

## SmartStart QR Code Format

Z-Wave SmartStart QR codes follow the S2 specification:
- Start with `90` prefix
- Contain checksum and version info
- Include the Device Specific Key (DSK)
- Total length is typically 52+ characters (usually ~97)

See [DEVELOPER.md](DEVELOPER.md) for detailed technical documentation.
