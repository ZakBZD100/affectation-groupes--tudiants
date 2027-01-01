"""Utilitaires UI : thème, infobulles, presets et config persistée."""
from __future__ import annotations

import json
import os
import sys
import tkinter as tk
from tkinter import ttk

from .chemins import base_donnees

PALETTE = {
    "bg": "#f5f7fb",
    "card": "#ffffff",
    "text": "#1f2a37",
    "muted": "#5f6b7a",
    "primary": "#1f6feb",
    "primary_active": "#155ec4",
    "primary_fg": "#ffffff",
    "ok_bg": "#d7f2d7",
    "ok_fg": "#145214",
    "warn_bg": "#fff1cc",
    "warn_fg": "#6a4b00",
    "err_bg": "#f8d7da",
    "err_fg": "#721c24",
    "neutral_bg": "#eef2f7",
    "neutral_fg": "#333333",
}

PRESETS_RESOLUTION = {
    "Rapide (30 s)": {"timeout": 30.0, "marge": 0},
    "Équilibré (120 s)": {"timeout": 120.0, "marge": 0},
    "Preuve (120 s, marge 0)": {"timeout": 120.0, "marge": 0},
}
PRESETS_INVERSE = {
    "Rapide (8 s)": 8.0,
    "Standard (60 s)": 60.0,
    "Preuve (120 s)": 120.0,
}

AIDE_TEXTES = {
    "f1": "f1 = équilibre des effectifs dans les groupes (plus bas = plus équilibré).",
    "f2": "f2 = nombre de groupes ouverts (prioritaire). Moins de groupes = mieux.",
    "f3": "f3 = conflits de parallélisation (paires de groupes incompatibles).",
    "marge": "Marge de groupes dans le pool (0 = pool minimal, mieux pour prouver OPTIMAL).",
    "k": "k total imposé. Laisser vide pour que le solveur choisisse k automatiquement.",
    "k_par_categorie": "Fixe le nombre de groupes pour un type (LV2, LV1, TD, TP).",
    "k_par_langue": "Fixe le nombre de groupes LV2 pour une langue.",
    "timeout": "Temps maximum du solveur CP-SAT (secondes).",
    "gap": "Gap = écart relatif objectif/borne. 0 = optimalité prouvée ; > 0 = preuve interrompue.",
    "budget": "Temps par résolution CP-SAT utilisé par l'optimisation inverse.",
    "poids": "Pondération du score : somme > 0, renormalisée automatiquement.",
    "preuve": "OPTIMAL = preuve mathématique. FEASIBLE = solution valide mais preuve incomplète.",
}


def chemin_config():
    return os.path.join(base_donnees(), "config_ui.json")


