// Intermediario entre las herramientas web de IngroTools y PVGIS (https://re.jrc.ec.europa.eu): PVGIS no habilita CORS,
// así que el navegador no puede pedirle el clima directo.
//
//   GET /tmy?lat=-31.42&lon=-64.19  ->  año meteorológico típico (TMY) en el formato compacto de Ingroma Solar
//                                     (una lista por columna; el mismo de `Ingroma Solar/web/public/clima/*.json`).
//
// Cada ubicación se pide a PVGIS una sola vez: la respuesta queda en la caché de Netlify (los datos de PVGIS no cambian),
// así el plan gratuito sobra. Solo responde con CORS a los orígenes de IngroTools.
import type { Config } from '@netlify/functions';

const PVGIS = 'https://re.jrc.ec.europa.eu/api/v5_3/tmy';
const ORIGENES = ['https://ingrotools.web.app', 'https://ingrotools.firebaseapp.com'];
const COLUMNAS: Record<string, number> = { 'G(h)': 0, 'Gb(n)': 0, 'Gd(h)': 0, T2m: 1, WS10m: 1 }; // decimales

const permitido = (o: string | null): o is string =>
  !!o && (ORIGENES.includes(o) || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(o));

const redondear = (x: unknown, d: number): number => {
  const f = 10 ** d;
  return Math.round(Number(x) * f) / f;
};

export const compactar = (tmy: any, lat: number, lon: number) => {
  const filas: any[] = tmy?.outputs?.tmy_hourly;
  if (!Array.isArray(filas) || filas.length < 8000) throw new Error('PVGIS devolvió un año incompleto');
  const salida: Record<string, unknown> = { fuente: 'PVGIS TMY v5.3', lat, lon, tiempo: filas.map((f) => String(f['time(UTC)'])) };
  for (const [k, d] of Object.entries(COLUMNAS)) salida[k] = filas.map((f) => redondear(f[k], d));
  return salida;
};

export default async (req: Request) => {
  const origen = req.headers.get('origin');
  const cors: Record<string, string> = { Vary: 'Origin', 'Netlify-Vary': 'header=Origin' };
  if (permitido(origen)) cors['Access-Control-Allow-Origin'] = origen;
  else if (origen) return new Response('Origen no permitido', { status: 403, headers: cors });
  if (req.method === 'OPTIONS') {
    return new Response(null, { status: 204, headers: { ...cors, 'Access-Control-Allow-Methods': 'GET', 'Access-Control-Max-Age': '86400' } });
  }

  const q = new URL(req.url).searchParams;
  const lat = Number(q.get('lat'));
  const lon = Number(q.get('lon'));
  if (!q.get('lat') || !q.get('lon') || !Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) {
    return Response.json({ error: 'lat y lon inválidas' }, { status: 400, headers: cors });
  }
  // Redondeo a ~100 m: misma respuesta (y misma entrada de caché) para pedidos casi iguales.
  const la = lat.toFixed(3);
  const lo = lon.toFixed(3);
  try {
    const r = await fetch(`${PVGIS}?lat=${la}&lon=${lo}&outputformat=json`, { signal: AbortSignal.timeout(25000) });
    if (!r.ok) return Response.json({ error: `PVGIS respondió ${r.status}`, detalle: (await r.text()).slice(0, 300) }, { status: 502, headers: cors });
    return Response.json(compactar(await r.json(), Number(la), Number(lo)), {
      headers: {
        ...cors,
        'Cache-Control': 'public, max-age=604800',
        'Netlify-CDN-Cache-Control': 'public, durable, s-maxage=31536000',
      },
    });
  } catch (e) {
    return Response.json({ error: `No se pudo consultar PVGIS: ${e instanceof Error ? e.message : String(e)}` }, { status: 502, headers: cors });
  }
};

export const config: Config = { path: '/tmy', method: ['GET', 'OPTIONS'] };
