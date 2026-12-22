import json
import os
from pathlib import Path
import queue
import signal
import struct
import subprocess
import threading
import time

from tomcam.services.speech_to_text import SpeechToText


class VoiceAssistant:
    SAMPLE_RATE = 16000
    SAMPLE_WIDTH = 2
    CHANNELS = 1
    CHUNK_SIZE = 8000
    COMMAND_TIMEOUT = 12
    SPEECH_PEAK_THRESHOLD = 450

    def __init__(self, on_command, on_status, model_path=None):
        project_root = Path(__file__).resolve().parents[3]
        self.model_path = Path(
            model_path
            or os.getenv(
                "TOMCAM_VOSK_MODEL",
                project_root / "data" / "models" / "vosk-model-small-en-us-0.15",
            )
        )
        self.device = os.getenv("TOMCAM_AUDIO_DEVICE", "plughw:1,0")
        self.on_command = on_command
        self.on_status = on_status
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._paused_ack = threading.Event()
        self._process_lock = threading.Lock()
        self._process = None
        self._command_queue = queue.Queue()
        self._listener_thread = None
        self._transcriber_thread = None

    def start(self):
        if self._listener_thread and self._listener_thread.is_alive():
            return
        self._stop_event.clear()
        self._transcriber_thread = threading.Thread(
            target=self._transcribe_loop,
            name="tomcam-voice-transcriber",
            daemon=True,
        )
        self._listener_thread = threading.Thread(
            target=self._listen_loop,
            name="tomcam-voice-listener",
            daemon=True,
        )
        self._transcriber_thread.start()
        self._listener_thread.start()

    def pause(self):
        self._pause_event.set()
        if not self._listener_thread or not self._listener_thread.is_alive():
            self._paused_ack.set()
            return
        with self._process_lock:
            process = self._process
            if process is not None and process.poll() is None:
                process.send_signal(signal.SIGINT)
        self._paused_ack.wait(timeout=3)

    def resume(self):
        self._paused_ack.clear()
        self._pause_event.clear()

    def stop(self):
        self._stop_event.set()
        with self._process_lock:
            process = self._process
            if process is not None and process.poll() is None:
                process.send_signal(signal.SIGINT)
        self._command_queue.put(None)
        for thread in (self._listener_thread, self._transcriber_thread):
            if thread:
                thread.join(timeout=3)

    def _listen_loop(self):
        try:
            from vosk import KaldiRecognizer, Model, SetLogLevel
        except ImportError as exc:
            self.on_status(
                "Voice control needs Vosk installed and its wake-word model."
            )
            return

        if not self.model_path.is_dir():
            self.on_status(
                f"Wake-word model missing: {self.model_path}. "
                "See voice setup in the README."
            )
            return

        try:
            SetLogLevel(-1)
            model = Model(str(self.model_path))
        except Exception as exc:
            self.on_status(f"Could not load voice model: {exc}")
            return

        wake_grammar = '["tom cam"]'
        self.on_status('Starting voice control; say "Tom Cam".')
        while not self._stop_event.is_set():
            if self._pause_event.is_set():
                self._paused_ack.set()
                self._stop_event.wait(0.1)
                continue

            process = None
            try:
                process = subprocess.Popen(
                    [
                        "arecord",
                        "-q",
                        "-D", self.device,
                        "-f", "S16_LE",
                        "-r", str(self.SAMPLE_RATE),
                        "-c", str(self.CHANNELS),
                        "-t", "raw",
                        "-",
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    bufsize=0,
                )
                with self._process_lock:
                    self._process = process
                recognizer = KaldiRecognizer(model, self.SAMPLE_RATE, wake_grammar)
                self.on_status('Listening for "Tom Cam".')

                while not self._stop_event.is_set() and not self._pause_event.is_set():
                    data = process.stdout.read(self.CHUNK_SIZE)
                    if not data:
                        if self._stop_event.is_set() or self._pause_event.is_set():
                            break
                        _, error = process.communicate()
                        raise RuntimeError(
                            error.decode("utf-8", errors="replace").strip()
                            or "Microphone recording stopped unexpectedly."
                        )
                    if not recognizer.AcceptWaveform(data):
                        continue
                    result = json.loads(recognizer.Result())
                    if not self._is_wake_phrase(result.get("text", "")):
                        continue

                    self.on_status("Wake phrase heard. Listening for a command.")
                    command_audio = self._capture_command(process.stdout, model)
                    if command_audio:
                        self._command_queue.put(command_audio)
                        self.on_status("Processing voice command...")
                    else:
                        self.on_status(
                            'No command heard. Say "Tom Cam" to try again.'
                        )
                    recognizer = KaldiRecognizer(
                        model, self.SAMPLE_RATE, wake_grammar
                    )

            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                if not self._stop_event.is_set() and not self._pause_event.is_set():
                    self.on_status(f"Voice microphone unavailable: {exc}")
                    self._stop_event.wait(3)
            except Exception as exc:
                if not self._stop_event.is_set() and not self._pause_event.is_set():
                    self.on_status(f"Voice recognition stopped: {exc}")
                    self._stop_event.wait(3)
            finally:
                if process is not None:
                    if process.poll() is None:
                        process.send_signal(signal.SIGINT)
                    process.communicate()
                with self._process_lock:
                    if self._process is process:
                        self._process = None
                if self._pause_event.is_set():
                    self._paused_ack.set()

        self.on_status("Voice control stopped.")

    def _capture_command(self, stream, model):
        from vosk import KaldiRecognizer

        recognizer = KaldiRecognizer(model, self.SAMPLE_RATE)
        audio = bytearray()
        speech_started = False
        deadline = time.monotonic() + self.COMMAND_TIMEOUT

        while (
            not self._stop_event.is_set()
            and not self._pause_event.is_set()
            and time.monotonic() < deadline
        ):
            data = stream.read(self.CHUNK_SIZE)
            if not data:
                return None

            usable_length = len(data) - len(data) % self.SAMPLE_WIDTH
            data = data[:usable_length]
            if not data:
                continue

            peak = max(
                abs(sample[0])
                for sample in struct.iter_unpack("<h", data)
            )
            if not speech_started:
                if peak < self.SPEECH_PEAK_THRESHOLD:
                    continue
                speech_started = True
                self.on_status("Listening...")

            audio.extend(data)
            if recognizer.AcceptWaveform(data):
                result = json.loads(recognizer.Result())
                if result.get("text", "").strip():
                    return bytes(audio)

        return bytes(audio) if speech_started else None

    @staticmethod
    def _is_wake_phrase(text):
        return "".join(char for char in text.casefold() if char.isalpha()) == "tomcam"

    def _transcribe_loop(self):
        service = SpeechToText()
        while not self._stop_event.is_set():
            audio = self._command_queue.get()
            if audio is None:
                return
            try:
                from speech_recognition import AudioData

                command = service.transcribe_audio(
                    AudioData(audio, self.SAMPLE_RATE, self.SAMPLE_WIDTH)
                )
            except Exception as exc:
                self.on_status(f"Could not understand command: {exc}")
                continue
            self.on_command(command)
            self.on_status('Say "Tom Cam" to give another command.')
