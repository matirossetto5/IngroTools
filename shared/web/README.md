# Piezas comunes de las herramientas web

Lo que comparten Ingrohydra, Ingrowind, Fundar, IngroCZ, Solar y Entrepisos en su versión web. Se importa con el alias
`@comun/…` (definido en `vite.ts` y en `tsconfig.base.json`); no es un paquete aparte ni tiene dependencias propias:
usa las de la herramienta que lo compila.

| Archivo | Qué es |
|---|---|
| `arranque.tsx` | Montaje de la app: login, pantalla de error con rescate de datos, service worker |
| `AuthGate.tsx`, `firebase.ts` | Ingreso con Firebase (solo si está configurado) |
| `documento.ts` | Los datos cargados: autoguardado, deshacer/rehacer, guardar y abrir archivo, cambios sin guardar |
| `archivo.ts`, `almacen.ts` | Lectura y validación de archivos, `localStorage` |
| `Cabecera.tsx`, `Dialogo.tsx`, `escritorio.ts` | Barra de arriba («← Menú», abrir, guardar) y preguntas |
| `obra.tsx` | Datos de la obra, compartidos entre herramientas |
| `python.ts`, `calculo.ts` | Motor de Python (Pyodide) y recálculo al editar |
| `tipologias.tsx`, `resultado.tsx` | Formularios descriptos desde Python, pestañas, avisos y memoria |
| `ui.tsx`, `memoriaArchivo.ts` | Campos de formulario, impresión y descargas |
| `vite.ts`, `tsconfig.base.json`, `tailwind.cjs`, `estilos.css` | Configuración de compilación |
| `empaquetar.py` | Arma el .zip con el código de Python y revisa que no falte ningún archivo |
| `preparar.mjs`, `plantillas/` | Copia Pyodide y arma `sw.js` y `py-worker.js` de cada herramienta (datos en `web/ingro.json`) |

Las pruebas (`*.test.ts`) corren con `npm test` desde cualquiera de las herramientas; las que simulan el navegador
(`*.dom.test.tsx`), desde Ingrohydra. En Entrepisos la página también corre dentro de la ventana de escritorio, que se
ocupa de los archivos (`escritorio.ts`).
