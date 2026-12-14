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
su caché sin conexión y sus datos guardados; no se modificó su código (todas se compilan con rutas relativas).

## Armar y publicar

```bash
node portal/construir.mjs          # compila las 4 (npm run build:web) y arma portal/dist
cd portal && firebase deploy --only hosting
```

`--sin-build` solo copia lo ya compilado. El sitio usa el Hosting `ingrotools` (el de Entrepisos), por lo que Entrepisos
pasa de la raíz a `/entrepisos/`. Los sitios por separado (`ingrotools-hydra`, `ingrotools-wind`, `ingrotools-fundar`)
dejan de hacer falta; pueden seguir publicados hasta que se decida apagarlos.

Quien tenga instalada la app de Entrepisos en el celu debe volver a instalarla desde el link nuevo.
