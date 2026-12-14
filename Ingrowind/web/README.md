# Ingrowind web

Versión web instalable (PWA) de Ingrowind: acción del viento según CIRSOC 102-25 y 102-2005 en 8 tipologías
(edificio SPRFV, edificio C&R, cartel, cubierta aislada, cubiertas curvas, silos y tanques, paneles solares y otras
estructuras).

**No hay una segunda copia de las fórmulas.** El cálculo es el mismo código Python de la aplicación de escritorio
(`../viento102` y `../gui/ejecutar_*.py`), que corre dentro del navegador con [Pyodide](https://pyodide.org). No hace
falta servidor de cálculo: funciona sin conexión después de la primera visita, y en Firebase alcanza con Hosting.

```
web/
├── src/                 interfaz (React + Tailwind): formulario genérico, resultados, memoria, login y el visor 3D
│                        (visor3d.ts + components/Visor3D.tsx, traducción del visor de escritorio a un canvas)
├── public/py-worker.js  worker que arranca Pyodide y llama a web_api (carga matplotlib con el primer esquema 2D)
├── vendor/              ruedas de Pyodide para los esquemas 2D (matplotlib y sus dependencias)
├── scripts/             preparar.mjs (copia Pyodide y vendor/) y empaquetar_python.py (zip con viento102,
│                        ejecutores, escenas 3D y esquemas)
└── ../web_api.py        puente Python <-> JavaScript (JSON): especificación de los formularios, lectura de datos
                         y tarjetas; sus tests (con paridad contra las páginas de escritorio) están en
                         ../gui/test_web_api.py
```

Los formularios **no están escritos a mano en la web**: `web_api.py` describe secciones, campos, opciones y
condiciones («este campo solo se ve con la norma 2005») y `src/components/Formulario.tsx` los dibuja. Para agregar o
mover un campo se toca solo `web_api.py` (y el test de paridad avisa si deja de coincidir con el escritorio).

## Desarrollo

```bash
npm install
npm run dev          # copia Pyodide, empaqueta el Python y abre http://localhost:3002
npm test             # pruebas de la web
npm run typecheck
```

`npm run build` genera `dist/` **sin login** (para probar). Cada compilación vuelve a empaquetar el Python:
si se cambia una fórmula o una memoria, la web la toma sola.

Pruebas del puente Python (mismos datos de entrada y mismos resultados que el escritorio; la parte de paridad pide
PySide6 y se omite si no está):

```bash
cd .. && PYTHONPATH=../shared python -m pytest -q gui/test_web_api.py
```

## Qué incluye y qué no (todavía)

- Incluye: las 8 tipologías con cálculo en vivo, norma 2025 y 2005 (con la comparación entre ediciones), velocidad por
  ciudad, tarjetas de resultado, unidad de presión (kN/m², tn/m², kg/m²), memoria de cálculo guiada (pantalla,
  imprimir / guardar PDF, texto), guardar y abrir datos (`.json`), datos de la obra y uso sin conexión.
- **Modelo 3D** de las 8 tipologías, con los mismos casos que el escritorio (en la nave: geometría y presiones por
  dirección, con GCpi± y cubierta en succión o presión). Las escenas las arma el mismo Python
  (`reportes/escena_3d.py`, `reportes/escenas_tipologias.py`) y el navegador solo las pinta: girar, desplazar,
  acercar (también con dos dedos), vistas planta / frente / lateral y la presión de cada cara al tocarla.
- **Esquemas 2D** (los mismos dibujos de matplotlib del escritorio, en SVG): zonas en planta de la nave, mapa de zonas
  de C&R, cartel (elevación y Caso C) y corte de la cubierta curva. matplotlib (unos 13 MB) se descarga recién con el
  primer esquema y después queda guardado para usar sin conexión; el modelo 3D no lo necesita.
- No incluye todavía: la animación del viento del visor 3D, el asistente de Kzt, el mapa de viento y las citas con
  enlace al reglamento (son de la interfaz de escritorio), ni la exportación a PDF del motor de escritorio (el PDF
  sale del diálogo de impresión del navegador, así que la paginación difiere).

## Publicar en Firebase

Sitio de Hosting propio (`ingrotools-wind`), así no pisa a Entrepisos (sitio principal) ni a Ingrohydra.

1. Una sola vez: `firebase hosting:sites:create ingrotools-wind`.
2. Authentication: activar **Correo electrónico/contraseña** (y Google, opcional) y crear el usuario; los mails
   autorizados están en `.env.firebase` (`VITE_ALLOWED_EMAILS`). Ver el README de Entrepisos.
3. `npm run build:web` (genera `dist-web/` con login; necesita Python 3 para empaquetar) y `firebase deploy`.
   La URL queda `https://ingrotools-wind.web.app`.

Al cambiar la app, subir `VERSION` en `public/sw.js`.
