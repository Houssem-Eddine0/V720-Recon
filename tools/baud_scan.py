#!/usr/bin/env python3
"""
baud_scan.py — Brute-force du baud rate du bootloader Beken BK7252 via le boot log.

Principe : pour chaque baud candidat, on ouvre le port, on provoque un reboot
(optionnel, via toggle DTR/RTS) et on ecoute quelques secondes. On score la
"lisibilite" du flux recu (ratio d'octets ASCII imprimables + bonus pour mots-cles
RT-Thread / Beken). Le baud qui donne le meilleur score est le bon.

Usage :
    py tools/baud_scan.py COM3                    # scan liste commune
    py tools/baud_scan.py COM3 --full             # scan liste etendue
    py tools/baud_scan.py COM3 --secs 4           # 4 s d'ecoute par baud
    py tools/baud_scan.py COM3 --toggle dtr       # pulse DTR pour rebooter la cible
    py tools/baud_scan.py COM3 --only 115200,2000000

Sorties : capture brute par baud dans tools/captures/<baud>.bin
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from dataclasses import dataclass

import serial

# Bauds frequents cote Beken / RT-Thread (du plus probable au moins probable).
COMMON_BAUDS: tuple[int, ...] = (115200, 2000000, 921600, 1500000, 230400, 460800, 74880)
FULL_BAUDS: tuple[int, ...] = (
    9600, 19200, 38400, 57600, 74880, 115200, 230400, 256000,
    460800, 500000, 921600, 1000000, 1152000, 1500000, 2000000, 3000000,
)

# Mots-cles qui trahissent un boot log Beken / RT-Thread en clair.
KEYWORDS: tuple[bytes, ...] = (
    b"RT-Thread", b"rt-thread", b"msh", b"Beken", b"BK72", b"bootloader",
    b"boot", b"version", b"flash", b"wifi", b"[", b"OK", b"init",
)

CAPTURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "captures")


@dataclass(frozen=True)
class ScanResult:
    baud: int
    total: int
    printable_ratio: float
    keyword_hits: int
    score: float
    preview: str


def printable_ratio(data: bytes) -> float:
    if not data:
        return 0.0
    ok = sum(1 for b in data if b in (9, 10, 13) or 32 <= b <= 126)
    return ok / len(data)


def keyword_hits(data: bytes) -> int:
    low = data.lower()
    return sum(low.count(k.lower()) for k in KEYWORDS)


def make_preview(data: bytes, limit: int = 160) -> str:
    text = "".join(chr(b) if (b in (10, 13) or 32 <= b <= 126) else "." for b in data[:limit])
    return text.replace("\r", "").replace("\n", " ")


def toggle_reset(ser: serial.Serial, line: str) -> None:
    """Pulse DTR ou RTS pour tenter un reset de la cible (si EN/RST y est cable)."""
    if line == "dtr":
        ser.dtr = False; time.sleep(0.05); ser.dtr = True
    elif line == "rts":
        ser.rts = False; time.sleep(0.05); ser.rts = True


def scan_one(port: str, baud: int, secs: float, toggle: str | None) -> ScanResult:
    buf = bytearray()
    try:
        with serial.Serial(port, baud, timeout=0.2) as ser:
            if toggle:
                toggle_reset(ser, toggle)
            deadline = time.time() + secs
            while time.time() < deadline:
                chunk = ser.read(4096)
                if chunk:
                    buf.extend(chunk)
    except serial.SerialException as exc:
        return ScanResult(baud, 0, 0.0, 0, -1.0, f"<ERREUR: {exc}>")

    data = bytes(buf)
    ratio = printable_ratio(data)
    hits = keyword_hits(data)
    # Score : lisibilite (0-1) pondere par le volume, + bonus mots-cles.
    volume_factor = min(len(data) / 64.0, 1.0)
    score = ratio * volume_factor + hits * 0.5
    if len(data) == 0:
        score = 0.0
    return ScanResult(baud, len(data), ratio, hits, score, make_preview(data))


def save_capture(baud: int, port: str, secs: float) -> None:
    """Re-capture propre au bon baud et ecrit le binaire + un essai texte."""
    os.makedirs(CAPTURE_DIR, exist_ok=True)
    buf = bytearray()
    with serial.Serial(port, baud, timeout=0.2) as ser:
        deadline = time.time() + secs
        while time.time() < deadline:
            chunk = ser.read(4096)
            if chunk:
                buf.extend(chunk)
    path = os.path.join(CAPTURE_DIR, f"{baud}.bin")
    with open(path, "wb") as fh:
        fh.write(buf)
    print(f"    capture brute -> {path} ({len(buf)} octets)")


def main() -> int:
    ap = argparse.ArgumentParser(description="Brute-force baud rate Beken via boot log")
    ap.add_argument("port", help="ex: COM3")
    ap.add_argument("--full", action="store_true", help="liste de bauds etendue")
    ap.add_argument("--secs", type=float, default=3.0, help="duree d'ecoute par baud")
    ap.add_argument("--toggle", choices=["dtr", "rts"], help="pulse DTR/RTS pour reset")
    ap.add_argument("--only", help="liste de bauds separes par des virgules")
    args = ap.parse_args()

    if args.only:
        bauds = tuple(int(x) for x in args.only.split(","))
    else:
        bauds = FULL_BAUDS if args.full else COMMON_BAUDS

    print(f"Port {args.port} | {len(bauds)} bauds | {args.secs}s chacun"
          + (f" | reset {args.toggle}" if args.toggle else ""))
    print("Astuce : debranche/rebranche l'alim de la camera PENDANT le scan pour"
          " capter l'amorcage.\n")
    print(f"{'baud':>9} | {'octets':>7} | {'lisible':>8} | {'motscles':>8} | score")
    print("-" * 70)

    results: list[ScanResult] = []
    for baud in bauds:
        r = scan_one(args.port, baud, args.secs, args.toggle)
        results.append(r)
        print(f"{r.baud:>9} | {r.total:>7} | {r.printable_ratio*100:>6.1f}% |"
              f" {r.keyword_hits:>8} | {r.score:>5.2f}")
        if r.preview and r.total:
            print(f"          preview: {r.preview[:120]}")

    print("-" * 70)
    ranked = sorted(results, key=lambda x: x.score, reverse=True)
    best = ranked[0]
    if best.score <= 0:
        print("Aucun signal lisible. Verifie : cablage TX<->RX croise, GND commun,"
              " et que la camera est bien alimentee + redemarre pendant le scan.")
        return 1

    print(f"MEILLEUR CANDIDAT : {best.baud} bauds "
          f"(lisible {best.printable_ratio*100:.0f}%, {best.keyword_hits} mots-cles)")
    if best.total:
        save_capture(best.baud, args.port, max(args.secs, 5.0))
    print(f"\nPour un terminal live :  py tools/serial_monitor.py {args.port} {best.baud}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
