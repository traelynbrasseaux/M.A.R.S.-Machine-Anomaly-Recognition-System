"""Live anomaly bars: separate Movement and Audio rows. Blue/green/red each second."""

from __future__ import annotations

import json
import threading
import time
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import serial

from mhm.capture.frame import PHASES, SCORE, FrameParser, StreamType

# SCORE payload stream ids match frame streams: Accel=1, Audio=2 (not 0/1).
STREAMS = (("movement", int(StreamType.ACCEL)), ("audio", int(StreamType.AUDIO)))


def color_for(phase_name: str | None, alert_bits: int) -> tuple[str, str]:
    """Return (bar_color, status_label). Idle is not training."""
    if phase_name in {"ranges", "bundle", "calibrate"}:
        return "blue", "training"
    if phase_name == "detect":
        return ("red", "anomaly") if alert_bits else ("green", "normal")
    return "gray", "idle"


class LiveState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.bars = {"movement": [], "audio": []}
        self.status = {"movement": "idle", "audio": "idle"}
        self.phase = "idle"
        self.alert = False
        self.running = False
        self.message = "Idle"
        self._ser: serial.Serial | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._demo = False
        self.port: str | None = None

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "bars": {
                    "movement": list(self.bars["movement"][-600:]),
                    "audio": list(self.bars["audio"][-600:]),
                },
                "status": dict(self.status),
                "phase": self.phase,
                "alert": self.alert,
                "running": self.running,
                "message": self.message,
                "demo": self._demo,
            }

    def _push(self, phases: dict[int, int], alerts: dict[int, int]) -> None:
        now = round(time.time(), 3)
        labels = []
        for name, idx in STREAMS:
            phase_name = PHASES[phases[idx]] if idx in phases else "idle"
            bits = alerts.get(idx, 0) if phase_name == "detect" else 0
            color, label = color_for(phase_name, bits)
            self.bars[name].append({"t": now, "color": color})
            self.status[name] = label
            if label == "anomaly":
                labels.append(name)

        names = [PHASES[p] for p in phases.values()]
        if any(n in {"ranges", "bundle", "calibrate"} for n in names):
            self.phase = "training"
            self.alert = False
            self.message = "Training"
        elif labels:
            self.phase = "anomaly"
            self.alert = True
            self.message = "Anomaly: " + " + ".join(labels)
        elif any(n == "detect" for n in names):
            self.phase = "ok"
            self.alert = False
            self.message = "Normal"
        else:
            self.phase = "idle"
            self.alert = False
            self.message = "Idle"

    def start(self, port: str | None, demo: bool) -> None:
        self.stop()
        self._demo = demo
        self.port = port
        self._stop.clear()
        with self.lock:
            self.bars = {"movement": [], "audio": []}
            self.status = {"movement": "idle", "audio": "idle"}
            self.running = True
            self.message = "Starting"
            self.phase = "training"
        self._thread = threading.Thread(
            target=self._demo_loop if demo else self._serial_loop,
            args=(() if demo else (port,)),
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._ser is not None:
            with suppress(Exception):
                self._ser.write(b"stop\n")
            with suppress(Exception):
                self._ser.close()
            self._ser = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
        self._thread = None
        with self.lock:
            self.running = False
            if self.message == "Starting":
                self.message = "Stopped"

    def _serial_loop(self, port: str) -> None:
        parser = FrameParser()
        phases: dict[int, int] = {}
        alerts: dict[int, int] = {}
        last_bar = 0.0
        try:
            ser = serial.Serial(port=None, baudrate=460800, timeout=0.05)
            ser.dtr = False
            ser.rts = False
            ser.port = port
            ser.open()
            self._ser = ser
            time.sleep(1.2)
            ser.write(b"learn 60 30\n")
            with self.lock:
                self.message = "Training"
                self.phase = "training"
            while not self._stop.is_set():
                data = ser.read(ser.in_waiting or 1)
                now = time.monotonic()
                for frame in parser.feed(data):
                    if frame.stream != StreamType.SCORE:
                        continue
                    stream, phase, flag = SCORE.unpack(frame.payload)[:3]
                    phases[stream] = phase
                    alerts[stream] = flag if PHASES[phase] == "detect" else 0
                if now - last_bar >= 1.0:
                    last_bar = now
                    with self.lock:
                        if phases:
                            self._push(phases, alerts)
                        else:
                            t = round(time.time(), 3)
                            for name, _ in STREAMS:
                                self.bars[name].append({"t": t, "color": "blue"})
                                self.status[name] = "training"
                            self.phase = "training"
                            self.message = "Training"
        except Exception as exc:
            with self.lock:
                self.message = f"Disconnected ({exc})"
                self.running = False
        finally:
            if self._ser is not None:
                try:
                    self._ser.write(b"stop\n")
                    self._ser.close()
                except Exception:
                    pass
                self._ser = None
            with self.lock:
                self.running = False

    def _demo_loop(self) -> None:
        move = (["blue"] * 6) + (["green"] * 5) + ["red", "green", "red", "green"] + (["green"] * 8)
        sound = (
            (["blue"] * 6) + (["green"] * 4) + ["green", "red", "red", "green"] + (["green"] * 8)
        )
        i = 0
        with self.lock:
            self.message = "Demo"
        while not self._stop.is_set():
            with self.lock:
                t = round(time.time(), 3)
                mc, ac = move[i % len(move)], sound[i % len(sound)]
                self.bars["movement"].append({"t": t, "color": mc})
                self.bars["audio"].append({"t": t, "color": ac})
                self.status["movement"] = {"blue": "training", "green": "normal", "red": "anomaly"}[
                    mc
                ]
                self.status["audio"] = {"blue": "training", "green": "normal", "red": "anomaly"}[ac]
                flagged = [n for n, c in (("movement", mc), ("audio", ac)) if c == "red"]
                if mc == "blue" or ac == "blue":
                    self.phase, self.alert, self.message = "training", False, "Training"
                elif flagged:
                    self.phase, self.alert, self.message = (
                        "anomaly",
                        True,
                        "Anomaly: " + " + ".join(flagged),
                    )
                else:
                    self.phase, self.alert, self.message = "ok", False, "Normal"
            i += 1
            self._stop.wait(1.0)
        with self.lock:
            self.running = False


STATE = LiveState()

PAGE = Path(__file__).with_name("index.html").read_text(encoding="utf-8")


def serve(port: str | None, demo: bool, http_port: int, out_dir: Path) -> None:
    del out_dir
    if port or demo:
        STATE.start(port, demo)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _json(self, payload: dict, code: int = 200) -> None:
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                body = PAGE.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/live":
                self._json(STATE.snapshot())
                return
            self.send_error(404)

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path == "/api/start":
                if not port and not demo:
                    self._json({"ok": False, "error": "need --port or --demo"}, 400)
                    return
                STATE.start(port, demo)
                self._json({"ok": True})
                return
            if path == "/api/stop":
                STATE.stop()
                self._json({"ok": True})
                return
            self.send_error(404)

    server = ThreadingHTTPServer(("127.0.0.1", http_port), Handler)
    print(f"Live bar UI: http://127.0.0.1:{http_port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        STATE.stop()
        server.shutdown()
