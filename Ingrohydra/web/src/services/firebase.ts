// Firebase (solo versión web). La configuración web de Firebase no es secreta: se pasa al compilar con variables VITE_FIREBASE_*
// (ver .env.example). Sin ellas —ventana Qt de escritorio o desarrollo local— la app corre sin login, como siempre.
import type { FirebaseOptions } from 'firebase/app';

export const configFirebase = (env: Record<string, string | undefined> = import.meta.env): FirebaseOptions | null => {
  const apiKey = env.VITE_FIREBASE_API_KEY?.trim();
  const projectId = env.VITE_FIREBASE_PROJECT_ID?.trim();
  if (!apiKey || !projectId) return null;
  return {
    apiKey,
    projectId,
    authDomain: env.VITE_FIREBASE_AUTH_DOMAIN?.trim() || `${projectId}.firebaseapp.com`,
    appId: env.VITE_FIREBASE_APP_ID?.trim(),
  };
};

// Mails autorizados (lista separada por comas en VITE_ALLOWED_EMAILS). Vacía = cualquier cuenta que Firebase Auth acepte.
export const mailPermitido = (mail: string | null | undefined, env: Record<string, string | undefined> = import.meta.env): boolean => {
  const lista = (env.VITE_ALLOWED_EMAILS ?? '').split(',').map((m) => m.trim().toLowerCase()).filter(Boolean);
  return lista.length === 0 || (!!mail && lista.includes(mail.toLowerCase()));
};
