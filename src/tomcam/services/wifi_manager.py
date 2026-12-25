from dataclasses import dataclass
from pathlib import Path
import subprocess
import tempfile
import os
import time


@dataclass
class WifiNetwork:
    ssid: str
    signal: int
    security: str
    connected: bool = False


class WifiPermissionError(RuntimeError):
    """Raised when NetworkManager denies the current user an operation."""


class WifiManager:
    SAVED_PROFILE_LOOKUP_TIMEOUT = 8

    def __init__(self, interface=None):
        self.interface = interface or os.getenv("TOMCAM_WIFI_INTERFACE", "wlan0")

    def _run(self, command, timeout=30):
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            raise RuntimeError(
                "NetworkManager's nmcli command was not found. "
                "Install or enable NetworkManager on the Raspberry Pi."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(
                f"Wi-Fi operation timed out after {timeout} seconds. "
                "Check the signal, adapter, and NetworkManager."
            ) from exc

        if result.returncode != 0:
            message = (
                result.stderr.strip()
                or result.stdout.strip()
                or "NetworkManager command failed"
            )
            if any(
                phrase in message.lower()
                for phrase in (
                    "not authorized",
                    "not permitted",
                    "permission denied",
                    "insufficient privileges",
                )
            ):
                raise WifiPermissionError(
                    "Wi-Fi permission denied. Add the tomCam user to the "
                    "tomcam-network group and install the PolicyKit rule "
                    "described in the README."
                )
            raise RuntimeError(message)

        return result.stdout.strip()

    @staticmethod
    def _parse_nmcli_line(line):
        """Split nmcli's escaped, colon-separated output."""
        fields = []
        current = []
        escaped = False

        for char in line:
            if escaped:
                current.append(char)
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == ":":
                fields.append("".join(current))
                current = []
            else:
                current.append(char)

        if escaped:
            current.append("\\")

        fields.append("".join(current))
        return fields

    def is_wifi_enabled(self):
        result = self._run(["nmcli", "radio", "wifi"])
        return result.lower() == "enabled"

    def set_wifi_enabled(self, enabled):
        self._run([
            "nmcli",
            "radio",
            "wifi",
            "on" if enabled else "off",
        ])

    def scan(self):
        self.set_wifi_enabled(True)

        output = self._run([
            "nmcli",
            "--terse",
            "--escape", "yes",
            "--fields", "SSID,SIGNAL,SECURITY,IN-USE",
            "device", "wifi", "list",
            "--rescan", "yes",
            "ifname", self.interface,
        ], timeout=40)

        networks = {}

        for line in output.splitlines():
            fields = self._parse_nmcli_line(line)

            if len(fields) != 4:
                continue

            ssid, signal, security, in_use = fields

            # Hidden networks have no readable SSID.
            if not ssid:
                continue

            try:
                signal = int(signal)
            except ValueError:
                signal = 0

            network = WifiNetwork(
                ssid=ssid,
                signal=signal,
                security=security,
                connected=in_use == "*",
            )

            # Avoid showing duplicate access points for one SSID.
            previous = networks.get(ssid)
            if previous is None or signal > previous.signal:
                networks[ssid] = network

        return sorted(
            networks.values(),
            key=lambda network: (
                network.connected,
                network.signal,
            ),
            reverse=True,
        )

    def get_saved_connections(self):
        deadline = time.monotonic() + self.SAVED_PROFILE_LOOKUP_TIMEOUT
        remaining = deadline - time.monotonic()
        output = self._run([
            "nmcli",
            "--terse",
            "--escape", "yes",
            "--fields", "NAME,TYPE",
            "connection",
            "show",
        ], timeout=min(3, remaining))

        saved = {}

        for line in output.splitlines():
            fields = self._parse_nmcli_line(line)

            if len(fields) != 2 or fields[1] != "802-11-wireless":
                continue

            connection_name = fields[0]
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    "Checking saved Wi-Fi profiles exceeded "
                    f"{self.SAVED_PROFILE_LOOKUP_TIMEOUT} seconds."
                )

            ssid = self._run([
                "nmcli",
                "--get-values",
                "802-11-wireless.ssid",
                "connection",
                "show",
                connection_name,
            ], timeout=min(2, remaining))

            if ssid:
                saved[ssid] = connection_name

        return saved

    def connect(self, ssid, password=None, security="", saved_connections=None):
        if not ssid:
            raise ValueError("SSID cannot be empty")

        saved = (
            self.get_saved_connections()
            if saved_connections is None
            else saved_connections
        )

        if ssid in saved:
            self._activate(saved[ssid], password)
            return

        protected = bool(security and security.strip() not in ("--", ""))

        if protected and not password:
            raise ValueError("A Wi-Fi password is required")

        if protected and ("\n" in password or "\r" in password):
            raise ValueError("Invalid password")

        connection_name = f"TomCam - {ssid}"

        command = [
            "nmcli",
            "connection",
            "add",
            "type", "wifi",
            "ifname", self.interface,
            "con-name", connection_name,
            "ssid", ssid,
            "connection.autoconnect", "yes",
        ]

        if protected:
            # WPA/WPA2 Personal. Enterprise networks need
            # additional 802.1X configuration.
            command.extend([
                "wifi-sec.key-mgmt", "wpa-psk",
                "wifi-sec.psk-flags", "0",
            ])

        self._run(command)

        try:
            self._activate(connection_name, password if protected else None)
        except Exception:
            # Remove an unsuccessful new profile.
            try:
                self._run([
                    "nmcli",
                    "connection",
                    "delete",
                    "id",
                    connection_name,
                ])
            except RuntimeError:
                pass
            raise

    def _activate(self, connection_name, password=None):
        command = [
            "nmcli",
            "connection",
            "up",
            "id",
            connection_name,
        ]
        if not password:
            self._run(command, timeout=60)
            return

        # Keep the Wi-Fi password out of the process command arguments.
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix="tomcam-wifi-",
            delete=False,
        ) as secret_file:
            secret_path = Path(secret_file.name)
            os.chmod(secret_path, 0o600)
            secret_file.write(
                "802-11-wireless-security.psk:" + password + "\n"
            )

        try:
            self._run(
                command + ["passwd-file", str(secret_path)],
                timeout=60,
            )
        finally:
            secret_path.unlink(missing_ok=True)

    def get_status(self):
        output = self._run([
            "nmcli",
            "--terse",
            "--escape", "yes",
            "--fields", "TYPE,STATE,CONNECTION",
            "device", "status",
        ])

        for line in output.splitlines():
            fields = self._parse_nmcli_line(line)

            if len(fields) == 3 and fields[0] == "wifi":
                return {
                    "state": fields[1],
                    "connection": fields[2],
                }

        return {
            "state": "unavailable",
            "connection": None,
        }

