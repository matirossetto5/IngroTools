# IngroTools

Las herramientas de cálculo de INGROMA en un solo repositorio, con la misma marca, los mismos datos de obra y el mismo formato de
memoria. Cada herramienta es un módulo independiente: se actualiza o se rompe sin afectar a las demás. Todas funcionan en el
escritorio (Windows) y en la web.

| Herramienta | Carpeta | Qué hace |
|---|---|---|
| Ingroma Solar | `Ingroma Solar/` | Instalaciones fotovoltaicas: diseño eléctrico, energía, economía, memoria técnica y propuesta comercial. La web es una cotización rápida. |
| Ingrohydra | `Ingrohydra/` | Pluviales (canales, bajadas, conductales) y conducciones a presión. |
| Ingrowind | `Ingrowind/` | Viento según CIRSOC 102-2025, con comparación contra la edición 2005 en edificios, carteles y cubiertas aisladas. |
| Ingroma Fundar | `Ingroma-Fundar-main/` | Zapatas aisladas, bases combinadas, proyectos y plano de replanteo. |
| IngroCZ | `IngroCZ/` | Correas C y Z de chapa conformada (CIRSOC 303). |
| Entrepisos | `Ingroma-Losetas-Pretensadas-main/` | Losas huecas SHAP y steel deck Alcor 75. |

El README de cada carpeta dice qué calcula, con qué criterios y qué falta confirmar (Ingrowind: `ESTADO_PROYECTO.md`; Entrepisos, además:
`NOTAS_TECNICAS.md`). Lo que está abierto en toda la plataforma está en
`PENDIENTES.md`.

```
IngroTools/
├── INGROMA.bat          abre el tablero con doble clic
├── shell/               tablero de herramientas y obras (python shell/main.py)
├── shared/ingro_brand/  lo común del escritorio: marca, obra, guardar y abrir, memorias
├── shared/web/          lo común de las páginas web
├── <herramienta>/       cálculo e interfaz de escritorio
├── <herramienta>/web/   la misma herramienta en el navegador
├── portal/              arma el sitio único con el menú y las seis herramientas
└── proxy-pvgis/         intermediario para que Solar web pida el clima de cualquier ubicación
```

## Escritorio

```bash
python shell/main.py
```

El tablero abre cada herramienta como **proceso aparte**, en su carpeta y con su `.venv` si lo tiene. Antes verifica sus dependencias
(`requires` en `shell/ingro_shell/modules.py`) y, si falta algo, dice qué instalar. La salida de error queda en
`%TEMP%\ingroma_logs\<herramienta>.log` («Ver registro» en la tarjeta). «← Tablero» trae el tablero al frente, y al cerrar con
cambios sin guardar se pregunta antes.

**Obras.** «Nueva obra…» crea `Documentos/IngroTools/<obra>/` con los datos de obra, comitente, ubicación, profesional y revisión. Con
una obra elegida, cada herramienta arranca con esos datos cargados y propone su subcarpeta al guardar, abrir y exportar. El panel lista
los archivos de la obra (doble clic para abrirlos). Solar guarda sus proyectos en su base interna (`~/.ingroma_solar`); a la obra van sus
exportaciones. Implementación: `shared/ingro_brand/obras.py` y `obra_qt.py`, `shell/ingro_shell/obras_panel.py`.

## Web

`https://ingrotools.web.app`: un menú y las seis herramientas, con un solo ingreso. El cálculo es el mismo código Python del escritorio,
que corre en el navegador (Pyodide); Entrepisos calcula en TypeScript y usa la misma página en el escritorio. Funciona sin conexión
después de la primera visita. Cómo armarla y publicarla: `portal/README.md`. Las piezas comunes: `shared/web/README.md`.

## Memorias

Las seis exportan la memoria en **PDF, Word y texto** con un solo motor, `shared/ingro_brand/memoria` (sin Qt): cada herramienta
convierte su cálculo en una lista de bloques (título, párrafo, ecuación, tabla, figura, veredicto) y el motor arma carátula, índice,
membrete y páginas. Solo el reporte HTML y la propuesta comercial de Solar son propios, porque no son memorias de cálculo.

## Pruebas

```bash
python -m pytest -q shell/tests shared/tests        # tablero y piezas comunes
cd IngroCZ && python -m pytest -q                   # cada herramienta, desde su carpeta
cd IngroCZ/web && npm test && npm run typecheck     # cada web, desde la suya
ruff check --config ruff.toml .                     # estilo, desde la raíz
```

En Linux hacen falta `QT_QPA_PLATFORM=offscreen` y, para Solar y Entrepisos, `QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --disable-gpu"`.
GitHub Actions (`.github/workflows/tests.yml`) corre lo mismo, con un trabajo por herramienta. Código de terceros: `THIRD_PARTY.md`.
