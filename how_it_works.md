# How It Works: QR Code Scanning & Z-Way API Integration

This document explains the technical details of how SmartStart QR codes are scanned and how the Z-Way APIs are used to add and remove devices from the provisioning list.

---

## Part 1: QR Code Scanning

### Libraries Used

| Library | Purpose |
|---------|---------|
| **OpenCV** (`cv2`) | Camera access, frame capture, image display |
| **pyzbar** | QR code detection and decoding |

### Scanning Flow

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Camera    │────▶│  Color      │────▶│  Grayscale  │────▶│   pyzbar    │
│   Frame     │     │  Frame      │     │  Conversion │     │   decode()  │
└─────────────┘     └─────────────┘     └─────────────┘     └──────┬──────┘
                                                                   │
                                                                   ▼
                                                           ┌─────────────┐
                                                           │  QR Code    │
                                                           │  Data       │
                                                           │  (string)   │
                                                           └─────────────┘
```

### Code Implementation

**1. Open the camera:**
```python
self.cap = cv2.VideoCapture(camera_index)  # 0 = MacBook built-in
self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)
```

**2. Capture a frame:**
```python
ret, frame = self.cap.read()
```

**3. Convert to grayscale (required by pyzbar):**
```python
gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
```

**4. Decode QR codes:**
```python
from pyzbar import pyzbar

decoded_objects = pyzbar.decode(gray)

for obj in decoded_objects:
    if obj.type == "QRCODE":
        qr_data = obj.data.decode("utf-8")  # The QR code content as string
        polygon = obj.polygon                # Corner points for bounding box
        rect = obj.rect                      # x, y, width, height
```

### SmartStart QR Code Validation

Not all QR codes are SmartStart codes. We validate with:

```python
def is_smartstart_qr(data: str) -> bool:
    # SmartStart QR codes:
    # 1. Start with "90" (S2 QR code prefix)
    # 2. Are at least 52 characters long
    return data.startswith("90") and len(data) >= 52
```

### SmartStart QR Code Format

```
9001540011312863046644034244645537249513523055211606001004354015...
││  │  │
││  │  └── TLV-encoded data (DSK, product info, etc.)
││  └───── Version (2 digits): "40"
│└──────── Checksum (3 digits): "015"
└───────── Prefix (always "90" for SmartStart)
```

The DSK (Device Specific Key) is embedded in the TLV data and looks like:
```
28630-46644-03424-46455-37249-51352-30552-11606
```

---

## Part 2: Z-Way API Integration

### Authentication

Z-Way requires session-based authentication.

**Request:**
```http
POST /ZAutomation/api/v1/login
Content-Type: application/json

{"login": "admin", "password": "N0name99"}
```

**Response:**
```json
{
  "data": {
    "sid": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
    "id": 1,
    "role": 1,
    "name": "admin"
  }
}
```

**Using the session:**
All subsequent requests must include the session ID in the header:
```http
ZWAYSession: a1b2c3d4-e5f6-7890-abcd-ef1234567890
```

**Python implementation:**
```python
def _authenticate(self, username: str, password: str):
    response = self.session.post(
        f"{self.host}/ZAutomation/api/v1/login",
        json={"login": username, "password": password}
    )
    data = response.json()
    self.session_id = data["data"]["sid"]
    self.session.headers.update({"ZWAYSession": self.session_id})
```

---

### Adding a Device (Provisioning)

**CRITICAL: Use `/ZWaveAPI/Run/` NOT `/JS/Run/`**

The `/JS/Run/` endpoint does NOT have access to the `controller` object. Using it will result in:
```
TypeError: undefined is not a function
```

**API Endpoint:**
```
GET /ZWaveAPI/Run/controller.NodeProvisioningQRAdd("<full_qr_code>")
```

**Example:**
```bash
curl "http://192.168.50.40:8083/ZWaveAPI/Run/controller.NodeProvisioningQRAdd(\"9001540011312863046644034244645537249513523055211606001004354015360220011220000400007064070803003\")" \
  -H "ZWAYSession: your-session-id"
```

**Response:**
- `null` = Success (device added to provisioning list)
- `HTTP 500` = Error (usually invalid QR format)
- `HTTP 401` = Not authenticated

**Python implementation:**
```python
def provision_qr(self, qr_data: str) -> bool:
    # URL-encode the JavaScript command
    js_command = f'controller.NodeProvisioningQRAdd("{qr_data}")'
    encoded_command = quote(js_command, safe="")

    response = self.session.get(
        f"{self.host}/ZWaveAPI/Run/{encoded_command}"
    )

    # "null" response means success
    return response.text.strip() in ("null", "true", "undefined")
```

**What happens on Z-Way:**
1. Z-Way parses the QR code to extract the DSK and device info
2. Adds the DSK to `controller.data.smartStart.dskProvisioningList`
3. Device will auto-include when powered on near the controller

---

### Removing a Device

**API Endpoint:**
```
GET /ZWaveAPI/Run/controller.NodeProvisioningQRRemove("<dsk>")
```

**IMPORTANT:** Remove uses DSK format, NOT the full QR code!

**DSK Format:**
```
XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX
```

**Example:**
```bash
curl "http://192.168.50.40:8083/ZWaveAPI/Run/controller.NodeProvisioningQRRemove(\"28630-46644-03424-46455-37249-51352-30552-11606\")" \
  -H "ZWAYSession: your-session-id"
