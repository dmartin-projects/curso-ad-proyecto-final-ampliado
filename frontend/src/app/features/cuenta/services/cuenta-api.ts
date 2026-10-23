import { HttpClient } from '@angular/common/http';
import { inject, Service } from '@angular/core';

import {
  Acceso,
  AltaTotp,
  AplicacionConectada,
  Seguridad,
  SesionActiva,
} from '../../../core/api/tipos';
import { APP_CONFIG } from '../../../core/config';

/** "Mi cuenta": lo que la persona ve y cambia de su propia cuenta. */
@Service()
export class CuentaApi {
  private readonly http = inject(HttpClient);
  private readonly api = inject(APP_CONFIG).apiUrl;

  // ── Aplicaciones conectadas (módulo 90, ejercicio 1)
  aplicaciones() {
    return this.http.get<AplicacionConectada[]>(`${this.api}/auth/aplicaciones/`);
  }

  retirarAcceso(clientId: string) {
    return this.http.delete<void>(`${this.api}/auth/aplicaciones/${encodeURIComponent(clientId)}/`);
  }

  // ── Métodos de acceso: la contraseña y los proveedores vinculados (módulo 91)
  acceso() {
    return this.http.get<Acceso>(`${this.api}/auth/acceso/`);
  }

  desvincular(proveedor: string) {
    return this.http.delete<void>(`${this.api}/auth/acceso/${encodeURIComponent(proveedor)}/`);
  }

  establecerPassword(datos: { nueva: string }) {
    // el access de antes ya no vale (CHECK_REVOKE_TOKEN): la respuesta trae otro, y la cookie de refresh, otra
    return this.http.post<{ access: string }>(`${this.api}/auth/establecer-password/`, datos);
  }

  /** Vincular es entrar en el proveedor: el backend prepara la ida (con mi sesión) y dice a dónde ir. */
  vincular(proveedor: string) {
    return this.http.post<{ url: string }>(
      `${this.api}/auth/social/${encodeURIComponent(proveedor)}/vincular/`,
      null,
    );
  }

  // ── Seguridad: verificación en dos pasos y passkeys (módulo 92)
  seguridad() {
    return this.http.get<Seguridad>(`${this.api}/auth/seguridad/`);
  }

  empezarTotp() {
    return this.http.post<AltaTotp>(`${this.api}/auth/seguridad/totp/`, null);
  }

  /** El primer código de la app confirma el alta; la respuesta trae los códigos de recuperación. */
  confirmarTotp(datos: { codigo: string }) {
    return this.http.post<{ codigos: string[] }>(
      `${this.api}/auth/seguridad/totp/confirmar/`,
      datos,
    );
  }

  /** Ejercicio 2: códigos de recuperación nuevos (los anteriores dejan de valer). */
  regenerarCodigos() {
    return this.http.post<{ codigos: string[] }>(`${this.api}/auth/seguridad/recuperacion/`, null);
  }

  desactivarTotp() {
    return this.http.delete(`${this.api}/auth/seguridad/totp/`);
  }

  retoPasskey() {
    return this.http.post<PublicKeyCredentialCreationOptionsJSON>(
      `${this.api}/auth/seguridad/passkeys/reto/`,
      null,
    );
  }

  registrarPasskey(respuesta: RegistrationResponseJSON) {
    return this.http.post(`${this.api}/auth/seguridad/passkeys/`, { respuesta });
  }

  quitarPasskey(id: number) {
    return this.http.delete(`${this.api}/auth/seguridad/passkeys/${id}/`);
  }

  // ── Sesiones abiertas (módulo 92)
  sesiones() {
    return this.http.get<SesionActiva[]>(`${this.api}/auth/sesiones/`);
  }

  cerrarSesion(sid: string) {
    return this.http.delete<void>(`${this.api}/auth/sesiones/${sid}/`);
  }

  cerrarLasDemas() {
    return this.http.post<{ cerradas: number }>(
      `${this.api}/auth/sesiones/cerrar-las-demas/`,
      null,
    );
  }
}
