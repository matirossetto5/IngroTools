# Bloque ST-1: Silos y Tanques, SPRFV + C&R — Arts. 4.5.2 y 5.10 — terminado

> Parte de [`ESTADO_PROYECTO.md`](../ESTADO_PROYECTO.md) (sección 5).

Fuente: Cap. 4, Art. 4.5.2 (SPRFV, págs. Cap.4-106 a 108) y Cap. 5,
Parte 5, Art. 5.10 (C&R, págs. Cap.5-159 a 162). Nuevo paquete
`viento102/silos_tanques/` (`sprfv_silos.py`, `cr_silos.py`). Tests en
`test_bloque_st1.py` (28).

**Cubre el caso AISLADO completo** (espaciamiento entre unidades >2D):
- SPRFV: `CF_PARED_AISLADO=0,63` (Ec. 4.5-1, Art. 4.5.2.1); techo
  (`CP_TECHO_AISLADO` Zona1/2, Art. 4.5.2.2, Ec. 4.5-4 sin G explícito
  pese a listarse como variable); fondo (`cp_fondo_aislado`,
  interpolación lineal C/h para C<=h/3, Art. 4.5.2.3).
- C&R: presión interna Ec. (5.10-5) para abiertos arriba; fondo
  (Zona 3 = 1,2/-0,9, Zonas 1-2 = 0,8/0,6, Art. 5.10.5); fuerza total
  de empuje Ec. (5.10-7) = 0,63·qh·D·H (Art. 5.10.7); ensamblado Ec.
  (5.10-1).

**También cubre AGRUPADO del SPRFV** (Art. 4.5.2.4, Fig. 4.5-6 —
tabla explícita, no gráfico): `cf_pared_agrupado` (Cf por H/D) y
`cp_techo_agrupado` (Cp por banda de theta y zona).

**Hallazgo importante — FLAG documentado en `cr_silos.py`**: el Art.
5.10.2 da una fórmula cerrada para el Cp(alpha) de paredes (Ecs.
5.10-2/3/4) que en teoría reproduce la Fig. 5.10-1. Se verificó
numéricamente y **NO coinciden** (p. ej. alpha=0°: fórmula da 0,85,
tabla da 0,7 en todas las columnas de H/D; alpha=90°, H/D=1: fórmula
-1,4, tabla -1,2 — diferencias de hasta 0,2, no explicables por
redondeo). Se implementaron **ambas** (`cp_pared_aislada_formula` y
`cp_pared_aislada`), y se adoptó la TABLA como fuente principal
recomendada (`cp_pared_aislada`, con interpolación bilineal en alpha y
H/D, más simetría alpha<->360-alpha) por ser la figura de uso directo
del reglamento; la fórmula queda disponible por trazabilidad. No se
pudo determinar cuál de las dos fuentes tiene el error en esta edición
del PDF — recomendado revisar contra otra edición o AS/NZS 1170.2:2011
antes de usar en un proyecto real.

