"""Onglet « Explorateur » : consulter les 27 instances déjà résolues."""
from __future__ import annotations

import csv
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .chemins import chemin_exports

COLONNES_VUES = (
    ("nom", "Instance", 190),
    ("effectif", "n", 55),
    ("categorie", "Catégorie", 90),
    ("statut", "Statut", 100),
    ("k_total", "k", 45),
    ("score", "Score", 90),
    ("score_evaluateur", "Score éval.", 95),
    ("f3_norm", "f3 normé", 85),
    ("gap", "Gap", 80),
    ("delta_score_greedy", "Δ greedy", 90),
)


def lire_csv(chemin):
    with open(chemin, "r", encoding="utf-8-sig", newline="") as fichier:
        return list(csv.DictReader(fichier))


class ExplorateurFrame(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=8)
        self.lignes = []
        self.etudiants = []
        self.chemin_instances = None
        self._construire()
        self.charger(chemin_exports())

    def _construire(self):
        haut = ttk.Frame(self)
        haut.pack(fill="x", pady=(0, 6))
        ttk.Label(haut, text="Fichier :").pack(side="left")
        self.chemin_var = tk.StringVar(value="")
        ttk.Label(haut, textvariable=self.chemin_var).pack(side="left", padx=(6, 10))
        ttk.Button(haut, text="Choisir un autre CSV…", command=self.choisir).pack(side="left")
        ttk.Button(haut, text="Charger cette instance", command=self.charger_instance_selectionnee).pack(side="left", padx=(8,0))
        self.info = ttk.Label(haut, text="")
        self.info.pack(side="right")

        filtres = ttk.Frame(self)
        filtres.pack(fill="x", pady=(0, 6))
        ttk.Label(filtres, text="Recherche :").pack(side="left")
        self.recherche = tk.StringVar()
        ttk.Entry(filtres, textvariable=self.recherche, width=24).pack(side="left", padx=(4, 12))
        ttk.Label(filtres, text="Statut :").pack(side="left")
        self.filtre_statut = tk.StringVar(value="Tous")
        ttk.Combobox(filtres, textvariable=self.filtre_statut, values=("Tous","OPTIMAL","FEASIBLE","ERREUR"), state="readonly", width=10).pack(side="left", padx=(4, 12))
        ttk.Label(filtres, text="Catégorie :").pack(side="left")
        self.filtre_cat = tk.StringVar(value="Toutes")
        self.combo_cat = ttk.Combobox(filtres, textvariable=self.filtre_cat, values=("Toutes",), state="readonly", width=14)
        self.combo_cat.pack(side="left", padx=(4, 0))
        self.recherche.trace_add("write", lambda *_: self._rafraichir_table())
        self.filtre_statut.trace_add("write", lambda *_: self._rafraichir_table())
        self.filtre_cat.trace_add("write", lambda *_: self._rafraichir_table())

        haut_table = ttk.Frame(self)
        haut_table.pack(fill="both", expand=True)
        colonnes = tuple(c[0] for c in COLONNES_VUES)
        self.arbre = ttk.Treeview(haut_table, columns=colonnes, show="headings", height=11)
        for cle, titre, largeur in COLONNES_VUES:
            self.arbre.heading(cle, text=titre, command=lambda c=cle: self._trier(c))
            self.arbre.column(cle, width=largeur, anchor="w")
        self._tri_col = None
        self._tri_rev = False
        barre = ttk.Scrollbar(haut_table, orient="vertical", command=self.arbre.yview)
        self.arbre.configure(yscrollcommand=barre.set)
        self.arbre.pack(side="left", fill="both", expand=True)
        barre.pack(side="right", fill="y")
        self.arbre.bind("<<TreeviewSelect>>", self._selection)

        bas = ttk.PanedWindow(self, orient="horizontal")
        bas.pack(fill="both", expand=True, pady=(8, 0))
        detail = ttk.LabelFrame(bas, text="Détail de l'instance", padding=4)
        liste = ttk.LabelFrame(bas, text="Étudiants de l'instance", padding=4)
        bas.add(detail, weight=1)
        bas.add(liste, weight=1)
        self.texte = tk.Text(detail, wrap="word", height=11)
        self.texte.pack(fill="both", expand=True)
        self.texte.config(state="disabled")

        cadre = ttk.Frame(liste)
        cadre.pack(fill="both", expand=True)
        self.arbre_etudiants = ttk.Treeview(
            cadre,
            columns=("id", "lv2", "statut", "groupe_lv2", "groupe_tp", "groupe_td"),
            show="headings",
            height=11,
        )
        for cle, titre, largeur in (
            ("id", "id", 45),
            ("lv2", "LV2", 95),
            ("statut", "Statut", 85),
            ("groupe_lv2", "Groupe LV2", 130),
            ("groupe_tp", "Groupe TP", 120),
            ("groupe_td", "Groupe TD", 120),
        ):
            self.arbre_etudiants.heading(cle, text=titre)
            self.arbre_etudiants.column(cle, width=largeur, anchor="w")
        barre_e = ttk.Scrollbar(cadre, orient="vertical", command=self.arbre_etudiants.yview)
        self.arbre_etudiants.configure(yscrollcommand=barre_e.set)
        self.arbre_etudiants.pack(side="left", fill="both", expand=True)
        barre_e.pack(side="right", fill="y")

    def charger(self, dossier):
        chemin = os.path.join(dossier, "instances.csv")
        if not os.path.isfile(chemin):
            self.info.config(text="exports/instances.csv introuvable")
            return
        try:
            self.lignes = lire_csv(chemin)
            chemin_e = os.path.join(dossier, "etudiants.csv")
            self.etudiants = lire_csv(chemin_e) if os.path.isfile(chemin_e) else []
        except Exception as erreur:
            messagebox.showerror("Explorateur", str(erreur), parent=self)
            return
        self.chemin_instances = chemin
        self.chemin_var.set(chemin)
        self.info.config(text="%d instance(s)" % len(self.lignes))
        cats = sorted({(l.get("categorie") or "").strip() for l in self.lignes if (l.get("categorie") or "").strip()})
        if hasattr(self, "combo_cat"):
            self.combo_cat["values"] = ("Toutes",) + tuple(cats)
        self._rafraichir_table()

    def _lignes_filtrees(self):
        q = (self.recherche.get() if hasattr(self, "recherche") else "").strip().lower()
        statut = self.filtre_statut.get() if hasattr(self, "filtre_statut") else "Tous"
        cat = self.filtre_cat.get() if hasattr(self, "filtre_cat") else "Toutes"
        out = []
        for i, l in enumerate(self.lignes):
            if statut != "Tous" and (l.get("statut") or "") != statut:
                continue
            if cat != "Toutes" and (l.get("categorie") or "") != cat:
                continue
            texte = " ".join(str(l.get(c, "")) for c, *_ in COLONNES_VUES).lower()
            if q and q not in texte:
                continue
            out.append((i, l))
        return out

    def _rafraichir_table(self):
        lignes = self._lignes_filtrees()
        if self._tri_col:
            col = self._tri_col
            def cle(item):
                v = str(item[1].get(col, "")).strip()
                try:
                    return (0, float(v))
                except Exception:
                    return (1, v.lower())
            lignes.sort(key=cle, reverse=self._tri_rev)
        self.arbre.delete(*self.arbre.get_children())
        for index, ligne in lignes:
            self.arbre.insert("", "end", iid=str(index), values=tuple(ligne.get(cle, "") for cle, *_ in COLONNES_VUES))
        self.info.config(text="%d / %d instance(s)" % (len(lignes), len(self.lignes)))

    def _trier(self, col):
        self._tri_rev = (self._tri_col == col and not self._tri_rev)
        self._tri_col = col
        self._rafraichir_table()

    def choisir(self):
        chemin = filedialog.askopenfilename(
            parent=self,
            title="Fichier instances.csv",
            filetypes=(("CSV", "*.csv"), ("Tous", "*.*")),
        )
        if chemin:
            self.charger(os.path.dirname(chemin))

    def charger_instance_selectionnee(self):
        selection = self.arbre.selection()
        if not selection:
            messagebox.showinfo("Instances", "Sélectionnez une instance dans la liste.", parent=self)
            return
        ligne = self.lignes[int(selection[0])]
        nom = ligne.get("nom", "")
        # try to load into Data tab via instances precalc
        app = self.winfo_toplevel()
        if not hasattr(app, "donnees"):
            return
        try:
            from .instances import lire_instances_precalculees
            for cand in lire_instances_precalculees():
                if cand["instance"].nom == nom:
                    app.donnees._instances_generees = [cand["instance"]]
                    app.donnees.source.set("genere")
                    app.donnees._changer_source()
                    app.donnees.liste_gen.config(values=[cand["instance"].nom])
                    app.donnees.liste_gen.current(0)
                    app.donnees._selection_generee()
                    app.notebook.select(app.donnees)
                    app._changement_donnees()
                    return
            messagebox.showinfo("Instances", "Instance '%s' introuvable dans exports/etudiants.csv." % nom, parent=self)
        except Exception as e:
            messagebox.showerror("Instances", str(e), parent=self)

    def _selection(self, _evenement=None):
        selection = self.arbre.selection()
        if not selection:
            return
        ligne = self.lignes[int(selection[0])]
        self.texte.config(state="normal")
        self.texte.delete("1.0", "end")
        self.texte.insert(
            "1.0",
            "\n".join("%-24s %s" % (cle + " :", valeur) for cle, valeur in ligne.items()),
        )
        self.texte.config(state="disabled")

        nom = ligne.get("nom", "")
        self.arbre_etudiants.delete(*self.arbre_etudiants.get_children())
        for e in self.etudiants:
            if e.get("instance") != nom:
                continue
            self.arbre_etudiants.insert(
                "",
                "end",
                values=(
                    e.get("id", ""),
                    e.get("lv2", ""),
                    e.get("statut", ""),
                    e.get("groupe_lv2", ""),
                    e.get("groupe_tp", ""),
                    e.get("groupe_td", ""),
                ),
            )
