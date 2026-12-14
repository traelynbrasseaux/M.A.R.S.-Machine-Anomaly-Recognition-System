"""Read startup diagnostics and request status without starting a run or flashing."""

import argparse
import time

import serial

from mhm.capture.frame import FrameParser, StreamType


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="/dev/cu.usbserial-0001")
    parser.add_argument("--seconds", type=float, default=12)
    args = parser.parse_args()
    device = serial.Serial(port=None, baudrate=460800, timeout=0.05)
    device.dtr = device.rts = False
    device.port = args.port
    frames = FrameParser()
    sent = False
    try:
        device.open()
        start = time.monotonic()
        while time.monotonic() - start < args.seconds:
            if not sent and time.monotonic() - start >= 2:
                device.write(b"status\n")
                sent = True
            for frame in frames.feed(device.read(device.in_waiting or 1)):
                if frame.stream == StreamType.LOG:
                    print(frame.payload.decode("utf-8", errors="replace"), flush=True)
        print(f"UART CRC errors: {frames.crc_errors}")
    except serial.SerialException as exc:
        parser.exit(1, f"Device check failed: {exc}\n")
    finally:
        device.close()


if __name__ == "__main__":
    main()
