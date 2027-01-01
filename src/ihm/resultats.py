"""Onglet « Résultats » : métriques, affectations, groupes et exports."""
from __future__ import annotations

import json
import traceback
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .chemins import SRC  # noqa: F401  (configure sys.path)
from .ui_utils import AIDE_TEXTES, PALETTE, installer_tooltip
from export_csv import (
    COLONNES_ETUDIANTS,
    COLONNES_INSTANCES,
    COLONNES_RESULTATS,
    _ecrire_csv,
    _ligne_instance,
    _lignes_etudiants,
    _lignes_resultats,
)

METRIQUES = (
    ("statut", "Statut"),
    ("temps_s", "Temps (s)"),
    ("gap", "Gap"),
    ("objectif", "Objectif"),
    ("best_bound", "Borne"),
    ("k", "Groupes ouverts"),
    ("f1", "f1"),
    ("f1_norm", "f1 normé"),
    ("f2", "f2"),
    ("f2_norm", "f2 normé"),
    ("f3", "f3"),
    ("f3_norm", "f3 normé"),
    ("score", "Score solveur"),
    ("score_evaluateur", "Score évaluateur"),
    ("score_greedy", "Score greedy"),
    ("k_greedy", "Groupes greedy"),
    ("taux_occupation", "Occupation"),
    ("delta_score_greedy", "Delta éval. vs greedy"),
)


def exporter_solutions(solutions, dossier):
    """Écrit les trois CSV du projet pour *toutes* les solutions résolues."""
    solutions = [s for s in solutions if s.get("aff")]
    if not solutions:
        raise ValueError("aucune solution résolue à exporter")
    os.makedirs(dossier, exist_ok=True)
    chemins = {
        "instances": os.path.join(dossier, "instances.csv"),
        "etudiants": os.path.join(dossier, "etudiants.csv"),
        "resultats": os.path.join(dossier, "resultats_etudiants.csv"),
    }
    lignes_instances = [_ligne_instance(s["instance"].resume(), s) for s in solutions]
    lignes_etudiants = []
    lignes_resultats = []
    for solution in solutions:
        instance = solution["instance"]
        lignes_etudiants.extend(_lignes_etudiants(instance, solution))
        lignes_resultats.extend(_lignes_resultats(instance, solution))
    _ecrire_csv(chemins["instances"], COLONNES_INSTANCES, lignes_instances)
    _ecrire_csv(chemins["etudiants"], COLONNES_ETUDIANTS, lignes_etudiants)
    _ecrire_csv(chemins["resultats"], COLONNES_RESULTATS, lignes_resultats)
    return chemins


def exporter_solution(instance, solution, dossier):
    """Écrit les trois CSV du projet pour la solution *affichée* (pas un re-solve)."""
    return exporter_solutions([solution], dossier)


