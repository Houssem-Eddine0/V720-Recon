#!/usr/bin/env python3
"""
detect_port.py — Detecte / surveille l'apparition du CH341 (ou tout adaptateur serie).

Usage :
    py tools/detect_port.py            # liste une fois
    py tools/detect_port.py --watch    # surveille jusqu'a ce qu'un nouveau port apparaisse
"""
import sys
import time
from serial.tools import list_ports

BASELINE_PORTS = {"COM1"}  # port ACPI legacy present au repos, a ignorer


def snapshot():
    return {p.device: p for p in list_ports.comports()}


def describe(p):
    bits = [p.device]
    if p.description and p.description != "n/a":
        bits.append(p.description)
    if p.hwid and p.hwid != "n/a":
        bits.append(p.hwid)
    return "  ".join(bits)


def list_once():
    ports = snapshot()
    if not ports:
        print("Aucun port serie detecte.")
        return
    for dev, p in sorted(ports.items()):
        tag = "" if dev in BASELINE_PORTS else "  <== candidat"
        print(f"{describe(p)}{tag}")


def watch():
    print("Surveillance des ports... branche le CH341 maintenant. (Ctrl+C pour arreter)")
    known = set(snapshot())
    print(f"Ports au depart : {sorted(known) or 'aucun'}")
    try:
        while True:
            cur = snapshot()
            new = set(cur) - known
            for dev in sorted(new):
                print(f"\n[+] NOUVEAU PORT : {describe(cur[dev])}")
                print(f"    -> lance :  py tools/baud_scan.py {dev}")
            removed = known - set(cur)
            for dev in sorted(removed):
                print(f"[-] Port retire : {dev}")
            known = set(cur)
            time.sleep(0.8)
    except KeyboardInterrupt:
        print("\nArret.")


if __name__ == "__main__":
    if "--watch" in sys.argv:
        watch()
    else:
        list_once()
