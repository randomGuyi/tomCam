from tomcam.config import theme
from tomcam.ui.pages.base_page import BasePage
from tomcam.ui.components.button import Button
from tomcam.ui.components.header import draw_header
from tomcam.ui.drawing import rounded_rect


class HomePage(BasePage):
    def __init__(self, app):
        super().__init__(app)
        self._controls = [
            Button("take_picture", "Take Picture", (42, 155, 345, 82), "Capture a new photo"),
            Button("voice_to_image", "Voice to Image", (413, 155, 345, 82), "Create an image using your voice"),
            Button("library", "Library", (42, 260, 345, 82), "View saved images"),
            Button("settings", "Settings", (413, 260, 345, 82), "Configure TomCam"),
        ]

    @property
    def controls(self):
        return self._controls

    def activate(self, key):
        if key == "take_picture":
            self.app.navigation.show_take_picture()
        elif key == "voice_to_image":
            self.app.navigation.show_voice_to_image()
        elif key == "library":
            self.app.navigation.show_library()
        elif key == "settings":
            self.app.navigation.show_settings()
        else:
            self.app.status_message = f"{key.replace('_', ' ').title()} is not implemented yet."

    def handle_voice_command(self, command):
        spoken = command.casefold().strip()
        self.app.status_message = ""
        if any(
            phrase in spoken
            for phrase in ("take a picture", "take photo", "open camera", "camera")
        ):
            self.app.navigation.show_take_picture()
        elif any(
            phrase in spoken
            for phrase in (
                "voice to image",
                "create image",
                "create an image",
                "generate image",
                "generate an image",
            )
        ):
            self.app.navigation.show_voice_to_image()
            if any(
                spoken.startswith(prefix)
                for prefix in (
                    "create an image of ",
                    "generate an image of ",
                    "draw an image of ",
                    "make an image of ",
                )
            ):
                self.app.navigation.current_page.handle_voice_command(command)
        elif "library" in spoken or "saved images" in spoken:
            self.app.navigation.show_library()
        elif "settings" in spoken or "wi-fi" in spoken or "wifi" in spoken:
            self.app.navigation.show_settings()
        elif "help" in spoken:
            self.app.status_message = (
                'Say "open camera", "create an image", "open library", '
                'or "open settings".'
            )
        else:
            self.app.status_message = f'Not understood: "{command[:45]}"'

    def draw(self, app):
        draw_header(app, "What would you like to do?",
                    'Say "Tom Cam", wait, then give a command')
        for index, button in enumerate(self.controls):
            button.draw(app, selected=index == self.focus_index)
        rounded_rect(app.renderer, 42, 390, 716, 48, 14, theme.SURFACE)
        app.render_text('Say "Tom Cam" to start a voice command',
                        62, 403, theme.MUTED, 18)
        if app.status_message:
            app.render_text(app.status_message, 430, 403, theme.SUCCESS, 18)

