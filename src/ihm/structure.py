"""Onglet « Structure » : comment les LV2 se répartissent dans les TD et TP.

Deux vues complémentaires, mises à jour après chaque résolution :

* un **tableau croisé** groupe × langue (effectif total et ventilation) ;
* un **schéma** de la hiérarchie TD → TP, chaque boîte affichant la
  composition par langue sous forme de barre empilée.

Les groupes LV2 sont indépendants des TD/TP : un étudiant a une LV2, un TD et
un TP, mais un TD n'est pas « le TD d'une langue ». Ce schéma rend ce
mélange visible au lieu de le laisser implicite.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .chemins import SRC  # noqa: F401  (configure sys.path)
from .donnees import LANGUES

COULEURS = {
    "Allemand": "#4C72B0",
    "Espagnol": "#DD8452",
    "Autre": "#55A868",
}
ORDRE_TYPES = {"LV2": 0, "LV1": 1, "TD": 2, "TP": 3}


def composition(solution):
    """Ventile chaque groupe par langue : {nom: {"total", "langues"}}."""
    aff = (solution or {}).get("aff") or {}
    instance = (solution or {}).get("instance")
    if instance is None:
        return {}
    etudiants = {e.id: e for e in instance.etudiants}
    comp = {
        g.nom: {"total": 0, "langues": {}}
        for g in (solution or {}).get("groupes", [])
    }
    for eid, groupes in aff.items():
        etudiant = etudiants.get(eid)
        if etudiant is None:
            continue
        for nom in groupes.values():
            if nom not in comp:
                continue
            comp[nom]["total"] += 1
            langues = comp[nom]["langues"]
            langues[etudiant.lv2] = langues.get(etudiant.lv2, 0) + 1
    return comp


class StructureFrame(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=8)
        self.solution = None
        self._construire()
        self.afficher(None)

    def _construire(self):
        ttk.Label(
            self,
            text=(
                "Les groupes LV2 sont indépendants des TD/TP : un étudiant a une "
                "LV2, un TD et un TP. Le tableau et le schéma montrent comment "
                "les langues se répartissent dans chaque TD et chaque TP."
            ),
            wraplength=980,
            justify="left",
        ).pack(anchor="w", pady=(0, 8))

        table = ttk.LabelFrame(self, text="Composition des groupes par langue", padding=6)
        table.pack(fill="both", expand=True)
        colonnes = ("groupe", "type", "parent", "total") + LANGUES
        self.arbre = ttk.Treeview(table, columns=colonnes, show="headings", height=7)
        largeurs = {
            "groupe": 190,
            "type": 60,
            "parent": 90,
            "total": 60,
            "Allemand": 90,
            "Espagnol": 90,
            "Autre": 90,
        }
        for colonne in colonnes:
            self.arbre.heading(colonne, text=colonne)
            self.arbre.column(colonne, width=largeurs.get(colonne, 90), anchor="w")
        barre = ttk.Scrollbar(table, orient="vertical", command=self.arbre.yview)
        self.arbre.configure(yscrollcommand=barre.set)
        self.arbre.pack(side="left", fill="both", expand=True)
        barre.pack(side="right", fill="y")

        schema = ttk.LabelFrame(self, text="Schéma TD → TP", padding=6)
        schema.pack(fill="both", expand=True, pady=(8, 0))
        zone = ttk.Frame(schema)
        zone.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(zone, background="white", highlightthickness=0)
        barre_y = ttk.Scrollbar(zone, orient="vertical", command=self.canvas.yview)
        barre_x = ttk.Scrollbar(schema, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=barre_y.set, xscrollcommand=barre_x.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        barre_y.pack(side="right", fill="y")
        barre_x.pack(fill="x")

        legende = ttk.Frame(schema)
        legende.pack(fill="x", pady=(4, 0))
        for langue in LANGUES:
            tk.Label(
                legende,
                text="  %s  " % langue,
                background=COULEURS[langue],
                foreground="white",
                font=("TkDefaultFont", 8, "bold"),
            ).pack(side="left", padx=(0, 6))

    def afficher(self, solution):
        self.solution = solution
        self.arbre.delete(*self.arbre.get_children())
        self.canvas.delete("all")
        if not solution or not solution.get("aff"):
            self.canvas.create_text(
                16,
                16,
                anchor="nw",
                text="Résolvez une instance pour voir la répartition des langues.",
                fill="#666666",
            )
            self.canvas.configure(scrollregion=(0, 0, 600, 60))
            return

        comp = composition(solution)
        groupes = [g for g in solution.get("groupes", []) if comp.get(g.nom, {}).get("total")]
        groupes.sort(key=lambda g: (ORDRE_TYPES.get(g.type, 9), g.nom))
        for g in groupes:
            donnees = comp[g.nom]
            langues = donnees["langues"]
            self.arbre.insert(
                "",
                "end",
                values=(
                    g.nom,
                    g.type,
                    g.parent or "",
                    donnees["total"],
                )
                + tuple(langues.get(langue, 0) for langue in LANGUES),
            )

        self._dessiner(groupes, comp)

    def _dessiner(self, groupes, comp):
        td = [g for g in groupes if g.type == "TD"]
        tp = [g for g in groupes if g.type == "TP"]
        par_parent = {}
        for g in tp:
            par_parent.setdefault(g.parent, []).append(g)

        x_td, largeur_td = 24, 340
        x_tp, largeur_tp = 470, 340
        pas = 96
        y = 20
        for groupe in td:
            enfants = par_parent.get(groupe.nom, [])
            hauteur_bloc = max(92, pas * max(1, len(enfants)))
            y_td = y
            bas = self._boite(
                x_td, y_td, largeur_td, comp[groupe.nom], groupe.nom + "  (TD)"
            )
            # Chaque TP enfant part du milieu droit du TD.
            depart = (x_td + largeur_td, (y_td + bas) // 2)
            for index, enfant in enumerate(enfants):
                y_tp = y_td + index * pas
                bas_tp = self._boite(
                    x_tp,
                    y_tp,
                    largeur_tp,
                    comp[enfant.nom],
                    enfant.nom + "  (TP)",
                )
                arrivee = (x_tp, (y_tp + bas_tp) // 2)
                self.canvas.create_line(
                    depart[0],
                    depart[1],
                    arrivee[0] - 12,
                    arrivee[1],
                    arrow="last",
                    fill="#888888",
                    width=1,
                )
            y += hauteur_bloc + 20

        # TP dont le parent n'est pas un TD ouvert : on les montre à part.
        orphelins = [g for g in tp if not g.parent or g.parent not in {t.nom for t in td}]
        if orphelins:
            self.canvas.create_text(
                x_td, y, anchor="nw", text="TP sans TD parent ouvert :", fill="#B00020"
            )
            y += 20
            for index, enfant in enumerate(orphelins):
                self._boite(
                    x_tp,
                    y + index * pas,
                    largeur_tp,
                    comp[enfant.nom],
                    enfant.nom + "  (TP)",
                )
            y += pas * len(orphelins)

        if not td and not tp:
            self.canvas.create_text(
                x_td, y, anchor="nw", text="Aucun TD/TP ouvert.", fill="#666666"
            )
            y += 30

        self.canvas.configure(scrollregion=(0, 0, x_tp + largeur_tp + 40, y + 24))

    def _boite(self, x, y, largeur, donnees, titre):
        """Dessine une boîte (titre, barre de langues, détail). Retourne le bas."""
        hauteur = 76
        self.canvas.create_rectangle(
            x, y, x + largeur, y + hauteur, outline="#444444", fill="#FAFAFA"
        )
        self.canvas.create_text(
            x + 12,
            y + 10,
            anchor="nw",
            text=titre,
            font=("TkDefaultFont", 10, "bold"),
        )
        self.canvas.create_text(
            x + largeur - 12,
            y + 10,
            anchor="ne",
            text="%d étudiant(s)" % donnees["total"],
            font=("TkDefaultFont", 9),
        )
        total = donnees["total"] or 1
        x_barre = x + 12
        largeur_barre = largeur - 24
        for langue in LANGUES:
            effectif = donnees["langues"].get(langue, 0)
            if effectif <= 0:
                continue
            part = largeur_barre * effectif / total
            self.canvas.create_rectangle(
                x_barre,
                y + 32,
                x_barre + part,
                y + 50,
                fill=COULEURS[langue],
                outline="",
            )
            x_barre += part
        detail = " · ".join(
            "%s %d" % (langue, donnees["langues"].get(langue, 0))
            for langue in LANGUES
            if donnees["langues"].get(langue, 0)
        )
        self.canvas.create_text(
            x + 12,
            y + 56,
            anchor="nw",
            text=detail or "—",
            font=("TkDefaultFont", 8),
            fill="#333333",
            width=largeur - 24,
        )
        return y + hauteur
