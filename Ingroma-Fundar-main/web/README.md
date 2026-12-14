# Fundar web

Versión web instalable (PWA) de Fundar: fundaciones directas de hormigón armado (CIRSOC 201-2024) con dos tipologías,
**zapata aislada** y **base combinada** de 2 a 8 columnas.

**No hay una segunda copia de las fórmulas.** El cálculo es el mismo código Python de la aplicación de escritorio
(`../fundar/core`, `../fundar/calculo`, `../fundar/controlador.py` y el informe `../fundar/reporte/informe.py`), que
corre dentro del navegador con [Pyodide](https://pyodide.org) más numpy. Funciona sin conexión después de la
segunda visita.

```
web/
├── src/                 interfaz (React + Tailwind): formulario genérico, tabla de hipótesis, resultados, login
├── public/py-worker.js  worker que arranca Pyodide, carga numpy y llama a web_api
├── vendor/              rueda de numpy para Pyodide (se copia a public/pyodide; no depende de ningún CDN)
├── scripts/             preparar.mjs (copia Pyodide y numpy) y empaquetar_python.py (zip con el motor de Fundar)
└── ../web_api.py        puente Python <-> JavaScript (JSON): especificación de los formularios, datos -> campos del
                         controlador, resumen de verificaciones e informe en HTML; sus tests están en
                         ../tests/test_web_api.py
```

Los formularios no están escritos a mano en la web: `web_api.py` describe secciones, campos, unidades, ayudas y
condiciones y `src/components/Formulario.tsx` los dibuja. Las hipótesis de carga (D, L, W…) se cargan en una tabla;
las combinaciones del CIRSOC 201 las arma el motor.

## Desarrollo

```bash
npm install
npm run dev          # copia Pyodide, empaqueta el Python y abre http://localhost:3002
npm test             # pruebas de la web
npm run typecheck
```

Pruebas del puente Python (resultados idénticos al controlador de escritorio): `python -m pytest tests/test_web_api.py`
desde la carpeta de Fundar.

Si se actualiza `pyodide` en `package.json`, hay que reemplazar también la rueda de numpy de `vendor/` por la que
corresponda a esa versión (`pyodide-lock.json` dice cuál).

## Qué incluye y qué no (todavía)

- Incluye: cálculo en vivo de ambas tipologías (servicio y últimas: capacidad portante, vuelco, deslizamiento,
  flexión, corte, punzonado, anclaje, tronco), resumen por verificación, armaduras adoptadas, combinaciones, cómputo
  de materiales (zapata aislada), informe paso a paso (pantalla, imprimir / guardar PDF, texto), guardar y abrir datos
  (`.json`), datos de la obra y uso sin conexión.
- No incluye todavía: los dibujos (planta, cortes, 3D), la grilla / plano de replanteo, el cómputo total del proyecto
  con varias fundaciones y la exportación a Word / PDF del escritorio (el PDF sale del diálogo de impresión del
  navegador). Las ecuaciones apiladas del PDF salen como línea de texto.

## Publicar en Firebase

Sitio de Hosting propio (`ingrotools-fundar`), salvo que se publique todo junto en el sitio unificado.

1. Una sola vez: `firebase hosting:sites:create ingrotools-fundar`.
2. Authentication: activar **Correo electrónico/contraseña**; los mails autorizados están en `.env.firebase`.
3. `npm run build:web` y `firebase deploy --only hosting`.

Al cambiar la app, subir `VERSION` en `public/sw.js`.
