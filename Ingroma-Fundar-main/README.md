# Ingroma Fundar

Aplicación de escritorio (Python) para el **cálculo y dimensionamiento de fundaciones**
según reglamentación **CIRSOC**, con fundamentación normativa trazable de cada resultado.

## Estado — Módulo de ZAPATA AISLADA: COMPLETO ✔

- [x] Entorno y estructura base
- [x] Núcleo: parámetros, unidades, convención, geometría, suelo, solicitaciones
- [x] Paso previo §4: traslado de esfuerzos + presiones (kern, despegue uniaxial y biaxial)
- [x] Bloque A — geotécnicas (servicio): A.2 capacidad (directa o Vesić/Meyerhof), A.3 vuelco,
      A.4 deslizamiento, **A.5 asentamientos** (inmediato + consolidación, opcionales por
      componente), A.6 despegue
- [x] Bloque B — estructurales (mayoradas), CIRSOC 201-2025:
  - B.1 altura útil (13.3.1.2) + recubrimiento mínimo (Tabla 20.5.1.3.1)
  - B.2 corte 1 dir (13.2.6.2a / 22.5)
  - B.3 punzonado biaxial (22.6.5.2 con λs=1.0 / 13.2.6.2b; transferencia γv/Jc art. 8.4.4);
    el perímetro crítico se recorta por los bordes de la base, así que las columnas de
    **medianera/lindero** (a menos de d/2 del borde) se calculan con 3 lados (borde) o
    2 lados (esquina), con las expresiones de Jc del ACI 318 (Fig. R8.4.4.2.3) y el
    momento por la excentricidad entre el centroide de la columna y el de la sección
  - B.4 flexión (22.3/22.2.2.4/13.2.7.1) + distribución en franja central para bases
    rectangulares (art. 13.3.3.3)
  - B.5 cuantía mínima (8.6.1.1)
  - B.6 anclaje en tracción (25.4.2)
  - B.7 transferencia columna-base: aplastamiento (22.8.3.2), armadura de espera (16.3.4.1),
    corte-fricción (22.9.4), anclaje en compresión de dowels (25.4.9)
  - B.8 separación de armadura: máxima (8.7.2.2) y mínima (25.2.1)
- [x] Bloque C — tronco de columna (pedestal), sobre la misma sección de la columna:
  - C.1 recubrimiento del tronco (Tabla 20.5.1.3.1)
  - C.2 cuantía longitudinal mínima/máxima 1%-8% (10.6.1.1); alternativa: pedestal de
    hormigón simple sin armar (Cap. 14) si no se carga armadura longitudinal
  - C.3 cantidad mínima de barras (10.7.3.1)
  - C.4 separación de armadura longitudinal (25.2.1), sobre la distribución real de
    barras alrededor del núcleo de la sección
  - C.5 separación de estribos (25.7.2)
  - C.6 empalme por yuxtaposición espera-tronco: compresión (25.5.5.1) y tracción
    Clase B (25.5.2.1)
  - C.7 flexocompresión biaxial: diagrama de interacción por bloque rectangular
    (22.4.2/22.2.2.4) combinado con carga recíproca de Bresler
  - C.8 esbeltez (6.2.5, columna corta)
  - Las comprobaciones del tronco (Bloque C) son **opcionales**: la casilla
    «Verificar tronco (Bloque C)» permite elegir si se corren o no
    (`verificar_tronco` en `calcular_zapata`/`calcular_base_combinada`).
    Destildada, el tronco se sigue considerando para el peso propio
    (vuelco y levantamiento B.9), el dibujo y el cómputo, pero no se verifica
    estructuralmente.
- [x] Pipeline `calcular_zapata` (enruta servicio→A, última→B, y C si hay tronco) +
      memoria de cálculo (texto y PDF)
- [x] Interfaz de escritorio (PySide6): `run_ui_qt.py`
- [x] Bases excéntricas (medianera/lindero): columna corrida hacia un lado o una esquina de
      la base, indicando el lado y la distancia al borde (`columna_excentrica` en
      `fundar/core/geometria.py`; selector "Excentricidad" en la UI)
- [x] Proyectos con varias fundaciones, persistidos en JSON (`fundar/core/proyecto.py`,
      pantallas `fundar/ui_pyside/inicio.py` y `fundar/ui_pyside/ventana_proyecto.py`)
- [x] **Plano de replanteo (grilla de ejes) por proyecto**: se ingresan las
      separaciones entre ejes en X e Y (luces, en metros; ejes rotulados
      A, B, C… en X y 1, 2, 3… en Y) y en cada intersección se asigna, con un
      clic, una de las fundaciones del proyecto (`Grilla` en
      `fundar/core/proyecto.py`, pestaña "Plano de fundaciones" en
      `fundar/ui_pyside/pages/grilla_page.py`). El plano se dibuja
      (`fundar/reporte/grilla.py`) y se agrega al informe del proyecto
      (PDF/Word) junto con el cómputo (cantidad de cada fundación). El panel
      permite **zoom in/out y escalar la vista** (rueda del mouse centrada en
      el cursor, botones Acercar/Alejar/Ajustar y paneo arrastrando) para
      trabajar planos de cualquier magnitud sin perder el detalle
