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
| S1 Seguridad eléctrica | ✅ (2026-12-07) |
| S2 Inversores con varios MPPT | ✅ (2026-12-07; S2.4 opcional queda pendiente) |
| S3 Coherencia del modelo energético y económico | ✅ (2026-12-07) |
| S4 Clima y datos del sitio | ✅ (2026-12-11; sin nieve: ver decisiones) |
| S5 Funcionalidades nuevas | ✅ (2026-12-11) |
| S6 Mantenimiento | ✅ salvo S6.3 (pendiente del usuario) |

---

## Fase S1 — Seguridad eléctrica (2–3 días)

Hoy la app puede proponer diseños que superan límites de la ficha del panel.

| # | Tarea | Prio | Esf. | Criterio de terminado |
|---|---|---|---|---|
| ✅ S1.1 | Agregar al panel la **tensión máxima del sistema** (`max_system_voltage_v`: 1000/1500 V). Opcional en el modelo; si falta, se asume 1000 V (lo conservador) y se avisa. Editable en el editor de catálogo; columna en el navegador | 🔴 | S | Paneles viejos (catálogo y proyectos guardados) cargan sin error con 1000 V supuesto |
| ✅ S1.2 | `compute_string_limits` / `string_length_window`: el largo máximo del string respeta también la Voc en frío ≤ tensión máxima del panel. Incluir el caso en `compatibility.py` (recomendaciones) y en el mensaje de `PanelInverterMismatchError` | 🔴 | S | Test: inversor 1500 V + panel 1000 V limita el string por el panel |
| ✅ S1.3 | Agregar al panel el **fusible serie máximo** (`max_series_fuse_a`, opcional) | 🔴 | S | Igual que S1.1 |
| ✅ S1.4 | Protecciones: el fusible de string queda entre 1,5·Isc y el fusible serie máximo del panel; si no hay hueco, avisar (y sugerir menos strings en paralelo) | 🔴 | S | Test con un panel de 15 A de fusible máximo y Isc 13 A |
| ✅ S1.5 | Normativa AR: reglas `ar_string_exceeds_module_voltage` y `ar_string_fuse_exceeds_module_rating`; ambas aparecen en la memoria técnica | 🔴 | S | Tests de `test_regulations.py` |

## Fase S2 — Inversores con varios MPPT (3–5 días)

Hoy todo el inversor se trata como un único MPPT y la corriente se compara con
la corriente DC total.

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| ✅ S2.1 | Modelo `Inverter`: `n_mppt` (por defecto 1), corriente máxima de entrada y de cortocircuito **por MPPT**. Migración de catálogo/proyectos guardados sin romper nada | 🟠 | M | Proyectos viejos dan el mismo resultado que antes |
| ✅ S2.2 | Dimensionamiento: repartir strings entre MPPTs, verificar corriente por MPPT; renombrar el concepto actual (`strings_per_mppt` = strings por inversor) donde corresponda | 🟠 | M | Test: inversor de 2 MPPT × 16 A con paneles de 14 A admite 2 strings, no 1 |
| ✅ S2.3 | Unifilar, memoria y planilla de materiales muestran strings por MPPT | 🟡 | S | Dibujo y memoria coinciden con el dimensionamiento |
| S2.4 | (Opcional) Orientaciones distintas por MPPT (techos a dos aguas, este-oeste) | 🟢 | L | Simulación suma ambos planos |

## Fase S3 — Coherencia del modelo energético y económico (3–5 días)

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| ✅ S3.1 | Pérdidas de cableado DC/AC salen de la caída de tensión calculada en `system_design.py` (con opción de valor manual) | 🟠 | M | Memoria muestra la pérdida usada y su origen |
| ✅ S3.2 | Baterías: degradación anual de capacidad y **costo de reemplazo** (año y monto) en el flujo de caja, igual que los inversores | 🟠 | M | Test: aislado a 25 años incluye un reemplazo |
| ✅ S3.3 | Consumo nocturno del inversor (Pnt) restado en la producción anual | 🟡 | S | Test: producción anual baja en ≈ Pnt × horas de noche |
| ✅ S3.4 | Ganancia bifacial (pvlib `infinite_sheds`), con altura y albedo editables; solo si el panel es bifacial | 🟢 | M | Test: bifacial en seguidor produce 5–10 % más que monofacial |

