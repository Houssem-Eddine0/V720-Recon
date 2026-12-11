#!/usr/bin/env python3
"""
boot_capture.py — Capture one-shot du boot log a un baud donne.

Ecoute pendant --secs, sauve TOUT le brut, et affiche l'analyse (lisibilite,
mots-cles, apercu). Concu pour attraper l'amorçage : on lance, puis on branche
l'alim de la camera pendant la fenetre d'ecoute.

Usage :
    py tools/boot_capture.py COM4 115200 --secs 20
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import time

import serial

CAPTURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "captures")
KEYWORDS = (b"RT-Thread", b"msh", b"Beken", b"BK72", b"boot", b"version",
            b"flash", b"wifi", b"init", b"OK")


def printable_ratio(data: bytes) -> float:
    if not data:
        return 0.0
    ok = sum(1 for b in data if b in (9, 10, 13) or 32 <= b <= 126)
    return ok / len(data)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("baud", type=int)
    ap.add_argument("--secs", type=float, default=20.0)
    args = ap.parse_args()

    os.makedirs(CAPTURE_DIR, exist_ok=True)
    stamp = dt.datetime.now().strftime("%H%M%S")
    path = os.path.join(CAPTURE_DIR, f"boot_{args.baud}_{stamp}.bin")

    print(f">>> Ecoute {args.port} @ {args.baud} pendant {args.secs:.0f}s.")
    print(">>> BRANCHE L'ALIM DE LA CAMERA MAINTENANT <<<\n")

    buf = bytearray()
    try:
        with serial.Serial(args.port, args.baud, timeout=0.2) as ser:
            deadline = time.time() + args.secs
            last = 0
            while time.time() < deadline:
                chunk = ser.read(4096)
                if chunk:
                    buf.extend(chunk)
                    if len(buf) - last >= 64:
                        print(f"  ... {len(buf)} octets recus")
                        last = len(buf)
    except serial.SerialException as exc:
        print(f"ERREUR port : {exc}")
        return 2

    data = bytes(buf)
    with open(path, "wb") as fh:
        fh.write(data)

    ratio = printable_ratio(data)
    low = data.lower()
    hits = {k.decode(): low.count(k.lower()) for k in KEYWORDS if low.count(k.lower())}
    preview = "".join(chr(b) if (b in (10, 13) or 32 <= b <= 126) else "."
                      for b in data[:400])

    print(f"\n=== RESULTAT @ {args.baud} ===")
    print(f"octets        : {len(data)}")
    print(f"lisible ASCII : {ratio*100:.1f}%")
    print(f"mots-cles     : {hits or 'aucun'}")
    print(f"brut sauve    : {path}")
    print("--- apercu (400 premiers octets) ---")
    print(preview)
    print("--- fin apercu ---")

    if ratio > 0.85 and hits:
        print("\n[OK] Boot log en CLAIR a ce baud. C'est le bon.")
    elif len(data) == 0:
        print("\n[!] Rien recu. Camera branchee a temps ? GND commun ? TX/RX croises ?")
    elif ratio > 0.85:
        print("\n[~] Texte lisible mais sans mot-cle : probablement bon, a confirmer.")
    else:
        print("\n[X] Majorite binaire -> mauvais baud (ou CH341 sature si baud eleve).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
