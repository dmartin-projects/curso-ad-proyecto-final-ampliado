import { HttpClient } from '@angular/common/http';
import { inject, Service } from '@angular/core';

import { Acceso, AplicacionConectada } from '../../../core/api/tipos';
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
}
