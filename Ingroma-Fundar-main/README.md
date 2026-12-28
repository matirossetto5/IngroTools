# Ingroma Fundar

Cálculo y dimensionamiento de **fundaciones superficiales** —zapatas aisladas y bases combinadas de
2 a 8 columnas— según CIRSOC 201-2025, con el fundamento normativo de cada resultado. Interfaz de
escritorio (PySide6) y versión web (`web/`), con el mismo motor.

## Qué calcula

- **Combinaciones de carga** automáticas a partir de las hipótesis (D, L, Lr, S, R, W, E, H, F, T):
  últimas de CIRSOC 101-2025 art. 2.3.2 y de servicio (ASD).
- **Paso previo**: traslado de esfuerzos a la cara superior de la base (las cargas se ingresan en la
  cabeza del tronco) y al plano de apoyo; presiones de contacto con despegue en una o dos
  direcciones, por equilibrio exacto (`fundar/calculo/contacto.py`).
- **Bloque A — geotécnicas (servicio)**: A.2 capacidad portante (q_adm directa o Vesić/Meyerhof),
  A.3 vuelco, A.4 deslizamiento, A.5 asentamientos (inmediato + consolidación, opcionales) y
  A.6 despegue.
- **Bloque B — estructurales (últimas)**, CIRSOC 201-2025, con la presión neta (contacto menos el
  peso de la base y el relleno):
  - B.0 estabilidad al vuelco con cargas mayoradas
  - B.1 altura útil (13.3.1.2) y recubrimiento mínimo (Tabla 20.5.1.3.1)
  - B.2 corte en una dirección (13.2.6.2 / 22.5)
  - B.3 punzonado biaxial (22.6.5.2; transferencia γv/Jc, 8.4.4), con perímetros abiertos cuando la
    columna está cerca de un borde o una esquina (medianera/lindero)
  - B.4 flexión en las dos caras y franja central en bases rectangulares (13.3.3.3)
  - B.5 armadura mínima (8.6.1.1)
  - B.6 anclaje en tracción, recto o con gancho (25.4)
  - B.7 transferencia columna-base: aplastamiento (22.8.3.2), armadura de espera (16.3.4.1), corte
    por fricción (22.9.4), tracción y anclaje de la espera
  - B.8 separación de armadura, máxima (8.7.2.2) y mínima (25.2.1)
  - B.9 levantamiento (tracción neta) y armadura superior
- **Bloque C — tronco de columna** (opcional, casilla «Verificar tronco»): recubrimiento, cuantía 1–8 %
  (10.6.1.1) o pedestal de hormigón simple (Cap. 14), cantidad y separación de barras, estribos,
  empalme con la espera, flexocompresión biaxial (Bresler) y esbeltez.
- **Base combinada** (`fundar/calculo/combinada.py`): viga longitudinal entre columnas, franja
  transversal por columna y punzonado individual o de grupo.
- **Cómputo de materiales** por rubro (suelos, hormigón, encofrado, acero), por fundación y total de
  la obra según las cantidades del plano.

## Qué ofrece la aplicación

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
- [x] **Informe del proyecto**: una sola memoria (PDF, Word o texto) con todas las zapatas y bases
      combinadas, el plano y el cómputo total de la obra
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

## Uso rápido

> **Primera vez:** instalá antes las dependencias (ver [Puesta en marcha](#puesta-en-marcha)). Si falta
> PySide6, el lanzador indica cómo instalarlo.

Interfaz de escritorio:
```powershell
.\.venv\Scripts\python.exe run_ui_qt.py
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
memoria de todas las fundaciones del proyecto, una atrás de otra (también en Word y texto).

Ejemplo por consola (sin interfaz):
```powershell
$env:PYTHONPATH="."; .\.venv\Scripts\python.exe examples\demo_zapata.py
```

## Principio de diseño

El **motor de cálculo** (`fundar/core`, `fundar/calculo`) es independiente de la
interfaz. Cada verificación devuelve un objeto `Verificacion` con:

- valor calculado y valor admisible
- estado (VERIFICA / NO VERIFICA)
- **referencia normativa** (reglamento, artículo, expresión usada)

Así la memoria de cálculo se arma automáticamente y todo queda fundamentado.

## Requisitos

- Python 3.12 o posterior
- Dependencias en `requirements.txt`

## Puesta en marcha

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

## Normativa

Las referencias (`fundar/core/normativa.py`) se contrastaron con los textos aprobados por la
Resolución 11/2026 (CIRSOC 101-2025 y 201-2025, publicados en argentina.gob.ar).

La carga de **viento** se puede ingresar a nivel de servicio (CIRSOC 102-2005, factor 1,6: es el valor
por defecto) o a nivel último (CIRSOC 102-2025 o Ingrowind, factor 1,0): hay que elegir el factor que
corresponda en «Factores de combinación».

## Alcance

No se verifican, y quedan a criterio del proyectista: el nivel freático (subpresión y peso sumergido),
el momento en la junta columna-base contra la armadura de espera, y la concentración de la armadura
transversal bajo cada columna en las bases combinadas.
