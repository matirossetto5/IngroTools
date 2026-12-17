import { describe, expect, it } from 'vitest';
import { configFirebase, mailPermitido } from './firebase';

describe('configFirebase', () => {
  it('sin clave o sin proyecto no hay login (escritorio / desarrollo)', () => {
    expect(configFirebase({})).toBeNull();
    expect(configFirebase({ VITE_FIREBASE_API_KEY: 'k' })).toBeNull();
  });
  it('arma la configuración y deduce authDomain', () => {
    expect(configFirebase({ VITE_FIREBASE_API_KEY: ' k ', VITE_FIREBASE_PROJECT_ID: 'ingro' })).toMatchObject({
      apiKey: 'k', projectId: 'ingro', authDomain: 'ingro.firebaseapp.com',
    });
  });
});

describe('mailPermitido', () => {
  const env = { VITE_ALLOWED_EMAILS: 'a@x.com, B@x.com' };
  it('acepta solo los de la lista, sin distinguir mayúsculas', () => {
    expect(mailPermitido('b@X.com', env)).toBe(true);
    expect(mailPermitido('c@x.com', env)).toBe(false);
    expect(mailPermitido(null, env)).toBe(false);
  });
  it('lista vacía = todos', () => expect(mailPermitido('c@x.com', {})).toBe(true));
});
