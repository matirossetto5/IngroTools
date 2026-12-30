# Ingroma Solar web

Versión web instalable (PWA) de **Ingroma Solar** como **cotización rápida**: con la ciudad, el consumo anual (o los 12
meses), el precio del kWh y, opcionalmente, el techo disponible, arma tres opciones (ahorro básico, recomendada y
máxima producción) con inversión, ahorro, recupero y la **propuesta para el cliente** (descargar en PDF y Word con el formato de todas las herramientas, imprimir, HTML).

**No hay una segunda copia de las fórmulas.** El cálculo es el mismo código Python de la aplicación de escritorio
(`../engine`: `engine.quick`, clima, finanzas y propuesta), que corre dentro del navegador con
[Pyodide](https://pyodide.org) más numpy, pandas, scipy y pvlib. Funciona sin conexión después de la segunda visita.

**Clima.** PVGIS no habilita CORS, así que el navegador no puede consultarlo directo. El año meteorológico típico (TMY)
de cada ciudad viene con la app en `public/clima/<ciudad>.json` (formato compacto, una lista por columna). Lo baja
`scripts/bajar_clima.py`, que corre el workflow **«Clima PVGIS para Solar web»** (GitHub sí llega a PVGIS) cuando cambia
la lista de ciudades o el script, o a mano desde Actions; commitea los archivos nuevos en la misma rama. Python
(`web_api.clima_pvgis`) lo convierte en la misma serie horaria del escritorio. Orden: copia guardada en el dispositivo →
archivo incluido → intermediario gratuito de Netlify (`../../proxy-pvgis`, URL en `VITE_PROXY_PVGIS`) → PVGIS directo →
estimación de cielo despejado del escritorio, y en ese caso la pantalla avisa que **sobrestima** la producción (con datos
reales de PVGIS, entre 24 % en Córdoba y 80 % en Ushuaia).

**Ubicación propia.** Además de las 32 ciudades, «Otra ubicación (coordenadas)…» acepta latitud, longitud y altitud; el
clima se pide al intermediario y queda guardado en el dispositivo.

```
web/
├── src/                 interfaz (React + Tailwind): clima (PVGIS), ofertas y propuesta
├── public/clima/        TMY de PVGIS por ciudad (lo genera scripts/bajar_clima.py)
├── ingro.json           nombre y qué carga el motor de Python (numpy, pandas, scipy, h5py, pydantic y pvlib)
├── vendor/              ruedas para Pyodide 0.29 (~47 MB; se copian a public/pyodide): sin depender de ningún CDN
├── scripts/             bajar_clima.py y empaquetar_python.py (zip con `engine` sin Qt)
└── ../web_api.py        puente Python <-> JavaScript (JSON): formulario, clima PVGIS, ofertas y propuesta HTML;
                         tests en ../tests/test_web_api.py
```

Lo común a todas las webs (barra de arriba, guardar y abrir, login, motor de Python, uso sin conexión) está en
`../../shared/web` (ver su README); acá queda solo lo propio de la herramienta.

## Desarrollo

```bash
npm install
npm run dev          # http://localhost:3005
npm test && npm run typecheck
```

Pruebas del puente: `python -m pytest tests/test_web_api.py` desde `Ingroma Solar/`.

La primera carga baja unos 60 MB (Pyodide + librerías científicas); después queda en el dispositivo.

## Qué incluye y qué no (todavía)

- Incluye: las 3 ofertas con supuestos editables (costo por Wp, dólar, autoconsumo, precio de inyección, aumento de
  tarifa, degradación, vida útil, mantenimiento, panel), consumo mensual con estacionalidad, límite por techo, propuesta
  para el cliente con datos de la empresa, guardar y abrir datos, y uso sin conexión.
- Incluye también, a diferencia del escritorio: cotizar en coordenadas propias con el clima de PVGIS.
- No incluye: el diseño completo (strings, protecciones, simulación horaria, baterías), lectura de facturas con OCR/PDF,
  exportación a Excel ni memoria técnica. Eso sigue en la aplicación de escritorio.

## Publicar

Se publica junto con las demás en el sitio unificado: ver `../../portal/README.md`. La cuenta de Authentication y los
mails autorizados (`.env.firebase`) se explican en el README de Entrepisos. El service worker cambia de versión solo:
`npm run preparar` la calcula a partir de lo que se publica.
