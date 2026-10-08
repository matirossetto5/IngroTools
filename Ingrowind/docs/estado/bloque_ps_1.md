[← Índice](../../ESTADO_PROYECTO.md) · Estado del proyecto Ingrowind, sección 5

# Bloque PS-1: Paneles solares de bajo perfil sobre techos — Art. 4.5.3 (Cap. 4) + Art. 5.11 (Cap. 5) — terminado

Fuente: Cap. 4, Art. 4.5.3, Ecs. (4.5-5)/(4.5-6), Fig. 4.5-7 (págs.
Cap.4-108 a 111 y Cap.4-129/130 del PDF); Cap. 5, Art. 5.11 (dispatch
puro al Art. 4.5.3, sin coeficientes propios — igual patrón que el
Art. 4.4.2 del Bloque Cartel-1). Nuevo paquete
`viento102/paneles_solares/` (`techo_bajo_perfil.py`), primer bloque
de la tipología "Paneles solares" del roadmap. Tests en
`test_bloque_ps1.py` (23).

- Fig. 4.5-7 trae 2 gráficos log-x de (GCrn)nom (banda de inclinación
  omega: 0°-5° "baja" y 15°-35° "alta", interpolación lineal entre
  ambas para 5°<omega<15°, Nota 2), cada uno con 3 curvas (zonas
  1/2/3 del techo). A diferencia de las figuras log-x de otros
  bloques (Figs. 5.10-2/3/4 del Bloque ST-1), acá NO hizo falta
  pixel-conteo: el reglamento IMPRIME como texto los valores exactos
  en los 2 quiebres de cada curva (recuadros punteados junto a cada
  curva, ej. "0,50/0,45/0,35" en An=500 y "0,15/0,10" en An=5000); se
  verificó con zoom que el quiebre cae exacto sobre la grilla vertical
  de An=500 en las 6 curvas, y que el punto inicial (An<=1) cae exacto
  sobre una línea de grilla horizontal en los 6 casos. Se reutilizó
  `edificio_cr.coeficientes_presion_cr.gcp_multitramo_log` para la
  interpolación log-lineal de 3 puntos por curva (mismo patrón que
  Silos, Bloque ST-1).
- `gcrn_nom` devuelve una MAGNITUD (no un par positivo/negativo como
  las figuras de C&R de edificios): la Nota 1 de la Fig. 4.5-7 dice
  que el mismo valor se aplica hacia (+) y alejándose (-) del panel.
- `calcular_gcrn` (Ec. 4.5-6) SÍ devuelve `CasosCpCR` (positivo/
  negativo) porque, aunque (GCrn)nom es simétrico, el factor de borde
  del conjunto gamma_E rompe la simetría: vale 1,5 solo para
  levantamiento en paneles expuestos (`panel_expuesto`, condición
  d0/d1/d2 del artículo) y 1,0 en cualquier otro caso (carga hacia
  abajo, o paneles no expuestos) — documentado explícitamente para no
  asumir +/- del mismo número.
- `factor_longitud_cuerda` (gamma_c): implementada tal cual la
  fórmula impresa (máx(0,6+0,06Lp; 0,8)), con un FLAG documentado: en
  todo el campo de aplicación del artículo (Lp<=2,10 m) el resultado
  es siempre 0,8, porque 0,6+0,06*2,10=0,726 nunca supera 0,8. No se
  "corrigió" a mín() por suponer una errata — se transcribió literal.
- `area_viento_normalizada` (Nota 3): Lb=mín(0,4*sqrt(h*WL), h, WS)
  con piso de 4,5 m antes de usarse en el denominador.
- Fuera de este bloque (documentado en `paneles_solares/__init__.py`
  y en el roadmap): Art. 4.5.4 (Fig. 4.5-8, paneles paralelos al
  techo, factor de ecualización "a") y Art. 4.5.5 (Figs. 4.5-9/4.5-10,
  paneles montados en el terreno — geometría de zonas por filas y
  coeficientes de presión/momento estáticos).

**Total del proyecto: 531 tests, todos pasando** (`python -m pytest viento102/ -v`).
