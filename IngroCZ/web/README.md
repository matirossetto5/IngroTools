# IngroCZ web

Versión web instalable (PWA) de IngroCZ: verificación de correas **C y Z** conformadas en frío según CIRSOC 303-2009,
en cuatro pestañas (cubierta, lateral, frente/posterior y entrepiso).

**No hay una segunda copia de las fórmulas.** El cálculo es el mismo código Python de la aplicación de escritorio
(`../ingrocz`), que corre dentro del navegador con [Pyodide](https://pyodide.org) más numpy. Funciona sin conexión
después de la segunda visita.

```
web/
├── src/                 interfaz (React + Tailwind): formulario genérico, hipótesis, resultados, login
├── public/py-worker.js  worker que arranca Pyodide, carga numpy y llama a web_api
├── vendor/              rueda de numpy para Pyodide (se copia a public/pyodide)
├── scripts/             preparar.mjs y empaquetar_python.py (zip con el paquete ingrocz sin Qt ni matplotlib)
└── ../web_api.py        puente Python <-> JavaScript (JSON): especificación de los formularios, datos -> caso del
                         motor e informe en HTML; tests en ../tests/test_web_api.py
```

## Desarrollo

```bash
npm install
npm run dev          # http://localhost:3002
npm test && npm run typecheck
```

Pruebas del puente (resultados idénticos a `ingrocz.entrada.calcular_caso`): `python -m pytest tests/test_web_api.py`
desde `IngroCZ/`.

## Qué incluye y qué no (todavía)

- Incluye: perfil de catálogo (C y Z) o manual, acero normalizado o manual, armado simple / espalda con espalda / tubo,
  correa simple o continua con empalme y vanos intermedios, hipótesis de carga y combinaciones de CIRSOC 101,
  todas las verificaciones (pandeo lateral-torsional, corte, interacciones, flecha, biaxial, aplastamiento),
  solicitaciones gobernantes, memoria con todos los pasos (imprimir / PDF / texto), guardar y abrir datos y uso sin
  conexión.
- No incluye todavía: gráficos (diagramas M/V, sección efectiva), proyecto con varias correas y cómputo, estudio de
  correas con Excel, ni la propuesta automática de perfil de catálogo.

## Publicar

Se publica junto con el resto en el sitio unificado (`../../portal/README.md`).
