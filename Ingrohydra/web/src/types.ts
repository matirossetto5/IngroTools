import { IDENT_VACIA, type Identificacion } from '@comun/obra';

export type Pestana = 'canales' | 'bajantes' | 'conductales' | 'presion';
export const PESTANAS: { id: Pestana; nombre: string; memoria: string }[] = [
  { id: 'canales', nombre: 'Canales', memoria: 'Canal' },
  { id: 'bajantes', nombre: 'Bajantes', memoria: 'Bajantes' },
  { id: 'conductales', nombre: 'Conductales', memoria: 'Conductales' },
  { id: 'presion', nombre: 'Presión', memoria: 'Presión' },
];

export const PERSONALIZADO = 'Personalizado';

export type Catalogos = {
  manning: { nombre: string; n: number }[];
  localidades: { nombre: string; provincia: string; intensidad: number; estimada: boolean }[];
  rugosidades: { nombre: string; texto: string }[];
  fluidos: string[];
  bajantes: { comerciales: [string, number][]; factorDefecto: number; rugosidadDefecto: number; recomendados: [number, string][] };
  conductales: { diametros: number[]; maximoTramos: number };
  presion: { velocidadMaxDefecto: number; diametros: number[]; fluidoDefecto: string };
  anchoChapa: number;
};

export type Esquema = { titulo: string; svg: string };

export type Resultado = {
  ok: boolean;
  error?: string;
  resumen?: { verifica: boolean; texto: string };
  derivados?: string;
  filas?: [string, string, string][];
  tabla?: { columnas: string[]; filas: string[][]; columnaVerifica: number };
  avisos?: string[];
  segmentos?: [string, string][];
  memoria_html?: string;
  memoria_txt?: string;
  esquemas?: Esquema[];
  porBajada?: { cantidad: number; ls: number }; // solo Canales: lo toma la pestaña Bajantes
};


// Los campos numéricos se guardan como texto para poder escribir «0,5» o dejar el campo vacío mientras se edita;
// Python acepta coma o punto decimal.
export type DatosCanales = {
  tipo: 'rectangular' | 'trapezoidal' | 'circular';
  pendiente: string; material: string; n: string;
  rectangular: { base: string; mismaAltura: boolean; altura: string; alturaIzq: string; alturaDer: string; pestanaIzq: string; pestanaDer: string; factorPct: string };
  trapezoidal: { base: string; anchoSuperior: string; altura: string; factorPct: string };
  circular: { diametro: string; llenado: string; factorPct: string };
  aporte: { modo: 'directa' | 'faldon'; area: string; largo: string; ancho: string; nTramos: string; localidad: string; intensidad: string; coef: string };
};
export type DatosBajantes = { factor: string; rugosidad: string; tramos: { nombre: string; aporteLs: string }[] };
export type TramoConductal = { nombre: string; longitud: string; ancho: string; largo: string; diametro: string; pendiente: string; n: string; cantidad: string; cotaProyecto: string; cotaInicial: string };
export type DatosConductales = { localidad: string; intensidad: string; tramos: TramoConductal[]; precios: Record<string, string> };
export type DatosPresion = { modo: 'perdida' | 'caudal'; fluido: string; material: string; caudalLs: string; cargaDisponible: string; longitud: string; sumaK: string; diametro: string; velocidadMax: string; perdidaMax: string };

export type Estado = {
  ident: Identificacion;
  canales: DatosCanales; bajantes: DatosBajantes; conductales: DatosConductales; presion: DatosPresion;
};

export const ESTADO_INICIAL: Estado = {
  ident: IDENT_VACIA,
  canales: {
    tipo: 'rectangular', pendiente: '0.005', material: 'Metal galvanizado', n: '0.016',
    rectangular: { base: '0.48', mismaAltura: true, altura: '0.10', alturaIzq: '0.10', alturaDer: '0.10', pestanaIzq: '0', pestanaDer: '0', factorPct: '50' },
    trapezoidal: { base: '0.40', anchoSuperior: '0.60', altura: '0.15', factorPct: '50' },
    circular: { diametro: '0.20', llenado: '0.70', factorPct: '100' },
    aporte: { modo: 'directa', area: '304', largo: '20', ancho: '15', nTramos: '1', localidad: PERSONALIZADO, intensidad: '200', coef: '1' },
  },
  bajantes: { factor: '0.33', rugosidad: '0.25', tramos: [{ nombre: 'Bajada 1', aporteLs: '5' }] },
  conductales: {
    localidad: PERSONALIZADO, intensidad: '200', precios: {},
    tramos: [{ nombre: 'Tramo 1', longitud: '10', ancho: '5', largo: '4', diametro: '', pendiente: '0.010', n: '0.009', cantidad: '1', cotaProyecto: '0.00', cotaInicial: '-0.80' }],
  },
  presion: { modo: 'perdida', cargaDisponible: '10', fluido: 'Agua', material: 'PVC', caudalLs: '50', longitud: '100', sumaK: '0', diametro: 'auto', velocidadMax: '2', perdidaMax: '' },
};
