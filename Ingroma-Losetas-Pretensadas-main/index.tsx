import '@comun/estilos.css';
import { montar } from '@comun/arranque';
import App from './App';
import { DOCUMENTO } from './utils/documento';

montar(App, { nombre: 'Entrepisos', clave: DOCUMENTO.clave });
