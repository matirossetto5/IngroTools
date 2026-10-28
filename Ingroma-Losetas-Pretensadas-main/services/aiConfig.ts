// Configuración y mensajes de error del asistente de IA (sin dependencias, así se prueba sin la librería de Google).

// Modelo por defecto. Es una versión de vista previa: Google puede retirarla. Si deja de existir, poner otro en
// `.env.local` (GEMINI_MODEL=...) sin recompilar; el mensaje de error lo indica.
export const DEFAULT_GEMINI_MODEL = 'gemini-3-flash-preview';

type EntornoIA = { GEMINI_API_KEY?: string; GEMINI_MODEL?: string } | undefined;

// El lanzador (run_local.py) inyecta window.__INGRO_ENV__ en runtime; la clave nunca queda en el bundle.
export const entornoIA = (): EntornoIA => (typeof window === 'undefined' ? undefined : (window as any).__INGRO_ENV__);

export const modeloGemini = (env: EntornoIA = entornoIA()): string => env?.GEMINI_MODEL?.trim() || DEFAULT_GEMINI_MODEL;

export const SIN_CLAVE = 'Error: API Key no configurada. Poner GEMINI_API_KEY en el archivo .env.local y reabrir la aplicación.';

// Cada causa se muestra distinta para que el usuario sepa qué corregir (antes todo era «Error de conexión con IA»).
export const mensajeErrorIA = (error: unknown, modelo: string = DEFAULT_GEMINI_MODEL): string => {
  const e = error as { status?: unknown; message?: unknown } | null;
  const status = typeof e?.status === 'number' ? e.status : undefined;
  const texto = typeof e?.message === 'string' ? e.message : '';
  if (status === 401 || status === 403 || /api key (not valid|expired)|API_KEY_INVALID|permission/i.test(texto)) {
    return 'La clave de Gemini fue rechazada (inválida, vencida o sin permiso). Revisar GEMINI_API_KEY en .env.local.';
  }
  if (status === 400 && /api key/i.test(texto)) {
    return 'La clave de Gemini no es válida. Revisar GEMINI_API_KEY en .env.local.';
  }
  if (status === 404 || /not found|no longer available|is not supported/i.test(texto)) {
    return `El modelo «${modelo}» ya no está disponible. Indicar otro con GEMINI_MODEL=... en .env.local y reabrir la aplicación.`;
  }
  if (status === 429 || /quota|rate.?limit|RESOURCE_EXHAUSTED/i.test(texto)) {
    return 'Se alcanzó la cuota o el límite de consultas de Gemini. Esperar unos minutos o revisar el plan de la clave.';
  }
  if (status !== undefined && status >= 500) {
    return `El servicio de Gemini no está disponible en este momento (error ${status}). Reintentar más tarde.`;
  }
  if (status === undefined && /failed to fetch|network|fetch failed|offline/i.test(texto)) {
    return 'Sin conexión a internet (o bloqueada): el asistente necesita acceso a Google.';
  }
  return `No se pudo consultar a la IA${status !== undefined ? ` (error ${status})` : ''}. Detalle: ${texto || 'desconocido'}`;
};
