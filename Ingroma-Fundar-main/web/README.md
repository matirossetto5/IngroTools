# Fundar web

Versión web instalable (PWA) de Fundar: fundaciones directas de hormigón armado (CIRSOC 201-2025) con dos tipologías,
**zapata aislada** y **base combinada** de 2 a 8 columnas.

**No hay una segunda copia de las fórmulas.** El cálculo es el mismo código Python de la aplicación de escritorio
(`../fundar/core`, `../fundar/calculo`, `../fundar/controlador.py` y el informe `../fundar/reporte/informe.py`), que
corre dentro del navegador con [Pyodide](https://pyodide.org) más numpy. Funciona sin conexión después de la
segunda visita.

```
web/
├── src/                 interfaz (React + Tailwind): tabla de hipótesis, resultados y esquemas
├── ingro.json           nombre y qué carga el motor de Python (numpy; matplotlib, con el primer esquema)
├── vendor/              ruedas de numpy y matplotlib para Pyodide (se copian a public/pyodide; sin CDN)
├── scripts/             empaquetar_python.py (zip con el motor de Fundar)
└── ../web_api.py        puente Python <-> JavaScript (JSON): especificación de los formularios, datos -> campos del
                         controlador, resumen de verificaciones e informe en HTML; sus tests están en
                         ../tests/test_web_api.py
```

Los formularios no están escritos a mano en la web: `web_api.py` describe secciones, campos, unidades, ayudas y
condiciones y el formulario común (`shared/web/tipologias.tsx`) los dibuja. Las hipótesis de carga (D, L, W…) se cargan en una tabla;
las combinaciones del CIRSOC 101-2025 las arma el motor.

Lo común a todas las webs (barra de arriba, guardar y abrir, login, motor de Python, uso sin conexión) está en
`../../shared/web` (ver su README); acá queda solo lo propio de la herramienta.

## Desarrollo

```bash
npm install
npm run dev          # copia Pyodide, empaqueta el Python y abre http://localhost:3003
npm test             # pruebas de la web
npm run typecheck
```

Pruebas del puente Python (resultados idénticos al controlador de escritorio): `python -m pytest tests/test_web_api.py`
desde la carpeta de Fundar.

Si se actualiza `pyodide` en `package.json`, hay que reemplazar también las ruedas de `vendor/` por las que
correspondan a esa versión (`pyodide-lock.json` dice cuáles).

## Qué incluye y qué no (todavía)

- Incluye: cálculo en vivo de ambas tipologías (servicio y últimas: capacidad portante, vuelco, deslizamiento,
  flexión, corte, punzonado, anclaje, tronco), resumen por verificación, armaduras adoptadas, combinaciones, cómputo
  de materiales, modelo 3D que se gira con el mouse o el dedo (`fundar/reporte/escena3d.py`), esquemas (planta, cortes, cargas), informe paso a paso (pantalla, descargar en PDF y Word con el mismo formato que el escritorio, imprimir, texto), guardar y abrir datos
  (`.json`), datos de la obra y uso sin conexión.
- **PDF y Word**: los arma el exportador del escritorio (`ingro_brand.memoria`, función `exportar` de `web_api.py`). Lo que
  necesita (matplotlib, python-docx: unos 12 MB, en `vendor/`) se baja recién con la primera descarga y queda guardado.
- No incluye todavía: la grilla / plano de replanteo, ni el cómputo total del proyecto
  con varias fundaciones.

## Publicar

Se publica junto con las demás en el sitio unificado: ver `../../portal/README.md`. La cuenta de Authentication y los
mails autorizados (`.env.firebase`) se explican en el README de Entrepisos. El service worker cambia de versión solo:
`npm run preparar` la calcula a partir de lo que se publica.
