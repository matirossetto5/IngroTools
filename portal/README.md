# Sitio unificado de IngroTools

Un solo link (`https://ingrotools.web.app`) con un menú y las herramientas en carpetas:

| Ruta | Herramienta |
|---|---|
| `/` | menú (esta carpeta, `public/`) |
| `/entrepisos/` | Entrepisos (`Ingroma-Losetas-Pretensadas-main`) |
| `/hydra/` | Ingrohydra (`Ingrohydra/web`) |
| `/wind/` | Ingrowind (`Ingrowind/web`) |
| `/fundar/` | Fundar (`Ingroma-Fundar-main/web`) |
| `/cz/` | IngroCZ (`IngroCZ/web`) |
| `/solar/` | Ingroma Solar, cotización rápida (`Ingroma Solar/web`) |

Todas comparten dominio, así que **se inicia sesión una sola vez**. Cada herramienta conserva su service worker,
su caché sin conexión y sus datos guardados. Desde cada una se vuelve con «← Menú», que avisa si hay cambios sin guardar.

## Armar y publicar

**Se publica solo.** Cuando un cambio entra a `main` y pasan las pruebas, `.github/workflows/publicar.yml` arma el sitio y lo
sube. Si las pruebas fallan, queda la versión anterior. A mano: Actions → «Publicar el sitio» → «Run workflow».

Usa el secreto `FIREBASE_SERVICE_ACCOUNT` del repositorio (Settings → Secrets and variables → Actions): el contenido completo
del archivo JSON que da Firebase en Configuración del proyecto → Cuentas de servicio → «Generar nueva clave privada». Ese
archivo da acceso al proyecto: no se commitea ni se comparte.

Desde una PC:

```bash
node portal/construir.mjs          # compila las 6 (npm run build:web) y arma portal/dist
cd portal && firebase deploy --only hosting --project ingrotools
```

`--sin-build` solo copia lo ya compilado. El sitio usa el Hosting `ingrotools` (el de Entrepisos), por lo que Entrepisos
pasa de la raíz a `/entrepisos/`. Los sitios por separado (`ingrotools-hydra`, `ingrotools-wind`, `ingrotools-fundar`)
dejan de hacer falta; pueden seguir publicados hasta que se decida apagarlos.

Publicar **solo desde esta carpeta**: Entrepisos ya no tiene Hosting propio (su `firebase.json` quedó solo con las
reglas de Firestore) y los `firebase.json` de las otras herramientas apuntan a sus sitios viejos por separado.

**Acceso.** Las cuentas se crean a mano en la consola de Firebase (Authentication → Users → «Agregar usuario») y el
registro de usuarios nuevos tiene que estar **desactivado** (Authentication → Settings → User actions → «Enable create
(sign-up)»): las pantallas de ingreso ya no ofrecen crear cuenta. El login solo oculta la interfaz: los archivos
publicados (código y cálculo) se pueden descargar sin sesión, porque Firebase Hosting no los protege.

**Sin conexión.** Todas las herramientas comparten el almacenamiento del navegador: cada service worker borra solo sus
propias copias viejas (prefijo de su `VERSION`), nunca las de otra herramienta, las del menú ni el clima de Solar.

Quien tenga instalada la app de Entrepisos en el celu debe volver a instalarla desde el link nuevo.