## Fase S4 — Clima y datos del sitio (2–4 días)

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| ✅ S4.1 | Caché en disco del TMY de PVGIS por ubicación (redondeada a ~1 km). Sin conexión se usa el caché antes que el cielo despejado | 🟠 | S | Abrir un proyecto ya simulado sin internet da el mismo resultado |
| ✅ S4.2 | Cargar un **TMY propio** (CSV) desde la UI, con zona horaria explícita (por defecto `America/Argentina/Buenos_Aires`) y validación de columnas y de un año completo | 🟢 | M | Test: un CSV en hora local no corre el sol 3 h |
| ✅ S4.3 | NASA POWER como fuente alternativa seleccionable (y comparación anual con PVGIS en la pestaña Clima) | 🟢 | S | Se ve la diferencia % entre fuentes |
| ~~S4.4~~ | ~~Carga de nieve según ubicación (CIRSOC 104)~~ | — | — | **Descartada** (decisión 4: la app se usa solo para el diseño eléctrico) |

## Fase S5 — Funcionalidades nuevas (5+ días)

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| ✅ S5.1 | Caída de tensión en el chequeo de normativa (aviso si supera el límite elegido) | 🟢 | S | Regla nueva con test |
| ✅ S5.2 | Comparador de alternativas: mismo proyecto con 2–4 combinaciones panel/inversor; tabla de kWh/kWp, CAPEX, TIR, LCOE (reusa `scenarios.py`) | 🟢 | M | Se puede elegir una alternativa y pasarla al diseño |
| ✅ S5.3 | Economía en dos monedas: elegir USD o pesos para el análisis; equipos en USD, tarifa en pesos, tipo de cambio inicial y **devaluación anual estimada** editable (ya existe una conversión fija `_cost_to_local` en `design_page.py` que hay que reemplazar) | 🟢 | M | Test: con devaluación = inflación de tarifa, el resultado en USD no cambia |
| ✅ S5.4 | Exportar planilla de materiales y presupuesto a Excel | 🟢 | S | Archivo abre en Excel con totales correctos |

## Fase S6 — Mantenimiento (en paralelo, cuando toque esos archivos)

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| ✅ S6.1 | Partir `ui/pages/design_page.py` (≈3350 líneas) en un módulo por paso del diseño | 🟡 | L | Tests de UI siguen en verde; ningún archivo > ~800 líneas |
| ✅ S6.2 | Usar `shared/ingro_brand` (ícono, QSS, FlowLayout) y borrar las copias (punto 1.2 del plan general) | 🟡 | S | Un cambio de paleta se propaga a Solar |
| ✅ S6.4 | Borrar viento y nieve de la UI, la normativa y la memoria técnica (decisión 4) | 🟡 | S | Hecho 2026-12-07 |
| S6.3 | Cerrar el punto 0.3 del plan general ("no abre Solar desde el shell") con el log del usuario | 🟠 | S | **Pendiente del usuario:** pasar el log |

---

## Decisiones del usuario (2026-12-07)

1. S1.1: paneles sin dato de tensión máxima → se asume **1000 V** (y se avisa). ✅ aplicado.
2. S3.4: **pueden existir paneles bifaciales** → S3.4 se mantiene en el plan.
3. S5.3: el análisis económico se puede hacer **en USD o en pesos**, con **devaluación estimada** editable.
4. **Viento y nieve no se consideran en el cálculo**: la app se usa solo para el diseño eléctrico.
   S4.4 se descarta y las secciones de viento y nieve **se borran** (S6.4, hecho). El viento como
   dato del clima (gráfico mensual, temperatura de celda) se mantiene.

## Registro de cambios

- **2026-12-07 — Fase S1.** Panel: `max_system_voltage_v` (1000 V supuestos si falta) y
  `max_series_fuse_a`, editables en Catálogo → Mis paneles, visibles en la tabla y en la ficha.
  El largo máximo del string respeta la tensión del panel (`string_length_window`,
  `compute_string_limits`, recomendaciones y alternativas compatibles); los mensajes dicen si limita
  el panel o el inversor. Fusible de string comparado con el fusible serie máximo (aviso en el diseño
  eléctrico y en la referencia de protecciones). Reglas nuevas `ar_string_exceeds_module_voltage` y
  `ar_string_fuse_exceeds_module_rating`. De paso: las sugerencias de inversores ya no incluyen
  equipos CEC con tensión AC 0 (no se podían cargar). Tests: `tests/test_module_limits.py`.
