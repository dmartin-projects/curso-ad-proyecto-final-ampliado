import {
  afterNextRender,
  Component,
  computed,
  DestroyRef,
  inject,
  input,
  signal,
} from '@angular/core';
import { email, form, FormField, FormRoot, required } from '@angular/forms/signals';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatDividerModule } from '@angular/material/divider';
import { MatInputModule } from '@angular/material/input';
import { Router, RouterLink } from '@angular/router';
import { firstValueFrom, lastValueFrom } from 'rxjs';

import { AuthStore } from '../../../../core/auth/auth-store';
import { Inicio } from '../../../../core/auth/interfaces/auth.models';
import { esCancelacion, Passkeys } from '../../../../core/auth/passkeys';
import { mensajeSocial, Social } from '../../../../core/auth/social';
import { RUTA_HOGARES } from '../../../../core/config';
import { ErrorApi } from '../../../../core/http/errores';

/** Un poco menos que los 5 minutos que el servidor guarda el reto de la passkey. */
const RENOVAR_RETO_MS = 4 * 60_000;

@Component({
  selector: 'app-login',
  imports: [
    FormField,
    FormRoot,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatButtonModule,
    RouterLink,
    MatDividerModule,
  ],
  templateUrl: './login.html',
})
export default class Login {
  private readonly auth = inject(AuthStore);
  private readonly router = inject(Router);
  readonly volver = input<string>(); // ?volver=/hogares/3/tickets (withComponentInputBinding)
  // Módulo 91: con lo que vuelve el backend si el inicio de sesión con un proveedor no se completa
  readonly codigoSocial = input<string>(undefined, { alias: 'error_social' });
  readonly proveedor = input<string>();
  protected readonly social = inject(Social);
  protected readonly errorSocial = computed(() => {
    const codigo = this.codigoSocial();
    return codigo ? mensajeSocial(codigo, this.social.nombre(this.proveedor())) : null;
  });
  protected readonly nombres = computed(() =>
    this.social
      .proveedores()
      .map((p) => p.nombre)
      .join(', '),
  );
  protected readonly error = signal<string | null>(null);
  protected readonly modelo = signal({ email: '', password: '' });
  private readonly passkeys = inject(Passkeys);
  protected readonly conPasskeys = computed(
    () => this.passkeys.disponible() && this.social.disponible(),
  );
  /** La espera del autorrelleno (conditional UI): se aborta al salir o al pulsar el botón (una ceremonia cada vez). */
  private autorrelleno: AbortController | null = null;
  private destruido = false;

  constructor() {
    afterNextRender(() => void this.ofrecerEnElAutorrelleno());
    inject(DestroyRef).onDestroy(() => {
      this.destruido = true;
      this.autorrelleno?.abort();
    });
  }

  protected readonly f = form(
    this.modelo,
    (r) => {
      required(r.email, { message: 'Escribe tu email' });
      email(r.email, { message: 'No parece un email' });
      required(r.password);
    },
    {
      submission: {
        action: async () => {
          this.error.set(null);
          try {
            await this.seguir(
              await firstValueFrom(this.auth.login(this.modelo().email, this.modelo().password)),
            );
          } catch (e) {
            const mensajes: Record<number, string> = {
              401: 'Email o contraseña incorrectos.',
              429: 'Demasiados intentos. Espera un minuto y vuelve a probar.',
            };
            this.error.set((e instanceof ErrorApi && mensajes[e.status]) || 'No se pudo entrar.');
          }
          return null;
        },
      },
    },
  );

  /** Dentro, a donde iba; con MFA, al segundo paso (el login a medias está en una cookie HttpOnly). */
  private async seguir(inicio: Inicio) {
    if (inicio.dentro) await this.router.navigateByUrl(this.volver() ?? RUTA_HOGARES);
    else
      await this.router.navigate(['/login/segundo-factor'], {
        queryParams: { volver: this.volver() ?? null },
      });
  }

  protected async entrarConPasskey() {
    this.autorrelleno?.abort();
    this.autorrelleno = null;
    // Si se cancela la ventana (o falla), el autorrelleno vuelve a ofrecerse: el email sigue ahí
    if ((await this.conPasskey({ condicional: false })) !== 'dentro')
      void this.ofrecerEnElAutorrelleno();
  }

  /** Conditional UI: las passkeys de Gastos aparecen en el autorrelleno del email, sin ventanas ni botones. */
  private async ofrecerEnElAutorrelleno() {
    if (!this.conPasskeys() || !(await this.passkeys.autorrelleno())) return;
    // El reto vive 5 minutos en el servidor: quien deja el login abierto más y elige su passkey recibiría un error.
    // La espera se rearma cada 4 minutos con un reto nuevo, hasta que entra, se va o pulsa el botón
    while (!this.destruido) {
      const espera = new AbortController();
      this.autorrelleno = espera;
      const renovar = setTimeout(() => espera.abort(), RENOVAR_RETO_MS);
      const resultado = await this.conPasskey({ condicional: true, signal: espera.signal });
      clearTimeout(renovar);
      if (resultado !== 'cancelado' || this.autorrelleno !== espera) return;
    }
  }

  private async conPasskey(opciones: {
    condicional: boolean;
    signal?: AbortSignal;
  }): Promise<'dentro' | 'cancelado' | 'error'> {
    this.error.set(null);
    try {
      const reto = await lastValueFrom(this.auth.retoPasskey());
      const respuesta = await this.passkeys.firmar(reto, opciones);
      await this.seguir(await firstValueFrom(this.auth.entrarConPasskey(respuesta)));
      return 'dentro';
    } catch (e) {
      if (esCancelacion(e)) return 'cancelado';
      this.error.set('No se ha podido entrar con la passkey.');
      return 'error';
    }
  }
}
