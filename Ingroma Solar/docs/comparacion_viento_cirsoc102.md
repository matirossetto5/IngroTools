# Viento sobre paneles: cálculo simplificado de Solar vs CIRSOC 102-25

Fecha: 2026-10-07. Comparación de `engine/structural/wind_load.py` (ASCE 7
simplificado) contra el núcleo CIRSOC 102-25 de Ingrowind (`viento102`), con
V = 45 m/s, Exposición C, Kd = 0,85, Kzt = 1, Ke = 1.

## Presión dinámica: equivalentes
`Kz` y `q` coinciden dentro de ±4 % (por ejemplo q = 1034 Pa en Solar y 1033 Pa
en CIRSOC a h = 9,1 m). La parte de presión dinámica no cambia el resultado.

## Coeficiente de presión: el de Solar era NO conservador

**Panel sobre techo** (h = 9,1 m, panel de 1,7 m², succión en Pa):

| ω | Solar interior | Solar borde | CIRSOC Zona 1 | Zona 2 | Zona 3 (esquina) |
|---|---|---|---|---|---|
| 10° | 923 | 1384 | 1007 | 1347 | 1593 |
| 20° | 1055 | 1582 | 1180 | 1593 | 1934 |
| 35° | 1252 | 1879 | 1180 | 1593 | 1934 |

Solar subestima la zona interior desde ~15° y las esquinas hasta ~35 %. Para
inclinaciones altas la figura del reglamento satura, y el Cp de Solar sigue
creciendo (ahí es más conservador).

**Panel sobre terreno** (qh a 2 m, 1,7 m², presión en Pa):

| ω | Solar | CIRSOC Zona 1 | CIRSOC Zona 2 |
|---|---|---|---|
| 10° | 800 | 1963 | 3272 |
| 20° | 915 | 2603 | 4327 |
| 30° | 1029 | 2603 | 4327 |

Solar subestima entre 2,3 y 4,7 veces. Y el valor CIRSOC todavía es un piso: solo
incluye el término estático (falta la parte dinámica, Fig. 4.5-11).

## Qué se hizo
- Nuevo `engine/structural/wind_cirsoc102.py`: adaptador que usa `viento102`
  como única fuente normativa (no copia fórmulas). Techo: Art. 4.5.3; terreno:
  Art. 4.5.5.
- `compute_solar_array_pressure_coefficient` queda obsoleta (`DeprecationWarning`).
- Tests con casos resueltos a mano: `tests/test_wind_cirsoc102.py`.

## Pendiente
- **Ningún flujo de Solar usa hoy la presión de viento**: la UI y el chequeo de
  cumplimiento solo comparan la velocidad cargada contra el máximo de la
  estructura. Falta decidir cómo se integra (datos del techo y de la zona por
  panel, memoria técnica con cita del artículo).
- Paneles paralelos al techo (Art. 4.5.4), seguidores y término dinámico del
  Art. 4.5.5.
- Las limitaciones y los puntos sin verificar del núcleo viven en
  `Ingrowind/ESTADO_PROYECTO.md`.
