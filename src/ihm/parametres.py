"""Onglet « Paramètres » : poids, profil de capacités et limites du solveur."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .chemins import SRC  # noqa: F401  (configure sys.path)
from .donnees import LANGUES
from evaluation import POIDS_DEFAUT
from groupes import PROFILS_CAPACITES


class ParametresFrame(ttk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text=" 2. Paramètres du solveur ", padding=8)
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

    def _construire(self):
        poids = ttk.Frame(self)
        poids.pack(fill="x")
        ttk.Label(poids, text="Poids du score :").pack(side="left")
        for titre, variable in (("f1", self.f1), ("f2", self.f2), ("f3", self.f3)):
            ttk.Label(poids, text=titre).pack(side="left", padx=(12, 2))
            ttk.Spinbox(
                poids,
                from_=0.0,
                to=1.0,
                increment=0.05,
                textvariable=variable,
                width=6,
                format="%.2f",
            ).pack(side="left")

        courant = ttk.Frame(self)
        courant.pack(fill="x", pady=(8, 0))
        ttk.Label(courant, text="Profil de capacités :").pack(side="left")
        ttk.Combobox(
            courant,
            textvariable=self.profil,
            values=tuple(PROFILS_CAPACITES) + ("personnalisé",),
            state="readonly",
            width=14,
        ).pack(side="left", padx=(4, 16))
        self.profil_combo = courant.winfo_children()[-1]
        self.profil_combo.bind("<<ComboboxSelected>>", self._sur_profil)
        ttk.Label(courant, text="Timeout (s) :").pack(side="left")
        ttk.Spinbox(
            courant, from_=1, to=600, increment=5, textvariable=self.timeout, width=6
        ).pack(side="left", padx=(4, 16))
        ttk.Label(courant, text="Marge de groupes :").pack(side="left")
        ttk.Spinbox(courant, from_=0, to=5, textvariable=self.marge, width=4).pack(side="left", padx=4)

        caps = ttk.Frame(self)
        caps.pack(fill="x", pady=(6, 0))
        ttk.Label(caps, text="Capacités max (places/groupe) :").pack(side="left")
        self.cap_spin = {}
        for type_ in ("LV2", "LV1", "TP", "TD"):
            ttk.Label(caps, text=type_).pack(side="left", padx=(10, 2))
            spin = ttk.Spinbox(
                caps, from_=1, to=200, textvariable=self.capacites[type_], width=5
            )
            spin.pack(side="left")
            self.cap_spin[type_] = spin
        ttk.Label(
            caps,
            text="(profil « personnalisé » = utilise ces valeurs)",
            foreground="#555555",
        ).pack(side="left", padx=(10, 0))

        cat = ttk.Frame(self)
        cat.pack(fill="x", pady=(8, 0))
        ttk.Label(cat, text="k par catégorie :").pack(side="left")
        for type_, (actif, valeur) in self.k_types.items():
            ttk.Checkbutton(cat, text=type_, variable=actif).pack(
                side="left", padx=(10, 2)
            )
            ttk.Spinbox(cat, from_=0, to=100, textvariable=valeur, width=4).pack(
                side="left"
            )

        langues = ttk.Frame(self)
        langues.pack(fill="x", pady=(4, 0))
        ttk.Label(langues, text="k par langue (LV2) :").pack(side="left")
        for langue, (actif, valeur) in self.k_langues.items():
            ttk.Checkbutton(langues, text=langue, variable=actif).pack(
                side="left", padx=(10, 2)
            )
            ttk.Spinbox(langues, from_=0, to=100, textvariable=valeur, width=4).pack(
                side="left"
            )

        bas = ttk.Frame(self)
        bas.pack(fill="x", pady=(8, 0))
        ttk.Checkbutton(bas, text="Imposer k =", variable=self.k_impose).pack(side="left")
        ttk.Spinbox(bas, from_=1, to=100, textvariable=self.k_valeur, width=5).pack(side="left", padx=(4, 16))
        ttk.Label(
            bas, text="Le greedy est toujours résolu pour la comparaison."
        ).pack(side="left", padx=(8, 0))
        ttk.Button(bas, text="Réinitialiser", command=self.reinitialiser).pack(side="right")

    def _sur_profil(self, _event=None):
        profil = self.profil.get()
        if profil in PROFILS_CAPACITES:
            for type_, valeur in PROFILS_CAPACITES[profil].items():
                self.capacites[type_].set(valeur)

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
