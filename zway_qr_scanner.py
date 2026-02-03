#!/usr/bin/env python3
"""
Z-Wave SmartStart QR Code Scanner and Provisioning Tool

Scans Z-Wave SmartStart QR codes via laptop camera and provisions
them to Z-Way using controller.NodeProvisioningQRAdd().

Compatible with Mac and Windows.
"""

import argparse
import os
import subprocess
import sys
import time
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox
from urllib.parse import quote

import cv2
import requests
from pyzbar import pyzbar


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
            else:
                print(f"[!] Warning: Authentication response missing session ID")
        except requests.RequestException as e:
            print(f"[!] Authentication failed: {e}")
            print("[*] Continuing without authentication...")

    def provision_qr(self, qr_data: str) -> bool:
        """
        Provision a device using its SmartStart QR code data.

        Args:
            qr_data: The raw QR code data string (SmartStart format)

        Returns:
            True if provisioning succeeded, False otherwise
        """
        # Z-Way ZWaveAPI endpoint (not JS/Run)
        zwave_api_url = f"{self.host}/ZWaveAPI/Run/"

        # Escape the QR data for JavaScript
        escaped_qr = qr_data.replace("\\", "\\\\").replace('"', '\\"')

        # Build the JS command
        js_command = f'controller.NodeProvisioningQRAdd("{escaped_qr}")'

        try:
            response = self.session.get(
                zwave_api_url + quote(js_command, safe=""),
                timeout=30,
            )
            response.raise_for_status()

            result = response.text.strip()
            print(f"[*] Z-Way response: {result}", flush=True)

            # Check for success - Z-Way returns "null" on success
            if result in ("null", "true", "undefined"):
                return True
            # Check for errors
            if "error" in result.lower() or "TypeError" in result:
                return False
            return True

        except requests.RequestException as e:
            print(f"[-] Error communicating with Z-Way: {e}", flush=True)
            return False

    def remove_dsk(self, dsk: str) -> bool:
        """
        Remove a device from the SmartStart provisioning list.

        Args:
            dsk: The DSK string (format: XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX)

        Returns:
            True if removal succeeded, False otherwise
        """
        zwave_api_url = f"{self.host}/ZWaveAPI/Run/"
        js_command = f'controller.NodeProvisioningQRRemove("{dsk}")'

        try:
            response = self.session.get(
                zwave_api_url + quote(js_command, safe=""),
                timeout=30,
            )
            response.raise_for_status()

            result = response.text.strip()
            if result in ("null", "true", "undefined"):
                return True
            return False

        except requests.RequestException as e:
            print(f"[-] Error communicating with Z-Way: {e}", flush=True)
            return False

    def list_provisioned(self) -> list:
        """
        Get list of all provisioned DSKs.

        Returns:
            List of dicts with DSK info, or empty list on error
        """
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

        except requests.RequestException as e:
            print(f"[-] Error communicating with Z-Way: {e}", flush=True)
            return []


class QRScanner:
    """Handles camera access and QR code detection."""

    def __init__(self, camera_index: int = 0):
        self.camera_index = camera_index
        self.cap = None

    def start(self) -> bool:
        """Initialize the camera."""
        self.cap = cv2.VideoCapture(self.camera_index)

        if not self.cap.isOpened():
            print(f"[-] Failed to open camera {self.camera_index}")
            return False

        # Set camera properties for better QR detection
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)

        print(f"[+] Camera {self.camera_index} opened successfully")
        return True

    def stop(self):
        """Release the camera."""
        if self.cap:
            self.cap.release()
        cv2.destroyAllWindows()

    def scan_frame(self, frame):
        """
        Scan a single frame for QR codes.

        Returns:
            List of decoded QR code data strings
        """
        # Convert to grayscale for better detection
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Detect and decode QR codes
        decoded_objects = pyzbar.decode(gray)

        qr_codes = []
        qr_details = []  # Store details for drawing later
        for obj in decoded_objects:
            if obj.type == "QRCODE":
                data = obj.data.decode("utf-8", errors="ignore")
                qr_codes.append(data)
                qr_details.append({
                    "data": data,
                    "polygon": obj.polygon,
                    "rect": obj.rect
                })

        return qr_codes, frame, qr_details

    def read_frame(self):
        """Read a single frame from the camera."""
        if not self.cap:
            return None
        ret, frame = self.cap.read()
        return frame if ret else None


