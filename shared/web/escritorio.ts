// La página corre en la ventana de escritorio (Entrepisos, run_local.py): abrir, guardar, volver al tablero y avisar al
// cerrar los hace esa ventana con su menú Archivo, así que la página no los repite.
export const enEscritorio = (): boolean => Boolean((window as unknown as { __INGRO_ESCRITORIO__?: boolean }).__INGRO_ESCRITORIO__);
