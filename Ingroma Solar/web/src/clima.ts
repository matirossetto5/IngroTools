// Clima del lugar: año meteorológico típico (TMY) de PVGIS, pedido desde el navegador y guardado en el dispositivo
// por ubicación (a ~1 km). Así la segunda cotización del mismo lugar sale al instante y también sin conexión.
export type Tmy = { outputs: { tmy_hourly: unknown[] }; inputs?: unknown };
export type OrigenClima = 'red' | 'guardado' | 'ninguno';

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

export const pedirClima = async (lat: number, lon: number, esperaMs = 25000): Promise<{ tmy: Tmy | null; origen: OrigenClima }> => {
  const clave = claveClima(lat, lon);
  const guardado = await leerGuardado(clave);
  if (guardado) return { tmy: guardado, origen: 'guardado' };
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), esperaMs);
  try {
    const r = await fetch(urlPvgis(lat, lon), { signal: ctl.signal });
    if (!r.ok) throw new Error(`PVGIS respondió ${r.status}`);
    const json: unknown = await r.json();
    if (!tmyValido(json)) throw new Error('respuesta incompleta');
    await guardar(clave, json);
    return { tmy: json, origen: 'red' };
  } catch {
    return { tmy: null, origen: 'ninguno' };
  } finally { clearTimeout(t); }
};
