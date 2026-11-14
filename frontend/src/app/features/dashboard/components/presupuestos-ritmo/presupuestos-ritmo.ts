import { CurrencyPipe } from '@angular/common';
import { Component, computed, input, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { RouterLink } from '@angular/router';

import type { PresupuestoConRitmo } from '../../interfaces/ritmo-del-mes.models';
import { BarraPresupuesto } from '../../../../shared/components/barra-presupuesto/barra-presupuesto';
import { TEXTO_ESTADO } from '../../../../shared/utils/ritmo';

/** Cuántos se ven de entrada: los que peor van (vienen ordenados). */
const VISIBLES = 3;

/** Módulo 108: cada presupuesto con su estado en palabras, su barra y la raya de "hoy". */
@Component({
  selector: 'app-presupuestos-ritmo',
  imports: [CurrencyPipe, RouterLink, MatButtonModule, BarraPresupuesto],
  templateUrl: './presupuestos-ritmo.html',
})
export class PresupuestosRitmo {
  readonly presupuestos = input.required<PresupuestoConRitmo[]>();
  /** false en meses pasados o futuros: la raya de hoy no tiene sentido */
  readonly conHoy = input(true);

  protected readonly textoEstado = TEXTO_ESTADO;
  protected readonly todos = signal(false);
  protected readonly visibles = computed(() =>
    this.todos() ? this.presupuestos() : this.presupuestos().slice(0, VISIBLES),
  );
  protected readonly ocultos = computed(() => this.presupuestos().length - VISIBLES);
  protected readonly abs = Math.abs;
}
