# Enlaces a las páginas del reglamento (2026-10-08)

> Parte de [`ESTADO_PROYECTO.md`](../ESTADO_PROYECTO.md) (Fase 6, punto 4 del plan de mejoras).

Cada cita de un reporte o de una tabla de la interfaz PySide6 (`Art. 5.3.2`, `Fig. 5.3-1`, `Tabla 1.11-1`…) se
subraya y, al hacer clic, abre en un visor la página del reglamento donde está (con ◀ ▶ para las páginas vecinas).

- `ui/citas.py` — detecta las citas (puro, sin Qt). Entiende listas: `Figs. 5.9-1A/B`, `Fig. 2.4-4/5/6`,
  `Arts. 2.4.3 y 5.5`, `Figs. 5.3-2B a 5.3-2G`, `Tabla C 5.3-1`. Las ecuaciones (`Ec. 5.3-1`) no se enlazan.
- `ui/reglamento.py` — `pagina_de_cita`: primero `ui/paginas_reglamento.json` (páginas **físicas** verificadas a mano:
  mapas de viento 38-41, Fig. 5.3-1 → 184, Fig. 5.3-6 → 197, Fig. 5.10-1 → 211) y después un índice automático que se
  arma leyendo el PDF con PyMuPDF (se guarda en `~/.ingrowind/indice_reglamento.json` y se rehace si cambia el PDF).
- `ui/widgets/reporte.py` — `ReporteTexto` (clic en el reporte) y `conectar_citas_en_tabla` (doble clic en la celda
  «Fuente»: tablas de C&R de edificio, silos y otras estructuras). `ui/widgets/visor_pagina.py` — visor y avisos.
- `python -m ui.verificar_citas` — con el PDF en su lugar, lista cada cita de los reportes con su página o «SIN UBICAR».

**Limitación importante**: el PDF no está en el repositorio, así que el índice automático solo se probó contra un PDF
sintético. Regla del índice: la primera página donde la cita aparece al *comienzo de una línea* (epígrafe o título),
sin contar las líneas del índice general (puntos guía). Si el epígrafe de una figura es una imagen, esa figura queda sin
ubicar: se carga a mano en `paginas_reglamento.json` (clave `fig:5.3-6`, `art:5.3.2`, `tabla:C5.3-1`). Conviene correr
`ui.verificar_citas` una vez con el PDF real y cargar las que falten.
