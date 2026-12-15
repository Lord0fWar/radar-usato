"""Registro delle piattaforme."""
import importlib
import pkgutil

from .base import BaseAdapter

ADAPTERS: dict[str, BaseAdapter] = {}


def register(cls: type[BaseAdapter]) -> type[BaseAdapter]:
    ADAPTERS[cls.name] = cls()
    return cls


# Import espliciti: l'analisi statica di PyInstaller li vede, mentre pkgutil non elenca i moduli dentro l'exe.
from . import bakeca, ebay, facebook, subito, vinted, wallapop  # noqa: E402,F401

# Adapter aggiunti da te: ogni altro modulo in questa cartella viene caricato in automatico (da sorgente).
for _m in pkgutil.iter_modules(__path__):
    if not _m.name.startswith("_") and _m.name != "base":
        importlib.import_module(f"{__name__}.{_m.name}")
