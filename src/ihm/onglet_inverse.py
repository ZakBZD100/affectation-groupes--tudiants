"""Onglet « Optimisation inverse » : apprendre les poids à partir d'une affectation a*.

Deux sources possibles pour a* : la solution affichée dans « Résultats », ou un
CSV d'affectation de référence (par exemple l'affectation réelle de l'admin).
Le calcul tourne dans un thread ; l'interface ne propose les poids appris
qu'après vérification par le solveur, et ne les applique qu'au clic de l'utilisateur.
"""
from __future__ import annotations

import csv
import os
import queue
import threading
import time
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .chemins import SRC  # noqa: F401  (configure sys.path)
from .solution import analyser_inverse, lire_affectation_csv, preparer_interface
from .ui_utils import AIDE_TEXTES, PALETTE, PRESETS_INVERSE, afficher_erreur, installer_tooltip
from evaluation import evaluer

CRITERES = ("f1", "f2", "f3")


def arrondir_poids(w):
    """Arrondit w* à 0,01 près en gardant une somme exacte de 1."""
    a, b = round(float(w[0]), 2), round(float(w[1]), 2)
    c = round(1.0 - a - b, 2)
    return (a, b, max(0.0, c))


class InverseFrame(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app
        self.aff_star = None
        self.resultat = None
        self.evaluation = None
        self._en_cours = False
        self._debut = None
        self.file = queue.Queue()
        self._construire()
        self.actualiser()

    def _construire(self):
        ttk.Label(
            self,
            text=(
                "À partir d'une affectation de référence a*, apprendre les poids "
                "w* (f1 équilibre, f2 groupes, f3 conflits) qui la rendent "
                "optimale, puis les appliquer aux Paramètres."
            ),
            wraplength=1000,
            justify="left",
            foreground="#333333",
        ).pack(fill="x", pady=(0, 8))

        source = ttk.LabelFrame(self, text=" 1. Affectation de référence a* ", padding=8)
        source.pack(fill="x")
        self.mode = tk.StringVar(value="solution")
        ttk.Radiobutton(
            source, text="Solution affichée dans « Résultats »",
            variable=self.mode, value="solution", command=self._sur_mode,
        ).pack(anchor="w")
        ligne_sol = ttk.Frame(source)
        ligne_sol.pack(fill="x", pady=(2, 6))
        ttk.Button(
            ligne_sol, text="Utiliser la solution affichée",
            command=self.utiliser_solution,
        ).pack(side="left", padx=(20, 0))
        self.label_solution = ttk.Label(ligne_sol, text="", foreground="#555555")
        self.label_solution.pack(side="left", padx=(10, 0))

        ttk.Radiobutton(
            source, text="Importer un CSV d'affectation (id, LV2, LV1, TP, TD)",
            variable=self.mode, value="csv", command=self._sur_mode,
        ).pack(anchor="w")
        ligne_csv = ttk.Frame(source)
        ligne_csv.pack(fill="x", pady=(2, 2))
        ttk.Button(
            ligne_csv, text="Choisir un CSV…", command=self.choisir_csv,
        ).pack(side="left", padx=(20, 0))
        ttk.Button(
            ligne_csv, text="Exporter un modèle CSV…", command=self.exporter_modele,
        ).pack(side="left", padx=(8, 0))
        self.label_csv = ttk.Label(ligne_csv, text="", foreground="#555555")
        self.label_csv.pack(side="left", padx=(10, 0))

        apercu = ttk.LabelFrame(self, text=" Vérification de a* ", padding=6)
        apercu.pack(fill="x", pady=(8, 0))
        self.texte_apercu = tk.Text(apercu, height=5, wrap="word")
        self.texte_apercu.pack(fill="x")
        self.texte_apercu.config(state="disabled")

        actions = ttk.LabelFrame(self, text=" 2. Apprentissage des poids ", padding=8)
        actions.pack(fill="x", pady=(8, 0))
        ligne = ttk.Frame(actions)
        ligne.pack(fill="x")
        installer_tooltip(ttk.Label(ligne, text="Budget par résolution (s) :"), AIDE_TEXTES["budget"]).pack(side="left")
        self.budget = tk.DoubleVar(value=60.0)
        spin_budget = ttk.Spinbox(
            ligne, from_=1.0, to=600.0, increment=10.0,
            textvariable=self.budget, width=6,
        )
        spin_budget.pack(side="left", padx=(4, 12))
        installer_tooltip(spin_budget, AIDE_TEXTES["budget"])
        ttk.Label(ligne, text="Preset :").pack(side="left", padx=(8, 2))
        self.preset_var = tk.StringVar(value="Standard (60 s)")
        preset = ttk.Combobox(
            ligne, textvariable=self.preset_var,
            values=tuple(PRESETS_INVERSE.keys()), state="readonly", width=16,
        )
        preset.pack(side="left", padx=(0, 8))
        preset.bind("<<ComboboxSelected>>", self._appliquer_preset)
        self.bouton_apprendre = ttk.Button(
            ligne, text="Apprendre les poids (w*)", command=self.demander,
            style="Primary.TButton",
        )
        self.bouton_apprendre.pack(side="left")
        ttk.Button(ligne, text="Effacer", command=self.effacer).pack(
            side="left", padx=(8, 0)
        )
        self.progression = ttk.Progressbar(ligne, orient="horizontal", length=170, mode="determinate", maximum=100)
        self.progression.pack(side="left", padx=(10, 0))
        self.etat = ttk.Label(ligne, text="", foreground="#555555")
        self.etat.pack(side="left", padx=(10, 0))
        self.raison = ttk.Label(actions, text="", foreground="#8a5a00")
        self.raison.pack(anchor="w", pady=(4, 0))

        bas = ttk.Frame(self)
        bas.pack(side="bottom", fill="x", pady=(8, 0))
        self.bouton_appliquer = ttk.Button(
            bas, text="Appliquer w* aux poids", command=self.appliquer,
            state="disabled",
        )
        self.bouton_appliquer.pack(side="left")
        self.bouton_appliquer_resoudre = ttk.Button(
            bas, text="Appliquer w* et résoudre",
            command=lambda: self.appliquer(et_resoudre=True),
            state="disabled",
        )
        self.bouton_appliquer_resoudre.pack(side="left", padx=(8, 0))

        resultat = ttk.LabelFrame(self, text=" Résultat de l'inversion ", padding=6)
        resultat.pack(fill="both", expand=True, pady=(8, 0))

        comp = ttk.Frame(resultat)
        comp.pack(fill="x", pady=(0, 6))
        ttk.Label(comp, text="Comparatif poids (actuels vs w*) :", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.arbre_cmp = ttk.Treeview(comp, columns=("source","f1","f2","f3"), show="headings", height=3)
        for col, titre, w in (("source","",140),("f1","f1 (équilibre)",110),("f2","f2 (groupes)",110),("f3","f3 (conflits)",110)):
            self.arbre_cmp.heading(col, text=titre)
            self.arbre_cmp.column(col, width=w, anchor="w")
        self.arbre_cmp.pack(fill="x", pady=(2, 2))
        self.interpretation = ttk.Label(comp, text="", foreground="#555555", wraplength=980, justify="left")
        self.interpretation.pack(anchor="w")

        self.texte_resultat = tk.Text(resultat, wrap="word", height=8)
        self.texte_resultat.pack(fill="both", expand=True)
        self.texte_resultat.config(state="disabled")

    # ------------------------------------------------------------------
    # Sélection de a*
    # ------------------------------------------------------------------
    def _sur_mode(self):
        if self.mode.get() == "solution":
            self.utiliser_solution(silencieux=True)
        else:
            self.aff_star = None
            self.resultat = None
            self._maj_boutons()
            self._maj_apercu("Importez un CSV d'affectation de référence.", "")

    def actualiser(self):
        """Appelé en entrant dans l'onglet : reprend la solution affichée."""
        if self.mode.get() == "solution":
            self.utiliser_solution(silencieux=True)
        else:
            self._maj_apercu(None, None)

    def utiliser_solution(self, silencieux=False):
        solution = getattr(self.app.resultats, "solution", None)
        if not solution or not solution.get("aff"):
            self.aff_star = None
            self.resultat = None
            self.label_solution.config(text="(aucune résolution affichée)")
            self._maj_boutons()
            self._maj_apercu(
                "Aucune solution affichée : résolvez d'abord une instance "
                "dans « Résultats », ou importez un CSV de référence.",
                "",
            )
            if not silencieux:
                messagebox.showinfo(
                    "Optimisation inverse",
                    "Résolvez d'abord une instance dans « Résultats ».",
                    parent=self,
                )
            return
        self.aff_star = solution["aff"]
        self.resultat = None
        self.label_solution.config(
            text="%s (%d étudiants)" % (solution["instance"].nom, len(self.aff_star))
        )
        self._maj_boutons()
        self._maj_apercu(None, None)

    def choisir_csv(self):
        try:
            instance = self.app.donnees.get_instance()
        except Exception as erreur:
            messagebox.showerror("Données invalides", str(erreur), parent=self)
            return
        chemin = filedialog.askopenfilename(
            parent=self,
            title="CSV d'affectation de référence",
            filetypes=(("CSV", "*.csv"), ("Tous", "*.*")),
        )
        if not chemin:
            return
        try:
            aff = lire_affectation_csv(chemin, instance)
        except Exception as erreur:
            messagebox.showerror("Import CSV", str(erreur), parent=self)
            return
        self.mode.set("csv")
        self.aff_star = aff
        self.resultat = None
        self.label_csv.config(
            text="%s (%d étudiants)" % (os.path.basename(chemin), len(aff))
        )
        self._maj_boutons()
        self._maj_apercu(None, None)

    def exporter_modele(self):
        """Écrit un CSV prêt à remplir (prérempli avec a* si disponible)."""
        try:
            instance = self.app.donnees.get_instance()
        except Exception as erreur:
            messagebox.showerror("Données invalides", str(erreur), parent=self)
            return
        chemin = filedialog.asksaveasfilename(
            parent=self,
            title="Modèle CSV d'affectation",
            defaultextension=".csv",
            filetypes=(("CSV", "*.csv"), ("Tous", "*.*")),
        )
        if not chemin:
            return
        aff = self.aff_star or {}
        with open(chemin, "w", encoding="utf-8-sig", newline="") as fichier:
            ecrivain = csv.writer(fichier)
            ecrivain.writerow(("id", "statut", "LV2", "LV1", "TP", "TD"))
            for e in instance.etudiants:
                g = aff.get(e.id, {})
                ecrivain.writerow((
                    e.id, e.statut,
                    g.get("LV2", ""), g.get("LV1", ""),
                    g.get("TP", ""), g.get("TD", ""),
                ))
        self.label_csv.config(text="%s (modèle)" % os.path.basename(chemin))
        messagebox.showinfo(
            "Modèle CSV",
            "Modèle écrit : remplissez les colonnes LV2, LV1, TP, TD avec "
            "les noms de groupes du profil choisi, puis cliquez sur « Choisir un CSV… ».",
            parent=self,
        )

    def _maj_apercu(self, texte=None, resultat_inverse=None):
        """Affiche la faisabilité et le score de a* sous les poids de l'UI."""
        if texte is not None:
            self._ecrire(texte)
            return
        if self.aff_star is None:
            self._maj_apercu("Aucune affectation de référence sélectionnée.", "")
            return
        try:
            instance = self.app.donnees.get_instance()
            params = self.app.parametres.get()
            s, groupes, compat = preparer_interface(instance, params)
            r = evaluer(
                s, groupes, self.aff_star, compat=compat, poids=params["poids"]
            )
        except Exception as erreur:
            self._maj_apercu("Aperçu indisponible : %s" % erreur, "")
            return
        if not r.faisable:
            lignes = [
                "a* est INFAISABLE avec l'instance et le profil actuels :",
                *("  - %s" % v for v in r.violations),
                "",
                "Vérifiez le profil de capacités, la marge et les noms de groupes.",
            ]
            self.evaluation = r
            self._ecrire("\n".join(lignes))
        else:
            self.evaluation = r
            f = tuple(round(float(r.normalises[c]), 4) for c in CRITERES)
            actifs = r.detail.get("criteres_actifs") or CRITERES
            self._ecrire("\n".join((
                "a* est faisable. Score sous les poids actuels : %.6f" % r.score,
                "f~ = (f1=%.4f, f2=%.4f, f3=%.4f) — critères actifs : %s"
                % (f[0], f[1], f[2], ", ".join(actifs)),
                "k = %s ; f1 = %s ; f3 = %s"
                % (r.detail.get("k"), r.criteres.get("f1"), r.criteres.get("f3")),
            )))

    def _ecrire(self, texte):
        self.texte_apercu.config(state="normal")
        self.texte_apercu.delete("1.0", "end")
        self.texte_apercu.insert("1.0", texte)
        self.texte_apercu.config(state="disabled")

    def _ecrire_resultat(self, texte):
        self.texte_resultat.config(state="normal")
        self.texte_resultat.delete("1.0", "end")
        self.texte_resultat.insert("1.0", texte)
        self.texte_resultat.config(state="disabled")

    def _appliquer_preset(self, _event=None):
        valeur = PRESETS_INVERSE.get(self.preset_var.get())
        if valeur is not None:
            self.budget.set(float(valeur))

    def _maj_boutons(self):
        pret = self.aff_star is not None and not self._en_cours
        faisable = self.evaluation is None or self.evaluation.faisable
        peut_apprendre = pret and faisable
        self.bouton_apprendre.config(state="normal" if peut_apprendre else "disabled")
        if self._en_cours:
            raison = "Apprentissage en cours…"
        elif self.aff_star is None:
            raison = "Choisissez une affectation de référence (solution ou CSV)."
        elif not faisable:
            raison = "a* est infaisable avec l'instance/profil actuel."
        else:
            raison = ""
        if hasattr(self, "raison"):
            self.raison.config(text=raison)
        self.bouton_appliquer.config(
            state="normal" if (self.resultat and self.resultat.get("w_etoile")
                               and not self._en_cours) else "disabled"
        )
        self.bouton_appliquer_resoudre.config(
            state="normal" if (self.resultat and self.resultat.get("w_etoile")
                               and not self._en_cours) else "disabled"
        )

    # ------------------------------------------------------------------
    # Apprentissage (thread)
    # ------------------------------------------------------------------
    def demander(self):
        if self._en_cours:
            return
        try:
            instance = self.app.donnees.get_instance()
            params = self.app.parametres.get()
            budget = float(self.budget.get())
            if budget <= 0:
                raise ValueError("le budget doit être > 0")
        except Exception as erreur:
            messagebox.showerror("Paramètres invalides", str(erreur), parent=self)
            return
        if self.aff_star is None:
            return
        self.resultat = None
        self._ecrire_resultat("")
        self._en_cours = True
        self._debut = time.monotonic()
        self._budget_courant = float(budget)
        self._maj_boutons()
        if hasattr(self, "progression"):
            try:
                self.progression.stop()
                self.progression.configure(mode="determinate", maximum=100, value=0)
            except Exception:
                pass
        self.etat.config(text="Apprentissage en cours… 0.0 s / %.0f s (0%%)" % self._budget_courant)
        self.after(120, self._verifier_file)
        self.after(200, self._maj_temps)
        fil = threading.Thread(
            target=self._travail,
            args=(instance, params, self.aff_star, budget),
            daemon=True,
        )
        fil.start()

    def _travail(self, instance, params, aff_star, budget):
        debut = time.monotonic()
        try:
            resultat, evaluation = analyser_inverse(
                instance, params, aff_star, budget=budget
            )
            self.file.put(("ok", (resultat, evaluation, time.monotonic() - debut)))
        except Exception:
            self.file.put(("erreur", traceback.format_exc()))

    def _maj_temps(self):
        if not self._en_cours or self._debut is None:
            return
        ecoule = time.monotonic() - self._debut
        budget = float(getattr(self, "_budget_courant", 0) or 0)
        pct = 0.0 if budget <= 0 else min(100.0, 100.0 * ecoule / budget)
        if hasattr(self, "progression"):
            try:
                self.progression.configure(mode="determinate", maximum=100)
                self.progression["value"] = pct
            except Exception:
                pass
        self.etat.config(text="Apprentissage en cours… %.1f s / %.0f s (%.0f%%)" % (ecoule, budget, pct))
        self.after(200, self._maj_temps)

    def _verifier_file(self):
        if not self.winfo_exists():
            return
        try:
            genre, contenu = self.file.get_nowait()
        except queue.Empty:
            self.after(120, self._verifier_file)
            return
        self._en_cours = False
        if hasattr(self, "progression"):
            try:
                self.progression.stop()
                self.progression.configure(mode="determinate", maximum=100, value=100)
            except Exception:
                pass
        if genre == "erreur":
            self.etat.config(text="Erreur pendant l'inversion.")
            self._maj_boutons()
            details = contenu if isinstance(contenu, str) else str(contenu)
            msg = details.splitlines()[-1] if details else "Erreur inconnue"
            afficher_erreur(self, "Optimisation inverse", msg, details)
            return
        resultat, evaluation, ecoule = contenu
        self.resultat = resultat
        self.evaluation = evaluation
        self._afficher_resultat(resultat, ecoule)
        self.etat.config(text="Terminé en %.1f s" % ecoule)
        self._maj_boutons()

    def _poids_actuels(self):
        try:
            p = self.app.parametres.get()["poids"]
            return (float(p.get("f1",0)), float(p.get("f2",0)), float(p.get("f3",0)))
        except Exception:
            return (0.0,0.0,0.0)

    def _maj_comparatif(self, w_star=None):
        if not hasattr(self, "arbre_cmp"):
            return
        for item in self.arbre_cmp.get_children():
            self.arbre_cmp.delete(item)
        act = self._poids_actuels()
        self.arbre_cmp.insert("", "end", values=("Poids actuels", "%.2f" % act[0], "%.2f" % act[1], "%.2f" % act[2]))
        if w_star is None:
            self.arbre_cmp.insert("", "end", values=("w* (appris)", "—", "—", "—"))
            self.arbre_cmp.insert("", "end", values=("Delta (w* - actuel)", "—", "—", "—"))
            if hasattr(self, "interpretation"):
                self.interpretation.config(text="")
            return
        w = arrondir_poids(w_star)
        self.arbre_cmp.insert("", "end", values=("w* (appris)", "%.2f" % w[0], "%.2f" % w[1], "%.2f" % w[2]))
        delta = (w[0]-act[0], w[1]-act[1], w[2]-act[2])
        self.arbre_cmp.insert("", "end", values=("Delta (w* - actuel)", "%+.2f" % delta[0], "%+.2f" % delta[1], "%+.2f" % delta[2]))
        if hasattr(self, "interpretation"):
            self.interpretation.config(text=self._interpreter_w(w))

    def _interpreter_w(self, w):
        parts = []
        if w[2] <= 0.001:
            parts.append("f3=0 : l'affectation ne cherche pas à réduire les conflits de parallélisation (preuve souvent plus facile, mais conflits non optimisés).")
        if w[1] >= 0.7:
            parts.append("f2 dominant : priorité forte à l'ouverture minimale de groupes.")
        if w[0] >= 0.4:
            parts.append("f1 élevé : l'équilibre des effectifs compte beaucoup.")
        if not parts:
            parts.append("Pondération mixte : compromis entre équilibre (f1), nombre de groupes (f2) et conflits (f3).")
        return "Interprétation : " + " ".join(parts)

    def _afficher_resultat(self, r, ecoule):
        if r is None:
            self._maj_comparatif(None)
            self._ecrire_resultat("a* est infaisable : aucun poids ne peut l'expliquer.")
            return
        w = r["w_etoile"]
        if w is None:
            self._maj_comparatif(None)
            self._ecrire_resultat("\n".join((
                "Aucune pondération ne rend a* optimale (%d candidats, %d tour(s))."
                % (r["nb_candidats"], r["tours"]),
                "Lecture : a* est battue par une autre affectation pour tout choix",
                "de poids >= 0 testé. L'admin n'est l'optimum d'aucune pondération.",
            )))
            return
        self._maj_comparatif(w)
        w_aff = arrondir_poids(w)
        preuve = (
            "optimalité prouvée" if r["preuve_optimale"]
            else "vérification en temps limité (optimalité non prouvée)"
        )
        retrouve = "Oui" if r["retrouve_a"] else "Non (un meilleur candidat existe)"
        lignes = [
            "w* = (f1=%.4f, f2=%.4f, f3=%.4f)  -> appliqué : (%.2f, %.2f, %.2f)"
            % (w[0], w[1], w[2], *w_aff),
            "a* optimale sous w* : %s - %s" % (retrouve, preuve),
            "Critères actifs : %s | candidats : %d | tours : %d | temps : %.1f s"
            % (", ".join(r["criteres_actifs"]), r["nb_candidats"], r["tours"], ecoule),
            "Ex-aequo : %d | marge minimale : %.6f"
            % (r["nb_ex_aequo"] or 0, r["marge_min"] or 0.0),
            "",
            "Score de a* sous w* : %s | score ré-optimisé : %s"
            % (
                "-" if r["score_etoile_w"] is None else "%.6f" % r["score_etoile_w"],
                "-" if r["score_reprise"] is None else "%.6f" % r["score_reprise"],
            ),
        ]
        self._ecrire_resultat("\n".join(lignes))

    def appliquer(self, et_resoudre=False):
        """Applique les poids appris aux champs de l'onglet Paramètres."""
        if not self.resultat or not self.resultat.get("w_etoile"):
            return
        w = arrondir_poids(self.resultat["w_etoile"])
        self.app.parametres.f1.set(w[0])
        self.app.parametres.f2.set(w[1])
        self.app.parametres.f3.set(w[2])
        self.etat.config(text="Poids appliqués : (%.2f, %.2f, %.2f)" % w)
        if et_resoudre:
            self.app.resoudre()
        else:
            self.app.notebook.select(self.app.parametres)

    def effacer(self):
        self.aff_star = None
        self.resultat = None
        self.evaluation = None
        self.label_solution.config(text="")
        self.label_csv.config(text="")
        self.etat.config(text="")
        self._ecrire_resultat("")
        self._maj_apercu("Aucune affectation de référence sélectionnée.", "")
        self._maj_boutons()
