#!/usr/bin/env python3
"""
serial_monitor.py — Terminal serie live (remplace PuTTY) + log horodate.

Lit en continu, affiche le texte lisible, et ecrit TOUT (brut) dans
tools/captures/monitor_<baud>.log. Tape du texte + Entree pour envoyer vers la
cible (utile pour reveiller un menu bootloader : souvent Entree, space, ou 'help').

Usage :
    py tools/serial_monitor.py COM3 115200
    py tools/serial_monitor.py COM3 2000000 --raw   # affiche aussi les octets non imprimables en hex
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import threading

import serial

CAPTURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "captures")


def to_display(data: bytes, raw: bool) -> str:
    if raw:
        return " ".join(f"{b:02X}" for b in data)
    return "".join(chr(b) if (b in (9, 10, 13) or 32 <= b <= 126) else "." for b in data)


def reader(ser: serial.Serial, log_path: str, raw: bool, stop: threading.Event) -> None:
    with open(log_path, "wb") as log:
        while not stop.is_set():
            data = ser.read(1024)
            if not data:
                continue
            log.write(data)
            log.flush()
            sys.stdout.write(to_display(data, raw))
            sys.stdout.flush()


def main() -> int:
    ap = argparse.ArgumentParser(description="Terminal serie live + log")
    ap.add_argument("port")
    ap.add_argument("baud", type=int)
    ap.add_argument("--raw", action="store_true", help="affiche en hex")
    args = ap.parse_args()

    os.makedirs(CAPTURE_DIR, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join(CAPTURE_DIR, f"monitor_{args.baud}_{stamp}.log")

    print(f"Connecte a {args.port} @ {args.baud}. Log -> {log_path}")
    print("Tape + Entree pour envoyer. Ctrl+C pour quitter.\n")

    stop = threading.Event()
    with serial.Serial(args.port, args.baud, timeout=0.2) as ser:
        t = threading.Thread(target=reader, args=(ser, log_path, args.raw, stop), daemon=True)
        t.start()
        try:
            for line in sys.stdin:
                ser.write(line.rstrip("\n").encode() + b"\r\n")
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
    print("\nFerme.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
