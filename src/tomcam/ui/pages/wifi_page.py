import queue
import textwrap
import threading

from tomcam.config import theme
from tomcam.services.wifi_manager import WifiManager
from tomcam.ui.components.button import Button
from tomcam.ui.components.header import draw_header
from tomcam.ui.components.touch_keyboard import TouchKeyboard
from tomcam.ui.pages.base_page import BasePage


class WifiPage(BasePage):
    MAX_VISIBLE_NETWORKS = 5

    def __init__(self, app):
        super().__init__(app)
        self.wifi = WifiManager()
        self.keyboard = TouchKeyboard()
        self.networks = []
        self.selected_network = None
        self.wifi_enabled = None
        self.status = "Scan for nearby networks to get started"
        self.awaiting_password = False
        self._saved_connections = None
        self._operation = None
        self._results = queue.Queue()
        self._worker = None
        self._controls = []

        self.status = "Checking Wi-Fi status..."
        self._start_worker("radio", self.wifi.is_wifi_enabled)
        self._update_controls()

    def _update_controls(self):
        network_buttons = []
        if not self.keyboard.visible:
            for index, network in enumerate(
                self.networks[:self.MAX_VISIBLE_NETWORKS]
            ):
                label = f"{network.ssid[:22]}  {network.signal}%"
                if network.connected:
                    label += "  Connected"
                elif network.security and network.security != "--":
                    label += "  Locked"
                network_buttons.append(
                    Button(
                        f"network:{index}",
                        label,
                        (42, 171 + index * 45, 716, 39),
                    )
                )

        if self.keyboard.visible:
            actions = [
                Button("connect", "Connect", (42, 422, 300, 48)),
                Button("back", "Cancel", (458, 422, 300, 48)),
            ]
        elif self.selected_network is not None:
            actions = [
                Button("scan", "Scan", (42, 422, 150, 48)),
                Button(
                    "toggle",
                    "Wi-Fi Off" if self.wifi_enabled else "Wi-Fi On",
                    (207, 422, 170, 48),
                ),
                Button("connect", "Connect", (392, 422, 170, 48)),
                Button("back", "Back", (577, 422, 181, 48)),
            ]
        else:
            actions = [
                Button("scan", "Scan", (42, 422, 205, 48)),
                Button(
                    "toggle",
                    "Wi-Fi Off" if self.wifi_enabled else "Wi-Fi On",
                    (270, 422, 240, 48),
                ),
                Button("back", "Back", (533, 422, 225, 48)),
            ]
        self._controls = network_buttons + actions
        self.focus_index = min(
            self.focus_index,
            max(0, len(self._controls) - 1),
        )

    @property
    def controls(self):
        return self._controls

    def activate(self, key):
        if key.startswith("network:"):
            index = int(key.split(":", 1)[1])
            self._select_network(self.networks[index])
        elif key == "scan":
            self.scan()
        elif key == "toggle":
            self.toggle_wifi()
        elif key == "connect":
            self.connect()
        elif key == "back":
            if self.keyboard.visible:
                self.keyboard.close()
                self._update_controls()
            else:
                self.app.navigation.show_settings()

    def go_back(self):
        if self.keyboard.visible:
            self.keyboard.close()
            self._update_controls()
        else:
            self.app.navigation.show_settings()

    def handle_voice_command(self, command):
        spoken = command.strip()
        normalized = spoken.casefold()

        if self.awaiting_password:
            if normalized in ("cancel", "never mind", "go back"):
                self.awaiting_password = False
                self.selected_network = None
                self.status = "Wi-Fi connection cancelled"
                return
            password = spoken
            for prefix in ("the password is ", "password is ", "password "):
                if normalized.startswith(prefix):
                    password = spoken[len(prefix):].strip()
                    break
            if not password:
                self.status = "Password was empty. Say the password or cancel."
                return
            self.connect(password=password)
            return

        if "scan" in normalized or "find networks" in normalized:
            self.scan()
        elif "turn wi-fi off" in normalized or "turn wifi off" in normalized:
            if self.wifi_enabled:
                self.toggle_wifi()
            else:
                self.status = "Wi-Fi is already off"
        elif "turn wi-fi on" in normalized or "turn wifi on" in normalized:
            if not self.wifi_enabled:
                self.toggle_wifi()
            else:
                self.status = "Wi-Fi is already on"
        elif normalized in ("home", "go home", "back", "cancel"):
            self.app.navigation.show_home()
        elif normalized.startswith("connect to "):
            self.connect_to_network(spoken[len("connect to "):].strip())
        elif normalized == "connect" and self.selected_network is not None:
            self.connect_to_network(self.selected_network.ssid)
        elif "status" in normalized:
            self.status = (
                f"Wi-Fi is {'on' if self.wifi_enabled else 'off'}; "
                f"{len(self.networks)} network(s) scanned"
            )
        else:
            self.status = (
                'Say "scan for networks", "connect to [network name]", '
                'or "go home".'
            )

    def connect_to_network(self, ssid):
        network = next(
            (
                item for item in self.networks
                if item.ssid.casefold() == ssid.casefold()
            ),
            None,
        )
        if network is None:
            self.status = f'Network "{ssid}" not found. Say "scan for networks".'
            return

        self._select_network(network, connect_if_saved=True)

    def _select_network(self, network, connect_if_saved=False):
        if self._operation:
            return
        self.selected_network = network
        self.keyboard.close()
        self.awaiting_password = False
        self._saved_connections = None
        protected = bool(
            network.security
            and network.security.strip() not in ("--", "")
        )
        self.status = f"Checking saved Wi-Fi profiles for {network.ssid}..."
        self._start_worker(
            "profiles",
            self.wifi.get_saved_connections,
            context=(network, protected, connect_if_saved),
        )
        self._update_controls()

    def handle_touch(self, event):
        if (
            self.keyboard.visible
            and event.type == 1792
            and self.keyboard.handle_touch(
                int(event.tfinger.x * theme.WIDTH),
                int(event.tfinger.y * theme.HEIGHT),
            )
        ):
            return
        super().handle_touch(event)

    def scan(self):
        if self._operation:
            return
        self.status = "Scanning for Wi-Fi networks..."
        self._update_controls()
        self._start_worker("scan", self.wifi.scan)

    def toggle_wifi(self):
        if self._operation:
            return
        self.status = "Changing Wi-Fi state..."

        def change_wifi_state():
            currently_enabled = self.wifi.is_wifi_enabled()
            self.wifi.set_wifi_enabled(not currently_enabled)
            return not currently_enabled

        self._start_worker("toggle", change_wifi_state)

    def connect(self, password=None):
        if self._operation:
            return
        if self.selected_network is None:
            self.status = "Select a network first"
            return

        if password is None:
            password = self.keyboard.get_value()
        network = self.selected_network
        supplied_password = bool(password)
        self.status = f"Connecting to {network.ssid}..."
        self._start_worker(
            "connect",
            lambda: self.wifi.connect(
                network.ssid,
                password=password,
                security=network.security,
                saved_connections=self._saved_connections,
            ),
            context=(network, supplied_password, self.awaiting_password),
        )

    def _start_worker(self, operation, function, context=None):
        self._operation = operation

        def run():
            try:
                result = function()
            except Exception as exc:
                self._results.put((operation, context, None, exc))
            else:
                self._results.put((operation, context, result, None))

        self._worker = threading.Thread(target=run, daemon=True)
        self._worker.start()

    def _update_operation(self):
        while True:
            try:
                operation, context, result, error = self._results.get_nowait()
            except queue.Empty:
                break

            self._operation = None
            self._worker = None
            if operation == "radio":
                if error:
                    self.status = f"Wi-Fi status unavailable: {error}"
                else:
                    self.wifi_enabled = result
                    self.status = "Scan for nearby networks to get started"
            elif operation == "scan":
                if error:
                    self.status = f"Wi-Fi scan failed: {error}"
                else:
                    self.networks = result
                    self.status = (
                        f"Found {len(result)} network(s)"
                        if result
                        else "No networks found"
                    )
            elif operation == "toggle":
                if error:
                    self.status = f"Could not change Wi-Fi state: {error}"
                else:
                    self.wifi_enabled = result
                    self.status = (
                        "Wi-Fi enabled" if result else "Wi-Fi disabled"
                    )
                    if not result:
                        self.networks = []
            elif operation == "profiles":
                network, protected, connect_if_saved = context
                self._saved_connections = result if not error else None
                if error:
                    self.status = (
                        f"Could not check saved profiles: {error}"
                    )
                    if protected:
                        self.keyboard.open()
                        self.awaiting_password = connect_if_saved
                        self.status = (
                            f"Enter the password for {network.ssid}; "
                            "saved profiles could not be checked."
                        )
                elif network.ssid in result:
                    self.status = f"Selected {network.ssid}"
                    if connect_if_saved:
                        self.awaiting_password = True
                        self.connect(password="")
                elif protected:
                    self.keyboard.open()
                    self.awaiting_password = connect_if_saved
                    self.status = (
                        f"Say the password for {network.ssid}. "
                        "It will not be displayed. Say cancel to stop."
                        if connect_if_saved
                        else "Enter the Wi-Fi password"
                    )
                elif connect_if_saved:
                    self.connect(password="")
                else:
                    self.status = f"Selected {network.ssid}"
            elif operation == "connect":
                network, supplied_password, voice_password_entry = context
                if error:
                    self.status = f"Could not connect to {network.ssid}: {error}"
                    if (
                        network.security
                        and network.security.strip() not in ("--", "")
                    ):
                        self.keyboard.open()
                        self.awaiting_password = voice_password_entry
                        if not supplied_password:
                            self.status = (
                                f"Could not connect to {network.ssid}. "
                                "Enter or say the Wi-Fi password, then retry."
                            )
                else:
                    self.keyboard.close()
                    self.awaiting_password = False
                    self.wifi_enabled = True
                    self.status = f"Connected to {network.ssid}"

            self._update_controls()

    def draw(self, app):
        self._update_operation()
        draw_header(app, "Wi-Fi & Networks")
        wifi_status = (
            "Unavailable"
            if self.wifi_enabled is None
            else "On" if self.wifi_enabled else "Off"
        )
        app.render_text(
            f"Wi-Fi: {wifi_status}",
            44,
            109,
            theme.MUTED,
            18,
        )
        status_lines = textwrap.wrap(
            self.status,
            width=78,
            max_lines=1 if self.keyboard.visible else 2,
        )
        for index, line in enumerate(status_lines):
            app.render_text(line, 44, 129 + index * 20, theme.MUTED, 18)

        if self.keyboard.visible:
            selected = self.selected_network.ssid if self.selected_network else ""
            app.render_text(
                f"Network: {selected[:32]}", 44, 163, theme.TEXT, 18
            )
            password = self.keyboard.get_value()
            app.render_text(
                f"Password: {'*' * len(password)}",
                44,
                184,
                theme.TEXT,
                18,
            )
            self.keyboard.draw(app)
        else:
            for index, button in enumerate(self.controls):
                if button.key.startswith("network:"):
                    button.draw(
                        app,
                        selected=index == self.focus_index,
                        compact=True,
                    )

        for index, button in enumerate(self.controls):
            if not button.key.startswith("network:"):
                button.draw(
                    app,
                    selected=index == self.focus_index,
                    compact=True,
                )
