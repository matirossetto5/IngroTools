# Ingrohydra web

Versión web instalable (PWA) de Ingrohydra: canales, bajantes, conductales y conducciones a presión.

**No hay una segunda copia de las fórmulas.** El cálculo es el mismo código Python de la aplicación de
escritorio (`../ingrohydra`), que corre dentro del navegador con [Pyodide](https://pyodide.org). No hace falta
servidor de cálculo: funciona sin conexión después de la primera visita, y en Firebase alcanza con Hosting.

```
web/
├── src/                 interfaz (React + Tailwind): formularios, resultados, memoria, login
├── public/py-worker.js  worker que arranca Pyodide y llama a ingrohydra.web_api
├── scripts/             preparar.mjs (copia Pyodide) y empaquetar_python.py (zip con ingrohydra + motor de memorias)
└── ../ingrohydra/web_api.py   puerta de entrada Python <-> JavaScript (JSON), con sus tests en ../tests/test_web_api.py
```

## Desarrollo

```bash
npm install
npm run dev          # copia Pyodide, empaqueta el Python y abre http://localhost:3001
npm test             # pruebas de la web
npm run typecheck
```

`npm run build` genera `dist/` **sin login** (para probar). Cada compilación vuelve a empaquetar el Python:
si se cambia una fórmula o una memoria, la web la toma sola.

Pruebas del motor Python (mismos números que escritorio):

```bash
cd .. && PYTHONPATH=../shared python -m pytest -q tests/test_web_api.py
```

## Qué incluye y qué no (todavía)

- Incluye: las 4 pestañas con cálculo en vivo, memoria de cálculo (pantalla, imprimir / guardar PDF, texto), memoria
  completa, guardar y abrir datos (`.json`), datos de la obra, y uso sin conexión.
- No incluye todavía: los esquemas dibujados de canal, captación y perfil de la red, ni la exportación a Word.
  El PDF sale del diálogo de impresión del navegador (no del motor de escritorio, así que la paginación difiere).

## Publicar en Firebase

Sitio de Hosting propio (`ingrotools-hydra`), así no pisa a Entrepisos (que usa el sitio principal del proyecto).

1. Una sola vez: `firebase hosting:sites:create ingrotools-hydra`.
2. Authentication: activar **Correo electrónico/contraseña** (y Google, opcional) y crear el usuario; los mails
   autorizados están en `.env.firebase` (`VITE_ALLOWED_EMAILS`). Ver el README de Entrepisos.
3. `npm run build:web` (genera `dist-web/` con login; necesita Python 3 para empaquetar) y `firebase deploy`.
   La URL queda `https://ingrotools-hydra.web.app`.

Al cambiar la app, subir `VERSION` en `public/sw.js`.
