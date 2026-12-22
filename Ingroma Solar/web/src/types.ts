// Tipos de lo que intercambian la interfaz y el puente de Python (`web_api.py`).

export type Condicion = Record<string, string[]>;

type Base = { etiqueta: string; si?: Condicion; ayuda?: string };
export type Campo =
  | (Base & { tipo: 'num'; k: string; unidad?: string })
  | (Base & { tipo: 'texto'; k: string })
  | (Base & { tipo: 'combo'; k: string; opciones: [string, string][]; unidad?: string })
  | (Base & { tipo: 'check'; k: string })
  | (Base & { tipo: 'nota' });

export type Seccion = { titulo: string; abierta: boolean; campos: Campo[]; si?: Condicion };
export type Tipologia = { id: string; titulo: string; secciones: Seccion[]; defectos: Record<string, string> };
export type Ciudad = { etiqueta: string; lat: number; lon: number; alt: number; clima: string };
export type Catalogos = { tipologias: Tipologia[]; ciudades: Ciudad[] };

export type Grafico = { titulo: string; svg: string };

export type Oferta = {
  nombre: string; recomendada: boolean; paneles: number; kwp: number; produccion_anual: number; cobertura: number; area: number;
  inversion_ars: number; inversion_usd: number; ahorro_anual: number; ahorro_mensual: number; recupero_anios: number | null;
  ahorro_total: number; limitada_por_techo: boolean; flujo: number[]; produccion_mensual: number[]; propuesta_html: string; graficos?: Grafico[];
};

export type Resultado = {
  ok: boolean; error?: string; ciudad?: string; consumo_anual?: number; precio_kwh?: number; inclinacion?: number; azimut?: number;
  rendimiento?: number; consumo_mensual?: number[]; estacional?: boolean;
  clima?: { fuente: string; etiqueta: string; respaldo: boolean };
  advertencias?: string[]; avisos_internos?: string[]; ofertas?: Oferta[]; graficos_clima?: Grafico[];
};

export type Estado = {
  tipologia: string;
  datos: Record<string, Record<string, string>>; // solo lo que difiere de los valores iniciales
};

export const ESTADO_INICIAL: Estado = { tipologia: 'rapida', datos: {} };
