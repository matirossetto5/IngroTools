# INGROMA — Entrepisos

(Antes «Losetas Pretensadas».) Verificación de dos sistemas de entrepiso, con memoria de cálculo imprimible:

- **Losas huecas pretensadas SHAP** (SHAP 30, 60 y 120; ficha técnica LHP rev. 0.7) con capa de compresión opcional:
  servicio contra el momento admisible de la ficha, flexión, corte vertical, corte horizontal (rasante), etapa
  constructiva, flecha activa, longitudes estándar de SHAP 30 y recomendaciones de la ficha. Asistente de IA opcional.
- **Placa colaborante (steel deck) Alcor 75** (manual técnico 2025): sobrecarga admisible de las tablas del fabricante
  (con y sin conectores), longitud sin apuntalar y líneas de puntales, más la justificación teórica para la memoria
  (flexión de la sección compuesta, corte vertical y flecha según SDI C-2017 / CIRSOC 201), las reacciones sobre vigas y,
  opcional, vibraciones por caminata (AISC Design Guide 11).
- **Voladizos** en los dos sistemas: armadura superior (ADN 420) y corte; en SHAP, el largo máximo de la ficha.
- **Buscar y comparar**: prueba todas las opciones de los dos sistemas para una luz y cargas y las ordena por peso propio.
- **Cómputo de materiales por m²** de cada sistema (hormigón, mortero, mallas, placa, fijaciones, conectores, puntales,
  armadura del voladizo), con superficie y desperdicio para el total de obra; también en la memoria y en la comparación.
- **Análisis económico**: lista de precios unitarios que carga el usuario (a mano o desde una planilla CSV que se baja y se
  vuelve a cargar), con la mano de obra por m²; da el costo por m² y el total de obra en el panel y en la memoria, y el buscador
  ordena por costo. Los precios se guardan con el caso y quedan recordados en el equipo.
- **Esquemas y dibujos**: corte transversal y esquema longitudinal de cada sistema dibujados con los datos del caso, y los
  detalles constructivos de los fabricantes (ficha SHAP LHP rev. 0.7; detalles constructivos Alcor 75 rev. 22 y su guía
  rápida de instalación), en el panel y en la memoria.
- **Proyecto y casos**: datos de la obra y del profesional en las memorias (con firma) y guardar/abrir el caso en un archivo.

La carpeta conserva el nombre `Ingroma-Losetas-Pretensadas-main` para no romper el shell ni los accesos existentes.

Es una interfaz web (Vite + React + TypeScript) que se usa como **aplicación de escritorio**: `run_local.py` abre la
interfaz ya compilada (`www/`) en una ventana de Qt (QtWebEngine, que viene con PySide6). No hace falta Node.js ni
internet para calcular.

## Usarla

```bash
python -m pip install PySide6
python run_local.py          # abre la ventana (también se lanza desde el shell INGROMA)
```

## Desarrollar

```bash
npm install
npm run dev                  # servidor de desarrollo (http://localhost:3000)
npm run build                # regenera www/ (se versiona: el escritorio usa esa carpeta)
npm test                     # tests de la lógica de cálculo (vitest)
python -m pytest tests       # tests del lanzador: servidor local y manejo de la clave
```

**Después de tocar el código de `components/`, `utils/` o `constants.ts`, correr `npm run build` y commitear `www/`.**
La integración continua lo verifica: falla si `www/` no coincide con lo que genera el código fuente.

## Dónde está cada cosa

| Archivo | Qué es |
|---|---|
| `utils/calculations.ts` | Lógica de cálculo de las losas SHAP (TypeScript puro, sin React). Es lo que cubren los tests. |
| `constants.ts` | Catálogo SHAP (líneas 30/60/120) y valores por defecto. |
| `steelDeck/alcor75.ts` | Datos del manual Alcor 75 (propiedades, pesos, tablas N° 1, 2 y 3), transcriptos sin estimar nada. |
| `utils/takeoff.ts`, `utils/costs.ts` | Cómputo de materiales por m² y análisis económico (precios, costo, planilla CSV). |
| `components/Schemes.tsx` | Esquemas del caso (SVG). `assets/ficha-shap/` y `assets/alcor75/`: dibujos recortados de los catálogos (`components/CatalogFigures.tsx`). |
| `utils/steelDeck.ts` | Verificación del steel deck: tablas del fabricante + verificaciones teóricas complementarias. |
| `types.ts` | Tipos de entrada y resultado. |
| `components/` | Interfaz React (formularios, resultados, memorias de cálculo, catálogo, asistente de IA). |
| `services/geminiService.ts` | Llamada al asistente de IA (Gemini). |
| `run_local.py` | Lanzador de escritorio: servidor local + ventana Qt. |
| `NOTAS_TECNICAS.md` | Supuestos y puntos a revisar del cálculo (**leer antes de usar los resultados en un proyecto**). |

