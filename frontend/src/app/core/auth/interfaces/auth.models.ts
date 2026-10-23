/** Cómo acaba un inicio de sesión: dentro, o falta el segundo factor (y con cuáles se puede dar). */
export type Inicio = { dentro: true } | { dentro: false; factores: string[] };

/** El segundo paso: un código (TOTP o de recuperación) o la respuesta de una passkey. */
export interface DatosSegundoFactor {
  factor: 'totp' | 'recuperacion' | 'passkey';
  codigo?: string;
  respuesta?: AuthenticationResponseJSON;
}
