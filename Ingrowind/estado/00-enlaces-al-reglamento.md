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

**Contra el PDF real (2026-12-09)**: las 41 citas de los reportes tienen su página física en
`paginas_reglamento.json`, cada una confirmada renderizando la página (encabezado del recuadro de la figura, epígrafe
de la tabla o título del artículo, más el pie «Cap. N-M»). Un test (`test_todas_las_citas_de_los_reportes_tienen_pagina_verificada`)
falla si un reporte suma una cita sin página verificada.

Regla del índice automático (respaldo para lo que no está en el JSON): gana el **epígrafe** sobre la mención.
- Figura: la línea «Figura X» sola (encabezado del recuadro). Una cita a la familia («Fig. 5.3-2») va a la primera
  variante («Figura 5.3-2A»).
- Tabla: «Tabla X. Título».
- Artículo: «X. TÍTULO» con el título en la misma línea (en el índice general va en la línea siguiente).
- Sin epígrafe en el texto, queda la primera mención al comienzo de una línea (sin las líneas con puntos guía).

Antes valía la primera mención, y caía en comentarios, la lista de símbolos o tablas de ejemplo: Fig. 2.4-4 → 95
(es 108), Fig. 2.4-1 → 69 (104), Fig. 4.5-5 → 125 (145), Fig. 5.5-1 → 159 (202), Fig. 5.3-2 → 163 (186),
Tabla 1.6-1 → 33 (45), Tabla 1.9-1 → 31 (59); y los artículos no se ubicaban por el punto tras el número.
Con la regla nueva, el índice automático coincide con las 41 páginas verificadas. Excepción conocida: el mapa
Fig. 1.5-1A da 35 en el índice (es 38, en el JSON).
