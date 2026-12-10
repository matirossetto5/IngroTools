# Plan de corrección — auditoría IngroCZ

**Origen:** auditoría exhaustiva de todo `ingrocz/` (5 revisiones en paralelo, cotejadas línea por línea contra CIRSOC-303-Reglamento.pdf) realizada el 2026-08-06.
**Estado:** PROPUESTA — cada fase se implementa y se valida con tests antes de pasar a la siguiente. No tocar nada de una fase posterior mientras la anterior no cierre.

Convención de prioridad: 🔴 crítica (resultado no conservador) · 🟠 robustez (falla silenciosa) · 🟡 precisión técnica a decidir · 🟢 calidad/mantenibilidad.

---

## Fase A — 🔴 Errores no conservadores (primero, sin excepción)

### A.1 — Espesor doble del solape: separar criterio de rigidez vs. resistencia
**Archivos:** [ingrocz/dominio.py](ingrocz/dominio.py) (`perfil_con_espesor_doble`), [ingrocz/verif_aplastamiento.py](ingrocz/verif_aplastamiento.py), [ingrocz/geometria_seccion.py](ingrocz/geometria_seccion.py) (`J`), [ingrocz/main.py](ingrocz/main.py) (líneas ~553/561/687/930).

- [x] **Aplastamiento (C.3.4.1):** *(ya resuelto con `factor_capas=2.0`)* dejar de usar `perfil_con_espesor_doble` para esta verificación. Calcular `Pn` con el perfil de espesor nominal `t` y **sumar** dos veces (`Pn_total = 2 · Pn(t)`), tal como exige el reglamento para almas de dos o más chapas.
- [x] **Rigidez torsional J (LTB, C.3.1.2.1):** *(2026-10-07: `calcular_correa_verificacion_empalmes` usa J_solape = 2·J(t); test `test_J_del_solape_es_el_doble_del_perfil_simple_no_ocho_veces`.)* no derivar `J` de la zona de solape desde `propiedades_brutas(perfil_con_espesor_doble(...))`. Definir explícitamente `J_solape = 2 · J(t₀)` (chapas independientes superpuestas, no monolíticas) y exponerlo como parámetro separado en vez de heredarlo del t duplicado.
- [ ] Confirmar que `A`, `Ix`, `Iy` (que sí escalan ~linealmente con t y están usados para rigidez EI del solape en `viga_continua`) siguen usando el camino de `perfil_con_espesor_doble` sin cambios — ese uso es correcto, solo J y aplastamiento están mal.
- [ ] Test de regresión: fijar el criterio esperado de J y Pn en la zona de solape con un caso numérico concreto.
- **Bloqueante:** ninguno. Es el ítem de mayor impacto — arrancar por acá.

### A.2 — Combinaciones de carga: factor `f1` vs. 0.5 fijo
**Archivo:** [ingrocz/cargas.py](ingrocz/cargas.py) (líneas ~245, ~263).

- [x] *(ya resuelto en `cargas.py`)* En A.4.3-2 y A.4.3-4, cambiar el término de `Lr` de `f1` a `0.5` fijo (el 0.5 es fijo para todo el grupo Lr/S/R, `f1` solo aplica al término `L`).
- [x] Corregir `test_f1_igual_1` en `tests/test_cargas.py`, que hoy fija el comportamiento incorrecto como esperado. *(verificado 2026-10-28: ya corregido)*
- [ ] *(BLOQUEADO: requiere el PDF de CIRSOC 101-2025)* Verificar A.4.3-5 (sismo) contra el texto exacto de **CIRSOC 101-2025** — el código incluye un término `Lr` que no está en la fórmula estándar ASCE7. Necesito que consigas el PDF de CIRSOC 101-2025 (no está en el repo) para confirmar si corresponde o hay que quitarlo.
- [x] Agregar tests que hoy faltan: A.4.3-5 y A.4.3-7 (industrial). *(2026-10-07: 6 tests nuevos en `tests/test_cargas.py`; A.4.3-5 se prueba SIN el término Lr dudoso.)*
- **Bloqueante:** el punto de A.4.3-5 depende de que consigas el texto de CIRSOC 101-2025.

---

## Fase B — 🟠 Robustez / falla silenciosa

### B.1 — Mostrar límites de validez ya calculados (no se ve nada hoy)
**Archivos:** [ingrocz/main.py](ingrocz/main.py) (`LimitesR`, `LimitesAplastamiento`), [ingrocz/verif_ltb.py](ingrocz/verif_ltb.py) (`verificar_flexion_ala_traccionada_R`), [ingrocz/informe_pdf.py](ingrocz/informe_pdf.py), [ingrocz/app.py](ingrocz/app.py).

