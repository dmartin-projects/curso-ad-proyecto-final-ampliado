import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, computed, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import type { RitmoDelMes } from '../../interfaces/ritmo-del-mes.models';
import { BarraPresupuesto } from '../../../../shared/components/barra-presupuesto/barra-presupuesto';
import { TEXTO_ESTADO } from '../../../../shared/utils/ritmo';

/**
 * Módulo 108: lo primero que se ve. Contesta a "¿cuánto me queda y cómo voy?" con frases, no con un panel
 * de cifras sueltas. El color del estado siempre va con su texto.
 */
@Component({
  selector: 'app-ritmo-del-mes',
  imports: [CurrencyPipe, DatePipe, RouterLink, BarraPresupuesto],
  templateUrl: './ritmo-del-mes.html',
  styleUrl: './ritmo-del-mes.css',
})
export class RitmoDelMesCard {
  readonly ritmo = input.required<RitmoDelMes>();
  /** AAAA-MM, para los textos ("hasta el 30 de noviembre") */
  readonly mes = input.required<string>();

  protected readonly textoEstado = TEXTO_ESTADO;
  protected readonly ultimoDia = computed(() => `${this.mes()}-${this.ritmo().diasDelMes}`);
  protected readonly hoyEnBarra = computed(
    () => (this.ritmo().dia / this.ritmo().diasDelMes) * 100,
  );
  protected readonly abs = Math.abs;
}
