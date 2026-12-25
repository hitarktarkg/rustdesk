#!/usr/bin/env python3
"""Covers the peer's screen and records every mouse button press: one "time button x y" line per
press in the log, and a dot at the place, so that a screenshot of the remote image on the phone shows
which taps arrived. Creating <log>.clear removes the dots."""
import os
import sys
import time
import tkinter as tk

LOG = sys.argv[1]
CLEAR = LOG + ".clear"
root = tk.Tk()
root.overrideredirect(True)
root.geometry(f"{root.winfo_screenwidth()}x{root.winfo_screenheight()}+0+0")
canvas = tk.Canvas(root, bg="#2f6db5", highlightthickness=0)
canvas.pack(fill="both", expand=True)


def press(e):
    with open(LOG, "a") as f:
        f.write(f"{time.time():.3f} {e.num} {e.x_root} {e.y_root}\n")
    canvas.create_oval(e.x - 7, e.y - 7, e.x + 7, e.y + 7, fill="#ffe600", outline="#000000")


def tick():
    if os.path.exists(CLEAR):
        os.remove(CLEAR)
        canvas.delete("all")
    # The connection manager window opens above when a session starts.
    root.lift()
    root.after(300, tick)


canvas.bind("<ButtonPress>", press)
tick()
root.mainloop()