class ResultatsFrame(ttk.LabelFrame):
    def __init__(self, parent, on_resoudre=None):
        super().__init__(parent, text=" 3. Résultats ", padding=8)
        self.on_resoudre = on_resoudre
        self.solution = None
        self.labels = {}
        self._aff_rows = []
        self._grp_rows = []
        self._toast_after = None
        self.bouton_resoudre = None
        self._construire()

    def _construire(self):
        barre = ttk.Frame(self)
        barre.pack(fill="x", pady=(0, 8))
        self.bouton_resoudre = ttk.Button(
            barre, text="Résoudre avec CP-SAT", command=self._demander_resolution,
            style="Primary.TButton",
        )
        self.bouton_resoudre.pack(side="left")
        export_menu = tk.Menubutton(barre, text="Exporter…", relief="raised")
        menu = tk.Menu(export_menu, tearoff=False)
        menu.add_command(label="Exporter les 3 CSV…", command=self.exporter_csv)
        menu.add_command(label="Exporter le rapport JSON…", command=self.exporter_json)
        export_menu["menu"] = menu
        export_menu.pack(side="left", padx=(8, 0))
        ttk.Button(barre, text="Aide ?", command=self._aide).pack(side="right")
        self.progression = ttk.Progressbar(barre, orient="horizontal", length=190, mode="determinate", maximum=100)
        self.progression.pack(side="left", padx=(12, 0))
        self.etat = ttk.Label(barre, text="Prêt.")
        self.etat.pack(side="left", padx=(10, 0))
        self.raison = ttk.Label(self, text="", foreground="#8a5a00")
        self.raison.pack(anchor="w", pady=(0, 4))
        self.toast = ttk.Label(self, text="", foreground=PALETTE["ok_fg"])
        self.toast.pack(anchor="w", pady=(0, 2))

        kpis = ttk.Frame(self)
        kpis.pack(fill="x", pady=(0, 6))
        self.kpi = {}
        for cle, libelle in (("statut","Statut"), ("score","Score éval."), ("k","Groupes (k)"), ("f3","Conflits f3"), ("gap","Gap / Preuve")):
            card = tk.Frame(kpis, bg=PALETTE["card"], highlightthickness=1, highlightbackground="#d7dde7", padx=10, pady=6)
            card.pack(side="left", fill="x", expand=True, padx=(0, 6))
            tk.Label(card, text=libelle, bg=PALETTE["card"], fg=PALETTE["muted"], font=("Segoe UI", 8)).pack(anchor="w")
            v = tk.Label(card, text="—", bg=PALETTE["card"], fg=PALETTE["text"], font=("Segoe UI", 13, "bold"))
            v.pack(anchor="w")
            self.kpi[cle] = (card, v)

        self.banniere = tk.Label(
            self, text="Aucune résolution lancée.", anchor="w", justify="left",
            padx=10, pady=8, relief="solid", borderwidth=1,
            bg="#f2f2f2", fg="#333333", font=("TkDefaultFont", 10, "bold"),
        )
        self.banniere.pack(fill="x", pady=(0, 8))
        note = ttk.Label(
            self,
            text=("f2 normé = (k − f2_min) / (f2_max − f2_min) : f2_norm = 1.0 peut signifier que le k minimal faisable est atteint. "
                  "Objectif/borne/gap sont calculés sur l'objectif réduit (constante du nombre minimal de groupes retirée)."),
            foreground="#555555", wraplength=980, justify="left",
        )
        note.pack(fill="x", pady=(0, 6))
        installer_tooltip(note, AIDE_TEXTES["gap"] + " " + AIDE_TEXTES["preuve"])

        corps = ttk.Frame(self)
        corps.pack(fill="both", expand=True)
        gauche = ttk.Frame(corps)
        gauche.pack(side="left", fill="y", padx=(0, 8))
        ttk.Label(gauche, text="Indicateurs", font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        grille = ttk.Frame(gauche)
        grille.pack(fill="x", pady=(4, 8))
        for ligne, (cle, libelle) in enumerate(METRIQUES):
            ttk.Label(grille, text=libelle).grid(row=ligne, column=0, sticky="w", padx=(0, 10), pady=1)
            valeur = ttk.Label(grille, text="—", font=("TkDefaultFont", 9, "bold"))
            valeur.grid(row=ligne, column=1, sticky="w", pady=1)
            self.labels[cle] = valeur

        ttk.Label(gauche, text="Comparaison Greedy / CP-SAT").pack(anchor="w", pady=(8, 2))
        comp = ttk.Frame(gauche)
        comp.pack(fill="x")
        self.arbre_cmp = ttk.Treeview(comp, columns=("methode","score","k","f1","f3","delta"), show="headings", height=4)
        for col, titre, w in (("methode","Méthode",90),("score","Score éval.",90),("k","k",40),("f1","f1",58),("f3","f3",46),("delta","Delta",86)):
            self.arbre_cmp.heading(col, text=titre)
            self.arbre_cmp.column(col, width=w, anchor="w")
        self.arbre_cmp.tag_configure("mieux", foreground=PALETTE["ok_fg"])
        self.arbre_cmp.tag_configure("moins", foreground=PALETTE["warn_fg"])
        self.arbre_cmp.pack(fill="x")
        self.texte_comparaison = tk.Text(gauche, width=52, height=6, wrap="word")
        self.texte_comparaison.pack(fill="x", pady=(4, 0))
        self.texte_comparaison.insert("1.0", "Lancez une résolution pour voir la comparaison.")
        self.texte_comparaison.config(state="disabled")

        droite = ttk.Notebook(corps)
        droite.pack(side="left", fill="both", expand=True)

        aff_frame = ttk.Frame(droite)
        filtre_aff = ttk.Frame(aff_frame)
        filtre_aff.pack(fill="x", pady=(0, 4))
        ttk.Label(filtre_aff, text="Filtre (id / groupe / statut) :").pack(side="left")
        self.filtre_aff = tk.StringVar()
        ttk.Entry(filtre_aff, textvariable=self.filtre_aff, width=24).pack(side="left", padx=(6, 0))
        self.filtre_aff.trace_add("write", lambda *_: self._rafraichir_aff())
        self.arbre_aff = self._arbre(aff_frame,
            ("id","lv2","statut","groupe_lv2","groupe_lv1","groupe_tp","groupe_td"),
            {"id":48,"lv2":80,"statut":100,"groupe_lv2":110,"groupe_lv1":80,"groupe_tp":80,"groupe_td":80})

        grp_frame = ttk.Frame(droite)
        filtre_grp = ttk.Frame(grp_frame)
        filtre_grp.pack(fill="x", pady=(0, 4))
        ttk.Label(filtre_grp, text="Filtre (nom / type) :").pack(side="left")
        self.filtre_grp = tk.StringVar()
        ttk.Entry(filtre_grp, textvariable=self.filtre_grp, width=24).pack(side="left", padx=(6, 0))
        self.filtre_grp.trace_add("write", lambda *_: self._rafraichir_groupes())
        self.arbre_groupes = self._arbre(grp_frame,
            ("nom","type","capacite","effectif","taux_occupation","parent"),
            {"nom":140,"type":60,"capacite":70,"effectif":70,"taux_occupation":120,"parent":80})
        self.arbre_groupes.tag_configure("ok", foreground=PALETTE["ok_fg"])
        self.arbre_groupes.tag_configure("mid", foreground=PALETTE["warn_fg"])
        self.arbre_groupes.tag_configure("low", foreground=PALETTE["err_fg"])

        droite.add(aff_frame, text="Affectations")
        droite.add(grp_frame, text="Groupes")

    def _arbre(self, parent, colonnes, largeurs):
        conteneur = ttk.Frame(parent)
        conteneur.pack(fill="both", expand=True)
        arbre = ttk.Treeview(conteneur, columns=colonnes, show="headings")
        for colonne in colonnes:
            arbre.heading(colonne, text=colonne, command=lambda c=colonne, a=arbre: self._trier(a, c, False))
            arbre.column(colonne, width=largeurs.get(colonne, 90), anchor="w")
        y = ttk.Scrollbar(conteneur, orient="vertical", command=arbre.yview)
        x = ttk.Scrollbar(conteneur, orient="horizontal", command=arbre.xview)
        arbre.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        arbre.grid(row=0, column=0, sticky="nsew")
        y.grid(row=0, column=1, sticky="ns")
        x.grid(row=1, column=0, sticky="ew")
        conteneur.rowconfigure(0, weight=1)
        conteneur.columnconfigure(0, weight=1)
        arbre._sort_rev = False
        return arbre

    def _trier(self, arbre, col, reverse):
        lignes = [(arbre.set(k, col), k) for k in arbre.get_children("")]
        def cle(v):
            s = str(v[0]).replace("%", "").replace("+", "").strip()
            try:
                return (0, float(s))
            except Exception:
                return (1, s.lower())
        lignes.sort(key=cle, reverse=reverse)
        for i, (_, k) in enumerate(lignes):
            arbre.move(k, "", i)
        arbre.heading(col, command=lambda: self._trier(arbre, col, not reverse))

    def _demander_resolution(self):
        if self.on_resoudre:
            self.on_resoudre()

    def set_occupation(self, texte):
        self.etat.config(text=texte)

    def set_solve_state(self, actif, raison="", timeout=None):
        """Compat: True = prêt, False = occupé (résolution en cours)."""
        self._occupe = not actif
        self._pret = actif
        self._raison = "" if actif else raison
        if timeout is not None:
            self._timeout = float(timeout)
        if actif and hasattr(self, "progression"):
            try:
                self.progression["value"] = 100
            except Exception:
                pass
        self._maj_bouton_resoudre()

    def set_ready(self, pret, raison=""):
        self._pret = bool(pret)
        self._raison = "" if pret else raison
        self._maj_bouton_resoudre()

    def _maj_bouton_resoudre(self):
        occupe = getattr(self, "_occupe", False)
        pret = getattr(self, "_pret", True)
        actif = pret and not occupe
        self.bouton_resoudre.config(state="normal" if actif else "disabled")
        if hasattr(self, "raison"):
            self.raison.config(text="" if (actif or occupe) else getattr(self, "_raison", ""))
        if hasattr(self, "progression"):
            try:
                if occupe:
                    self.progression.stop()
                    self.progression.configure(mode="determinate", maximum=100, value=0)
                else:
                    self.progression.stop()
            except Exception:
                pass

    def set_progression(self, ecoule, timeout):
        if not hasattr(self, "progression"):
            return
        try:
            timeout = float(timeout)
        except Exception:
            timeout = 0.0
        pct = 0.0 if timeout <= 0 else max(0.0, min(100.0, 100.0 * float(ecoule) / timeout))
        try:
            self.progression.configure(mode="determinate", maximum=100)
            self.progression["value"] = pct
        except Exception:
            pass

    def _toast_msg(self, texte, erreur=False):
        if not hasattr(self, "toast"):
            return
        self.toast.config(text=texte, foreground=PALETTE["err_fg"] if erreur else PALETTE["ok_fg"])
        if self._toast_after:
            try:
                self.after_cancel(self._toast_after)
            except Exception:
                pass
        self._toast_after = self.after(5000, lambda: self.toast.config(text=""))

    def effacer(self):
        self.solution = None
        self._aff_rows = []
        self._grp_rows = []
        for valeur in self.labels.values():
            valeur.config(text="—")
        for arbre in (self.arbre_aff, self.arbre_groupes, getattr(self, "arbre_cmp", None)):
            if arbre is None:
                continue
            for item in arbre.get_children():
                arbre.delete(item)
        self.texte_comparaison.config(state="normal")
        self.texte_comparaison.delete("1.0", "end")
        self.texte_comparaison.insert("1.0", "Lancez une résolution pour voir la comparaison.")
        self.texte_comparaison.config(state="disabled")
        self.etat.config(text="Prêt.")
        self.banniere.config(text="Aucune résolution lancée.", bg="#f2f2f2", fg="#333333")
        self._maj_kpis(None)

    def _maj_kpis(self, ind):
        if not hasattr(self, "kpi"):
            return
        def setv(cle, valeur, bg=PALETTE["card"], fg=PALETTE["text"]):
            card, lbl = self.kpi[cle]
            card.configure(bg=bg, highlightbackground=bg)
            for w in card.winfo_children():
                w.configure(bg=bg)
            card.winfo_children()[0].configure(fg=PALETTE["muted"])
            lbl.configure(text=str(valeur), fg=fg)
        if not ind:
            for cle in self.kpi:
                setv(cle, "—")
            return
        statut = str(ind.get("statut", "?"))
        if statut == "OPTIMAL":
            setv("statut", "OPTIMAL", PALETTE["ok_bg"], PALETTE["ok_fg"])
        elif statut == "FEASIBLE":
            setv("statut", "FEASIBLE", PALETTE["warn_bg"], PALETTE["warn_fg"])
        else:
            setv("statut", statut, PALETTE["err_bg"], PALETTE["err_fg"])
        score = ind.get("score_evaluateur", ind.get("score", 0))
        setv("score", "%.4f" % score if isinstance(score, (int, float)) else score)
        setv("k", ind.get("k", "—"))
        setv("f3", ind.get("f3", "—"))
        gap = ind.get("gap")
        if statut == "OPTIMAL" or gap == 0:
            setv("gap", "Preuve OK (0)", PALETTE["ok_bg"], PALETTE["ok_fg"])
        elif isinstance(gap, (int, float)):
            setv("gap", "%.4g" % gap, PALETTE["warn_bg"], PALETTE["warn_fg"])
        else:
            setv("gap", "—")

    def afficher(self, solution):
        self.solution = solution
        self._toast_msg("Résolution terminée : %s" % solution["ind"].get("statut", "?"))
        ind = dict(solution["ind"])
        evaluation = solution.get("evaluation")
        if evaluation is not None and evaluation.score is not None:
            ind["score_evaluateur"] = round(evaluation.score, 6)
        greedy = ind.get("greedy", {})
        if greedy.get("faisable"):
            ind["score_greedy"] = round(greedy.get("score", 0), 6)
            ind["k_greedy"] = greedy.get("k")
        if "delta_score_greedy" in ind and isinstance(ind["delta_score_greedy"], (int, float)):
            ind["delta_score_greedy"] = "%+.6f" % ind["delta_score_greedy"]
        for cle, _ in METRIQUES:
            valeur = ind.get(cle, "—")
            if isinstance(valeur, float):
                valeur = round(valeur, 6)
            self.labels[cle].config(text=str(valeur))
        self._maj_kpis(ind)
        self._maj_banniere(solution["ind"])

        self._aff_rows = []
        for e in solution["instance"].etudiants:
            groupes = solution["aff"].get(e.id, {})
            self._aff_rows.append((e.id, e.lv2, e.statut, groupes.get("LV2", ""), groupes.get("LV1", ""), groupes.get("TP", ""), groupes.get("TD", "")))
        self._rafraichir_aff()

        parents = {g.nom: g.parent for g in solution["groupes"]}
        effectifs = solution["eff"]
        self._grp_rows = []
        for g in solution["groupes"]:
            effet = effectifs.get(g.nom, 0)
            taux = 100.0 * effet / g.capacite if g.capacite else 0.0
            self._grp_rows.append((g.nom, g.type, g.capacite, effet, "%.0f%%" % taux, parents.get(g.nom) or "", taux))
        self._rafraichir_groupes()

        for item in self.arbre_cmp.get_children():
            self.arbre_cmp.delete(item)
        def fmt(v):
            return "%.6f" % v if isinstance(v, (int, float)) else str(v)
        delta_txt = ind.get("delta_score_greedy")
        if greedy.get("faisable"):
            self.arbre_cmp.insert("", "end", values=("Greedy", fmt(greedy.get("score", 0)), greedy.get("k"), "%.3f" % greedy.get("f1", 0), greedy.get("f3"), ""))
        else:
            self.arbre_cmp.insert("", "end", values=("Greedy", "non faisable", "—", "—", "—", ""))
        tag = ""
        dv = solution["ind"].get("delta_score_greedy")
        if isinstance(dv, (int, float)):
            tag = "mieux" if dv > 0 else ("moins" if dv < 0 else "")
        if evaluation is not None and evaluation.faisable:
            self.arbre_cmp.insert("", "end", values=("CP-SAT", fmt(evaluation.score), evaluation.detail.get("k"), "%.3f" % evaluation.criteres.get("f1", 0), evaluation.criteres.get("f3"), delta_txt or "—"), tags=(tag,) if tag else ())
        else:
            self.arbre_cmp.insert("", "end", values=("CP-SAT", "non faisable", "—", "—", "—", delta_txt or "—"))

        lignes = []
        lignes.append("Score solveur CP-SAT : %.6f (poids de l'interface)" % solution["ind"].get("score", 0))
        gap = solution["ind"].get("gap")
        if gap is not None:
            if solution["ind"].get("statut") == "OPTIMAL":
                lignes.append("Optimalité prouvée (gap=0).")
            else:
                lignes.append("Gap : %.6f (0 = optimalité prouvée ; > 0 = preuve interrompue par le timeout)." % gap)
        if solution["ind"].get("delta_score_greedy") is not None:
            lignes.append("Delta évaluateur (CP-SAT - Greedy) : %s" % ind["delta_score_greedy"])
            lignes.append("Delta k : %s" % solution["ind"].get("delta_k_greedy"))
        kb = solution["ind"].get("k_par_bloc")
        if kb:
            lignes.append("")
            lignes.append("Groupes ouverts par bloc : " + "  ".join("%s=%d" % (k, v) for k, v in kb.items()))
        self.texte_comparaison.config(state="normal")
        self.texte_comparaison.delete("1.0", "end")
        self.texte_comparaison.insert("1.0", "\n".join(lignes))
        self.texte_comparaison.config(state="disabled")
        self.set_occupation("Résolution terminée : %s" % solution["ind"].get("statut", "?"))

    def _rafraichir_aff(self):
        if not hasattr(self, "arbre_aff"):
            return
        filtre = (self.filtre_aff.get() if hasattr(self, "filtre_aff") else "").strip().lower()
        for item in self.arbre_aff.get_children():
            self.arbre_aff.delete(item)
        for row in getattr(self, "_aff_rows", []):
            texte = " ".join(str(x).lower() for x in row)
            if filtre and filtre not in texte:
                continue
            self.arbre_aff.insert("", "end", values=row)

    def _rafraichir_groupes(self):
        if not hasattr(self, "arbre_groupes"):
            return
        filtre = (self.filtre_grp.get() if hasattr(self, "filtre_grp") else "").strip().lower()
        for item in self.arbre_groupes.get_children():
            self.arbre_groupes.delete(item)
        for row in getattr(self, "_grp_rows", []):
            nom, type_, cap, effet, taux_txt, parent, taux = row
            if filtre and filtre not in ("%s %s" % (nom, type_)).lower():
                continue
            marque = ("■ " if taux >= 85 else ("▤ " if taux >= 60 else "□ ")) + taux_txt
            tag = "ok" if taux >= 85 else ("mid" if taux >= 60 else "low")
            self.arbre_groupes.insert("", "end", values=(nom, type_, cap, effet, marque, parent), tags=(tag,))

    def _maj_banniere(self, ind):
        statut = str(ind.get("statut", "?"))
        gap = ind.get("gap")
        objectif = ind.get("objectif")
        borne = ind.get("best_bound")
        if statut == "OPTIMAL":
            texte = "OPTIMAL — optimalité prouvée (gap = 0)."
            bg, fg = "#d7f2d7", "#145214"
        elif statut in ("FEASIBLE",):
            pct = ("%.4f %%" % (100 * gap)) if isinstance(gap, (int, float)) else "?"
            qualite = "solution quasi optimale" if isinstance(gap, (int, float)) and gap <= 0.01 else "solution faisable (preuve incomplète)"
            texte = "FEASIBLE — %s. Gap = %s (objectif %s / borne %s)." % (qualite, pct, objectif, borne)
            bg, fg = ("#e8f4d8", "#35520f") if isinstance(gap, (int, float)) and gap <= 0.01 else ("#fff1cc", "#6a4b00")
        elif statut in ("ERREUR", "INFEASIBLE", "MODEL_INVALID"):
            texte = "%s — aucune solution exploitable." % statut
            bg, fg = "#f8d7da", "#721c24"
        else:
            texte = "Statut : %s" % statut
            bg, fg = "#f2f2f2", "#333333"
        self.banniere.config(text=texte, bg=bg, fg=fg)

    def _verifier_solution(self):
        if self.solution is None:
            messagebox.showinfo("Export", "Résolvez d'abord une instance.", parent=self)
            return None
        return self.solution

    def exporter_csv(self):
        solution = self._verifier_solution()
        if solution is None:
            return
        dossier = filedialog.askdirectory(parent=self, title="Dossier de destination des CSV")
        if not dossier:
            return
        try:
            chemins = exporter_solution(solution["instance"], solution, dossier)
        except Exception as erreur:
            from .ui_utils import afficher_erreur
            afficher_erreur(self, "Export CSV", str(erreur), traceback.format_exc())
            return
        self._toast_msg("3 CSV exportés dans %s" % os.path.basename(dossier))

    def exporter_json(self):
        solution = self._verifier_solution()
        if solution is None:
            return
        chemin = filedialog.asksaveasfilename(parent=self, title="Rapport JSON", defaultextension=".json", filetypes=(("JSON", "*.json"), ("Tous", "*.*")))
        if not chemin:
            return
        rapport = {"instance": solution["instance"].nom, "indicateurs": solution["ind"], "affectations": solution["aff"]}
        try:
            with open(chemin, "w", encoding="utf-8") as fichier:
                json.dump(rapport, fichier, indent=2, ensure_ascii=False, default=str)
        except Exception as erreur:
            from .ui_utils import afficher_erreur
            afficher_erreur(self, "Export JSON", str(erreur), traceback.format_exc())
            return
        self._toast_msg("Rapport JSON exporté : %s" % os.path.basename(chemin))

    def _aide(self):
        texte = (
            "f1 — équilibre : mesure le déséquilibre des effectifs entre groupes (plus bas = mieux).\n"
            "f2 — groupes : nombre de groupes ouverts (prioritaire, plus bas = mieux).\n"
            "f3 — conflits : paires de groupes qui se chevauchent (plus bas = mieux).\n\n"
            "Score = combinaison pondérée des critères normalisés (poids f1/f2/f3). La somme des poids doit être > 0.\n\n"
            "Gap = écart relatif entre l'objectif trouvé et la borne théorique.\n"
            "  • gap = 0  → OPTIMAL : optimalité prouvée.\n"
            "  • gap > 0  → FEASIBLE : solution valide, mais la preuve d'optimalité est incomplète (timeout / marge).\n\n"
            "Pour favoriser une preuve OPTIMAL : marge = 0 et timeout suffisant."
        )
        win = tk.Toplevel(self)
        win.title("Aide — Résultats")
        win.transient(self.winfo_toplevel())
        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Comprendre les indicateurs", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))
        tk.Message(frm, text=texte, width=560, justify="left").pack(fill="both", expand=True)
        ttk.Button(frm, text="Fermer", command=win.destroy).pack(anchor="e", pady=(10, 0))
