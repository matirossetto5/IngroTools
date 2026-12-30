# Ingrohydra web

Versión web instalable (PWA) de Ingrohydra: canales, bajantes, conductales y conducciones a presión.

**No hay una segunda copia de las fórmulas.** El cálculo es el mismo código Python de la aplicación de
escritorio (`../ingrohydra`), que corre dentro del navegador con [Pyodide](https://pyodide.org). No hace falta
servidor de cálculo: funciona sin conexión después de la primera visita, y en Firebase alcanza con Hosting.

```
web/
├── src/                 interfaz (React + Tailwind): formularios, resultados y memoria
├── ingro.json           nombre de la herramienta y qué carga el motor de Python (lo lee shared/web/preparar.mjs)
├── scripts/             empaquetar_python.py (zip con ingrohydra + motor de memorias)
└── ../ingrohydra/web_api.py   puerta de entrada Python <-> JavaScript (JSON), con sus tests en ../tests/test_web_api.py
```

Lo común a todas las webs (barra de arriba, guardar y abrir, login, motor de Python, uso sin conexión) está en
`../../shared/web` (ver su README); acá queda solo lo propio de la herramienta.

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

- Incluye: las 4 pestañas con cálculo en vivo, los esquemas de canal, captación y perfil de la red, memoria de cálculo
  (pantalla, descargar en PDF y Word con el mismo formato que el escritorio, imprimir, texto), memoria completa, guardar y abrir datos (`.json`), deshacer, datos de la
  obra y uso sin conexión.
- **PDF y Word**: los arma el exportador del escritorio (`ingro_brand.memoria`, función `exportar` de `web_api.py`). Lo que
  necesita (matplotlib, python-docx: unos 12 MB, en `vendor/`) se baja recién con la primera descarga y queda guardado.

## Publicar

Se publica junto con las demás en el sitio unificado: ver `../../portal/README.md`. La cuenta de Authentication y los
mails autorizados (`.env.firebase`) se explican en el README de Entrepisos. El service worker cambia de versión solo:
`npm run preparar` la calcula a partir de lo que se publica.
