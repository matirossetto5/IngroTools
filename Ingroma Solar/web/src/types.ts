import { IDENT_VACIA } from '@comun/obra';
import type { EstadoTipologias, Tipologia } from '@comun/tipologias';

// Tipos de lo que intercambian la interfaz y el puente de Python (`web_api.py`).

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

// Solar no usa los datos de obra ni hipótesis: el nombre del cliente es un campo más del formulario.
export type Estado = EstadoTipologias;

export const ESTADO_INICIAL: Estado = { tipologia: 'rapida', ident: IDENT_VACIA, datos: {}, hipotesis: {} };