- [x] `verificar_flexion_ala_traccionada_R` debe embeber el resultado de `verificar_limites_R` en sus `notas`, igual que ya hace `verificar_aplastamiento`. *(2026-09-25: ahora recibe `luz_m`/`geo` y embebe las 6 condiciones geométricas + `TODAS OK` en `notas`.)*
- [x] UI y PDF deben mostrar `reporte.limites_R` / `reporte.limites_aplastamiento` explícitamente (hoy se calculan y se descartan). *(2026-09-25: nueva propiedad `ReporteCorrea.advertencias_limites`, mostrada en `app.py` [label de advertencias] y en `informe_pdf.py` [portada de cada correa + `notas` de cada verificación, que antes NO se exportaban al PDF — hallazgo nuevo, ver commit].)*
- [x] Agregar el chequeo faltante de la condición (6) de C.3.1.3: longitud de solape ≥ 1.5·d en apoyos interiores (dato ya disponible en `GeometriaPortico.solapes`). *(2026-09-25: `LimitesR.solape_interior_ok`, `verif_ltb._condicion_solape_interior_ok`.)*

### B.2 — Propagar `convergio` de sección efectiva
**Archivos:** [ingrocz/seccion_efectiva.py](ingrocz/seccion_efectiva.py), [ingrocz/seccion_efectiva_debil.py](ingrocz/seccion_efectiva_debil.py), [ingrocz/verif_flexion.py](ingrocz/verif_flexion.py), [ingrocz/verif_ltb.py](ingrocz/verif_ltb.py), [ingrocz/informe_pdf.py](ingrocz/informe_pdf.py).

- [x] Que los orquestadores consulten `resultado.convergio` y, si es `False`, agreguen una nota visible en el reporte (mínimo) o lancen una alerta clara. *(2026-09-25: `verif_flexion.py` ya lo hacía; agregado a `verif_ltb.py` — `verificar_ltb`, `verificar_ltb_armada`, `verificar_flexion_ala_traccionada_R` — vía `_nota_convergencia`. Ahora también visible en el PDF, ver B.1.)*

### B.3 — Reemplazar `except Exception` genéricos que esconden bugs
**Archivos:** [ingrocz/informe_pdf.py:315](ingrocz/informe_pdf.py) (`generar_informe_proyecto`), [ingrocz/seleccion_catalogo.py:93](ingrocz/seleccion_catalogo.py), [ingrocz/app.py](ingrocz/app.py) (múltiples `except Exception` en `_calcular` y afines).

- [x] Dejar de atrapar `Exception` a secas donde escondía bugs. *(2026-10-07: en vez de una excepción de dominio nueva —que habría obligado a convertir decenas de `raise ValueError` y, en los redibujados en vivo, igual hay que atrapar los `ValueError` de parseo del formulario— se acotaron los puntos a las excepciones esperadas: `app.py` redibujado en vivo → `(ValueError, KeyError, tk.TclError)`; propuesta de espesor intermedio → `(ValueError, ArithmeticError)`; `seleccion_catalogo.py` distingue falla esperada de "Error interno" (con `logger.exception`). Los `except Exception` que quedan en `app.py` son bordes de la interfaz que ya hacen `logger.exception` + `showerror`. Sin Tkinter en este entorno, los cambios de `app.py` están compilados pero no se ejercitaron; los de `seleccion_catalogo.py` sí tienen tests.) Original: `seleccion_catalogo.py:93` se revisó y NO es un caso de swallow: el mensaje ya se guarda en `CandidatoCatalogo.error` y se muestra al usuario, `app.py:204`.)*
- [x] `informe_pdf.py`: guardar `(nombre_correa, mensaje_excepción)` en vez de solo el nombre, y mostrarlo al usuario. *(2026-09-25: `generar_informe_proyecto` devuelve `list[tuple[str, str]]` + `logger.exception`.)*
- [x] `app.py`: agregar `logging.exception(...)` antes de cada `messagebox.showerror` — ya hecho en el commit anterior (`ef29926`).
- [x] Chequeo de mecanismo (matriz singular) antes de `np.linalg.solve` en `viga_continua.resolver_viga_continua` — ya hecho en el commit anterior (`ef29926`).

### B.4 — Validación de entrada (geometría, límites Cap. B, solapes)
**Archivos:** [ingrocz/dominio.py](ingrocz/dominio.py) (`PerfilCZ.__post_init__`, `GeometriaPortico.__post_init__`), [ingrocz/ancho_efectivo.py](ingrocz/ancho_efectivo.py), [ingrocz/geometria_seccion.py](ingrocz/geometria_seccion.py) (`_anchos_planos`), [ingrocz/viga_continua.py](ingrocz/viga_continua.py) (`construir_malla_correa`), [ingrocz/io_excel.py](ingrocz/io_excel.py).

