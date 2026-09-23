# Prompt de arranque — Núcleo de cálculo Edificio SPRFV (CIRSOC 102-2025)

## Contexto del proyecto

Estoy desarrollando una herramienta propia de cálculo de cargas de viento
según el **Reglamento Argentino de Acción del Viento sobre las Construcciones
CIRSOC 102, edición julio 2025**, inspirada en el alcance funcional del
software open-source **Zonda/ZondaPro** (que resuelve lo mismo para
CIRSOC 102-2005), pero desarrollada desde cero para uso propio en INGROMA /
Solana SRL.

El proyecto completo cubre tres tipologías: **Edificio (SPRFV + C&R)**,
**Cartel** y **Cubierta Aislada**, con una arquitectura por capas:

1. Núcleo de cálculo (Python puro, sin UI, testeable) — un módulo por tipología
2. Directores geométricos (arman geometría 3D de zonas de presión)
3. Escena 3D interactiva
4. Formulario de entrada (GUI, PySide6)
5. Motor de reportes (memoria de cálculo con cita normativa)

Ya existe un **documento comparativo CIRSOC 102-2005 vs 102-2025**
(`Comparativo_CIRSOC102_2005_2025.docx`, adjunto) que resume los cambios
normativos relevantes para cada módulo. Usalo como mapa de referencia rápida,
pero la fuente de verdad para cada fórmula, tabla y figura es siempre el
**reglamento CIRSOC 102-25 completo** (`Reglamento-CIRSOC-102-25.pdf`,
adjunto) — nunca asumas un valor de memoria ni lo tomes del comparativo sin
verificarlo contra el artículo original.

## Alcance de este bloque

Implementar **exclusivamente el núcleo de cálculo del SPRFV (Sistema
Principal Resistente a la Fuerza del Viento) para Edificios**, capítulos 1 y
2 del reglamento, procedimiento direccional. **No** incluir en este bloque:
Componentes y Revestimientos, Cartel, Cubierta Aislada, GUI, vista 3D, ni
reportes — esos son bloques posteriores.

## Pipeline de cálculo a implementar

```
Entradas geometría/ubicación
   → Art. 1.5   Mapa de riesgo de viento → V según Categoría de Riesgo (I/II/III-IV)
   → Art. 1.6   Factor de direccionalidad Kd
   → Art. 1.7.3 Categoría de exposición (B/C/D — sin Categoría A) → constantes Tabla 1.9-1
   → Art. 1.8   Factor topográfico Kzt (Fig. 1.8-1, si corresponde)
   → Art. 1.9   Factor de efecto de ráfaga G (edificio rígido, 0,85) o Gf (flexible, Art. 1.9.5)
   → Art. 1.10  Clasificación de cerramiento → GCpi (presión interna)
   → Art. 1.12  Factor de altitud Ke
   → Art. 1.13  Presión dinámica qz / qh (Tabla 1.13-1 — Kz recalibrado, tope 2,41, NO 2,01 de la edición 2005)
   → Cap. 2     Coeficientes de presión Cp de paredes y cubierta, Figura 2.4-1, por dirección de viento y ángulo de cubierta
   → p = q · G · Cp − qh · (±GCpi)   (presión de diseño neta por zona y dirección)
   → Art. 2.1.5 Nota de carga de viento de diseño mínima (solo advertencia, no reduce el cálculo)
```

## Entradas del usuario (interfaz de la función principal, aún sin GUI)

- Geometría: ancho `B`, largo `L`, altura media de cubierta `h`, ángulo de cubierta `θ`
- Ubicación: localidad o velocidad básica de viento directa
- Categoría de Riesgo: I / II / III / IV (define únicamente qué mapa de velocidad usar — **no** debe influir en ningún otro cálculo, a diferencia de CIRSOC 102-2005 donde el Factor de Importancia sí lo hacía)
- Categoría de exposición: B / C / D
- Clasificación de cerramiento: cerrado / parcialmente cerrado / abierto
- Rigidez: rígido (G=0,85 fijo) o flexible (requiere período natural, relación de amortiguamiento, y demás datos del Art. 1.9.5 para Gf)
- Datos topográficos si aplica loma/escarpa/colina (Art. 1.8)

