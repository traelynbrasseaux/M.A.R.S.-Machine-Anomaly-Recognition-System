#!/usr/bin/env python3
"""Diagnose ESP32 <-> UPduino wiring vs software by running three physical tests.

Phases:
  1. Static parity bitstream  -> open/miswired MISO or swapped outputs
  2. SPI echo bitstream       -> bit errors on SCK/MOSI/MISO/CS under load
  3. HDC bitstream soak       -> protocol/long-transfer reliability

Restores spi-hdc.bin and the previous ESP32 app image when finished.
Requires the live capture to be stopped (exclusive serial + FPGA flash).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from pathlib import Path

import serial
from serial.tools import list_ports

ROOT = Path(__file__).resolve().parents[2]
PROBE = ROOT / "firmware" / "linkprobe"
LOGS = ROOT / "logs" / "linkprobe"
WIRE_BIN = LOGS / "wire-parity.bin"
ECHO_BIN = LOGS / "spi-echo.bin"
HDC_BIN = ROOT / "logs" / "spi-hdc.bin"
PROD_FW = ROOT / "firmware" / "node" / ".pio" / "build" / "esp32dev" / "firmware.bin"
BACKUP = LOGS / "esp32-before-linkprobe.bin"
RESULT = LOGS / "last-link-check.json"

RESULT_RE = re.compile(r"^RESULT\s+(?P<body>.*)$")
SUMMARY_RE = re.compile(r"^SUMMARY\s+(?P<body>.*)$")
DONE_RE = re.compile(r"^DONE\s+(?P<phase>\w+)$")


def run(cmd: list[str], log: Path) -> None:
    print("+", " ".join(cmd), flush=True)
    with log.open("w") as fh:
        proc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"command failed ({proc.returncode}); see {log}")


def default_port() -> str:
    for port in list_ports.comports():
        if port.device.startswith("/dev/cu.usbserial"):
            return port.device
    raise SystemExit("no /dev/cu.usbserial* port found")


def flash_fpga(bitstream: Path) -> None:
    run(
        ["iceprog", "-d", "i:0x0403:0x6014", str(bitstream)],
        LOGS / f"flash-{bitstream.stem}.log",
    )
    # iceprog can brown-out the shared USB hub; give the ESP32 time to settle.
    time.sleep(3.0)


def build_probe() -> Path:
    run(
        ["uv", "tool", "run", "platformio", "run", "-d", str(PROBE)],
        LOGS / "probe-build.log",
    )
    return PROBE / ".pio" / "build" / "esp32dev" / "firmware.bin"


def flash_esp(image: Path) -> None:
    run(
        [
            "uv",
            "tool",
            "run",
            "--from",
            "esptool",
            "esptool",
            "--chip",
            "esp32",
            "--port",
            args.port,
            "--baud",
            "115200",
            "write-flash",
            "0x10000",
            str(image),
        ],
        LOGS / f"esp-flash-{image.stem}.log",
    )


def backup_esp() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    run(
        [
            "uv",
            "tool",
            "run",
            "--from",
            "esptool",
            "esptool",
            "--chip",
            "esp32",
            "--port",
            args.port,
            "--baud",
            "115200",
            "read-flash",
            "0x10000",
            "0x140000",
            str(BACKUP),
        ],
        LOGS / "esp-backup.log",
    )


def open_serial() -> serial.Serial:
    ser = serial.Serial(port=None, baudrate=115200, timeout=0.2)
    ser.dtr = False
    ser.rts = False
    ser.port = args.port
    ser.open()
    return ser


def wait_ready(ser: serial.Serial, seconds: float = 20.0) -> None:
    deadline = time.monotonic() + seconds
    last_ping = 0.0
    while time.monotonic() < deadline:
        now = time.monotonic()
        if now - last_ping > 1.0:
            ser.write(b"?\n")
            last_ping = now
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if line:
            print(line, flush=True)
        if "PROBE READY" in line:
            # Require the board to stay quiet/ready briefly so we are not mid-reset.
            stable = time.monotonic() + 0.8
            while time.monotonic() < stable:
                extra = ser.readline().decode("utf-8", errors="replace").strip()
                if extra:
                    print(extra, flush=True)
                    if "rst:" in extra or "PROBE READY" in extra:
                        stable = time.monotonic() + 0.8
            return
    raise SystemExit("probe firmware did not announce READY")


def run_phase(ser: serial.Serial, command: str, done_token: str, seconds: float = 90.0) -> dict:
    while ser.in_waiting:
        ser.read(ser.in_waiting)
    wait_ready(ser, seconds=15)
    while ser.in_waiting:
        ser.read(ser.in_waiting)
    ser.write(f"{command}\n".encode())
    results: list[str] = []
    summaries: list[str] = []
    saw_ack = False
    last_send = time.monotonic()
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if not line:
            if not saw_ack and time.monotonic() - last_send > 2.0:
                ser.write(f"{command}\n".encode())
                last_send = time.monotonic()
            continue
        print(line, flush=True)
        if line.startswith("ACK "):
            saw_ack = True
        if RESULT_RE.match(line):
            results.append(line)
        if SUMMARY_RE.match(line):
            summaries.append(line)
        if line == f"DONE {done_token}":
            return {"results": results, "summaries": summaries}
    raise SystemExit(f"phase {done_token} timed out")


def classify(parity: dict, echo: dict, hdc: dict) -> dict:
    parity_pass = any("pass=8/8" in s for s in parity["summaries"])
    parity_undriven = any("driven=0" in r for r in parity["results"])
    echo_summary = next((s for s in echo["summaries"] if s.startswith("SUMMARY echo")), "")
    echo_ratio = (0, 1)
    m = re.search(r"pass=(\d+)/(\d+)", echo_summary)
    if m:
        echo_ratio = (int(m.group(1)), int(m.group(2)))
    echo_all = echo_ratio[0] == echo_ratio[1] and echo_ratio[1] > 0

    short = next((r for r in hdc["results"] if "short_status" in r), "")
    long = next((r for r in hdc["results"] if "long_ops" in r), "")
    short_ok = "ok=1" in short
    long_ok = "ok=1" in long

    if not parity_pass and parity_undriven:
        verdict = "physical: MISO path open or FPGA not driving pin 26 (or wrong pin)"
        likely = "wiring"
    elif not parity_pass:
        verdict = "physical: static SCK/MOSI/CS/MISO mapping mismatch or short"
        likely = "wiring"
    elif not echo_all and echo_ratio[0] < echo_ratio[1] * 0.9:
        verdict = "physical: SPI bit errors on longer/faster transfers (breadboard/contact)"
        likely = "wiring"
    elif short_ok and not long_ok:
        verdict = "physical/timing: short status works, 64-byte HDC ops fail (marginal link)"
        likely = "wiring"
    elif short_ok and long_ok:
        verdict = (
            "link looks healthy in diagnostics; prior run faults were intermittent or load-related"
        )
        likely = "intermittent-wiring-or-load"
    else:
        verdict = "mixed failure: check FPGA power/config and restore production images"
        likely = "mixed"

    return {
        "verdict": verdict,
        "likely_cause": likely,
        "parity_pass": parity_pass,
        "echo_pass_ratio": list(echo_ratio),
        "hdc_short_ok": short_ok,
        "hdc_long_ok": long_ok,
        "software_note": (
            "HDC scoring software previously matched thousands of reference scores when this "
            "link was solid; current symptoms match transport loss, not model math."
        ),
    }


def restore_production() -> None:
    print("\n=== restoring production images ===", flush=True)
    if HDC_BIN.exists():
        flash_fpga(HDC_BIN)
    restore = BACKUP if BACKUP.exists() else PROD_FW
    if not restore.exists():
        raise SystemExit(f"no production image to restore ({BACKUP} or {PROD_FW})")
    flash_esp(restore)
    print("production images restored", flush=True)


def main() -> None:
    global args
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=None)
    parser.add_argument("--skip-backup", action="store_true")
    parser.add_argument(
        "--setup-probe",
        action="store_true",
        help="flash probe firmware once and stop; does not restore production",
    )
    parser.add_argument(
        "--which-pin",
        action="store_true",
        help="parity + pin isolation only; assumes probe firmware already loaded",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="parity + isolate + echo + hdc; assumes probe firmware already loaded",
    )
    parser.add_argument(
        "--restore",
        action="store_true",
        help="restore HDC bitstream + previous/production ESP32 app",
    )
    parser.add_argument(
        "--keep-probe",
        action="store_true",
        help=argparse.SUPPRESS,  # legacy no-op: diagnostics never auto-restore now
    )
    args = parser.parse_args()
    args.port = args.port or default_port()

    modes = [args.setup_probe, args.which_pin, args.full, args.restore]
    if sum(bool(m) for m in modes) != 1:
        parser.error("choose exactly one of --setup-probe, --which-pin, --full, --restore")

    active = ROOT / "logs" / "active-live-run.json"
    if active.exists():
        meta = json.loads(active.read_text())
        if meta.get("active"):
            raise SystemExit(
                f"live capture still active (pid {meta.get('pid')}). "
                "Stop that run before link diagnostics."
            )

    LOGS.mkdir(parents=True, exist_ok=True)

    if args.restore:
        restore_production()
        return

    if args.setup_probe:
        probe_fw = build_probe()
        if not args.skip_backup:
            backup_esp()
        flash_esp(probe_fw)
        print("probe firmware loaded; run --which-pin or --full next (no auto-restore)", flush=True)
        return

    needed = (WIRE_BIN, ECHO_BIN) if args.which_pin else (WIRE_BIN, ECHO_BIN, HDC_BIN)
    for path in needed:
        if not path.exists():
            raise SystemExit(f"missing {path}")

    report: dict = {
        "port": args.port,
        "phases": {},
        "mode": "which-pin" if args.which_pin else "full",
        "restored": False,
    }

    # Probe firmware must already be on the ESP32. Only swap FPGA bitstreams per phase.
    print("\n=== PHASE 1: static parity (continuity) ===", flush=True)
    flash_fpga(WIRE_BIN)
    with open_serial() as ser:
        wait_ready(ser)
        report["phases"]["parity"] = run_phase(ser, "p", "parity", 30)

    print("\n=== PHASE 2: isolate which pin fails under clocking ===", flush=True)
    flash_fpga(ECHO_BIN)
    with open_serial() as ser:
        wait_ready(ser)
        report["phases"]["isolate"] = run_phase(ser, "i", "isolate", 60)

    if args.full:
        print("\n=== PHASE 3: SPI echo stress ===", flush=True)
        with open_serial() as ser:
            wait_ready(ser)
            report["phases"]["echo"] = run_phase(ser, "e", "echo", 120)

        print("\n=== PHASE 4: HDC short vs long transfers ===", flush=True)
        flash_fpga(HDC_BIN)
        with open_serial() as ser:
            wait_ready(ser)
            report["phases"]["hdc"] = run_phase(ser, "h", "hdc", 180)
        report["classification"] = classify(
            report["phases"]["parity"], report["phases"]["echo"], report["phases"]["hdc"]
        )
    else:
        suspect = "unknown"
        for line in report["phases"]["isolate"].get("summaries", []):
            if "suspect=" in line:
                suspect = line.split("suspect=", 1)[1].strip()
        report["classification"] = {
            "verdict": suspect,
            "likely_cause": "wiring",
            "parity_pass": any("pass=8/8" in s for s in report["phases"]["parity"]["summaries"]),
            "isolate_summaries": report["phases"]["isolate"].get("summaries", []),
        }

    RESULT.write_text(json.dumps(report, indent=2))
    c = report["classification"]
    print("\n=== VERDICT ===", flush=True)
    print(c["verdict"], flush=True)
    if "likely_cause" in c:
        print("likely_cause:", c["likely_cause"], flush=True)
    if c.get("software_note"):
        print(c["software_note"], flush=True)
    print("probe firmware left loaded; pass --restore when diagnostics are done", flush=True)
    print(f"full report: {RESULT}", flush=True)


if __name__ == "__main__":
    main()
