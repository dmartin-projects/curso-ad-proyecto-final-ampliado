import { HttpClient } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { form, FormField, FormRoot, required } from '@angular/forms/signals';
import { MatButtonModule } from '@angular/material/button';
import { MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { lastValueFrom } from 'rxjs';

import { FactoresReautenticacion } from '../../api/tipos';
import { APP_CONFIG } from '../../config';
import { ErrorApi } from '../../http/errores';
import { AuthStore } from '../auth-store';
import { esCancelacion, Passkeys } from '../passkeys';
import { Navegador, Social } from '../social';

/** La ventana del step-up: confirmar con la contraseña, un código o una passkey (la abre Reautenticacion). */
@Component({
  selector: 'app-reautenticar',
  imports: [
    FormField,
    FormRoot,
    MatButtonModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
  ],
  templateUrl: './dialogo-reautenticar.html',
})
export class DialogoReautenticar {
  private readonly http = inject(HttpClient);
  private readonly api = inject(APP_CONFIG).apiUrl;
  private readonly ref = inject<MatDialogRef<DialogoReautenticar, boolean>>(MatDialogRef);
  private readonly navegador = inject(Navegador);
  private readonly auth = inject(AuthStore);
  protected readonly passkeys = inject(Passkeys);
  protected readonly social = inject(Social);
  protected readonly factores = signal<FactoresReautenticacion | null>(null);
  protected readonly conTotp = signal(false);
  protected readonly error = signal<string | null>(null);
  private readonly modelo = signal({ codigo: '' });

  protected readonly formulario = form(this.modelo, (r) => required(r.codigo), {
    submission: {
      action: async () => {
        const factor = this.conTotp() ? 'totp' : 'contrasena';
        await this.enviar({ factor, codigo: this.modelo().codigo });
        return null;
      },
    },
  });

  constructor() {
    this.http.get<FactoresReautenticacion>(`${this.api}/auth/reautenticar/`).subscribe((f) => {
      this.factores.set(f);
      this.conTotp.set(f.factores.includes('totp'));
    });
  }

  protected async conPasskey() {
    try {
      const opciones = await lastValueFrom(
        this.http.post<PublicKeyCredentialRequestOptionsJSON>(
          `${this.api}/auth/reautenticar/reto/`,
          null,
        ),
      );
      await this.enviar({ factor: 'passkey', respuesta: await this.passkeys.firmar(opciones) });
    } catch (e) {
      if (!esCancelacion(e)) this.error.set('No se ha podido usar la passkey.');
    }
  }

  /** Ejercicio 3: la ida al proveedor para ESTA sesión (con el JWT); a la vuelta, la sesión ya es reciente. */
  protected async conProveedor(proveedor: string) {
    const { url } = await lastValueFrom(
      this.http.post<{ url: string }>(
        `${this.api}/auth/social/${encodeURIComponent(proveedor)}/reautenticar/`,
        { volver: location.pathname },
      ),
    );
    this.navegador.ir(url);
  }

  /** Sin nada con qué confirmarlo (GitHub no dice cuándo se autenticó): una sesión nueva lo es por definición. */
  protected salir() {
    this.ref.close(false);
    this.auth.logout();
  }

  private async enviar(datos: object) {
    this.error.set(null);
    try {
      await lastValueFrom(this.http.post(`${this.api}/auth/reautenticar/`, datos));
      this.ref.close(true);
    } catch (e) {
      const errores = e instanceof ErrorApi ? Object.values(e.errores).flat() : [];
      this.error.set(
        errores[0] ?? (e instanceof ErrorApi ? e.titulo : 'No se ha podido comprobar.'),
      );
    }
  }
}
