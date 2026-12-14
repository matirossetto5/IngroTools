import { describe, expect, it } from 'vitest';
import { claveClima, expandir, tmyValido, urlProxy, urlPvgis } from './clima';

describe('clima', () => {
  it('arma la consulta de PVGIS con 3 decimales', () => {
    expect(urlPvgis(-31.4201, -64.1888)).toBe('https://re.jrc.ec.europa.eu/api/v5_3/tmy?lat=-31.420&lon=-64.189&outputformat=json');
  });
  it('la clave guardada distingue ciudades y agrupa a ~1 km', () => {
    expect(claveClima(-31.42, -64.19)).toBe(claveClima(-31.4201, -64.1899));
    expect(claveClima(-31.42, -64.19)).not.toBe(claveClima(-32.95, -60.64));
  });
  it('solo acepta un año completo', () => {
    expect(tmyValido(null)).toBe(false);
    expect(tmyValido({ outputs: { tmy_hourly: new Array(100) } })).toBe(false);
    expect(tmyValido({ outputs: { tmy_hourly: new Array(8760) } })).toBe(true);
  });
  it('el archivo compacto vuelve al formato de PVGIS', () => {
    const t = expandir({ tiempo: ['20050101:0000', '20050101:0100'], 'G(h)': [0, 10], 'Gb(n)': [0, 5], 'Gd(h)': [0, 4], T2m: [20.5, 21], WS10m: [1, 2], lat: -31.4, lon: -64.2 });
    expect(t.outputs.tmy_hourly[1]).toEqual({ 'time(UTC)': '20050101:0100', 'G(h)': 10, 'Gb(n)': 5, 'Gd(h)': 4, T2m: 21, WS10m: 2 });
    expect(tmyValido(t)).toBe(false); // dos horas no son un año
  });
  it('arma la consulta al intermediario sin barras dobles', () => {
    expect(urlProxy('https://x.netlify.app/', -31.4201, -64.1888)).toBe('https://x.netlify.app/tmy?lat=-31.420&lon=-64.189');
  });
});
