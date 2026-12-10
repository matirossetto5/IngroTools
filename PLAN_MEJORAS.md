# Dónde quedamos (actualizado 2026-10-07)

**Rama de trabajo:** `claude/wizardly-sagan-7vrf1w`, PR abierto: [matirossetto5/IngroTools#9](https://github.com/matirossetto5/IngroTools/pull/9). Seguir empujando a esa rama; no crear otro PR.

| Fase | Estado |
|---|---|
| 0 Verificaciones | ✅ (falta cerrar con el usuario por qué no abre Solar desde el shell: ahora el shell muestra el error) |
| 1 Base común | ✅ |
| 2 Solar + viento | ❎ retirada (2026-12-07): Solar queda solo para el diseño eléctrico; el viento sobre paneles sigue en Ingrowind |
| 3 Ingrohydra | ✅ |
| 4 IngroCZ | ✅ parcial: bloqueado por material del usuario (ejemplos AISI, CIRSOC 101-2025) y 2 decisiones de producto |
| 5 Fundar | ✅ UI PySide6 completa (proyectos, base combinada, plano de replanteo); el shell la abre; Tkinter retirada (2026-10-08) |
| 6 Ingrowind | 🟡 puntos 1, 2, 3 y 4 hechos (UI PySide6 con 8 pestañas, con cúpulas y abovedadas, Tkinter retirada, enlaces al reglamento); 5 (norma 102-2005 + comparador) hecho para Edificio SPRFV (2026-12-10; faltan C&R y demás tipologías) y falta 6 (revisión técnica externa) |
| 7 Entrepisos (ex Losetas) | 🟡 tests, seguridad del servidor y de la clave, CI y documentación hechos; decidido mantener la web en Qt; renombrada «Entrepisos» (2026-10-21): solo catálogo SHAP (ficha LHP rev. 0.7, VIBROCOM retirado) y steel deck Alcor 75 (tablas del manual + verificaciones teóricas en la memoria); faltan Pe y secciones reales de SHAP (no vienen en la ficha); φ = 0,9 decidido |
| 8 Producto | ⏳ opcional |
| 9 Memorias e interfaz comunes | 🟡 motor común (`shared/ingro_brand/memoria`) y ventana estándar (`ventana`) hechos; Ingrohydra, Ingrowind, Fundar, Solar e IngroCZ (informe e interfaz PySide6) y Entrepisos (ventana con marca y memoria PDF/Word/texto por el motor común; interfaz web propia) adoptados (2026-12-10); cerrada la Fase 9 salvo decisiones de producto |

**Contraste con la calculadora web «CIRSOC Viento» (2026-12-09):** ver
`Ingrowind/estado/13-contraste-cirsoc-viento-web.md`. Se corrigieron el aviso de V (> 70 m/s saltaba con ciudades
del propio reglamento), el Kd de silos (0,85 → 1,0) y la curva positiva de C&R de vertiente única 5.3-5A/B;
se agregaron la clasificación de cerramiento desde aberturas y G/Gf elegible en la pestaña SPRFV. Los tres valores
dudosos se releyeron en el PDF el mismo día: Kd de silos y umbrales de cerramiento confirmados, y 5.3-5B corregida
a +0,4 → +0,3 (sección 5 de ese archivo).

**Próximo paso sugerido:** Fase 6, punto 5 (comparador CIRSOC 102-2005 vs 2025: necesita datos de la edición 2005 que
no están en el repo) o decidir los puntos abiertos de Losetas (`NOTAS_TECNICAS.md`). Punto 6 de la Fase 6 (revisión técnica externa): lo hace una persona; ver las
dudas acumuladas en `Ingrowind/estado/`.

**Pendientes del usuario:**
1. Revisor técnico de los valores del CIRSOC 102-25 sin verificar (Fase 6).
2. Ejemplos resueltos del manual AISI y PDF de CIRSOC 101-2025 (Fase 4).
3. Decidir: `io_excel.py` de IngroCZ (conservar/retirar), DSM (implementar/dar de baja),
   Losetas (web o PySide6), comercialización (Fase 8).
4. Probar en su máquina: abrir Solar desde el shell (si falla, pasar el mensaje o
   `%TEMP%\ingroma_logs\ingroma_solar.log`).

**Notas técnicas para retomar:** Bash anda; Qt funciona headless en el entorno de la sesión
(`QT_QPA_PLATFORM=offscreen`, y `QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --disable-gpu"` para
los tests de Solar). Las pruebas con interfaz Tkinter no se pueden correr ahí (falta `tkinter`).

---

# Plan de mejoras — Plataforma INGROMA

Origen: análisis módulo por módulo (2026-10-07). Cada fase se implementa y se
valida (tests o prueba manual) antes de pasar a la siguiente. Prioridad:
🔴 resultado incorrecto/no conservador · 🟠 riesgo o falla silenciosa ·
🟡 deuda técnica · 🟢 mejora/producto.

Estimación de esfuerzo: S (≤½ día) · M (1–3 días) · L (más de 3 días).

---

## Fase 0 — Verificaciones y cierre inmediato (1–2 días)

| # | Tarea | Prio | Esf. | Criterio de terminado |
|---|---|---|---|---|
| 0.1 | Sincronizar la copia local con la rama `claude/wizardly-sagan-7vrf1w` (el fix del lanzador del shell ya está en remoto) | 🟠 | S | `git status` limpio |
| 0.2 | Probar el fix del shell: abrir cada módulo desde el shell; forzar un fallo (renombrar una dependencia) y ver el aviso + log en `%TEMP%\ingroma_logs` | 🟠 | S | Se ve el error en vez de "no pasa nada" |
| 0.3 | Averiguar la causa real de "no abre Ingroma Solar" con ese log (`python -m ui.app` en `Ingroma Solar/`) | 🔴 | S | Ingroma Solar abre desde el shell |
| 0.4 | **IngroCZ Fase A**: confirmar si A.1 (espesor doble en aplastamiento y J) y A.2 (f1 vs 0,5 en combinaciones) están corregidos; si no, corregirlos con tests | 🔴 | M | Casillas tildadas y tests de regresión |
| 0.5 | Fundar: advertir en la pestaña "Cargas" que calcula con datos por defecto (o ocultarla) hasta migrar "Geometría y datos" | 🔴 | S | El usuario no ve VERIFICA/NO VERIFICA sobre datos que no cargó |

## Fase 1 — Base común del monorepo (2–4 días) — ✅ hecha (2026-10-07)

| # | Tarea | Prio | Esf. | Criterio |
|---|---|---|---|---|
| 1.1 | CI (GitHub Actions): correr los tests de cada módulo en jobs separados (Solar, Hydra, Wind, CZ, Fundar) | 🟡 | M | PR muestra estado por módulo |
| 1.2 | Ingroma Solar usa `shared/ingro_brand` (ícono, QSS, FlowLayout) y se borran sus copias | 🟡 | S | Un cambio de paleta se propaga a Solar |
| 1.3 | Chequeo de dependencias al arrancar en cada módulo (mensaje claro con el comando de instalación) | 🟠 | S | Módulo sin dependencia → mensaje, no cierre mudo |
| 1.4 | Shell: evitar abrir dos veces el mismo módulo (traer al frente o avisar) y mostrar "en ejecución" en la tarjeta | 🟢 | S | Doble clic no abre 2 instancias |
| 1.5 | Shell: botón/enlace "Ver log" en la tarjeta del módulo | 🟢 | S | Abre `ingroma_logs/<modulo>.log` |
| 1.6 | Revisar `Ingrowind/Zonda/`: quitar del repo lo que sea de terceros o documentar licencia | 🟡 | S | Nada voluminoso o sin licencia versionado |
| 1.7 | Actualizar README y `CLAUDE.md` de Ingrohydra (hoy dice que la UI principal es Tkinter) | 🟡 | S | Documentación coincide con el código |

## Fase 2 — Ingroma Solar + Ingrowind: un solo cálculo de viento — ❎ retirada (2026-12-07: Solar sin viento ni nieve)

Hecho: comparación (`Ingroma Solar/docs/comparacion_viento_cirsoc102.md`), adaptador `wind_cirsoc102.py`, función vieja obsoleta, tests. Pendiente: integrarlo en la UI/memoria de Solar (hoy ningún flujo usa presión de viento).

1. Comparar `Ingroma Solar/engine/structural/wind_load.py` con `Ingrowind/viento102/paneles_solares/` para los mismos casos (techo bajo perfil, techo paralelo, terreno). Registrar diferencias.
2. Decidir (con el responsable técnico) la fuente única: recomendado Ingrowind (CIRSOC 102-25 trazable).
3. Exponer el núcleo `viento102` como paquete importable desde Solar (sin romper la regla de procesos separados: dependencia de código vía `pip install -e`, no import cruzado de carpetas).
4. Reemplazar o contrastar `wind_load.py` y agregar tests con casos resueltos.
5. Criterio: la memoria de Solar cita artículo y figura del CIRSOC 102-25.

## Fase 3 — Ingrohydra (2–4 días) — ✅ hecha (2026-10-07)

Notas: `gui/` retirada tras cerrar 4 brechas de paridad. Lluvias estimadas: no se pudieron verificar sin datos IDF oficiales; quedan señaladas en la interfaz y en `Ingrohydra/docs/lluvias_a_verificar.md` (18). Presión: sin memoria/Word todavía.

1. Retirar `gui/` (Tkinter) una vez confirmado que `ui/` cubre todo; mover lo reutilizable (`mathmarkup`, etc.) a donde corresponda.
2. Verificar valores de lluvia marcados como `estimado=True` contra curvas IDF locales y actualizar `datos/intensidad_lluvia.py`.
3. (Funcionalidad) Conducciones a presión: Darcy-Weisbach con Moody, usando `datos/rugosidad.py` y `datos/viscosidad.py`; con tests contra ejemplo resuelto.

## Fase 4 — IngroCZ (3–6 días) — ✅ parcial (2026-10-07)

Hecho: A.1/A.2 (Fase 0), B.3 (excepciones acotadas), tests de A.4.3-5/A.4.3-7, documentación de estado. **Bloqueado por material externo**: ejemplos AISI resueltos y CIRSOC 101-2025. **Decisiones de producto pendientes**: destino de `io_excel.py` y DSM. La migración a PySide6 queda para después de Ingrowind.

1. Cerrar Fase B.3 (excepción de dominio en lugar de `except Exception`).
2. Conseguir 1–2 ejemplos resueltos (AISI Cold-Formed Steel Design Manual) y anclar `Mn`, `Vn`, `Pn`, `Ix_efectivo` con tests.
3. Conseguir CIRSOC 101-2025 y resolver A.4.3-5 (sismo) y tests faltantes A.4.3-5/A.4.3-7.
4. Decisiones de producto: destino de `io_excel.py`; DSM implementar o corregir `ARQUITECTURA_FASE0.md`.
5. Migrar a PySide6 después de Ingrowind (misma plantilla de página y tablas).

## Fase 5 — Ingroma Fundar: migración a PySide6 (2–3 semanas) — ✅ completa (2026-10-08)

Hecho: estado compartido (`EstadoFundacion`), «Geometría y datos» con esquemas, Cargas sobre datos reales, Vista 3D, Cómputos, Informe (+PDF/Word), esquema de cargas y base combinada y gestión de proyectos con plano de replanteo (UI PySide6 completa; el shell abre Fundar como «Disponible»). Tkinter retirada el 2026-10-08.

Orden: (1) decidir modelo de estado compartido entre pestañas (recomendado: objeto de estado con señales Qt) → (2) Geometría y datos + esquema en `QPainter` → (3) Vista 3D (`FigureCanvasQTAgg`) → (4) Cómputos → (5) Informe (widget de texto enriquecido como en Ingrohydra) → (6) `app_combinada` y `proyectos`. En cada paso: `cargas_page.py` deja de usar `campos_por_defecto()` cuando exista el formulario real; tests offscreen por pestaña. Al terminar, el shell marca Fundar como "Disponible" y se retira `fundar/ui/`.

## Fase 6 — Ingrowind (3–6 semanas, por tipologías)

1. ✅ Partir `ESTADO_PROYECTO.md` en un índice + un archivo por bloque (`Ingrowind/estado/`, 2026-10-08).
2. ✅ GUI para las tipologías que tenían solo núcleo (2026-10-08): una pestaña por tipología en `Ingrowind/ui/` — edificio SPRFV, edificio C&R (Partes 1 y 2, todas las formas de cubierta), cartel, cubierta aislada, silos/tanques, paneles solares y otras estructuras. Quedan fuera: chimeneas, tanques, carteles abiertos y torres (Figs. 4.5-1 a 4.5-3, sin núcleo).
3. ✅ Migrar la ventana de Tkinter a PySide6 y retirarla (2026-10-08): `Ingrowind/ui/` reemplaza a `gui/gui_edificio.py` (borrado; sigue en el historial de git); `main.py` y `Calcular_Edificio.bat` abren la interfaz PySide6 y se conserva el registro de errores en `~/.ingrowind/errores.log`.
4. ✅ (a verificar con el PDF real) Enlaces a la página del PDF por cada `Art.`/`Fig.`/`Tabla` citado: clic en los reportes y doble clic en las tablas; ver `Ingrowind/estado/00-enlaces-al-reglamento.md`.
5. 🟡 (2026-12-10) Norma CIRSOC 102-2005 elegible + comparador 2005/2025 para **Edificio SPRFV** (selector en la pestaña, pestaña «Comparación», `viento102/edificio_sprfv_2005/`); ver `Ingrowind/estado/14-norma-2005-y-comparador.md`. Faltan C&R y el resto de las tipologías.
6. **Revisión técnica externa** de los puntos sin verificar: discrepancia fórmula/tabla en silos (Art. 5.10.2), extrapolación del Art. 2.4.4 (voladizos SPRFV), figuras leídas por píxeles (5.3-6, 5.4-1, 5.10-2/3/4). Hasta entonces, advertencia visible en el reporte.

## Fase 7 — Losetas Pretensadas — 🟡 casi (2026-10-09)

1. ✅ Tests de la lógica de cálculo: `utils/calculations.test.ts` (vitest, 44 casos con valores calculados a mano; verificados con mutaciones) y `npm test`. Los puntos a revisar del cálculo están en `Ingroma-Losetas-Pretensadas-main/NOTAS_TECNICAS.md` (φ = 1 en flexión, propiedades de sección estimadas, Mn = 1,6·Madm).
2. ✅ Decidido (2026-10-09): se mantiene la web en ventana Qt por ahora (razones y condiciones de reevaluación en el README del módulo).
3. ✅ Clave de Gemini: el bundle no la contiene (test), solo se inyecta `GEMINI_API_KEY` (antes se entregaba todo `.env.local` a la página) y el riesgo de distribuir una clave propia quedó documentado en el README (para terceros: clave de cada usuario o proxy).
4. ✅ Servidor local: escucha solo en 127.0.0.1, sirve solo `www/` (traversal, `.env.local`, código fuente → 404), ahora sin listado de carpetas y solo lectura; `tests/test_run_local.py`.
5. ✅ CI: job «Losetas Pretensadas» (vitest, `npm run build` + comprobación de que `www/` está al día, pytest del lanzador).
6. ✅ (2026-10-21) Renombrada **Entrepisos**. Losas huecas: solo SHAP (SHAP 30/60/120, ficha LHP rev. 0.7: series por línea, mortero, Madm con capa de SHAP 30, longitudes estándar, recomendaciones de capa y montaje); VIBROCOM retirado. Nuevo sistema **steel deck Alcor 75** (manual 2025): tablas de sobrecarga admisible con y sin conectores, longitud sin apuntalar y puntales, más flexión, corte y flecha teóricos (SDI C-2017 / CIRSOC 201) en la memoria. Se corrigió la impresión de las memorias (salían en blanco).
7. ✅ (2026-10-21) φ = 0,9 en flexión; voladizos (SHAP y steel deck); vibraciones DG11 del steel deck; pestaña «Buscar y comparar»; datos del proyecto, firma y casos guardados; memorias con coma decimal; asistente de IA en steel deck.
8. ✅ (2026-10-21) Cómputo de materiales por m² (panel, memoria y comparación), con superficie y desperdicio para el total de obra.
9. ✅ (2026-10-21) Análisis económico (lista de precios del usuario con planilla CSV, costo por m² y de obra, buscador por costo); esquemas del caso y detalles constructivos de la ficha SHAP y de Alcor 75 (detalles rev. 22 y guía rápida) en el panel y la memoria; panel de datos con scroll propio e índice de secciones.

## Fase 9 — Memorias e interfaz comunes (en curso, 2026-12-10)

Decidido: un único motor de memoria con el formato de Ingrowind. Hecho: modelo `Memoria`/`Bloque`, PDF (documento
movido desde Ingrowind), Word, HTML y texto; barra de marca, identificación, `PanelExportar` y visor; Ingrohydra
(4 pestañas + memoria completa) e Ingrowind (PDF común, Word/texto por puente; barra de identificación en vez del
diálogo «Datos de la obra»). Fundar: PDF y Word (zapata, combinada, proyecto con plano y cómputos) por `fundar/reporte/comun.py`; reportlab y `mathtext_flow` retirados; el logo del cliente (`logo_path`) ya no va en la carátula. Pendiente, de a una herramienta:
Solar: PDF y Word de la memoria técnica por `engine/reports/technical_common.py` (gráficos SVG rasterizados con QtSvg; el HTML y la propuesta comercial siguen igual). IngroCZ: informe por el motor común e interfaz migrada a PySide6 en `ingrocz/ui_qt/` (Tkinter retirada). Entrepisos: `utils/memoria.ts` (vitest) arma la memoria neutra de SHAP y steel deck; `run_local.py` la pide a la página, `memoria_web.py` la pasa al motor común y el menú Archivo exporta PDF/Word/texto (con los esquemas SVG del caso, rasterizados con QtSvg, y los detalles de catálogo). Ingrohydra: la pestaña «Presión» también tiene memoria (pantalla, PDF, Word y texto, y entra en la memoria completa). Pendiente en
Ingrowind: el PDF, el Word y el texto de cada tipología salen del mismo contenido por el motor común, con las vistas 3D en su paso (`Pagina.memoria_comun`; el SPRFV de Edificio conserva su PDF propio con planta de zonas y suma las vistas 3D al Word). Fase 9 cerrada.

## Fase 8 — Producto (opcional, según estrategia)

- Ingroma Solar etapa 13: API (FastAPI) + frontend web, multiusuario y licencias. Solo si se decide comercializar.
- Evaluar embeber módulos en pestañas dentro del shell una vez que todos sean PySide6.
- Instalador único de la plataforma (hoy solo Solar tiene empaquetado).

---

## Dependencias entre fases

```
Fase 0 ──► Fase 1 ──┬─► Fase 2 (Solar+Wind)
                    ├─► Fase 3 (Hydra)
                    ├─► Fase 4 (CZ) ──► (usa plantilla de Fase 6)
                    └─► Fase 5 (Fundar) ──► Fase 6 (Wind GUI) ──► Fase 8
                    Fase 7 (Losetas) en paralelo
```

## Decisiones que necesito de vos

1. ¿Retiramos `gui/` de Ingrohydra y `fundar/ui/` al terminar cada migración, o se conservan?
2. ¿Fuente única de viento para Solar: Ingrowind (recomendado)?
3. ¿Quién hace la revisión técnica de los valores del reglamento sin verificar?
4. ¿Se comercializa (Fase 8) o es solo uso interno?
5. ¿Se mantiene Losetas como web o se reescribe en PySide6?

## Riesgos

- Trabajar por tipología en Ingrowind y por pestaña en Fundar es largo; conviene entregar por etapas usables, no al final.
- Cambios de cálculo (Fases 0.4, 2) pueden modificar resultados vigentes: documentar el antes y el después en cada caso.
