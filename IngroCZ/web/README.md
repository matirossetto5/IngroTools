# IngroCZ web

Versión web instalable (PWA) de IngroCZ: verificación de correas **C y Z** conformadas en frío según CIRSOC 303-2009,
en cuatro pestañas (cubierta, lateral, frente/posterior y entrepiso).

**No hay una segunda copia de las fórmulas.** El cálculo es el mismo código Python de la aplicación de escritorio
(`../ingrocz`), que corre dentro del navegador con [Pyodide](https://pyodide.org) más numpy. Funciona sin conexión
después de la segunda visita.

```
web/
├── src/                 interfaz (React + Tailwind): hipótesis, resultados y diagramas
├── ingro.json           nombre y qué carga el motor de Python (numpy)
├── vendor/              rueda de numpy para Pyodide (se copia a public/pyodide)
├── scripts/             empaquetar_python.py (zip con el paquete ingrocz sin Qt ni matplotlib)
└── ../web_api.py        puente Python <-> JavaScript (JSON): especificación de los formularios, datos -> caso del
                         motor e informe en HTML; tests en ../tests/test_web_api.py
```

Lo común a todas las webs (barra de arriba, guardar y abrir, login, motor de Python, uso sin conexión) está en
`../../shared/web` (ver su README); acá queda solo lo propio de la herramienta.

## Desarrollo

```bash
npm install
npm run dev          # http://localhost:3004
npm test && npm run typecheck
```

Pruebas del puente (resultados idénticos a `ingrocz.entrada.calcular_caso`): `python -m pytest tests/test_web_api.py`
desde `IngroCZ/`.

## Qué incluye y qué no (todavía)

- Incluye: perfil de catálogo (C y Z) o manual, acero normalizado o manual, armado simple / espalda con espalda / tubo,
  correa simple o continua con empalme y vanos intermedios, hipótesis de carga y combinaciones de CIRSOC 101,
  todas las verificaciones (pandeo lateral-torsional, corte, interacciones, flecha, biaxial, aplastamiento),
  solicitaciones gobernantes, esquemas y diagramas, memoria con todos los pasos (descargar en PDF y Word con el mismo formato que el escritorio, imprimir, texto), guardar y abrir datos y uso sin
  conexión.
- **PDF y Word**: los arma el exportador del escritorio (`ingro_brand.memoria`, función `exportar` de `web_api.py`). Lo que
  necesita (matplotlib, python-docx: unos 12 MB, en `vendor/`) se baja recién con la primera descarga y queda guardado.
- No incluye todavía: proyecto con varias correas y cómputo, estudio de
  correas con Excel, ni la propuesta automática de perfil de catálogo.

## Publicar

Se publica junto con las demás en el sitio unificado: ver `../../portal/README.md`. La cuenta de Authentication y los
mails autorizados (`.env.firebase`) se explican en el README de Entrepisos. El service worker cambia de versión solo:
`npm run preparar` la calcula a partir de lo que se publica.