```

**Response:**
- `null` = Success (device removed)
- No error if DSK doesn't exist

**Python implementation:**
```python
def remove_dsk(self, dsk: str) -> bool:
    js_command = f'controller.NodeProvisioningQRRemove("{dsk}")'
    encoded_command = quote(js_command, safe="")

    response = self.session.get(
        f"{self.host}/ZWaveAPI/Run/{encoded_command}"
    )

    return response.text.strip() in ("null", "true", "undefined")
```

---

### Listing Provisioned Devices

**API Endpoint:**
```
GET /ZWaveAPI/Data/0
```

This returns the entire Z-Wave network data structure. The provisioned devices are at:
```
response["controller"]["data"]["smartStart"]["dskProvisioningList"]
```

**Example Response Structure:**
```json
{
  "controller": {
    "data": {
      "smartStart": {
        "dskProvisioningList": {
          "28630-46644-03424-46455-37249-51352-30552-11606": {
            "content": {"value": "9001540011312863..."},
            "enabled": {"value": true},
            "smartStartCapable": {"value": true},
            "longRange": {"value": false}
          },
          "04720-19634-45242-19882-59425-23852-33660-53071": {
            "content": {"value": "9001310171310472..."},
            "enabled": {"value": true},
            "smartStartCapable": {"value": true},
            "longRange": {"value": false}
          }
        }
      }
    }
  }
}
```

**Python implementation:**
```python
def list_provisioned(self) -> list:
    response = self.session.get(f"{self.host}/ZWaveAPI/Data/0")
    data = response.json()

    dsk_list = data["controller"]["data"]["smartStart"]["dskProvisioningList"]

    devices = []
    for dsk, value in dsk_list.items():
        if "-" in dsk:  # Filter out non-DSK keys
            devices.append({
                "dsk": dsk,
                "pin": dsk.split("-")[0],  # First 5 digits
                "enabled": value.get("enabled", {}).get("value", False),
                "content": value.get("content", {}).get("value", ""),
                "smartStartCapable": value.get("smartStartCapable", {}).get("value", False),
                "longRange": value.get("longRange", {}).get("value", False),
            })

    return devices
```

---

## API Summary Table

| Action | Endpoint | Input Format | Output |
|--------|----------|--------------|--------|
| **Login** | `POST /ZAutomation/api/v1/login` | `{"login":"...", "password":"..."}` | `{"data":{"sid":"..."}}` |
| **Add** | `GET /ZWaveAPI/Run/controller.NodeProvisioningQRAdd("<qr>")` | Full QR code (starts with "90") | `null` on success |
| **Remove** | `GET /ZWaveAPI/Run/controller.NodeProvisioningQRRemove("<dsk>")` | DSK format (XXXXX-XXXXX-...) | `null` on success |
| **List** | `GET /ZWaveAPI/Data/0` | N/A | JSON with dskProvisioningList |

---

## Testing the APIs Manually

```bash
# 1. Get session ID
SID=$(curl -s -X POST 'http://192.168.50.40:8083/ZAutomation/api/v1/login' \
  -H 'Content-Type: application/json' \
  -d '{"login":"admin","password":"N0name99"}' | \
  python3 -c 'import sys,json; print(json.load(sys.stdin)["data"]["sid"])')

echo "Session ID: $SID"

# 2. Add a device (use real QR code)
curl "http://192.168.50.40:8083/ZWaveAPI/Run/controller.NodeProvisioningQRAdd(\"90015400113128630...\")" \
  -H "ZWAYSession: $SID"

# 3. List all provisioned devices
curl -s "http://192.168.50.40:8083/ZWaveAPI/Data/0" \
  -H "ZWAYSession: $SID" | \
  python3 -c "
import sys, json
data = json.load(sys.stdin)
dsk_list = data['controller']['data']['smartStart']['dskProvisioningList']
for dsk in dsk_list:
    if '-' in dsk:
        print(dsk)
"

# 4. Remove a device
curl "http://192.168.50.40:8083/ZWaveAPI/Run/controller.NodeProvisioningQRRemove(\"28630-46644-03424-46455-37249-51352-30552-11606\")" \
  -H "ZWAYSession: $SID"
```

---

## Common Errors

| Error | Cause | Solution |
|-------|-------|----------|
| `TypeError: undefined is not a function` | Using `/JS/Run/` instead of `/ZWaveAPI/Run/` | Change endpoint to `/ZWaveAPI/Run/` |
| `HTTP 401 Unauthorized` | Missing or expired session | Re-authenticate to get new session ID |
| `HTTP 500 Internal Server Error` | Invalid QR code format | Verify QR starts with "90" and is valid |
| `null` response but device not added | QR code already provisioned | Check existing list first |