- [x] `PerfilCZ.__post_init__`: validar H,B,D,t,R > 0, B2 > 0 — ya hecho en el commit anterior (`ef29926`).
- [x] `_anchos_planos`: validar que los 4 anchos planos resultantes sean > 0. *(2026-09-25.)*
- [x] `GeometriaPortico`: validar `separacion_porticos > 0`, `separacion_correas > 0`, `n_tillas >= 0` — ya hecho en el commit anterior (`ef29926`).
- [x] Validar límites de aplicabilidad del Cap. B (b/t ≤ 60/500 según B.1.1, h/t ≤ 200 según B.1.2). *(2026-09-25: decisión tomada — ADVERTENCIA visible en reporte, no `ValueError` duro, mismo criterio que `LimitesR`/`LimitesAplastamiento` [no bloquear el cálculo por un límite de aplicabilidad de método, avisar y dejar que el proyectista decida]. `geometria_seccion.LimitesCapituloB`/`verificar_limites_capitulo_b`, expuesto en `ReporteCorrea.limites_capitulo_b` y `advertencias_limites`.)*
- [x] `construir_malla_correa`: validar que la suma de medias longitudes de solape no exceda la luz del tramo. *(2026-09-25: `ValueError` — a diferencia del punto anterior, acá el defecto es un bug de modelado silencioso (elemento descartado, hueco en la malla), no un límite de aplicabilidad a criterio del usuario.)*
- [x] `io_excel.py`: validar celdas numéricas con mensaje de fila/hoja — ya hecho en el commit anterior (`ef29926`).

---

## Fase C — 🟡 Precisión técnica a decidir con vos

Estos no son bugs claros — son puntos donde el código toma una decisión de ingeniería razonable pero no 100% literal del reglamento, o una extrapolación. Decidido con el usuario el 2026-09-25 (los 4 ítems, criterio recomendado aceptado en los 4 casos):

- [x] **`ro_centro_corte`** ([verif_ltb.py](ingrocz/verif_ltb.py)) incluía `y0²` además de `x0²` en ejes LOCALES — el reglamento pide `x0²` en ejes PRINCIPALES. Decisión: sacar `y0²` y quedar estrictos al artículo. *Implementación real: no bastaba con borrar `y0²` a secas (mezclaba `x0` local con `rx/ry` en ejes principales, dando un resultado peor que el anterior) — se rota `(x0,y0)` a los ejes principales con `bruta.theta_p` antes de quedarse con la componente x. Verificado numéricamente: para Z anidable el efecto NO es marginal como se pensaba (ro bajó ~2,6% en el caso de prueba), y se validó el signo de la rotación cruzando contra `I_max`/`Ixy` independientemente calculados. Test: `test_ro_centro_corte_rota_x0_y0_a_ejes_principales`, `test_ro_centro_corte_perfil_C_no_cambia`.*
- [x] **`Se` en flexión** ([verif_flexion.py](ingrocz/verif_flexion.py)): revisado — ya es literal al artículo (Se de la fibra comprimida, fijada por el llamador según el sentido físico real de la carga en cada verificación normativa; no hay ningún punto del código donde el lado quede ambiguo dentro de una misma verificación). Cerrado sin cambios de código.
- [x] **Signo de M en el apoyo** ([main.py](ingrocz/main.py), `_reaccion_gobernante`): antes se descartaba el signo y se elegía el ala efectiva de C.3.5 comparando `|M_pos_max|` vs `|M_neg_min|` (máximos GLOBALES de toda la correa). Corregido: `_reaccion_gobernante` ahora devuelve también `M_en_apoyo_con_signo` (signo real en la sección que gobierna la reacción), y `ef_apoyo` se elige con ese signo. Test de regresión que fuerza divergencia entre ambos criterios (con perfil Z anidable asimétrico para que sea numéricamente distinguible): `test_interaccion_aplastamiento_usa_signo_real_no_maximos_globales`.
- [x] **`seccion_efectiva_debil.py`** (eje débil): se agregó `ADVERTENCIA_EJE_DEBIL` en las `notas` de `verificar_interaccion_biaxial` (`verif_interacciones.py`) — antes solo constaba en el docstring del módulo, invisible en el reporte/PDF entregable; ahora viaja con `notas`, que la Fase B ya hizo visible en UI y PDF. Pendiente (no resuelto acá, fuera de alcance de un fix de código): conseguir una segunda fuente de verificación numérica para el eje débil — depende de material externo (ejemplo AISI resuelto), ver Fase D.