- [x] **Cómputo de materiales en la memoria (individual y de toda la obra)**:
      la planilla por rubro (movimiento de suelos, hormigón, encofrado, acero,
      con subtotales y cuantía) que ya se veía en la UI ahora se exporta a la
      memoria PDF/Word de cada fundación, y el informe del proyecto agrega un
      **"Cómputo total de la obra"** que suma todas las fundaciones según su
      cantidad en el plano (`computar_materiales_proyecto` en
      `fundar/calculo/computos.py`)
- [x] Memoria de cálculo en PDF con formato de entrega a cliente: portada
      (proyecto/cliente/obra/profesional/logo), encabezado y pie con paginación, y
      esquemas (planta, cortes X-X/Y-Y y vista 3D) embebidos (`fundar/reporte/memoria.py`,
      `fundar/reporte/esquemas.py`)
- [x] **Cálculo detallado paso a paso** en cada verificación (UI y PDF): fórmula
      simbólica, sustitución numérica, resultado y procedencia de cada valor,
      incluyendo el paso previo §4 (traslado de esfuerzos) y A.1 (distribución de
      presiones) — campo `pasos` de `Verificacion` (`fundar/core/resultado.py`)
- [x] Vista 3D rehecha (`fundar/reporte/dibujo3d.py`, compartida entre la UI
      interactiva y el PDF): caras sombreadas por orientación en una sola colección
      (ordenamiento correcto al rotar), proyección ortográfica, proporciones reales,
      pozo de excavación con paredes translúcidas y cotas L/B/h/Df
- [x] Longitud de patilla (gancho a 90°) ingresable por el usuario: armadura
      inferior y superior de la base (vacío = 12·db / barra recta), y longitud
      + dirección de doblado de la patilla de los hierros longitudinales del
      tronco (`patilla_inferior`/`patilla_superior` en `calcular_zapata`;
      `Tronco.patilla_long`/`Tronco.direccion_patilla`). Se reflejan en los
      esquemas (planta/cortes/elevación del tronco), la memoria y el cómputo
      de materiales.
- [ ] Empaquetado a .exe (pausado a pedido del usuario mientras el proyecto está en desarrollo)

**250+ tests, todos en verde.**

## Uso rápido

> **Primera vez:** antes de ejecutar `run_ui.py` hay que instalar las dependencias
> (ver [Puesta en marcha](#puesta-en-marcha)). Si falta alguna, el lanzador ahora
> muestra una ventana indicando cuáles son y cómo instalarlas, en lugar de cerrarse.

Interfaz de escritorio:
```powershell
.\.venv\Scripts\python.exe run_ui.py
```
Se abre la pantalla de **Proyectos**: creá uno nuevo (nombre, cliente, obra, datos
del profesional y logo opcional) o abrí uno existente. Dentro de un proyecto, la
sidebar izquierda lista sus **Fundaciones** (agregar/duplicar/renombrar/eliminar);
cada una se calcula igual que antes — cargá geometría, materiales, suelo y
combinaciones; el informe (memoria trazable) y el estado (VERIFICA/NO VERIFICA) se
actualizan solos. Los campos de asentamiento (Es, Cc, e0, H) son opcionales: si se
dejan vacíos, A.5 no se evalúa.

«Guardar» persiste el proyecto (todas sus fundaciones) en un archivo `.json`.
«Exportar PDF…» (dentro de cada fundación) genera la memoria de cálculo de esa
fundación; «Exportar informe del proyecto (PDF)» genera un único PDF con la
memoria de todas las fundaciones del proyecto, una atrás de otra.

Ejemplo por consola (sin interfaz):
```powershell
$env:PYTHONPATH="."; .\.venv\Scripts\python.exe examples\demo_zapata.py
```

## Principio de diseño

El **motor de cálculo** (`fundar/core`, `fundar/verificaciones`) es independiente de la
interfaz. Cada verificación devuelve un objeto `Verificacion` con:

- valor calculado y valor admisible
- estado (VERIFICA / NO VERIFICA)
- **referencia normativa** (reglamento, artículo, expresión usada)

Así la memoria de cálculo se arma automáticamente y todo queda fundamentado.

## Requisitos

- Python 3.14
- Dependencias en `requirements.txt`

## Puesta en marcha

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

## Aviso normativo

Los números de artículo de CIRSOC 201-2025 se cargan en `fundar/core/normativa.py`
y deben validarse contra el texto oficial del reglamento. Las referencias marcadas
como `POR_CONFIRMAR` requieren verificación contra el documento vigente.