## Asistente de IA (opcional) y la clave de Gemini

El asistente (en las pestañas de losas SHAP y steel deck) manda al servicio de Google los datos de la loseta, las cargas y los resultados del caso que estés mirando.
**Esos datos salen de la computadora**: antes de la primera consulta la aplicación pide aceptar un aviso de privacidad (el consentimiento se
recuerda en ese equipo). Necesita internet y una clave en `.env.local` (ese archivo no se versiona):

```
GEMINI_API_KEY=tu_clave
# opcional: otro modelo, sin recompilar (por defecto gemini-3-flash-preview)
GEMINI_MODEL=nombre-del-modelo
```

- La clave **no está en el bundle compilado**: `run_local.py` la inyecta en la página en el momento de abrirla, y solo esa
  variable (las demás de `.env.local` no llegan al navegador). Los tests lo verifican.
- Aun así, dentro de la ventana la clave es legible por el JavaScript de la página. **Está bien para uso interno en una
  máquina de confianza. Si se distribuye a terceros, no incluir una clave propia**: cada usuario debe poner la suya, o hay que
  mover la llamada a un servidor intermedio (proxy) que guarde la clave y limite el uso. Con una clave compartida, cualquiera
  que tenga la aplicación puede extraerla.
- El modelo por defecto (`gemini-3-flash-preview`) es una versión de vista previa: Google puede retirarlo. Si pasa, el asistente lo avisa
  («el modelo … ya no está disponible») y alcanza con poner otro en `GEMINI_MODEL`, sin recompilar. Los demás fallos también se distinguen:
  clave inválida o sin permiso, cuota agotada, servicio caído y sin conexión.

## Servidor local

Para que Chromium cargue los módulos ES (no lo permite bajo `file://`), `run_local.py` sirve `www/` con un servidor HTTP
mínimo que: escucha **solo en 127.0.0.1** (puerto efímero, no accesible desde la red), sirve únicamente archivos de `www/`
(rutas con `..`, `.env.local`, el código fuente y el listado de carpetas devuelven 404), acepta solo lectura (GET/HEAD) y
se cierra con la ventana. Cubierto por `tests/test_run_local.py`.

## Web en ventana Qt o reescritura en PySide6

Hoy funciona como web dentro de Qt. Decisión tomada (2026-10-09): **mantenerlo así por ahora**. Reescribirlo en
PySide6 serviría para unificar el aspecto con el resto de la plataforma y sacar el paso de compilación con Node, pero
implica portar `calculations.ts`, el formulario, los gráficos y el informe, con riesgo de que cambien los números. Si se
decide hacerlo, los tests de `utils/calculations.test.ts` sirven como valores de referencia del portado. Conviene
reevaluarlo si se quiere embeber el módulo en el shell o si se elimina el asistente de IA.

## Versión web instalable (PWA)

`npm run build` deja en `www/` una web instalable: `manifest.webmanifest`, `sw.js` (service worker) e `icons/`.
Se publica `www/` en cualquier hosting estático con HTTPS (Vercel, Netlify…); en el celular se instala con
«Agregar a pantalla de inicio» (Safari) o «Instalar app» (Chrome) y funciona sin conexión tras la primera visita.
El service worker no se registra en la ventana Qt de escritorio. Al cambiar la app, subir `VERSION` en `public/sw.js`.
Pendiente: el asistente IA no tiene clave en la versión web (hace falta un backend que guarde `GEMINI_API_KEY`).

### Publicar en Firebase

1. Crear el proyecto en la consola de Firebase; activar **Authentication → Google** y **Firestore**.
2. Poner el ID en `.firebaserc`, y la config web y los mails autorizados en `.env.production.local` (modelo: `.env.example`). Los mismos mails van en `firestore.rules`.
3. `npm run build` y `firebase deploy` (Hosting + reglas). Sin las variables `VITE_FIREBASE_*` la app se compila sin login: no publicar así.
4. El `www/` que se versiona se compila sin Firebase (es el de escritorio); el de Hosting se compila aparte con las variables.
