// Configuración de Vite común a las herramientas web: cada una pone su puerto y, si hace falta, su carpeta de salida.
import { dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const comun = dirname(fileURLToPath(import.meta.url));

// `navegador`: corre también las pruebas que necesitan un navegador simulado (jsdom); alcanza con que lo haga una herramienta.
export const configWeb = (puerto: number, plugins: unknown[], { salida = 'dist', navegador = false } = {}) => ({
  base: './',
  // Solo esta PC (127.0.0.1), y permiso para leer las piezas comunes, que están fuera de la carpeta de la herramienta.
  server: { port: puerto, host: '127.0.0.1', fs: { allow: ['.', comun] } },
  build: { outDir: salida, emptyOutDir: true, chunkSizeWarningLimit: 1500 },
  plugins: plugins as never[],
  // Las piezas comunes no tienen node_modules propio: usan las dependencias de la herramienta que las compila.
  resolve: { alias: { '@comun': comun }, dedupe: ['react', 'react-dom', 'firebase', 'vitest'] },
  test: {
    include: ['**/*.test.{ts,tsx}', `${comun}/**/*.test.ts`, ...(navegador ? [`${comun}/**/*.dom.test.tsx`] : [])],
    exclude: ['**/node_modules/**', '**/dist*/**', '**/www/**'],
  },
});
