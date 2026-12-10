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
- Alcance 2005: SPRFV de edificios rígidos cerrados / parcialmente cerrados (Fig. 3) y C&R de cubiertas a dos y cuatro aguas
  (ver sección siguiente). Faltan edificios de baja altura por Fig. 4 y Gf flexible (error explícito), y el resto de las
  tipologías (cartel, silos, cubierta aislada…).
- Memoria PDF de la 2005: no disponible (el botón avisa); la memoria de texto sí.
- Kzt: se usa el mismo asistente/valor del formulario (Fig. 1.8-1 de la 2025); la Fig. 2 de la 2005 tiene el mismo esquema
  K1·K2·K3 pero **no se contrastó** tabla por tabla.
- La Fig. 3 y las Tablas 1/4/5/6/7 se leyeron una vez; falta la revisión técnica externa (Fase 6, punto 6).
- Estratificación de la pared a barlovento por altura: no (igual que el 2025): qz en z = h.

## C&R de Edificio (2005) — segunda entrega
Pestaña «Edificio — C&R»: selector de norma, V 2005, exposición A, categoría → I, pestaña «Comparación 2005 / 2025».

| Archivo | Contenido |
|---|---|
| `viento102/edificio_cr_2005/coeficientes.py` | GCp de Fig. 5A (paredes), 5B (cubiertas 0-10°, 10-30°, 30-45° y aleros) y Fig. 8 (h > 20 m); curvas lineales en log10(A) leídas de las figuras ampliadas; distancia «a»; parapeto; presión mínima 0,50 kN/m² |
| `viento102/edificio_cr_2005/comparador.py` | Empareja (elemento, zona) y calcula variaciones sobre la magnitud |
| `viento102/edificio_sprfv_2005/presion_dinamica.py` | `caso=1` de la Tabla 5 (C&R): z mínimo 30 m en A y 10 m en B |
| `gui/ejecutar_edificio_cr_2005.py` | Runner (Ec. 18, h ≤ 20 m; Ec. 19, h > 20 m), memoria y comparación |
| `viento102/tests/test_cr_2005.py` | 59 tests (vértices de figuras, Tabla 5 Caso 1, Ec. 18/19 a mano, comparador) |

Hallazgos: las paredes coinciden con la 2025; las cubiertas 2005 dan GCp de succión notablemente menores (θ ≤ 10°, zona 1: −1,0 vs −1,7)
y la presión mínima es 0,50 vs 0,80 kN/m². En Fig. 8 los vértices de paredes están en 2 m² (la 2025 usa 1 m²).
La exposición A se compara contra B (aviso en el reporte).

**No implementado (2005 C&R):** Fig. 5C (escalonada), Figs. 6 y 7 (vertiente única, múltiples, sierra), cúpulas y bóvedas,
Art. 5.12.4.3 (20 < h < 30 m alternativo), método simplificado (Tabla 3), edificio elevado, zona 1'. Las formas no soportadas dan
error explícito.

## Cartel libre lleno (2005) — tercera entrega
Pestaña «Cartel»: selector de norma, V 2005, exposición A, categoría → I, pestaña «Comparación 2005 / 2025».

| Archivo | Contenido |
|---|---|
| `viento102/cartel_2005/coeficientes.py` | Cf de la Tabla 11 (a nivel del terreno: ν = s/B; sobre el nivel: M/N), Nota 3 (h − s < 0,25·s → a nivel), e = 0,2·B (Nota 4) |
| `gui/ejecutar_cartel_2005.py` | F = qz·G·Cf·Af (Art. 5.13, Ec. 20) con qz **al baricentro** (z = h − s/2), Kd = 0,85 (Tabla 6), I (Tabla 1); memoria y comparación |
| `viento102/tests/test_cartel_2005.py` | 30 tests (vértices de la Tabla 11, qz a mano, errores, comparación) |

Diferencias con la 2025: Cf de la Tabla 11 (más bajo que la Fig. 4.4-1 en los casos típicos: 1,2 vs ~1,76 para B = 12, s = 3, h = 8);
qz al baricentro y no a h; sin Caso C ni reducciones por porosidad / dos caras. Exposición A se compara contra B.
**No implementado:** carteles abiertos y reticulados (Tabla 12), torres (Tabla 13), carteles adosados a pared, PDF de la 2005.

## Ampliación de Cartel y C&R (2005)
**Cartel:** Tabla 12 (carteles abiertos y reticulados: filas de ε, elementos planos o circulares con D·√qz ≤ 5,3) y Tabla 13
(torres cuadradas y triangulares, con los factores de las Notas 3 y 4). Af = ε·B·s. Comparación 2025 solo para carteles llenos.

**C&R de Edificio:** se agregan cubiertas escalonadas (Fig. 5C, con la regla de intersección zona 3→2, 2→1 y la franja b = 1,5·h1),
dos aguas múltiples (Fig. 6), vertiente única (Fig. 7A, zonas 1, 2, 2', 3, 3') y diente de sierra (Fig. 7B, vano A vs. B/C/D), todas
para h ≤ 20 m (`viento102/edificio_cr_2005/otras_formas.py`), y el procedimiento alternativo del Art. 5.12.4.3 (20 < h < 30 m, h/B ≤ 1).
Las curvas se leyeron de las figuras ampliadas; con θ ≤ 10° (3° en vertiente única) rige la Fig. 5B (Nota 5).

**La 2005 no define** (no es una limitación del programa): GCp de C&R para cúpulas ni cubiertas abovedadas (solo Cp de SPRFV, Tabla 8),
ni edificio elevado (superficie inferior). Esas formas dan error en modo 2005.
**Sigue sin implementar:** cartel adosado a pared, Tabla 3 (método simplificado), edificios de baja altura por Fig. 4, Gf flexible, PDF 2005.

## Cubierta aislada (2005)
Anexo I de la 2005: p = qh·G·Cpn (G = 0,85), Tablas I.1 (vertiente única, θ 0° a 30°) e I.2 (dos aguas, θ −20° a −5° y 5° a 30°),
Cpn global y locales por zona A-D (Fig. I.1), relación de bloqueo ζ, cenefas (Cpn 1,3 / 0,6). Tablas en
`viento102/cubierta_aislada_2005/_tablas.py` (transcritas y verificadas contra la imagen); runner `gui/ejecutar_cubierta_aislada_2005.py`.
La comparación con la 2025 es de envolventes (las dos ediciones organizan los coeficientes distinto). qh global con Caso 2 y zonas locales con Caso 1.
**No implementado:** cubiertas múltiples (Tabla I.3), fricción (Tabla I.4), modelo 3D y PDF en modo 2005.
