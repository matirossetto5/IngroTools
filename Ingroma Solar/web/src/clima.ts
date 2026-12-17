// Clima del lugar: año meteorológico típico (TMY) de PVGIS. En orden:
// 1. lo ya guardado en este dispositivo para esa ubicación (~1 km);
// 2. el archivo que viene con la app (public/clima/, bajado de PVGIS por scripts/bajar_clima.py): PVGIS no habilita
//    CORS, así que el navegador en general no puede consultarlo directo;
// 3. el intermediario gratuito (función de Netlify en `proxy-pvgis/`, URL en VITE_PROXY_PVGIS): cualquier ubicación;
// 4. PVGIS directo (por si algún día habilita CORS);
// 5. nada: Python usa la estimación de cielo despejado y lo avisa.
export type Tmy = { outputs: { tmy_hourly: unknown[] }; inputs?: unknown };
export type OrigenClima = 'red' | 'incluido' | 'guardado' | 'ninguno';

export const PROXY_PVGIS: string = (import.meta.env.VITE_PROXY_PVGIS ?? '').trim();

export const urlProxy = (base: string, lat: number, lon: number): string =>
  `${base.replace(/\/+$/, '')}/tmy?lat=${lat.toFixed(3)}&lon=${lon.toFixed(3)}`;

// Formato compacto de public/clima/*.json: una lista por columna, en vez de una fila por hora.
export type ClimaCompacto = { tiempo: string[]; 'G(h)': number[]; 'Gb(n)': number[]; 'Gd(h)': number[]; T2m: number[]; WS10m: number[]; lat?: number; lon?: number };
const COLUMNAS = ['G(h)', 'Gb(n)', 'Gd(h)', 'T2m', 'WS10m'] as const;

// Vuelve al formato de PVGIS, que es el que lee Python (`web_api.clima_pvgis`).
export const expandir = (c: ClimaCompacto): Tmy => ({
  inputs: { location: { latitude: c.lat, longitude: c.lon } },
  outputs: {
    tmy_hourly: c.tiempo.map((t, i) => {
      const fila: Record<string, string | number> = { 'time(UTC)': t };
      for (const k of COLUMNAS) fila[k] = c[k][i];
      return fila;
    }),
  },
});

const CACHE = 'solar-clima-v1';

export const urlPvgis = (lat: number, lon: number): string =>
  `https://re.jrc.ec.europa.eu/api/v5_3/tmy?lat=${lat.toFixed(3)}&lon=${lon.toFixed(3)}&outputformat=json`;

// La clave redondea a 2 decimales (~1 km): dos ciudades distintas nunca comparten clima.
export const claveClima = (lat: number, lon: number): string => `https://clima.local/tmy/${lat.toFixed(2)}/${lon.toFixed(2)}`;

export const tmyValido = (x: unknown): x is Tmy => {
  const filas = (x as Tmy | null)?.outputs?.tmy_hourly;
  return Array.isArray(filas) && filas.length >= 8000;
};

const leerGuardado = async (clave: string): Promise<Tmy | null> => {
  try {
    const hit = await (await caches.open(CACHE)).match(clave);
    const t = hit ? await hit.json() : null;
    return tmyValido(t) ? t : null;
  } catch { return null; }
};

const guardar = async (clave: string, t: Tmy): Promise<void> => {
  try { await (await caches.open(CACHE)).put(clave, new Response(JSON.stringify(t), { headers: { 'content-type': 'application/json' } })); } catch { /* sin caché */ }
};

const pedirConTiempo = async (url: string, esperaMs: number): Promise<Response> => {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), esperaMs);
  try { return await fetch(url, { signal: ctl.signal }); } finally { clearTimeout(t); }
};

// Archivo incluido o respuesta del intermediario: los dos vienen en formato compacto.
const compactoDe = async (url: string, esperaMs = 30000): Promise<Tmy | null> => {
  try {
    const r = await pedirConTiempo(url, esperaMs);
    if (!r.ok) return null;
    const c = (await r.json()) as ClimaCompacto; // si el servidor devuelve otra cosa (p. ej. index.html), falla acá
    const t = Array.isArray(c?.tiempo) && COLUMNAS.every((k) => Array.isArray(c[k]) && c[k].length === c.tiempo.length) ? expandir(c) : null;
    return tmyValido(t) ? t : null;
  } catch { return null; }
};

export const pedirClima = async (lat: number, lon: number, archivo?: string, proxy = PROXY_PVGIS, esperaMs = 25000): Promise<{ tmy: Tmy | null; origen: OrigenClima }> => {
  const clave = claveClima(lat, lon);
  const guardado = await leerGuardado(clave);
  if (guardado) return { tmy: guardado, origen: 'guardado' };
  const incluido = archivo ? await compactoDe(archivo) : null;
  if (incluido) return { tmy: incluido, origen: 'incluido' };
  const intermediario = proxy ? await compactoDe(urlProxy(proxy, lat, lon), esperaMs + 5000) : null;
  if (intermediario) {
    await guardar(clave, intermediario);
    return { tmy: intermediario, origen: 'red' };
  }
  try {
    const r = await pedirConTiempo(urlPvgis(lat, lon), esperaMs);
    if (!r.ok) throw new Error(`PVGIS respondió ${r.status}`);
    const json: unknown = await r.json();
    if (!tmyValido(json)) throw new Error('respuesta incompleta');
    await guardar(clave, json);
    return { tmy: json, origen: 'red' };
  } catch {
    return { tmy: null, origen: 'ninguno' };
  }
};
