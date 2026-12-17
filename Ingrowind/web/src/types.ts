// Tipos de lo que intercambian la interfaz y el puente de Python (`web_api.py`).

export type Condicion = Record<string, string[]>;

export type Campo =
  | { tipo: 'num'; k: string; etiqueta: string; si?: Condicion; calculado?: Condicion }
  | { tipo: 'combo'; k: string; etiqueta: string; opciones: [string, string][]; si?: Condicion }
  | { tipo: 'check'; k: string; etiqueta: string; si?: Condicion }
  | { tipo: 'ciudad'; k: string; etiqueta: string; si?: Condicion }
  | { tipo: 'derivado'; k: string; etiqueta: string; boton?: { etiqueta: string; destino: string }; si?: Condicion }
  | { tipo: 'nota'; etiqueta: string; si?: Condicion };

export type Seccion = { titulo: string; abierta: boolean; campos: Campo[]; si?: Condicion; si_altura?: { min?: number; max?: number } };

export type Tipologia = { id: string; titulo: string; subtitulo: string; secciones: Seccion[]; defectos: Record<string, string> };

export type Ciudad = { v: Record<string, number>; v2005: number | null };

export type Catalogos = { tipologias: Tipologia[]; ciudades: Record<string, Ciudad>; personalizado: string; unidades: string[] };

export type OpcionVista = { k: string; etiqueta: string; valores: string[] };

// Casos del modelo 3D y de los esquemas 2D que ofrece la tipología con el resultado actual.
export type Vistas = { casos3d: string[]; esquemas: string[]; opciones: OpcionVista[] };

export type Tarjeta = { titulo: string; valor: string; sub: string };

export type Resultado = {
  ok: boolean;
  error?: string;
  tarjetas?: Tarjeta[];
  avisos?: string[];
  derivados?: Record<string, string>;
  memoria_html?: string;
  memoria_txt?: string;
  comparacion_html?: string;
  comparacion_txt?: string;
  norma?: '2025' | '2005';
  vistas?: Vistas;
};

export const CAMPOS_IDENT = ['Obra', 'Comitente', 'Ubicación', 'Profesional', 'Revisión'] as const;
export type Identificacion = Record<(typeof CAMPOS_IDENT)[number], string>;

export type Estado = {
  tipologia: string;
  unidad: string;
  ident: Identificacion;
  datos: Record<string, Record<string, string>>;
};

export const ESTADO_INICIAL: Estado = {
  tipologia: 'edificio_sprfv',
  unidad: 'kN/m²',
  ident: { Obra: '', Comitente: '', Ubicación: '', Profesional: '', Revisión: '' },
  datos: {},
};