## Salida esperada

Estructura de datos (no UI todavía) con la presión de diseño por:
- Superficie de pared (barlovento, sotavento, laterales)
- Zona de cubierta (según geometría — barlovento/sotavento, con subdivisión por distancia desde el borde si el ángulo lo requiere)
- Para las 2 direcciones normales de viento (paralelo y perpendicular a la cumbrera)
- Cada valor con su artículo/figura de referencia normativa adjunto (para trazabilidad en el futuro reporte)

## Requisitos no negociables

1. **Trazabilidad normativa**: cada función/constante debe citar en su
   docstring el artículo, tabla o figura exacta del CIRSOC 102-25 de la que
   proviene. Si programás un valor sin verificarlo contra el PDF, marcalo
   explícitamente como pendiente de verificación — nunca lo des como
   definitivo.
2. **Arquitectura primero, código después**: antes de escribir la primera
   línea de implementación, presentame el árbol de módulos/funciones
   propuesto (nombres, firmas, qué artículo resuelve cada una) para que lo
   valide.
3. **Validación por bloques**: implementá y validá en este orden, sin
   avanzar al siguiente sin confirmación mía:
   - Bloque 1a: velocidad básica + mapa de riesgo + direccionalidad + exposición (Arts. 1.5–1.7)
   - Bloque 1b: factor topográfico (Art. 1.8)
   - Bloque 1c: factor de ráfaga G/Gf (Art. 1.9) — el más delicado, incluye la corrección de la respuesta de fondo Q con (B+h) normal al viento mencionada en el changelog de migración de Zonda
   - Bloque 1d: presión dinámica qz/qh y Tabla 1.13-1 completa (Art. 1.13)
   - Bloque 1e: coeficientes Cp de paredes y cubierta, Figura 2.4-1 (Cap. 2), con sus distintos casos según ángulo de cubierta
   - Bloque 1f: ensamblado final — presión de diseño neta por zona/dirección
4. **Tests con valores de referencia**: para cada bloque, generá al menos un
   caso de prueba resuelto a mano (o verificado contra un ejemplo del propio
   reglamento, que trae ejemplos de aplicación) antes de darlo por cerrado.
5. **Sin UI ni dependencias gráficas** en este bloque — Python puro,
   funciones y dataclasses, fácilmente testeable con pytest.
6. **Flags explícitos en los puntos de mayor riesgo de error**:
   - Distinción entre edificio rígido y flexible (Gf requiere datos dinámicos que el usuario puede no tener a mano — proponé un valor por defecto conservador y avisá que es una simplificación)
   - Casos límite de ángulo de cubierta donde cambia la figura de referencia (7°, 20°, 27°, 45°) — verificar que no haya "saltos" de coeficiente no físicos en los bordes de rango
   - Elección correcta del mapa de velocidad según Categoría de Riesgo (Fig. 1.5-1 A/B/C) — no confundir con el viejo Factor de Importancia de 2005

## Estilo de trabajo esperado

Igual que en proyectos anteriores (zapatas aisladas, correas C y Z): pensá
como analista de sistemas incluso para esta herramienta propia. Priorización
estratégica antes de picar código. Iteración sin ida y vuelta innecesaria —
si algo es ambiguo en el reglamento, elegí la interpretación más
conservadora, marcala como supuesto explícito, y seguí. No me preguntes por
cosas que podés resolver leyendo el PDF adjunto.

## Archivos adjuntos a este prompt

- `Reglamento-CIRSOC-102-25.pdf` (fuente de verdad normativa)
- `Comparativo_CIRSOC102_2005_2025.docx` (mapa rápido de qué cambió, no reemplaza al reglamento)
