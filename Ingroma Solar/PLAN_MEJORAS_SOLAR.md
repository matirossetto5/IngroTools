# Plan de mejoras — Ingroma Solar

Origen: revisión del motor y la UI (2026-12-07), con los 407 tests en verde.
Se aplica por fases, en orden: cada tarea se cierra con tests (o prueba manual
si es solo UI) antes de pasar a la siguiente. Al terminar una tarea se marca ✅
acá mismo con la fecha.

Prioridad: 🔴 resultado incorrecto/no conservador · 🟠 riesgo o falla silenciosa ·
🟡 deuda técnica · 🟢 mejora/producto.
Esfuerzo: S (≤½ día) · M (1–3 días) · L (más de 3 días).

## Dónde quedamos

| Fase | Estado |
|---|---|
| S1 Seguridad eléctrica | ⏳ siguiente |
| S2 Inversores con varios MPPT | ⏳ |
| S3 Coherencia del modelo energético y económico | ⏳ |
| S4 Clima y datos del sitio | ⏳ |
| S5 Funcionalidades nuevas | ⏳ |
| S6 Mantenimiento | ⏳ |

---

## Fase S1 — Seguridad eléctrica (2–3 días)

Hoy la app puede proponer diseños que superan límites de la ficha del panel.

| # | Tarea | Prio | Esf. | Criterio de terminado |
|---|---|---|---|---|
| S1.1 | Agregar al panel la **tensión máxima del sistema** (`max_system_voltage_v`: 1000/1500 V). Opcional en el modelo; si falta, se asume 1000 V (lo conservador) y se avisa. Editable en el editor de catálogo; columna en el navegador | 🔴 | S | Paneles viejos (catálogo y proyectos guardados) cargan sin error con 1000 V supuesto |
| S1.2 | `compute_string_limits` / `string_length_window`: el largo máximo del string respeta también la Voc en frío ≤ tensión máxima del panel. Incluir el caso en `compatibility.py` (recomendaciones) y en el mensaje de `PanelInverterMismatchError` | 🔴 | S | Test: inversor 1500 V + panel 1000 V limita el string por el panel |
| S1.3 | Agregar al panel el **fusible serie máximo** (`max_series_fuse_a`, opcional) | 🔴 | S | Igual que S1.1 |
| S1.4 | Protecciones: el fusible de string queda entre 1,5·Isc y el fusible serie máximo del panel; si no hay hueco, avisar (y sugerir menos strings en paralelo) | 🔴 | S | Test con un panel de 15 A de fusible máximo y Isc 13 A |
| S1.5 | Normativa AR: reglas `ar_string_exceeds_module_voltage` y `ar_string_fuse_exceeds_module_rating`; ambas aparecen en la memoria técnica | 🔴 | S | Tests de `test_regulations.py` |

## Fase S2 — Inversores con varios MPPT (3–5 días)

Hoy todo el inversor se trata como un único MPPT y la corriente se compara con
la corriente DC total.

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| S2.1 | Modelo `Inverter`: `n_mppt` (por defecto 1), corriente máxima de entrada y de cortocircuito **por MPPT**. Migración de catálogo/proyectos guardados sin romper nada | 🟠 | M | Proyectos viejos dan el mismo resultado que antes |
| S2.2 | Dimensionamiento: repartir strings entre MPPTs, verificar corriente por MPPT; renombrar el concepto actual (`strings_per_mppt` = strings por inversor) donde corresponda | 🟠 | M | Test: inversor de 2 MPPT × 16 A con paneles de 14 A admite 2 strings, no 1 |
| S2.3 | Unifilar, memoria y planilla de materiales muestran strings por MPPT | 🟡 | S | Dibujo y memoria coinciden con el dimensionamiento |
| S2.4 | (Opcional) Orientaciones distintas por MPPT (techos a dos aguas, este-oeste) | 🟢 | L | Simulación suma ambos planos |

