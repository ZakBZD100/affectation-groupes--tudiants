"""Fenêtre principale de l'application d'affectation de groupes."""
from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
import traceback
from tkinter import messagebox, ttk

from .donnees import DonneesFrame
from .explorateur import ExplorateurFrame
from .lots import ResolutionLotsFrame
from .onglet_inverse import InverseFrame
from .parametres import ParametresFrame
from .resultats import ResultatsFrame
from .solution import resoudre_interface
from .structure import StructureFrame
from .ui_utils import PALETTE, afficher_erreur, charger_config, configurer_style, sauvegarder_config


ETAPES = (
    ("Données", "Données"),
    ("Paramètres", "Paramètres"),
    ("Résoudre", "Résolution lots"),
    ("Résultats", "Résultats"),
)


class Application(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Affectation de groupes — CP-SAT")
        self.geometry("1240x860")
        self.minsize(1060, 740)
        configurer_style(self)
        self.file = queue.Queue()
        self._resolution_en_cours = False
        self._resolution_debut = None
        self.donnees = None  # assigné après construction (callback pendant l'init)

        self._construire_entete()

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        self.donnees = DonneesFrame(self.notebook, on_change=self._changement_donnees)
        self.parametres = ParametresFrame(self.notebook, on_change=self._changement_parametres)
        self.resultats = ResultatsFrame(self.notebook, on_resoudre=self.resoudre)
        self.structure = StructureFrame(self.notebook)
        self.lots = ResolutionLotsFrame(self.notebook, app=self)
        self.explorateur = ExplorateurFrame(self.notebook)
        self.inverse = InverseFrame(self.notebook, app=self)
        self.notebook.add(self.donnees, text="Données")
        self.notebook.add(self.parametres, text="Paramètres")
        self.notebook.add(self.lots, text="Résolution lots")
        self.notebook.add(self.resultats, text="Résultats")
        self.notebook.add(self.structure, text="Structure")
        self.notebook.add(self.explorateur, text="Instances pré-calculées")
        self.notebook.add(self.inverse, text="Optimisation inverse")
        self.notebook.bind("<<NotebookTabChanged>>", self._onglet_change)

        self.etat = ttk.Label(
            self,
            text="Prêt — choisissez des données puis cliquez sur « Résoudre avec CP-SAT ».",
            anchor="w",
            style="Status.TLabel",
        )
        self.etat.pack(fill="x", side="bottom", padx=10, pady=(0, 8))
        self._maj_stepper()
        self._charger_config_ui()
        self._changement_donnees()
        self._bind_raccourcis()
        self.protocol("WM_DELETE_WINDOW", self._fermer)

    def _construire_entete(self):
        entete = ttk.Frame(self, padding=(10, 10, 10, 4))
        entete.pack(fill="x")
        haut = ttk.Frame(entete)
        haut.pack(fill="x")
        ttk.Label(
            haut, text="Affectation de groupes",
            font=("Segoe UI", 14, "bold"),
        ).pack(side="left")
        self.stepper = ttk.Frame(haut)
        self.stepper.pack(side="right")
        self._step_labels = {}
        for i, (nom, _tab) in enumerate(ETAPES):
            lbl = ttk.Label(self.stepper, text="%d. %s" % (i + 1, nom), style="Step.TLabel")
            lbl.pack(side="left", padx=(4, 0))
            self._step_labels[nom] = lbl

        resume = ttk.Frame(entete, style="Card.TFrame", padding=8)
        resume.pack(fill="x", pady=(8, 0))
        self.resume_label = ttk.Label(
            resume,
            text="Instance : —    Profil : —    Timeout : —    Marge : —    Poids : —",
            style="Card.TLabel",
        )
        self.resume_label.pack(side="left", fill="x", expand=True)
        self.hint_label = ttk.Label(resume, text="", style="CardMuted.TLabel")
        self.hint_label.pack(side="right")

    def _maj_stepper(self, onglet=None):
        if not hasattr(self, "notebook"):
            return
        try:
            onglet = onglet or self.notebook.tab(self.notebook.select(), "text")
        except Exception:
            onglet = "Données"
        ordre = [e[0] for e in ETAPES]
        actif = "Résoudre" if onglet in ("Résolution lots", "Structure", "Instances pré-calculées", "Optimisation inverse") else onglet
        if onglet == "Résultats":
            actif = "Résultats"
        actif_idx = ordre.index(actif) if actif in ordre else 0
        resolu = bool(getattr(self.resultats, "solution", None))
        for i, nom in enumerate(ordre):
            style = "Step.TLabel"
            if nom == "Résultats" and resolu and actif != "Résultats":
                style = "StepDone.TLabel"
            elif i == actif_idx:
                style = "StepActive.TLabel"
            elif i < actif_idx:
                style = "StepDone.TLabel"
            self._step_labels[nom].configure(style=style)

    def _maj_resume(self):
        if not hasattr(self, "resume_label"):
            return
        try:
            params = self.parametres.get()
        except Exception:
            params = {"profil": "—", "timeout": "—", "marge": "—", "poids": {}}
        nom, n = "—", "—"
        try:
            inst = self.donnees.get_instance()
            nom, n = inst.nom, inst.n
        except Exception:
            pass
        p = params.get("poids", {})
        poids = "f1=%.2f  f2=%.2f  f3=%.2f" % (
            float(p.get("f1", 0)), float(p.get("f2", 0)), float(p.get("f3", 0))
        )
        self.resume_label.config(
            text="Instance : %s (n=%s)    Profil : %s    Timeout : %ss    Marge : %s    Poids : %s"
            % (nom, n, params.get("profil", "—"), params.get("timeout", "—"),
               params.get("marge", "—"), poids)
        )
        if nom == "—":
            self.hint_label.config(text="Choisissez une instance pour activer la résolution.")
        else:
            self.hint_label.config(text="Prêt à résoudre.")

    def _changement_parametres(self):
        self._maj_resume()

    def _changement_donnees(self):
        if self._resolution_en_cours or self.donnees is None:
            return
        try:
            instance = self.donnees.get_instance()
            self.etat.config(text="Instance prête : %s (%d étudiants)" % (instance.nom, instance.n))
            if hasattr(self, "resultats"):
                self.resultats.set_ready(True)
        except ValueError:
            self.etat.config(text="En attente de données…")
            if hasattr(self, "resultats"):
                self.resultats.set_ready(False, "Choisissez d’abord une instance valide dans l’onglet Données.")
        if hasattr(self, "lots"):
            self.lots.actualiser_unitaire()
        if hasattr(self, "inverse"):
            self.inverse.actualiser()
        self._maj_resume()
        self._maj_stepper()

    def _onglet_change(self, _evenement=None):
        """Rafraîchit la liste plurielle quand on entre dans l'onglet dédié."""
        if hasattr(self, "lots") and self.notebook.select() == str(self.lots):
            self.lots.actualiser()
            self.lots.actualiser_unitaire()
        if hasattr(self, "inverse") and self.notebook.select() == str(self.inverse):
            self.inverse.actualiser()
        try:
            onglet = self.notebook.tab(self.notebook.select(), "text")
        except Exception:
            onglet = None
        self._maj_stepper(onglet)
        self._maj_resume()

    def afficher_solution(self, solution):
        """Met à jour les onglets Résultats et Structure pour une solution."""
        self.resultats.afficher(solution)
        self.structure.afficher(solution)
        self.notebook.select(self.resultats)

    def resoudre(self):
        if self._resolution_en_cours:
            return
        try:
            instance = self.donnees.get_instance()
            params = self.parametres.get()
        except Exception as erreur:
            messagebox.showerror("Données invalides", str(erreur), parent=self)
            return

        self._resolution_en_cours = True
        self._resolution_debut = time.monotonic()
        self._timeout_courant = float(params.get("timeout", 0) or 0)
        self.resultats.set_solve_state(False, timeout=self._timeout_courant)
        self.resultats.effacer()
        self.resultats.set_occupation("Résolution en cours… 0.0 s / %.0f s (0%%)" % self._timeout_courant)
        self.resultats.set_progression(0.0, self._timeout_courant)
        self.etat.config(
            text="Résolution de %s (0.0/%.0f s, 0%%)…" % (instance.nom, self._timeout_courant)
        )
        self.update_idletasks()
        fil = threading.Thread(
            target=self._travail, args=(instance, params), daemon=True
        )
        fil.start()
        self.after(120, self._verifier_file)
        self.after(200, self._maj_temps)

    def _travail(self, instance, params):
        """Exécuté dans un thread : ne touche jamais aux widgets Tkinter."""
        try:
            self.file.put(("ok", resoudre_interface(instance, params)))
        except Exception:
            self.file.put(("erreur", traceback.format_exc()))

    def _maj_temps(self):
        if not self._resolution_en_cours or self._resolution_debut is None:
            return
        ecoule = time.monotonic() - self._resolution_debut
        timeout = float(getattr(self, "_timeout_courant", 0) or 0)
        pct = 0.0 if timeout <= 0 else min(100.0, 100.0 * ecoule / timeout)
        self.resultats.set_progression(ecoule, timeout)
        self.resultats.set_occupation(
            "Résolution en cours… %.1f s / %.0f s (%.0f%%)"
            % (ecoule, timeout, pct)
        )
        self.etat.config(text="Résolution en cours… %.1f/%.0f s (%.0f%%)" % (ecoule, timeout, pct))
        self.after(200, self._maj_temps)

    def _verifier_file(self):
        try:
            genre, contenu = self.file.get_nowait()
        except queue.Empty:
            self.after(120, self._verifier_file)
            return

        ecoule = 0.0
        if self._resolution_debut is not None:
            ecoule = time.monotonic() - self._resolution_debut
        self._resolution_en_cours = False
        timeout = float(getattr(self, "_timeout_courant", 0) or 0)
        self.resultats.set_progression(min(ecoule, timeout) if timeout > 0 else ecoule, timeout or ecoule or 1)
        self.resultats.set_solve_state(True)
        if genre == "erreur":
            self.etat.config(text="Erreur pendant la résolution (%.1f s)." % ecoule)
            details = contenu if isinstance(contenu, str) else str(contenu)
            msg = details.splitlines()[-1] if details else "Erreur inconnue"
            afficher_erreur(self, "Résolution", msg, details)
            return
        self.resultats.afficher(contenu)
        self.structure.afficher(contenu)
        self.notebook.select(self.resultats)
        self.etat.config(
            text="Terminé en %.1f s : %s — %s"
            % (ecoule, contenu["instance"].nom, contenu["ind"].get("statut", "?"))
        )


    def _bind_raccourcis(self):
        self.bind_all("<Control-r>", lambda e: self.resoudre())
        self.bind_all("<Control-R>", lambda e: self.resoudre())
        self.bind_all("<Control-e>", lambda e: self.resultats.exporter_csv())
        self.bind_all("<Control-E>", lambda e: self.resultats.exporter_csv())
        self.bind_all("<Control-l>", lambda e: (self.notebook.select(self.inverse), self.inverse.demander()))
        self.bind_all("<Control-L>", lambda e: (self.notebook.select(self.inverse), self.inverse.demander()))

    def _charger_config_ui(self):
        cfg = charger_config()
        try:
            p = cfg.get("parametres", {})
            if "f1" in p: self.parametres.f1.set(float(p["f1"]))
            if "f2" in p: self.parametres.f2.set(float(p["f2"]))
            if "f3" in p: self.parametres.f3.set(float(p["f3"]))
            if "profil" in p: self.parametres.profil.set(p["profil"])
            if "timeout" in p: self.parametres.timeout.set(float(p["timeout"]))
            if "marge" in p: self.parametres.marge.set(int(p["marge"]))
            if "budget_inverse" in p and hasattr(self, "inverse"):
                self.inverse.budget.set(float(p["budget_inverse"]))
        except Exception:
            pass

    def _sauvegarder_config_ui(self):
        try:
            params = self.parametres.get()
        except Exception:
            params = {}
        cfg = {
            "parametres": {
                "f1": float(params.get("poids", {}).get("f1", 0.25)),
                "f2": float(params.get("poids", {}).get("f2", 0.60)),
                "f3": float(params.get("poids", {}).get("f3", 0.15)),
                "profil": params.get("profil"),
                "timeout": params.get("timeout"),
                "marge": params.get("marge"),
                "budget_inverse": float(self.inverse.budget.get()) if hasattr(self, "inverse") else 60.0,
            }
        }
        sauvegarder_config(cfg)

    def _fermer(self):
        self._sauvegarder_config_ui()
        self.destroy()


def main():
    application = Application()
    application.mainloop()


if __name__ == "__main__":
    main()
