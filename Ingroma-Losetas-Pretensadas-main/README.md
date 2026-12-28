# INGROMA — Entrepisos

(Antes «Losetas Pretensadas».) Verificación de dos sistemas de entrepiso, con memoria de cálculo imprimible:

- **Losas huecas pretensadas SHAP** (SHAP 30, 60 y 120; ficha técnica LHP rev. 0.7) con capa de compresión opcional:
  servicio contra el momento admisible de la ficha, flexión, corte vertical, corte horizontal (rasante), etapa
  constructiva, flecha activa, longitudes estándar de SHAP 30 y recomendaciones de la ficha.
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
- **Datos de la obra y archivos**: obra y profesional en las memorias (con firma); abrir, guardar y deshacer, con aviso si
  quedan cambios sin guardar. Los archivos `.entrepiso.json` sirven en el escritorio y en la web.

La carpeta conserva el nombre `Ingroma-Losetas-Pretensadas-main` para no romper el shell ni los accesos existentes.

Es una interfaz web (Vite + React + TypeScript) que se usa como **aplicación de escritorio**: `run_local.py` abre la
interfaz ya compilada (`www/`) en una ventana de Qt (QtWebEngine, que viene con PySide6). No hace falta Node.js ni
internet para calcular.

## Usarla

```bash
python -m pip install PySide6 numpy matplotlib pillow python-docx
python run_local.py          # abre la ventana (también se lanza desde el shell INGROMA)
```

## Desarrollar

```bash
npm install
npm run dev                  # servidor de desarrollo (http://localhost:3000)
npm run build                # regenera www/ (se versiona: el escritorio usa esa carpeta)
npm test                     # tests de la lógica de cálculo (vitest)
python -m pytest tests       # tests de escritorio: servidor local, ventana y memoria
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
| `components/` | Interfaz React (formularios, resultados, memorias de cálculo, catálogo) |
| `run_local.py`, `ventana.py` | Escritorio: servidor local y ventana Qt (menú Archivo, guardar, aviso al cerrar, precios recordados). |
| `utils/documento.ts`, `utils/projectFile.ts` | El caso: qué se guarda y cómo se completa al abrirlo. Lo demás (autoguardado, archivos, login) está en `../shared/web`. |
| `NOTAS_TECNICAS.md` | Supuestos y puntos a revisar del cálculo (**leer antes de usar los resultados en un proyecto**). |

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
reevaluarlo si se quiere embeber el módulo en el shell.

## Versión web instalable (PWA)

`npm run build` deja en `www/` una web instalable: `manifest.webmanifest`, `sw.js` (service worker) e `icons/`.
Publicada con HTTPS, en el celular se instala con «Agregar a pantalla de inicio» (Safari) o «Instalar app» (Chrome) y
funciona sin conexión tras la primera visita.
El service worker no se registra en la ventana Qt de escritorio y cambia de versión solo (`npm run preparar`).

### Publicar en Firebase

Proyecto: `ingrotools` (config en `.env.firebase`, no secreta).

1. En la consola de Firebase: **Authentication → Sign-in method**: activar **Correo electrónico/contraseña** (y Google, opcional); crear **Firestore**.
   Crear el usuario en Authentication → Users → «Agregar usuario» (correo y contraseña) y, en Settings → User actions,
   desactivar «Enable create (sign-up)». La pantalla de ingreso no permite crear cuentas.
2. Mails autorizados: `VITE_ALLOWED_EMAILS` en `.env.firebase` y la lista de `firestore.rules` (deben coincidir).
3. `npm run build:web` (genera `dist-web/` con login). **La web se publica desde `portal/`** (sitio unificado, en
   `/entrepisos/`): ver `portal/README.md`. Desde esta carpeta `firebase deploy` solo sube las reglas de Firestore; ya no
   tiene Hosting, así no puede pisar el sitio unificado.
4. `npm run build` sigue generando el `www/` de escritorio, sin Firebase ni login.