## Fase S3 — Coherencia del modelo energético y económico (3–5 días)

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| S3.1 | Pérdidas de cableado DC/AC salen de la caída de tensión calculada en `system_design.py` (con opción de valor manual) | 🟠 | M | Memoria muestra la pérdida usada y su origen |
| S3.2 | Baterías: degradación anual de capacidad y **costo de reemplazo** (año y monto) en el flujo de caja, igual que los inversores | 🟠 | M | Test: aislado a 25 años incluye un reemplazo |
| S3.3 | Consumo nocturno del inversor (Pnt) restado en la producción anual | 🟡 | S | Test: producción anual baja en ≈ Pnt × horas de noche |
| S3.4 | Ganancia bifacial (pvlib `infinite_sheds`), con altura y albedo editables; solo si el panel es bifacial | 🟢 | M | Test: bifacial en seguidor produce 5–10 % más que monofacial |

## Fase S4 — Clima y datos del sitio (2–4 días)

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| S4.1 | Caché en disco del TMY de PVGIS por ubicación (redondeada a ~1 km). Sin conexión se usa el caché antes que el cielo despejado | 🟠 | S | Abrir un proyecto ya simulado sin internet da el mismo resultado |
| S4.2 | Cargar un **TMY propio** (CSV) desde la UI, con zona horaria explícita (por defecto `America/Argentina/Buenos_Aires`) y validación de columnas y de un año completo | 🟢 | M | Test: un CSV en hora local no corre el sol 3 h |
| S4.3 | NASA POWER como fuente alternativa seleccionable (y comparación anual con PVGIS en la pestaña Clima) | 🟢 | S | Se ve la diferencia % entre fuentes |
| S4.4 | Carga de nieve según ubicación (CIRSOC 104) en vez de un número manual | 🟢 | M | **Bloqueado:** necesita el mapa/tabla de nieve del reglamento (pendiente del usuario) |

## Fase S5 — Funcionalidades nuevas (5+ días)

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| S5.1 | Caída de tensión en el chequeo de normativa (aviso si supera el límite elegido) | 🟢 | S | Regla nueva con test |
| S5.2 | Comparador de alternativas: mismo proyecto con 2–4 combinaciones panel/inversor; tabla de kWh/kWp, CAPEX, TIR, LCOE (reusa `scenarios.py`) | 🟢 | M | Se puede elegir una alternativa y pasarla al diseño |
| S5.3 | Economía en dos monedas: equipos en USD, tarifa en ARS, tipo de cambio y su evolución; tasa real vs nominal | 🟢 | M | **Decisión del usuario:** cómo modelar inflación/devaluación |
| S5.4 | Exportar planilla de materiales y presupuesto a Excel | 🟢 | S | Archivo abre en Excel con totales correctos |

## Fase S6 — Mantenimiento (en paralelo, cuando toque esos archivos)

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| S6.1 | Partir `ui/pages/design_page.py` (≈3350 líneas) en un módulo por paso del diseño | 🟡 | L | Tests de UI siguen en verde; ningún archivo > ~800 líneas |
| S6.2 | Usar `shared/ingro_brand` (ícono, QSS, FlowLayout) y borrar las copias (punto 1.2 del plan general) | 🟡 | S | Un cambio de paleta se propaga a Solar |
| S6.3 | Cerrar el punto 0.3 del plan general ("no abre Solar desde el shell") con el log del usuario | 🟠 | S | **Pendiente del usuario:** pasar el log |

---

## Decisiones pendientes del usuario

1. S1.1: ¿asumir 1000 V para paneles sin dato (conservador) o pedir el dato obligatorio al cargar un panel?
2. S3.4: ¿se usan paneles bifaciales en proyectos reales? Si no, se posterga.
3. S5.3: cómo modelar pesos/dólares (tipo de cambio fijo, devaluación anual, todo en USD).
4. S4.4: conseguir la tabla/mapa de nieve del CIRSOC 104.