- **2026-12-07 — S6.4.** Borrados viento y nieve: `engine/structural/` (CIRSOC 102 y 104, anclajes,
  verificación de la estructura), la regla de cargas estructurales, los campos de viento y nieve del
  contexto normativo y de las estructuras del catálogo, la sección de viento de la memoria técnica,
  los grupos de viento y de cargas del sitio en el paso Normativa, y el núcleo de Ingrowind del
  empaquetado. Proyectos y catálogos guardados con esos datos abren igual (se ignoran).
- **2026-12-07 — Fase S2.** Inversor: `n_mppt` (1 por defecto, como la base CEC), `mppt_max_current_a`
  y `mppt_max_isc_a` (opcionales; sin dato se reparte la corriente total). Los strings admitidos se
  limitan por la corriente de cada entrada y se reparten entre todas (`StringConfiguration.mppt_inputs`,
  `strings_by_mppt`, `max_strings_per_mppt`). `strings_per_mppt`, que contaba los strings de todo el
  inversor, pasa a llamarse `strings_per_inverter`. Fusible de string, seccionador y la regla
  `ar_dc_current_exceeds_inverter` usan los strings en paralelo de la entrada más cargada. El unifilar,
  el resumen del sistema, el diseño eléctrico, el catálogo (columnas «MPPT» y «Corriente por MPPT»,
  editor y ficha) muestran las entradas MPPT. Tests: `tests/test_multi_mppt.py`.
- **2026-12-07 — Fase S3.** *Cableado:* si el grupo «Pérdidas» no está tildado y ya hay diseño
  eléctrico, la simulación usa como pérdida de cableado DC/AC la caída de tensión de los cables
  calculados (`ElectricalDesign.wiring_loss_fractions`, ponderada por paneles e inversores) y la tabla
  de pérdidas lo aclara. *Consumo en espera:* el inversor consume Pnt cuando la potencia DC no llega a
  la de arranque (`inverter_standby_power_w`); la producción anual es neta de ese consumo y la tabla
  de pérdidas lo muestra. *Baterías:* el despacho informa la energía entregada; la vida sale de los
  ciclos equivalentes (ficha o típicos por química: LFP 6000, NMC 4000, plomo 1200) con tope de vida
  calendario (15/12/6 años), o se carga a mano en el paso Economía; los reemplazos entran al OPEX
  como los del inversor (`OpexParameters.battery_replacement_years/cost`). No se modela la pérdida
  gradual de capacidad entre reemplazos (solo el reemplazo). *Bifaciales:* cara trasera con
  `pvlib.bifacial.infinite_sheds` (`engine/simulation/bifacial.py`), solo en estructura abierta;
  bifacialidad de la ficha o 0,70 supuesta; altura 1 m (fijo) o 1,5 m (seguidor) y albedo 0,2 por
  defecto (la altura se puede pasar al motor, todavía no se edita en la interfaz). Ganancia típica
  medida: +6,9 % fijo, +5,2 % seguidor. De paso: el supuesto de reemplazo de inversores en Economía
  se mostraba sin convertir a la moneda local. Tests: `tests/test_s3_simulation.py`.
- **2026-12-11 — Fase S4.** *Caché (S4.1):* el TMY de PVGIS se guarda en `~/.ingroma_solar/cache`
  (variable `INGROMA_SOLAR_CACHE_DIR`) por ubicación redondeada a 0,01° (~1 km) y se lee antes que la
  red: un proyecto ya simulado abre sin internet con el mismo resultado; un archivo dañado o una
  carpeta sin permisos no rompen nada (se vuelve a descargar / se ignora). `load_pvgis_tmy(site,
  cache_dir=None, use_cache=True)`. *TMY propio (S4.2):* `load_custom_tmy(path, site, timezone=None)`
  interpreta `time` en hora local (por defecto la del sitio, Buenos Aires) y lo pasa a UTC; valida
  columnas, vacíos, fechas repetidas, unidades imposibles y año completo, con `WeatherFileError` y un
  mensaje de qué corregir. Botón «Usar TMY propio (CSV)…» en Clima, con elección de zona horaria.
  *NASA POWER (S4.3):* `load_nasa_power_tmy` arma un año típico de 8760 h promediando los últimos 3
  años completos (un solo año arrastra ±5 % de variabilidad), con el mismo caché; selector de fuente
  en Clima y `compare_climate_sources` (GHI/DNI/DHI y temperatura, diferencia %) con tabla y gráfico
  mensual. La fuente elegida a mano pasa a ser la del proyecto: `AppState.adopt_weather` y
  `weather_choice_serial` hacen que Diseño descarte su copia anterior. **Sin verificar contra la red
  real:** el entorno de desarrollo no llega a `power.larc.nasa.gov`; la descarga de NASA POWER se
  probó solo con respuestas simuladas con el formato de pvlib. Tests: `tests/test_climate.py` y
  `tests/test_ui_smoke.py` (4 nuevos de interfaz). Aviso: en la UI la fuente NASA y la comparación
  dependen de esa descarga; si falla, se mantiene la fuente anterior.