def play_success_sound():
    """Play a sound for successful provisioning."""
    if sys.platform == "darwin":
        subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def play_duplicate_sound():
    """Play a sound for duplicate/already provisioned."""
    if sys.platform == "darwin":
        subprocess.Popen(["afplay", "/System/Library/Sounds/Basso.aiff"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def play_failure_sound():
    """Play a sound for provisioning failure."""
    if sys.platform == "darwin":
        subprocess.Popen(["afplay", "/System/Library/Sounds/Sosumi.aiff"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def is_smartstart_qr(data: str) -> bool:
    """
    Check if QR code data is a Z-Wave SmartStart QR code.

    SmartStart QR codes start with '90' followed by version info
    and contain the DSK (Device Specific Key).
    """
    if not data:
        return False

    # SmartStart QR codes start with "90" (S2 QR code prefix)
    # Format: 90<checksum><version><dsk and other TLV data>
    return data.startswith("90") and len(data) >= 52


def parse_smartstart_qr(data: str) -> dict:
    """
    Parse SmartStart QR code data.

    Returns dictionary with parsed fields or None if invalid.
    """
    if not is_smartstart_qr(data):
        return None

    try:
        info = {
            "raw": data,
            "prefix": data[0:2],
            "checksum": data[2:5],
            "version": data[5:7],
        }

        # Extract DSK from the TLV data (simplified)
        # Full DSK is 16 bytes (32 hex chars) typically starting at position 7
        # The format varies based on TLV structure
        if len(data) >= 39:
            # DSK is typically encoded in the data portion
            info["dsk_preview"] = f"{data[7:12]}-XXXXX-XXXXX-XXXXX-XXXXX"

        return info
    except Exception:
        return {"raw": data}


def run_scanner(
    zway_host: str,
    camera_index: int = 0,
    username: str = None,
    password: str = None,
    auto_provision: bool = False,
):
    """
    Main scanner loop.

    Args:
        zway_host: Z-Way controller URL
        camera_index: Camera device index
        username: Z-Way username (optional)
        password: Z-Way password (optional)
        auto_provision: If True, automatically provision valid QR codes
    """
    # Initialize Z-Way connection
    provisioner = ZWayProvisioner(zway_host, username, password)

    # Initialize scanner
    scanner = QRScanner(camera_index)
    if not scanner.start():
        print("[-] Failed to start camera. Try a different camera index with -c")
        sys.exit(1)

    print("\n" + "=" * 60)
    print("Z-Wave SmartStart QR Code Scanner")
    print("=" * 60)
    print(f"Z-Way Host: {zway_host}")
    print(f"Auto-provision: {'Enabled' if auto_provision else 'Disabled'}")
    print("-" * 60)
    print("Controls:")
    print("  SPACE  - Provision currently detected QR code")
    print("  Q      - Quit")
    print("  C      - Clear last detection")
    print("=" * 60 + "\n")

    provisioned_codes = set()
    last_detected = None
    last_detected_time = 0
    detection_cooldown = 2.0  # Seconds before same code can be re-provisioned
    last_sound_for = None  # Track which code we last played a sound for
    last_provision_time = 0  # Track when last successful provision happened
    provision_grace_period = 2.0  # Seconds to show "success" before "already provisioned"

    try:
        while True:
            frame = scanner.read_frame()
            if frame is None:
                print("[-] Failed to read frame")
                time.sleep(0.1)
                continue

            # Scan for QR codes
            qr_codes, annotated_frame, qr_details = scanner.scan_frame(frame)

            # Draw bounding boxes with appropriate colors
            in_grace_period = (time.time() - last_provision_time) < provision_grace_period

            for qr_info in qr_details:
                data = qr_info["data"]
                points = qr_info["polygon"]
                x, y, w, h = qr_info["rect"]

                # Choose color based on provisioning status
                if data in provisioned_codes and not in_grace_period:
                    box_color = (0, 165, 255)  # Orange for already provisioned
                    label = "ALREADY PROVISIONED"
                elif is_smartstart_qr(data):
                    box_color = (0, 255, 0)  # Green for new/just provisioned SmartStart
                    label = "SmartStart QR - OK" if data in provisioned_codes else "SmartStart QR"
                else:
                    box_color = (255, 255, 0)  # Cyan for other QR
                    label = "QR Code"

                # Draw bounding box
                if len(points) == 4:
                    pts = [(p.x, p.y) for p in points]
                    for i in range(4):
                        cv2.line(annotated_frame, pts[i], pts[(i + 1) % 4], box_color, 3)

                # Draw label
                cv2.putText(annotated_frame, label, (x, y - 10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, box_color, 2)

            # Process detected QR codes
            current_smartstart = None
            for qr_data in qr_codes:
                if is_smartstart_qr(qr_data):
                    current_smartstart = qr_data
                    current_time = time.time()

                    # New detection
                    if qr_data != last_detected:
                        last_detected = qr_data
                        last_detected_time = current_time

                        parsed = parse_smartstart_qr(qr_data)
                        print(f"\n[+] SmartStart QR detected!", flush=True)
                        print(f"    Raw: {qr_data[:40]}...", flush=True)
                        if parsed and "dsk_preview" in parsed:
                            print(f"    DSK Preview: {parsed['dsk_preview']}", flush=True)

                        if qr_data in provisioned_codes:
                            print("    Status: Already provisioned this session", flush=True)
                            if last_sound_for != qr_data:
                                play_duplicate_sound()
                                last_sound_for = qr_data
                        elif auto_provision:
                            print("    Auto-provisioning...", flush=True)
                            if provisioner.provision_qr(qr_data):
                                print("[+] Provisioning successful!", flush=True)
                                provisioned_codes.add(qr_data)
                                play_success_sound()
                                last_sound_for = qr_data
                                last_provision_time = time.time()
                            else:
                                print("[-] Provisioning failed", flush=True)
                                play_failure_sound()

            # Reset sound tracking when no QR is detected
            if not current_smartstart:
                last_sound_for = None

            # Display status on frame
            status_text = "Scanning for SmartStart QR codes..."
            status_color = (255, 255, 255)

            if current_smartstart:
                # Play duplicate sound if scanning an already-provisioned code (but not during grace period)
                if current_smartstart in provisioned_codes and last_sound_for != current_smartstart and not in_grace_period:
                    play_duplicate_sound()
                    last_sound_for = current_smartstart

                if current_smartstart in provisioned_codes and not in_grace_period:
                    status_text = "QR Code already provisioned"
                    status_color = (0, 255, 255)  # Yellow
                elif current_smartstart in provisioned_codes and in_grace_period:
                    status_text = "Provisioned successfully!"
                    status_color = (0, 255, 0)  # Green
                elif auto_provision:
                    status_text = "SmartStart QR detected - Auto-provisioning..."
                    status_color = (0, 255, 0)  # Green
                else:
                    status_text = "SmartStart QR detected - Press SPACE to provision"
                    status_color = (0, 255, 0)  # Green

            # Draw semi-transparent background for text visibility
            overlay = annotated_frame.copy()
            cv2.rectangle(overlay, (0, 0), (700, 75), (0, 0, 0), -1)
            cv2.addWeighted(overlay, 0.6, annotated_frame, 0.4, 0, annotated_frame)

            cv2.putText(
                annotated_frame,
                status_text,
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                status_color,
                2,
            )

            # Show provisioned count
            cv2.putText(
                annotated_frame,
                f"Provisioned: {len(provisioned_codes)} | Press Q to quit",
                (10, 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (255, 255, 255),
                2,
            )

            # Display frame
            cv2.imshow("Z-Wave SmartStart QR Scanner", annotated_frame)

            # Handle key presses
            key = cv2.waitKey(1) & 0xFF

            if key == ord("q") or key == ord("Q"):
                print("\n[*] Quitting...")
                break

            elif key == ord(" "):  # Space bar
                if current_smartstart and current_smartstart not in provisioned_codes:
                    print(f"\n[*] Manual provisioning...")
                    if provisioner.provision_qr(current_smartstart):
                        print("[+] Provisioning successful!")
                        provisioned_codes.add(current_smartstart)
                        play_success_sound()
                    else:
                        print("[-] Provisioning failed")
                        play_failure_sound()
                elif current_smartstart in provisioned_codes:
                    print("[*] Already provisioned this session")
                    play_duplicate_sound()
                else:
                    print("[*] No SmartStart QR code detected")

            elif key == ord("c") or key == ord("C"):
                last_detected = None
                print("[*] Cleared last detection")

    except KeyboardInterrupt:
        print("\n[*] Interrupted by user")
    finally:
        scanner.stop()
        print(f"\n[*] Session complete. Provisioned {len(provisioned_codes)} device(s).")
        # Refresh the web manager page
        webbrowser.open("http://localhost:8888")


def list_cameras():
    """List available camera devices."""
    print("Scanning for available cameras...")
    available = []

    for i in range(10):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            ret, _ = cap.read()
            if ret:
                available.append(i)
                # Try to get camera name (platform dependent)
                backend = cap.getBackendName()
                print(f"  Camera {i}: Available (backend: {backend})")
            cap.release()

    if not available:
        print("  No cameras found")
    return available


def preview_cameras():
    """Show a preview of each available camera to help identify them."""
    print("Camera Preview Mode - Press any key to switch to next camera, Q to quit")
    print("=" * 60)

    for i in range(10):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            ret, frame = cap.read()
            if ret:
                print(f"\n[*] Showing Camera {i} - Press any key for next, Q to quit")

                while True:
                    ret, frame = cap.read()
                    if not ret:
                        break

                    # Add camera index label
                    cv2.putText(
                        frame,
                        f"Camera {i} - Press any key for next, Q to quit",
                        (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.8,
                        (0, 255, 0),
                        2,
                    )

                    cv2.imshow("Camera Preview", frame)
                    key = cv2.waitKey(1) & 0xFF

                    if key == ord('q') or key == ord('Q'):
                        cap.release()
                        cv2.destroyAllWindows()
                        print("\n[*] Preview ended")
                        return
                    elif key != 255:  # Any other key
                        break

            cap.release()

    cv2.destroyAllWindows()
    print("\n[*] All cameras previewed")


def list_provisioned_devices(host: str, username: str = None, password: str = None):
    """List all provisioned DSKs."""
    print(f"Connecting to {host}...")
    provisioner = ZWayProvisioner(host, username, password)

    devices = provisioner.list_provisioned()
    if not devices:
        print("\n[*] No provisioned devices found.")
        return

    print(f"\n{'='*80}")
    print(f"Provisioned Devices ({len(devices)} total)")
    print(f"{'='*80}")
    print(f"{'#':<3} {'PIN':<6} {'DSK':<48} {'Enabled':<8} {'LR':<4}")
    print(f"{'-'*80}")

    for i, dev in enumerate(devices, 1):
        enabled = "Yes" if dev["enabled"] else "No"
        lr = "Yes" if dev["longRange"] else "No"
        print(f"{i:<3} {dev['pin']:<6} {dev['dsk']:<48} {enabled:<8} {lr:<4}")

    print(f"{'='*80}")
    print("\nTo delete a device, use: --delete-dsk <DSK>")
    print("To delete ALL devices, use: --delete-all")


def delete_provisioned_device(host: str, username: str, password: str, dsk: str):
    """Delete a specific provisioned DSK."""
    print(f"Connecting to {host}...")
    provisioner = ZWayProvisioner(host, username, password)

    # Validate DSK format
    if "-" not in dsk or len(dsk.split("-")) != 8:
        print(f"[-] Invalid DSK format: {dsk}")
        print("    Expected format: XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX")
        return

    print(f"\n[*] Deleting DSK: {dsk}")
    if provisioner.remove_dsk(dsk):
        print(f"[+] Successfully deleted: {dsk}")
    else:
        print(f"[-] Failed to delete: {dsk}")
        print("    (Device may not exist in provisioning list)")


def delete_all_provisioned_devices(host: str, username: str, password: str):
    """Delete ALL provisioned DSKs."""
    print(f"Connecting to {host}...")
    provisioner = ZWayProvisioner(host, username, password)

    devices = provisioner.list_provisioned()
    if not devices:
        print("\n[*] No provisioned devices to delete.")
        return

    print(f"\n[!] WARNING: About to delete {len(devices)} provisioned device(s)!")
    print("    This action cannot be undone.")

    # Show what will be deleted
    for dev in devices:
        print(f"    - {dev['dsk']}")

    confirm = input("\nType 'DELETE' to confirm: ")
    if confirm != "DELETE":
        print("[*] Cancelled. No devices were deleted.")
        return

    print(f"\n[*] Deleting {len(devices)} device(s)...")
    deleted = 0
    failed = 0

    for dev in devices:
        if provisioner.remove_dsk(dev["dsk"]):
            print(f"    [+] Deleted: {dev['dsk']}")
            deleted += 1
        else:
            print(f"    [-] Failed: {dev['dsk']}")
            failed += 1

    print(f"\n[*] Complete. Deleted: {deleted}, Failed: {failed}")


def run_management_gui(host: str, username: str = None, password: str = None):
    """Run the GUI for managing provisioned devices."""

    class DeviceManagerGUI:
        def __init__(self, root, provisioner):
            self.root = root
            self.provisioner = provisioner
            self.devices = []

            # Window setup
            self.root.title("Z-Wave SmartStart Device Manager")
            self.root.geometry("900x500")
            self.root.minsize(800, 400)

            # Create main frame
            main_frame = ttk.Frame(root, padding="10")
            main_frame.grid(row=0, column=0, sticky="nsew")

            # Configure grid weights
            root.columnconfigure(0, weight=1)
            root.rowconfigure(0, weight=1)
            main_frame.columnconfigure(0, weight=1)
            main_frame.rowconfigure(1, weight=1)

            # Header
            header_frame = ttk.Frame(main_frame)
            header_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))

            ttk.Label(header_frame, text="SmartStart Provisioned Devices",
                      font=("Helvetica", 16, "bold")).pack(side="left")

            self.status_label = ttk.Label(header_frame, text="", foreground="gray")
            self.status_label.pack(side="right")

            # Treeview for device list
            tree_frame = ttk.Frame(main_frame)
            tree_frame.grid(row=1, column=0, sticky="nsew")
            tree_frame.columnconfigure(0, weight=1)
            tree_frame.rowconfigure(0, weight=1)

            columns = ("pin", "dsk", "enabled", "longrange")
            self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings",
                                      selectmode="extended")

            # Column headings
            self.tree.heading("pin", text="PIN")
            self.tree.heading("dsk", text="DSK")
            self.tree.heading("enabled", text="Enabled")
            self.tree.heading("longrange", text="Long Range")

            # Column widths
            self.tree.column("pin", width=80, anchor="center")
            self.tree.column("dsk", width=500, anchor="w")
            self.tree.column("enabled", width=80, anchor="center")
            self.tree.column("longrange", width=80, anchor="center")

            # Scrollbar
            scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
            self.tree.configure(yscrollcommand=scrollbar.set)

            self.tree.grid(row=0, column=0, sticky="nsew")
            scrollbar.grid(row=0, column=1, sticky="ns")

            # Button frame
            button_frame = ttk.Frame(main_frame)
            button_frame.grid(row=2, column=0, sticky="ew", pady=(10, 0))

            ttk.Button(button_frame, text="Refresh",
                       command=self.refresh_devices).pack(side="left", padx=(0, 5))

            ttk.Button(button_frame, text="Delete Selected",
                       command=self.delete_selected).pack(side="left", padx=5)

            ttk.Button(button_frame, text="Delete All",
                       command=self.delete_all).pack(side="left", padx=5)

            ttk.Separator(button_frame, orient="vertical").pack(side="left", fill="y", padx=10)

            ttk.Button(button_frame, text="Select All",
                       command=self.select_all).pack(side="left", padx=5)

            ttk.Button(button_frame, text="Deselect All",
                       command=self.deselect_all).pack(side="left", padx=5)

            # Info label at bottom
            info_frame = ttk.Frame(main_frame)
            info_frame.grid(row=3, column=0, sticky="ew", pady=(10, 0))

            ttk.Label(info_frame, text=f"Connected to: {host}",
                      foreground="gray").pack(side="left")

            # Initial load
            self.refresh_devices()

        def refresh_devices(self):
            """Refresh the device list from Z-Way."""
            self.status_label.config(text="Loading...")
            self.root.update()

            # Clear existing items
            for item in self.tree.get_children():
                self.tree.delete(item)

            # Get devices
            self.devices = self.provisioner.list_provisioned()

            # Populate tree
            for dev in self.devices:
                enabled = "✓" if dev["enabled"] else "✗"
                lr = "✓" if dev["longRange"] else "✗"
                self.tree.insert("", "end", values=(
                    dev["pin"],
                    dev["dsk"],
                    enabled,
                    lr
                ))

            self.status_label.config(text=f"{len(self.devices)} device(s)")

        def get_selected_dsks(self):
            """Get DSKs of selected items."""
            selected = self.tree.selection()
            dsks = []
            for item in selected:
                values = self.tree.item(item, "values")
                dsks.append(values[1])  # DSK is second column
            return dsks

        def delete_selected(self):
            """Delete selected devices."""
            dsks = self.get_selected_dsks()
            if not dsks:
                messagebox.showwarning("No Selection", "Please select devices to delete.")
                return

            # Confirm
            msg = f"Delete {len(dsks)} selected device(s)?\n\n"
            msg += "\n".join([f"  • {dsk[:20]}..." for dsk in dsks[:5]])
            if len(dsks) > 5:
                msg += f"\n  ... and {len(dsks) - 5} more"

            if not messagebox.askyesno("Confirm Delete", msg):
                return

            # Delete
            self.status_label.config(text="Deleting...")
            self.root.update()

            deleted = 0
            for dsk in dsks:
                if self.provisioner.remove_dsk(dsk):
                    deleted += 1

            messagebox.showinfo("Complete", f"Deleted {deleted} of {len(dsks)} device(s).")
            self.refresh_devices()

        def delete_all(self):
            """Delete all devices."""
            if not self.devices:
                messagebox.showwarning("No Devices", "No devices to delete.")
                return

            # Confirm
            msg = f"DELETE ALL {len(self.devices)} DEVICE(S)?\n\n"
            msg += "This action cannot be undone!"

            if not messagebox.askyesno("Confirm Delete All", msg, icon="warning"):
                return

            # Double confirm
            if not messagebox.askyesno("Are You Sure?",
                                        "Are you absolutely sure you want to delete ALL devices?",
                                        icon="warning"):
                return

            # Delete all
            self.status_label.config(text="Deleting all...")
            self.root.update()

            deleted = 0
            for dev in self.devices:
                if self.provisioner.remove_dsk(dev["dsk"]):
                    deleted += 1

            messagebox.showinfo("Complete", f"Deleted {deleted} of {len(self.devices)} device(s).")
            self.refresh_devices()

        def select_all(self):
            """Select all items in the tree."""
            for item in self.tree.get_children():
                self.tree.selection_add(item)

        def deselect_all(self):
            """Deselect all items in the tree."""
            self.tree.selection_remove(*self.tree.get_children())

    # Create provisioner
    print(f"Connecting to {host}...")
    provisioner = ZWayProvisioner(host, username, password)

    # Create and run GUI
    root = tk.Tk()
    app = DeviceManagerGUI(root, provisioner)
    root.mainloop()


def test_zway_connection(host: str, username: str = None, password: str = None):
    """Test connection to Z-Way controller."""
    print(f"Testing connection to {host}...")

    provisioner = ZWayProvisioner(host, username, password)

    # Test basic connectivity
    try:
        response = provisioner.session.get(
            f"{host}/JS/Run/zway.controller.data.softwareRevisionVersion.value",
            timeout=10,
        )
        if response.ok:
            version = response.text.strip().strip('"')
            print(f"[+] Connected! Z-Way version: {version}")
            return True
        else:
            print(f"[-] Connection failed: HTTP {response.status_code}")
            return False
    except requests.RequestException as e:
        print(f"[-] Connection failed: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Z-Wave SmartStart QR Code Scanner and Provisioning Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                          # Scan with auto-provisioning (default)
  %(prog)s -m                       # Manual mode (press SPACE to provision)
  %(prog)s -c 1                     # Use camera index 1
  %(prog)s -u admin -p password     # Authenticate with Z-Way
  %(prog)s --list-cameras           # List available cameras
  %(prog)s --test                   # Test Z-Way connection
  %(prog)s --list-dsk               # List provisioned devices
  %(prog)s --delete-dsk <DSK>       # Delete a provisioned device
  %(prog)s --delete-all             # Delete ALL provisioned devices
  %(prog)s --gui                    # Open device management GUI
        """,
    )

    parser.add_argument(
        "--host",
        default="http://192.168.50.40:8083",
        help="Z-Way controller URL (default: http://192.168.50.40:8083)",
    )
    parser.add_argument(
        "-c",
        "--camera",
        type=int,
        default=0,
        help="Camera index (default: 0)",
    )
    parser.add_argument(
        "-u",
        "--username",
        help="Z-Way username",
    )
    parser.add_argument(
        "-p",
        "--password",
        help="Z-Way password",
    )
    parser.add_argument(
        "-m",
        "--manual",
        action="store_true",
        help="Disable auto-provisioning (require SPACE to provision)",
    )
    parser.add_argument(
        "--list-cameras",
        action="store_true",
        help="List available cameras and exit",
    )
    parser.add_argument(
        "--preview-cameras",
        action="store_true",
        help="Preview each camera to identify which is which",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Test Z-Way connection and exit",
    )
    parser.add_argument(
        "--list-dsk",
        action="store_true",
        help="List all provisioned DSKs and exit",
    )
    parser.add_argument(
        "--delete-dsk",
        metavar="DSK",
        help="Delete a specific DSK from provisioning list (format: XXXXX-XXXXX-...)",
    )
    parser.add_argument(
        "--delete-all",
        action="store_true",
        help="Delete ALL provisioned DSKs (use with caution!)",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Open the device management GUI",
    )

    args = parser.parse_args()

    if args.list_cameras:
        list_cameras()
        sys.exit(0)

    if args.preview_cameras:
        preview_cameras()
        sys.exit(0)

    if args.test:
        success = test_zway_connection(args.host, args.username, args.password)
        sys.exit(0 if success else 1)

    if args.list_dsk:
        list_provisioned_devices(args.host, args.username, args.password)
        sys.exit(0)

    if args.delete_dsk:
        delete_provisioned_device(args.host, args.username, args.password, args.delete_dsk)
        sys.exit(0)

    if args.delete_all:
        delete_all_provisioned_devices(args.host, args.username, args.password)
        sys.exit(0)

    if args.gui:
        run_management_gui(args.host, args.username, args.password)
        sys.exit(0)

    run_scanner(
        zway_host=args.host,
        camera_index=args.camera,
        username=args.username,
        password=args.password,
        auto_provision=not args.manual,
    )


if __name__ == "__main__":
    main()
