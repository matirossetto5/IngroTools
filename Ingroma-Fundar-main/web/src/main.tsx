import '@comun/estilos.css';
import { montar } from '@comun/arranque';
import App from './App';
import { DOCUMENTO } from './storage';

montar(App, { nombre: 'Fundar', clave: DOCUMENTO.clave });