- **2026-12-11 — Fase S5.** *Caída de tensión (S5.1):* regla `ar_voltage_drop_exceeds_limit` (aviso)
  cuando la caída de un circuito DC o AC supera el límite elegido en el diseño eléctrico (`DesignContext.electrical`).
  De paso se corrigió un `KeyError` del dimensionado de cables: si ninguna sección con ampacidad
  conocida cumplía la caída (tendidos larguísimos) el motor elegía 400 mm², que no está en la tabla;
  ahora usa la mayor y la regla avisa. *Comparador (S5.2):* grupo «Comparador de alternativas» en el
  paso Informe: se agregan 2–4 selecciones panel/inversor (con costos editables), «Comparar» corre
  dimensionamiento, simulación y economía de cada una con los pasos del propio diseño (mismas cifras
  que un diseño manual), sin diálogos (`_batch_calculation`), marca el mejor valor de cada fila,
  informa las incompatibles y restaura el diseño del usuario; «Usar en el diseño» la aplica. La
  tabla de escenarios ahora rotula VAN/LCOE en US$ cuando corresponde y no marca «mejor» entre pesos
  y dólares. *Dos monedas (S5.3):* `engine/financial/currency.py` (`CurrencyModel`: moneda del análisis,
  tipo de cambio inicial, devaluación anual). El flujo se arma en pesos nominales con los costos
  dolarizados devaluándose (`OpexParameters.local_currency_drift`) y se convierte año a año si el
  análisis es en USD; el año 1 usa el tipo de cambio inicial (misma convención que la escalación de
  tarifa), de modo que con devaluación = escalación el resultado en USD no cambia (test). La tasa de
  descuento es en la moneda del análisis. La propuesta al cliente sigue en pesos. Memoria, planilla y
  escenarios muestran la moneda del análisis. Sin tocar nada, el comportamiento es el de antes (pesos,
  devaluación 0). *Excel (S5.4):* `engine/reports/excel.py` y botón «Planilla a Excel»: hojas
  Materiales y Presupuesto con totales, porcentajes y precio con margen como fórmulas; verificado
  abriendo el archivo con LibreOffice. Nueva dependencia opcional: `openpyxl` (extra `ui`).
  Tests: `test_currency.py`, `test_excel_export.py`, `test_regulations.py`, `test_scenarios.py` y 6 de
  interfaz en `test_ui_smoke.py`.
- **2026-12-11 — Fase S6.** *S6.1:* `ui/pages/design_page.py` (3656 líneas) se partió en un módulo por
  paso dentro de `ui/pages/design_steps/` (`calc_state`, `preliminary`, `catalog`, `consumption`,
  `sizing`, `simulation`, `economics`, `compliance`, `report`, `scenarios` y `common` con constantes
  y auxiliares). Cada paso es un mixin de `DesignPage` (sin cambios de lógica: los métodos se movieron
  tal cual, así `page.<campo>`, la persistencia de entradas y los tests siguen igual). `design_page.py`
  queda con la orquestación, el clima y el dimensionamiento (≈410 líneas); el archivo mayor es `sizing.py`
  (≈540). Los nombres que los tests parchean (`load_pvgis_tmy`, `_WeatherFetchWorker`,
  `_synthetic_clearsky_weather`) siguen en `design_page.py`. *S6.2:* verificado: Solar ya no tiene
  copias de ícono, QSS ni FlowLayout; todo sale de `shared/ingro_brand` (`apply_theme`, `ui/branding.py`
  re-exporta). Los colores sueltos que quedan son de gráficos y estados de los widgets propios.