**Continuación (misma sesión que cerró el bloque): C&R de cubiertas
aisladas (Art. 5.10.4, Fig. 5.10-2) y C&R agrupado completo (Art.
5.10.6, Figs. 5.10-3 cubiertas / 5.10-4 paredes)** — las 3 figuras
pendientes eran gráficos log-x sin tabla de valores (mismo tipo que la
Fig. 5.3-6 o la Fig. 5.4-1 de otros bloques). Se renderizaron a 600
dpi (Cap.5-194 a 198 del PDF) y se leyeron por pixel-conteo con
regresión lineal sobre las líneas de grilla (residuo <0,02 en los 3
casos) en vez de por inspección visual, a diferencia del método usado
en Fig. 5.3-6 (ahí se necesitó regresión por espaciado de grilla
porque los quiebres no caían sobre grilla; acá los 3 gráficos tienen
un único tramo log-lineal de 10 a 100 m2, sin quiebre intermedio, así
que alcanzó con medir 2 columnas por curva). Nuevas funciones en
`silos_tanques/cr_silos.py`: `gcp_cubierta_aislada` (Fig. 5.10-2,
zonas 1/2/3/4 + positivo por Línea A/B según theta),
`gcp_cubierta_agrupada` (Fig. 5.10-3, zonas 1/2/3a/3b/4 — 3b y 4
comparten la misma curva impresa), `gcp_pared_agrupada` (Fig. 5.10-4,
zonas 5a/5b/8/9, un solo signo por zona a diferencia de las cubiertas)
y `zonas_pared_agrupada` (Caso A: 5 zonas con hueco 0<S<0,25D; Caso B:
solo 5a/5b, silos intermedios con S<=0). `dimension_b_zona1_techo_aislado`
reutiliza `sprfv_silos.dimension_b_zona1_techo` (misma tabla H/D->b en
ambas figuras, Fig. 4.5-5 y Fig. 5.10-2). Nuevo módulo
`silos_tanques/espaciamiento.py` con
`interpolar_espaciamiento_intermedio` (interpolación lineal genérica
en el espaciamiento de centro a centro, 1,25D<s<2D, aplicable tanto a
Cf de SPRFV como a (GCp) de C&R — cierra el punto pendiente de
espaciamiento intermedio para todo el Art. 5.10 y el Art. 4.5.2).
Tests agregados a `test_bloque_st1.py` (15 nuevos).

Con esto, el **Bloque ST-1 queda funcionalmente completo**: SPRFV
(aislado + agrupado + intermedio) y C&R (aislado + agrupado +
intermedio, paredes/techos/fondos) de silos, tanques y recipientes
cilíndricos verticales con h<=40 m. Fuera de alcance (no pedido):
derivación automática de geometría en planta de un grupo real de
silos (más de 2 unidades, posiciones no alineadas).

**Total del proyecto: 508 tests, todos pasando** (`python -m pytest viento102/ -v`).

## Interfaz y runner (2026-10-08)

- Runner sin UI: `gui/ejecutar_silos.py` (`calcular_resultados_silo`, `generar_reporte_silo`), tests en
  `gui/test_ejecutar_silos.py` (21). La configuración sale de s/D: vacío o ≥ 2 aislado, ≤ 1,25 agrupado,
  entre ambos intermedio. SPRFV: arrastre en pared (Ec. 4.5-1, qz en H/2 para aislado; qh para agrupado),
  techo zonas 1/2 (Ec. 4.5-4) y fondo separado del suelo. C&R: paredes (Fig. 5.10-1 con la fórmula
  5.10-2/3/4 al lado, o Fig. 5.10-4 agrupadas, caso A/B), cubierta (Figs. 5.10-2/3, zona 4 solo con θ > 15°),
  fondo (Art. 5.10.5), presión interna de silos abiertos (Ec. 5.10-5) y empuje total (Ec. 5.10-7).
  Valida h ≤ 40 m, D ≤ 40 m, 0,25 ≤ H/D ≤ 4 y θ < 30°.
- Pestaña «Silos y tanques» en `ui/pages/silos_page.py`: una tabla por tipo de cálculo + reporte.
- **Decisiones del runner a confirmar** (el núcleo no las fija): (1) con espaciamiento intermedio, el SPRFV
  interpola Cf/Cp entre agrupado y aislado y usa qh para la pared; en C&R se informan ambos casos sin
  interpolar porque las zonas aislada/agrupada no se corresponden; (2) la pared agrupada usa la misma forma
  F = q·G·Cf·Af de la Ec. 4.5-1 con qh; (3) en techos, GCpi lo ingresa el usuario (por defecto 0 = solo presión
  externa) salvo silos abiertos (Ec. 5.10-5); (4) qz de la pared aislada se evalúa en H/2 (silo apoyado en el suelo).
- Pendiente: domos θ ≥ 10° (Fig. 2.4-2), grupos reales de más de 2 silos, dibujo de zonas, exportación a PDF.