---

## Fase D — 🟢 Calidad / mantenibilidad (cuando A, B y C estén cerradas)

- [ ] Decidir destino de `ingrocz/io_excel.py`: ¿vía alternativa soportada o legado a retirar? *(pendiente — decisión de producto. Hechos: la UI no lo usa; solo sus 8 tests y `demo.py`; ya documentado como "vía alternativa" en su docstring.)*
- [ ] Decidir si se implementa DSM o se da de baja del diseño. *(pendiente — decisión de alcance. El documento de arquitectura ya refleja que NO está implementado. Es complementario y no normativo, así que no afecta si un perfil verifica.)*
- [x] Renombrar `unidades.G` (gravedad) para no colisionar con `Acero.G` (módulo de corte) — ya hecho en el commit anterior (`ef29926`, ahora `GRAVEDAD_NORMAL`).
- [x] Renombrar variables cruzadas en `geometria_seccion.py` (`Ixx0`/`Iyy0` acumulan lo contrario de lo que su nombre sugiere). *(2026-09-25: el problema real estaba en `_aporte_segmento` — sus variables locales `ix`/`iy`/`ixx`/`iyy` sonaban a "van directo a Ix/Iy" pero alimentan Qy/Qx/Iyy/Ixx respectivamente (Iy usa x², no "xx"). Renombradas a `sx`/`sy`/`sxx`/`syy`/`sxy` [por lo que integran, no por el eje al que "suenan"] y comentado el mapeo en el punto de uso. `Ixx0`/`Iyy0` en sí ya estaban bien nombrados respecto de `Ix`/`Iy` finales.)*
- [x] Escritura atómica en `proyecto.guardar_proyecto` (archivo temporal + `os.replace`). *(2026-09-25.)*
- [x] Tests directos para `ingrocz/app.py` (hoy sin cobertura) — al menos `_entrada_comun`/`_construir_entrada`/`_caso_por_defecto`, que no dependen de Tkinter. *(2026-09-25: `tests/test_entrada.py` — prueba directamente `ingrocz/entrada.py` [donde vive esta lógica, sin Tkinter] en vez de importarla indirectamente vía `app.py`; de paso, `tests/test_informe_pdf.py` importaba `_caso_por_defecto`/`_construir_entrada` desde `app.py`, arrastrando Tkinter innecesariamente — corregido para importar de `entrada.py` directo, así toda la suite corre sin Tkinter instalado.)*
- [ ] *(BLOQUEADO: requiere material del usuario)* Conseguir 1-2 ejemplos numéricos resueltos (AISI Cold-Formed Steel Design Manual, con conversión de unidades) y agregar tests de regresión que anclen `Mn`/`Vn`/`Pn`/`Ix_efectivo` contra esos valores — hoy toda la validación es por consistencia interna/simetría, salvo `torsion_seccion.py`. *(pendiente — necesita conseguir el material de referencia, no es un fix de código.)*

---

## Fase E — Segunda auditoría (2026-10-20)

