"""Revisa qué citas de los reportes de Ingrowind se ubican en el PDF del reglamento.

    python -m ui.verificar_citas            # usa Reglamento-CIRSOC-102-25.pdf junto a main.py

Arma el índice del PDF, genera el reporte por defecto de cada pestaña y lista cada cita con la página donde la
encontró (o «SIN UBICAR»). Las que no se ubican se cargan a mano en `ui/paginas_reglamento.json`."""

from __future__ import annotations

import sys
from pathlib import Path

_SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from . import reglamento
from .citas import Cita, encontrar_citas


def citas_de_los_reportes() -> dict[str, Cita]:
    """Citas (por clave) que aparecen en los reportes por defecto de todas las pestañas."""
    from PySide6.QtWidgets import QApplication

    from .main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)          # noqa: F841 -- debe seguir viva
    ventana = MainWindow()
    citas: dict[str, Cita] = {}
    for pagina in (ventana.edificio, ventana.edificio_cr, ventana.cartel, ventana.cubierta_aislada, ventana.silos,
                   ventana.paneles, ventana.otras):
        pagina.actualizar() if hasattr(pagina, "actualizar") else pagina.actualizar_vistas()
        pagina.calcular() if hasattr(pagina, "calcular") else None
        for c in encontrar_citas(pagina.reporte.toPlainText()):
            citas.setdefault(c.clave, c)
    ventana.close()
    return dict(sorted(citas.items()))


def main() -> int:
    if not reglamento.RUTA_REGLAMENTO.exists():
        print(f"No está el PDF del reglamento:\n  {reglamento.RUTA_REGLAMENTO}", file=sys.stderr)
        return 1
    citas = citas_de_los_reportes()
    sin_ubicar = 0
    for clave, cita in citas.items():
        pagina = reglamento.pagina_de_cita(cita)
        sin_ubicar += pagina is None
        print(f"  {cita.etiqueta:<18} {'página ' + str(pagina) if pagina else 'SIN UBICAR':<14} ({clave})")
    print(f"\n{len(citas) - sin_ubicar} de {len(citas)} citas ubicadas.")
    if sin_ubicar:
        print("Cargá las que faltan en ui/paginas_reglamento.json, con la clave entre paréntesis.")
    return 0 if not sin_ubicar else 2


if __name__ == "__main__":
    sys.exit(main())
