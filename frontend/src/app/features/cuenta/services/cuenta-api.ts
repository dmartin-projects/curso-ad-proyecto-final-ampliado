import { HttpClient } from '@angular/common/http';
import { inject, Service } from '@angular/core';

import { AplicacionConectada } from '../../../core/api/tipos';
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
}
