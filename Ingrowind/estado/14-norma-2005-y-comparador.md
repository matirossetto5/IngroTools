# Bloque 14 — Norma CIRSOC 102-2005 y comparador 2005 / 2025 (SPRFV de Edificio)

**Estado (2026-12-10):** primera entrega, solo **Edificio — SPRFV**. Fuente normativa: `Reglamento-CIRSOC-102-05.pdf`
(edición julio 2005, en la raíz de `Ingrowind/`). Las tablas se leyeron del PDF renderizado como imagen, igual que el 2025.

## Qué se puede hacer
- En la pestaña **Edificio — SPRFV**, sección «Viento y terreno»: **Norma de cálculo** = `CIRSOC 102-25` o `CIRSOC 102-2005`.
  Con la 2005 se calcula con el Cap. 5 (Fig. 3, Tablas 1 a 7) y la memoria sale con esa edición (texto, sin enlaces al PDF).
- **V según la edición 2005** (vacío = la misma V): los mapas de V son distintos en cada edición; la 2005 trae su tabla de
  ciudades (Fig. 1B, `VELOCIDADES_CIUDADES_2005`).
- Categoría del edificio (I-IV) → factor de importancia **I** de la Tabla 1 (en la 2025 solo elige el mapa de V).
- Exposición **A** (solo existe en la 2005; la 2025 la eliminó, C 1.7.3).
- Pestaña **Comparación 2005 / 2025**: parámetros lado a lado, presión por zona de ambas ediciones, variación y envolventes.
  La variación se mide sobre la magnitud: «+» = más carga en la 2025.
- CLI: `python -m gui.ejecutar_edificio_sprfv_2005 [--comparar] [--v-2005=40] [--exposicion A] …`

## Dónde está
| Archivo | Contenido |
|---|---|
| `viento102/edificio_sprfv_2005/constantes.py` | Tablas 1, 4, 6, 7, Fig. 1B, presión mínima (Art. 1.4) |
| `…/presion_dinamica.py` | Kz (Tabla 5, Caso 2), qz (Ec. 13), G rígido (Art. 5.8.1) |
| `…/coeficientes_presion.py` | Cp de la Fig. 3 (reusa el motor de interpolación del 2025 con las tablas 2005) |
| `…/ensamblado.py` | `p = q·G·Cp − qi·(GCpi)` (Art. 5.12.2.1, Ec. 15) |
| `…/comparador.py` | Empareja zonas por nombre y calcula variaciones |
| `gui/ejecutar_edificio_sprfv_2005.py` | Runner, memoria 2005 y reporte de comparación |
| `viento102/tests/test_edificio_2005.py` | 46 tests (Tabla 5, Fig. 3, Ec. 15 a mano, comparador) |

## Diferencias 2005 → 2025 verificadas
- Kz: tope 2,01 (2005) vs 2,41 (2025); constantes α y zg distintas; la 2005 tiene exposición A.
- Factor de importancia **I** (2005, afecta qz) vs **Ke** por altitud (2025); en la 2025 la categoría solo elige el mapa de V.
- GCpi: la 2005 no tiene «parcialmente abierto» (se trata como parcialmente cerrado, ±0,55); misma Tabla ±0,18 / ±0,55.
- Cp de cubierta: la 2005 NO da el segundo valor −0,18 en las celdas donde la 2025 sí; los `0,0*` son solo de interpolación.
- Carga mínima: 0,50 kN/m² (Art. 1.4) vs 0,75 pared / 0,40 cubierta (2025, Art. 2.1.5).
- Paredes (Cp 0,8 / −0,5…−0,2 / −0,7), Kd = 0,85, G = 0,85 y la fórmula de G rígido son iguales.
- Con la **misma V y exposición B-D** las dos ediciones dan presiones casi idénticas (Kh difiere ~0,1 %); la diferencia real de
  cargas viene de los **mapas de V** y de I (2005) vs Ke (2025).

## Pendiente / límites
- Alcance 2005: SPRFV de edificios rígidos cerrados / parcialmente cerrados (Fig. 3). Faltan C&R (Figs. 5-8, Tabla 3), edificios de
  baja altura por Fig. 4 y Gf flexible (error explícito), y el resto de las tipologías (cartel, silos, cubierta aislada…).
- Memoria PDF de la 2005: no disponible (el botón avisa); la memoria de texto sí.
- Kzt: se usa el mismo asistente/valor del formulario (Fig. 1.8-1 de la 2025); la Fig. 2 de la 2005 tiene el mismo esquema
  K1·K2·K3 pero **no se contrastó** tabla por tabla.
- La Fig. 3 y las Tablas 1/4/5/6/7 se leyeron una vez; falta la revisión técnica externa (Fase 6, punto 6).
- Estratificación de la pared a barlovento por altura: no (igual que el 2025): qz en z = h.
