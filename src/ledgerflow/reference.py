"""Référentiels métier partagés entre le générateur de source et l'ETL."""

from __future__ import annotations

DEPARTMENTS = [
    ("VTE", "Ventes", "Commercial"),
    ("MKT", "Marketing", "Commercial"),
    ("IT", "Informatique", "Support"),
    ("RH", "Ressources humaines", "Support"),
    ("OPS", "Operations", "Production"),
]

EXPENSE_CATEGORIES = ["Personnel", "Marketing", "Infrastructure", "Fournitures", "Deplacements"]

# catégorie -> (prix catalogue moyen, ratio coût/prix)
PRODUCT_CATEGORIES = {
    "Logiciels": (900.0, 0.35),
    "Materiel": (450.0, 0.70),
    "Services": (300.0, 0.45),
    "Formation": (200.0, 0.40),
}

COUNTRIES = ["Tunisie", "France", "Allemagne", "Maroc", "Italie"]
SEGMENTS = ["PME", "Grand compte", "Public"]

UNKNOWN_KEY = -1
