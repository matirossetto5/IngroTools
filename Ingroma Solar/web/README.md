# Ingroma Solar web

Versión web instalable (PWA) de **Ingroma Solar** como **cotización rápida**: con la ciudad, el consumo anual (o los 12
meses), el precio del kWh y, opcionalmente, el techo disponible, arma tres opciones (ahorro básico, recomendada y
máxima producción) con inversión, ahorro, recupero y la **propuesta para el cliente** (imprimir / guardar PDF / HTML).

**No hay una segunda copia de las fórmulas.** El cálculo es el mismo código Python de la aplicación de escritorio
(`../engine`: `engine.quick`, clima, finanzas y propuesta), que corre dentro del navegador con
[Pyodide](https://pyodide.org) más numpy, pandas, scipy y pvlib. Funciona sin conexión después de la segunda visita.

**Clima.** Al elegir la ciudad, el navegador baja el año meteorológico típico (TMY) de PVGIS
(`re.jrc.ec.europa.eu`) y lo guarda en el dispositivo (Cache API) por ubicación: la próxima vez sale al instante y sin
internet. Python (`web_api.clima_pvgis`) lo convierte en la misma serie horaria del escritorio. Si no hay conexión ni
copia guardada, se usa la estimación de cielo despejado del escritorio y la pantalla avisa que **sobrestima** la
producción.

```
web/
├── src/                 interfaz (React + Tailwind): formulario genérico, clima (PVGIS), ofertas y propuesta, login
├── public/py-worker.js  worker que arranca Pyodide, carga numpy/pandas/scipy/h5py/pydantic y pvlib, y llama a web_api
├── vendor/              ruedas para Pyodide 0.29 (~47 MB; se copian a public/pyodide): sin depender de ningún CDN
├── scripts/             preparar.mjs y empaquetar_python.py (zip con `engine` sin Qt)
└── ../web_api.py        puente Python <-> JavaScript (JSON): formulario, clima PVGIS, ofertas y propuesta HTML;
                         tests en ../tests/test_web_api.py
```

## Desarrollo

```bash
npm install
npm run dev          # http://localhost:3003
npm test && npm run typecheck
```

Pruebas del puente: `python -m pytest tests/test_web_api.py` desde `Ingroma Solar/`.

La primera carga baja unos 60 MB (Pyodide + librerías científicas); después queda en el dispositivo.

## Qué incluye y qué no (todavía)

- Incluye: las 3 ofertas con supuestos editables (costo por Wp, dólar, autoconsumo, precio de inyección, aumento de
  tarifa, degradación, vida útil, mantenimiento, panel), consumo mensual con estacionalidad, límite por techo, propuesta
  para el cliente con datos de la empresa, guardar y abrir datos, y uso sin conexión.
- No incluye: el diseño completo (strings, protecciones, simulación horaria, baterías), lectura de facturas con OCR/PDF,
  exportación a Excel ni memoria técnica. Eso sigue en la aplicación de escritorio.
