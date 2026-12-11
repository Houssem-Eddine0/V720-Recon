#!/usr/bin/env python3
"""
reset_metronome.py — Fenetre metronome + suivi d'etat du dump en direct.

Phase 1 (handshake) : alterne DEBRANCHE/REBRANCHE pour aider a rythmer le
power-cycling pendant que l'outil essaie d'accrocher le BootROM.

Des qu'un fichier de statut (ecrit par bkutils/uart_downloader.py, cote a
cote avec le dossier de l'outil clone, nomme "link_status.txt") indique
que le lien est pris, la fenetre bascule en mode fixe "ACCROCHE ! NE TOUCHE
PLUS A L'ALIM" et affiche ensuite la progression du dump en direct.

Usage :
    py tools/reset_metronome.py <chemin_vers_link_status.txt>
    py tools/reset_metronome.py   # utilise tools/link_status.txt par defaut
"""
import os
import sys
import tkinter as tk

STEPS: tuple[tuple[str, str, int], ...] = (
    ("DEBRANCHE\n(2 sec)", "#c0392b", 2000),
    ("REBRANCHE\n(3 sec)", "#27ae60", 3000),
)

POLL_MS = 200


def read_status(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def main(status_path: str) -> None:
    root = tk.Tk()
    root.title("Rythme Reset")
    root.attributes("-topmost", True)
    label = tk.Label(root, font=("Arial", 22, "bold"), width=24, height=5,
                      justify="center")
    label.pack()

    state = {"locked": False, "cycle_job": None}

    def cycle_tick(i: int = 0) -> None:
        if state["locked"]:
            return
        text, bg, delay = STEPS[i]
        label.config(text=text, bg=bg, fg="white")
        state["cycle_job"] = root.after(delay, cycle_tick, 1 - i)

    def poll_status() -> None:
        raw = read_status(status_path)
        if raw.startswith(("LOCKED", "PROGRESS", "DONE")):
            if not state["locked"]:
                state["locked"] = True
                if state["cycle_job"]:
                    root.after_cancel(state["cycle_job"])

            if raw.startswith("DONE_OK"):
                label.config(text="TERMINE !\nDump OK\nTu peux debrancher",
                             bg="#1e8449", fg="white")
            elif raw.startswith("DONE_FAIL"):
                label.config(text="TERMINE\navec erreurs\nTu peux debrancher",
                             bg="#b9770e", fg="white")
            elif raw.startswith("PROGRESS"):
                try:
                    _, done, total = raw.split()
                    pct = 100 * int(done) / max(int(total), 1)
                    label.config(
                        text=f"ACCROCHE !\nNE TOUCHE PLUS\nLecture {pct:5.1f}%",
                        bg="#1565c0", fg="white")
                except ValueError:
                    label.config(text="ACCROCHE !\nNE TOUCHE PLUS A L'ALIM",
                                 bg="#1565c0", fg="white")
            else:
                label.config(text="ACCROCHE !\nNE TOUCHE PLUS A L'ALIM",
                             bg="#1565c0", fg="white")
        root.after(POLL_MS, poll_status)

    cycle_tick()
    poll_status()
    root.mainloop()


if __name__ == "__main__":
    default_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "link_status.txt")
    status_path = sys.argv[1] if len(sys.argv) > 1 else default_path
    main(status_path)