def charger_config():
    chemin = chemin_config()
    if not os.path.isfile(chemin):
        return {}
    try:
        with open(chemin, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def sauvegarder_config(data):
    chemin = chemin_config()
    try:
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


class Tooltip:
    """Infobulle simple sur un widget Tk/ttk."""

    def __init__(self, widget, text, delay=450):
        self.widget = widget
        self.text = text
        self.delay = delay
        self._after = None
        self._tip = None
        widget.bind("<Enter>", self._planifier, add="+")
        widget.bind("<Leave>", self._cacher, add="+")
        widget.bind("<ButtonPress>", self._cacher, add="+")

    def _planifier(self, _e=None):
        self._annuler()
        self._after = self.widget.after(self.delay, self._afficher)

    def _annuler(self):
        if self._after:
            try:
                self.widget.after_cancel(self._after)
            except Exception:
                pass
            self._after = None

    def _afficher(self):
        if self._tip or not self.text:
            return
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
        self._tip = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        try:
            tw.wm_attributes("-topmost", True)
        except Exception:
            pass
        tw.wm_geometry("+%d+%d" % (x, y))
        label = tk.Label(
            tw, text=self.text, justify="left", background="#2d3748",
            foreground="#ffffff", relief="solid", borderwidth=1,
            padx=8, pady=5, wraplength=360,
        )
        label.pack()

    def _cacher(self, _e=None):
        self._annuler()
        if self._tip:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


def installer_tooltip(widget, text):
    if text:
        Tooltip(widget, text)
    return widget


def afficher_erreur(parent, titre, message, details=None):
    """Boîte d'erreur avec détails repliables + copie."""
    details = details or ""
    win = tk.Toplevel(parent)
    win.title(titre)
    win.transient(parent.winfo_toplevel() if hasattr(parent, "winfo_toplevel") else parent)
    win.resizable(True, True)
    win.geometry("560x220")
    frm = ttk.Frame(win, padding=12)
    frm.pack(fill="both", expand=True)
    ttk.Label(frm, text=message, wraplength=520, justify="left").pack(anchor="w")
    box = tk.Text(frm, height=8, wrap="word")
    if details:
        box.insert("1.0", details)
        box.config(state="disabled")
        box.pack(fill="both", expand=True, pady=(10, 0))
    btns = ttk.Frame(frm)
    btns.pack(fill="x", pady=(10, 0))
    def copier():
        txt = message + ("\n\n" + details if details else "")
        win.clipboard_clear()
        win.clipboard_append(txt)
    ttk.Button(btns, text="Copier l'erreur", command=copier).pack(side="left")
    ttk.Button(btns, text="Fermer", command=win.destroy).pack(side="right")
    win.grab_set()
    return win


def configurer_style(root):
    """Applique un style ttk cohérent (ne casse pas les widgets existants)."""
    style = ttk.Style(root)
    # Thème stable sur Windows, portable ailleurs.
    for theme in ("vista", "clam", style.theme_use()):
        try:
            style.theme_use(theme)
            break
        except Exception:
            continue

    root.configure(bg=PALETTE["bg"])
    style.configure(".", font=("Segoe UI", 9))
    style.configure("TFrame", background=PALETTE["bg"])
    style.configure("TLabelframe", background=PALETTE["bg"], padding=6)
    style.configure("TLabelframe.Label", background=PALETTE["bg"], foreground=PALETTE["text"])
    style.configure("TLabel", background=PALETTE["bg"], foreground=PALETTE["text"])
    style.configure("TCheckbutton", background=PALETTE["bg"])
    style.configure("TRadiobutton", background=PALETTE["bg"])

    style.configure("Primary.TButton", font=("Segoe UI", 9, "bold"), padding=(10, 4))
    style.configure("Secondary.TButton", padding=(8, 3))

    style.configure("Card.TFrame", background=PALETTE["card"])
    style.configure("Card.TLabel", background=PALETTE["card"], foreground=PALETTE["text"])
    style.configure("Muted.TLabel", background=PALETTE["bg"], foreground=PALETTE["muted"])
    style.configure("CardMuted.TLabel", background=PALETTE["card"], foreground=PALETTE["muted"])

    style.configure("Step.TLabel", background=PALETTE["bg"], foreground=PALETTE["muted"], padding=(8, 4))
    style.configure("StepActive.TLabel", background="#dbeafe", foreground=PALETTE["primary"],
                    font=("Segoe UI", 9, "bold"), padding=(8, 4))
    style.configure("StepDone.TLabel", background="#e8f5e9", foreground=PALETTE["ok_fg"],
                    padding=(8, 4))

    style.configure("Status.TLabel", background=PALETTE["neutral_bg"], foreground=PALETTE["neutral_fg"],
                    padding=(8, 4))
    style.configure("KpiTitle.TLabel", background=PALETTE["card"], foreground=PALETTE["muted"],
                    font=("Segoe UI", 8))
    style.configure("KpiValue.TLabel", background=PALETTE["card"], foreground=PALETTE["text"],
                    font=("Segoe UI", 13, "bold"))
    return style
