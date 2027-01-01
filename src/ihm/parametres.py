"""Onglet « Paramètres » : poids, profil de capacités et limites du solveur."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .chemins import SRC  # noqa: F401  (configure sys.path)
from .donnees import LANGUES
from .ui_utils import AIDE_TEXTES, PRESETS_RESOLUTION, installer_tooltip
from evaluation import POIDS_DEFAUT
from groupes import PROFILS_CAPACITES


class ParametresFrame(ttk.LabelFrame):
    def __init__(self, parent, on_change=None):
        super().__init__(parent, text=" 2. Paramètres du solveur ", padding=8)
        self.on_change = on_change
        self.f1 = tk.DoubleVar(value=POIDS_DEFAUT["f1"])
        self.f2 = tk.DoubleVar(value=POIDS_DEFAUT["f2"])
        self.f3 = tk.DoubleVar(value=POIDS_DEFAUT["f3"])
        self.profil = tk.StringVar(value="standard")
        self.timeout = tk.DoubleVar(value=120.0)
        self.k_impose = tk.BooleanVar(value=False)
        self.k_valeur = tk.IntVar(value=0)
        self.marge = tk.IntVar(value=0)
        # Capacités libres : utilisées quand le profil vaut « personnalisé ».
        self.capacites = {
            t: tk.IntVar(value=PROFILS_CAPACITES["standard"][t])
            for t in ("LV2", "LV1", "TP", "TD")
        }
        # k par catégorie : chaque type peut être fixé indépendamment.
        self.k_types = {
            t: (tk.BooleanVar(value=False), tk.IntVar(value=0))
            for t in ("LV2", "LV1", "TD", "TP")
        }
        # k par langue : pour le LV2, un bloc par langue choisie.
        self.k_langues = {
            langue: (tk.BooleanVar(value=False), tk.IntVar(value=0))
            for langue in LANGUES
        }
        self._construire()
        self._lier_traces()

    def _construire(self):
        poids = ttk.LabelFrame(self, text="Score (poids)", padding=6)
        poids.pack(fill="x")
        installer_tooltip(ttk.Label(poids, text="Pondération :"), AIDE_TEXTES["poids"]).pack(side="left")
        for titre, variable, aide in (
            ("f1 équilibre", self.f1, AIDE_TEXTES["f1"]),
            ("f2 groupes", self.f2, AIDE_TEXTES["f2"]),
            ("f3 conflits", self.f3, AIDE_TEXTES["f3"]),
        ):
            installer_tooltip(ttk.Label(poids, text=titre), aide).pack(side="left", padx=(12, 2))
            spin = ttk.Spinbox(
                poids, from_=0.0, to=1.0, increment=0.05,
                textvariable=variable, width=6, format="%.2f",
            )
            spin.pack(side="left")
            installer_tooltip(spin, aide)
        ttk.Label(
            poids, text="(somme > 0 ; le score évaluateur utilise ces mêmes poids)",
            foreground="#555555",
        ).pack(side="left", padx=(12, 0))

        caps = ttk.LabelFrame(self, text="Capacités des groupes", padding=6)
        caps.pack(fill="x", pady=(6, 0))
        ligne = ttk.Frame(caps)
        ligne.pack(fill="x")
        ttk.Label(ligne, text="Profil :").pack(side="left")
        self.profil_combo = ttk.Combobox(
            ligne,
            textvariable=self.profil,
            values=tuple(PROFILS_CAPACITES) + ("personnalisé",),
            state="readonly",
            width=14,
        )
        self.profil_combo.pack(side="left", padx=(4, 16))
        self.profil_combo.bind("<<ComboboxSelected>>", self._sur_profil)
        installer_tooltip(ttk.Label(ligne, text="Marge de groupes :"), AIDE_TEXTES["marge"]).pack(side="left")
        spin_marge = ttk.Spinbox(ligne, from_=0, to=5, textvariable=self.marge, width=4)
        spin_marge.pack(side="left", padx=(4, 8))
        installer_tooltip(spin_marge, AIDE_TEXTES["marge"])
        ttk.Label(
            ligne,
            text="(0 = pool minimal, meilleur pour prouver l'optimalité)",
            foreground="#555555",
        ).pack(side="left")

        ligne2 = ttk.Frame(caps)
        ligne2.pack(fill="x", pady=(4, 0))
        ttk.Label(ligne2, text="Places max / groupe :").pack(side="left")
        self.cap_spin = {}
        for type_ in ("LV2", "LV1", "TP", "TD"):
            ttk.Label(ligne2, text=type_).pack(side="left", padx=(10, 2))
            spin = ttk.Spinbox(
                ligne2, from_=1, to=200, textvariable=self.capacites[type_], width=5
            )
            spin.pack(side="left")
            self.cap_spin[type_] = spin
        self.mode_cap_label = ttk.Label(
            ligne2, text="(profil standard)", foreground="#555555"
        )
        self.mode_cap_label.pack(side="left", padx=(10, 0))

        contraintes = ttk.LabelFrame(self, text="Contraintes sur le nombre de groupes (optionnel)", padding=6)
        contraintes.pack(fill="x", pady=(6, 0))
        cat = ttk.Frame(contraintes)
        cat.pack(fill="x")
        installer_tooltip(ttk.Label(cat, text="k par catégorie :"), AIDE_TEXTES["k_par_categorie"]).pack(side="left")
        for type_, (actif, valeur) in self.k_types.items():
            ttk.Checkbutton(cat, text=type_, variable=actif).pack(side="left", padx=(10, 2))
            ttk.Spinbox(cat, from_=0, to=100, textvariable=valeur, width=4).pack(side="left")

        langues = ttk.Frame(contraintes)
        langues.pack(fill="x", pady=(4, 0))
        installer_tooltip(ttk.Label(langues, text="k par langue (LV2) :"), AIDE_TEXTES["k_par_langue"]).pack(side="left")
        for langue, (actif, valeur) in self.k_langues.items():
            ttk.Checkbutton(langues, text=langue, variable=actif).pack(side="left", padx=(10, 2))
            ttk.Spinbox(langues, from_=0, to=100, textvariable=valeur, width=4).pack(side="left")

        total = ttk.Frame(contraintes)
        total.pack(fill="x", pady=(4, 0))
        installer_tooltip(ttk.Checkbutton(total, text="Imposer k total =", variable=self.k_impose), AIDE_TEXTES["k"]).pack(side="left")
        installer_tooltip(ttk.Spinbox(total, from_=1, to=100, textvariable=self.k_valeur, width=5), AIDE_TEXTES["k"]).pack(side="left", padx=(4, 16))
        ttk.Label(
            total, text="(laisser libre pour que le solveur choisisse k automatiquement)",
            foreground="#555555",
        ).pack(side="left")

        bas = ttk.Frame(self)
        bas.pack(fill="x", pady=(8, 0))
        installer_tooltip(ttk.Label(bas, text="Timeout (s) :"), AIDE_TEXTES["timeout"]).pack(side="left")
        spin_timeout = ttk.Spinbox(bas, from_=1, to=600, increment=30, textvariable=self.timeout, width=6)
        spin_timeout.pack(side="left", padx=(4, 12))
        installer_tooltip(spin_timeout, AIDE_TEXTES["timeout"])
        ttk.Label(bas, text="Preset :").pack(side="left", padx=(8, 2))
        self.preset_var = tk.StringVar(value="Équilibré (120 s)")
        preset = ttk.Combobox(
            bas, textvariable=self.preset_var,
            values=tuple(PRESETS_RESOLUTION.keys()),
            state="readonly", width=22,
        )
        preset.pack(side="left", padx=(0, 8))
        preset.bind("<<ComboboxSelected>>", self._appliquer_preset)
        ttk.Label(
            bas,
            text="Le greedy est toujours comparé. Pour prouver OPTIMAL : marge 0 + timeout élevé.",
            foreground="#555555",
        ).pack(side="left", padx=(0, 8))
        ttk.Button(bas, text="Réinitialiser", command=self.reinitialiser).pack(side="right")

    def _lier_traces(self):
        vars_ = [self.f1, self.f2, self.f3, self.profil, self.timeout,
                 self.k_impose, self.k_valeur, self.marge]
        vars_ += list(self.capacites.values())
        for actif, val in self.k_types.values():
            vars_ += [actif, val]
        for actif, val in self.k_langues.values():
            vars_ += [actif, val]
        for v in vars_:
            try:
                v.trace_add("write", self._notifier)
            except Exception:
                pass

    def _notifier(self, *_args):
        if self.on_change:
            self.on_change()

    def _sur_profil(self, _event=None):
        profil = self.profil.get()
        if profil in PROFILS_CAPACITES:
            for type_, valeur in PROFILS_CAPACITES[profil].items():
                self.capacites[type_].set(valeur)
        self._notifier()

    def _appliquer_preset(self, _event=None):
        preset = PRESETS_RESOLUTION.get(self.preset_var.get())
        if not preset:
            return
        self.timeout.set(preset["timeout"])
        self.marge.set(preset["marge"])
        self._notifier()

    def reinitialiser(self):
        self.f1.set(POIDS_DEFAUT["f1"])
        self.f2.set(POIDS_DEFAUT["f2"])
        self.f3.set(POIDS_DEFAUT["f3"])
        self.profil.set("standard")
        self.timeout.set(120.0)
        self.k_impose.set(False)
        self.k_valeur.set(0)
        self.marge.set(0)
        for type_, valeur in PROFILS_CAPACITES["standard"].items():
            self.capacites[type_].set(valeur)
        for actif, valeur in self.k_types.values():
            actif.set(False)
            valeur.set(0)
        for actif, valeur in self.k_langues.values():
            actif.set(False)
            valeur.set(0)
        self._notifier()

    def get(self):
        """Retourne les paramètres validés, prêts pour `resoudre`."""
        poids = {"f1": self.f1.get(), "f2": self.f2.get(), "f3": self.f3.get()}
        if any(v < 0 for v in poids.values()) or sum(poids.values()) <= 0:
            raise ValueError("les poids doivent être >= 0 et leur somme > 0")
        timeout = self.timeout.get()
        if timeout <= 0:
            raise ValueError("le timeout doit être > 0")
        marge = self.marge.get()
        if marge < 0:
            raise ValueError("la marge doit être >= 0")
        k_par_type = {
            type_: variable.get()
            for type_, (actif, variable) in self.k_types.items()
            if actif.get()
        }
        for type_, valeur in k_par_type.items():
            if valeur < 0:
                raise ValueError(
                    "k par catégorie (%s) doit être >= 0" % type_
                )
        k_par_bloc = {
            langue: variable.get()
            for langue, (actif, variable) in self.k_langues.items()
            if actif.get()
        }
        for langue, valeur in k_par_bloc.items():
            if valeur < 0:
                raise ValueError(
                    "k par langue (%s) doit être >= 0" % langue
                )
        capacites = {type_: var.get() for type_, var in self.capacites.items()}
        for type_, valeur in capacites.items():
            if valeur <= 0:
                raise ValueError("la capacité %s doit être > 0" % type_)
        profil = self.profil.get()
        if profil != "personnalisé":
            # On garde le profil nommé comme source de vérité, mais on reflète
            # ses capacités dans les champs pour que l'utilisateur voie bien.
            capacites = dict(PROFILS_CAPACITES[profil])
        return {
            "poids": poids,
            "profil": profil,
            "capacites": capacites,
            "timeout": timeout,
            "k": self.k_valeur.get() if self.k_impose.get() else None,
            "k_par_type": k_par_type or None,
            "k_par_bloc": k_par_bloc or None,
            "marge": marge,
        }