- [x] 🔴 **J del solape en LTB:** la corrección de A.1 solo guardaba J = 2·J(t) en el reporte; `verificar_ltb` recalculaba desde el perfil de espesor 2t (J ×8, hasta +43% de Mn). Ahora `_construir_reporte` pasa `bruta`/`torsion` a las verificaciones de LTB. Test: `test_ltb_del_tramo_con_empalme_usa_J_doble_no_ocho_veces`.
- [x] 🟡 **Tillas como apoyo del plano débil:** antes el eje débil se resolvía apoyado solo en pórticos (las tillas no cambiaban My ni la flecha débil). Ahora son apoyos simples en el plano débil (`construir_malla_correa(apoyos_en_tillas=True)`); la flecha débil se compara contra Lu/150.
- [x] 🔴 **C.5.2.1 con Mnx de C.3.1 completo:** la interacción biaxial usaba solo C.3.1.1 (sección arriostrada). Ahora toma la menor entre φb·Mnx (C.3.1.1) y la resistencia de diseño por LTB del ala comprimida de esa sección (`Mdx_ltb`). *Criterio tomado de AISI S100 C5.2.1 (base de CIRSOC 303) — confirmar contra el texto de CIRSOC 303 C.5.2.1 cuando esté disponible el PDF.*
- [x] 🟠 **Misma regla de entrada en todos lados:** `entrada.validar_entrada` (armado no soportado con empalme/vanos intermedios) la usan Calcular, el PDF (antes calculaba el perfil simple en silencio) y la propuesta de catálogo. Las Z quedan continuas con al menos 2 luces.
- [x] 🟠 **Propuesta de catálogo = Calcular:** con solapes usa `calcular_correa_verificacion_empalmes` (reporte del tramo más exigido) y respeta el armado.
- [x] 🟢 **Interfaz:** indicador TUBO; propuestas en segundo plano con avance y Cancelar; aviso de cambios sin guardar (Salir/Nuevo/Abrir); una sola ventana por correa.
- [x] 🟢 **Etiquetas de M−** por ala comprimida, no "succión" (en continuas suele ser gravedad sobre apoyo).
- [x] 🟢 **Peso por metro único:** `geometria_seccion.peso_lineal_kg_m` (desarrollo exterior × t × ρ, criterio de la planilla de la empresa) en estudio y propuesta.
- [x] 🟡 **Factor de viento (CIRSOC 102-2025):** *(2026-10-28)* Ingrowind entrega W a nivel ÚLTIMO (Kd incluido, factor de carga 1,0, Apéndice B). Ahora el nivel de W es una opción del caso (pestaña Cargas → «Nivel de la carga de viento W cargada»: 1,6 / 1,5 = servicio, 1,0 = último). Con 1,0: A.4.3-4/-6 llevan 1,0·W, la W acompañante 0,5·W y las combinaciones de servicio 0,6·W. **El valor por defecto sigue siendo 1,6** (compatibilidad con casos guardados); decidir si pasa a 1,0.
- [x] 🟢 **Cargas por m² de superficie de cubierta:** documentado (antes el texto decía proyección horizontal y el código no aplicaba cos θ).
- [x] 🟡 **Corte del eje débil** por las alas (C.3.2.1 aplicado a cada ala, con advertencia de extensión).
- [x] 🟡 **C.3.3 con M y V concurrentes** (misma combinación y sección), antes M máximo + V máximo.
- [x] 🟡 **Factor R, condición (3)** con la altura total H/t.
- [x] 🟡 **Aplastamiento** solo con reacciones de apoyo (compresión); el levantamiento no aplasta el alma.

### Funcionalidades nuevas (2026-10-20)

- [x] Diagramas del plano débil y deformadas (pestaña Diagramas con selector de plano; páginas nuevas en el PDF).
- [x] Estudio de correas, perfiles de stock y proyectos predefinidos desde el menú Herramientas.
- [x] Resumen y cómputo de materiales del proyecto (`resumen_proyecto.py`, cantidad por correa), en la interfaz, en Excel y como primera página del PDF.
- [x] Sobrecarga de uso L alternada por vanos en correas continuas (activada por defecto; no afecta correas sin L).
- [x] Cb calculado por segmento entre tillas — opcional (casilla en Configuración), el criterio fijo sigue siendo Cb = 1.

---

## Orden de trabajo sugerido para mañana

1. Fase A completa (A.1 y A.2, salvo la parte de A.4.3-5 que depende de que consigas CIRSOC 101-2025).
2. Fase B.1 y B.2 (mostrar límites + convergencia) — bajo esfuerzo, cierra el hueco de "falla silenciosa" más visible.
3. Fase B.3 y B.4 (excepciones + validación de entrada) — más extenso, tocar módulo por módulo con tests.
4. Repasar juntos la Fase C antes de tocar código (son decisiones, no fixes mecánicos).
5. Fase D al final, sin apuro.

---

## Fase F — Tercera revisión (2026-10-28)

- [x] 🟠 Nivel del viento editable (ver Fase E, último ítem) con combinaciones de servicio coherentes (0,6·W con W último).
- [x] 🟠 Coma decimal en los campos numéricos de la interfaz (`6,5`) y mensaje que nombra el campo.
- [x] 🟡 `predefinidos.carpeta_predefinidos()` ya no crea la carpeta al listar/leer (solo al guardar).
- [x] 🟡 `guardar_proyecto`: un fallo al borrar el temporal ya no tapa el error original.
- [x] 🟡 Humo de la interfaz (`tests/test_ui_humo.py`; desde 2026-12-10 sobre PySide6, offscreen, sin xvfb).
- [x] 🟡 `requirements.txt` y `requirements-dev.txt`.
- [ ] 🟠 **φv constante (0,95)** en `verif_corte.py`: AISI S100 distingue φv según h/t (0,95 / 0,97 / 0,90, según la edición). 98 de los 184 perfiles C del catálogo con F-24 tienen h/t > √(E·kv/Fy). *Pendiente: contrastar con el texto de CIRSOC 303 C.3.2.1.*
- [ ] 🟡 Límite de flecha personalizado (hoy solo L/150 y L/300).
