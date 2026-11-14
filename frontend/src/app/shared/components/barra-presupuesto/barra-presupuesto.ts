import { CurrencyPipe } from '@angular/common';
import { Component, computed, input } from '@angular/core';

import { Estado } from '../../utils/ritmo';

/**
 * Módulo 108: la barra de un presupuesto, con la raya de "hoy" (dónde deberías ir gastando lo justo cada
 * día). Es un role="meter": un lector de pantalla oye "Gastado de Súper, 226,10 € de 400,00 €".
 * El color sale del estado, pero el estado en palabras lo pone quien la usa, al lado.
 */
@Component({
  selector: 'app-barra-presupuesto',
  imports: [CurrencyPipe],
  template: `
    <div
      class="barra"
      [class.gruesa]="gruesa()"
      role="meter"
      [attr.aria-label]="etiqueta()"
      aria-valuemin="0"
      [attr.aria-valuemax]="importe()"
      [attr.aria-valuenow]="gastado()"
      [attr.aria-valuetext]="(gastado() | currency) + ' de ' + (importe() | currency)"
    >
      <span class="relleno" [attr.data-estado]="estado()" [style.width.%]="llenado()"></span>
      @if (hoy() !== null) {
        <span class="hoy" [style.left.%]="hoy()" aria-hidden="true">
          @if (gruesa()) {
            <span>hoy</span>
          }
        </span>
      }
    </div>
  `,
  styleUrl: './barra-presupuesto.css',
})
export class BarraPresupuesto {
  readonly gastado = input.required<number>();
  readonly importe = input.required<number>();
  readonly estado = input.required<Estado>();
  readonly etiqueta = input.required<string>();
  /** Dónde cae hoy, 0-100; null en un mes que no es el actual (la raya no tiene sentido) */
  readonly hoy = input<number | null>(null);
  /** La grande del resumen, con la palabra "hoy" encima */
  readonly gruesa = input(false);

  /** La barra no se sale aunque te pases */
  protected readonly llenado = computed(() =>
    this.importe() > 0 ? Math.min(100, (this.gastado() / this.importe()) * 100) : 0,
  );
}
