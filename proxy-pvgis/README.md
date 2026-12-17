# Intermediario PVGIS (Netlify, gratis)

PVGIS (`re.jrc.ec.europa.eu`) no habilita CORS: el navegador no puede pedirle el clima directo. Esta función de Netlify
lo pide por la herramienta web de Solar y le devuelve el año meteorológico típico (TMY) en el formato compacto de
`Ingroma Solar/web/public/clima/*.json`.

```
GET https://ingrotools-pvgis.netlify.app/tmy?lat=-31.42&lon=-64.19
```

- **Gratis:** plan Free de Netlify (permite uso comercial; si se pasara del cupo mensual, el sitio se pausa, no cobra).
  Cada ubicación se pide a PVGIS una sola vez: la respuesta queda en la caché durable de Netlify, y la app además la
  guarda en el dispositivo.
- **CORS solo para IngroTools:** `ingrotools.web.app`, `ingrotools.firebaseapp.com` y `localhost`. Un navegador desde
  otro sitio recibe 403. No es un control de acceso (los datos de PVGIS son públicos), solo evita que otras webs lo usen.
- Las 32 ciudades de la lista ya vienen con la app (no pasan por acá). Esto es para **coordenadas propias**.

## Publicar

Proyecto de Netlify sin build (carpeta base `proxy-pvgis`, publica `public/`, función en `netlify/functions/tmy.mts`):

```bash
cd proxy-pvgis
npx netlify-cli deploy --prod     # la primera vez pide enlazar o crear el proyecto
```

Después, en `Ingroma Solar/web/.env.firebase`: `VITE_PROXY_PVGIS=https://<proyecto>.netlify.app`, y volver a armar y
publicar el portal (`node portal/construir.mjs` + `firebase deploy --only hosting` desde `portal/`).

Tipos: `npm install && npm run typecheck`.

## Publicado

- Proyecto de Netlify `ingrotools-pvgis` (equipo personal, plan gratuito): https://ingrotools-pvgis.netlify.app
- Acceso: la versión de producción es pública (la usa la app desde el navegador); las vistas previas siguen pidiendo
  el inicio de sesión del equipo de Netlify.
- Ya configurado en `Ingroma Solar/web/.env.firebase` (`VITE_PROXY_PVGIS`).
