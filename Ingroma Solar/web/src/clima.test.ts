import { describe, expect, it } from 'vitest';
import { claveClima, tmyValido, urlPvgis } from './clima';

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
});
