import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { configWeb } from '../shared/web/vite';

// `www/` se versiona: es la interfaz que abre la ventana de escritorio (run_local.py).
export default defineConfig(configWeb(3000, [react()], { salida: 'www' }));
