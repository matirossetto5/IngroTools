import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { configWeb } from '../../shared/web/vite';

export default defineConfig(configWeb(3001, [react()], { navegador: true }));
