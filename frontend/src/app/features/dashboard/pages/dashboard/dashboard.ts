import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, computed, inject, input } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Router, RouterLink } from '@angular/router';
import { injectQuery, keepPreviousData, QueryClient } from '@tanstack/angular-query-experimental';
import type { ChartData } from 'chart.js';
import { lastValueFrom } from 'rxjs';

import { HogarStore } from '../../../../core/hogar/hogar-store';
import { Grafico } from '../../../../shared/components/grafico/grafico';
import { Importe } from '../../../../shared/components/importe/importe';
import { DiasSemanaCard } from '../../components/dias-semana/dias-semana';
import { GraficosFijados } from '../../components/graficos-fijados/graficos-fijados';
import { GraficoFijado } from '../../interfaces/dashboard.models';
import { DashboardApi } from '../../services/dashboard-api';

const mesDe = (fecha: Date) => fecha.toLocaleDateString('sv-SE').slice(0, 7); // AAAA-MM

@Component({
  selector: 'app-dashboard',
  imports: [
    DatePipe,
    DecimalPipe,
    RouterLink,
    MatCardModule,
    MatButtonModule,
    MatIconModule,
    MatProgressBarModule,
    Grafico,
    Importe,
    DiasSemanaCard,
    GraficosFijados,
  ],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.css',
})
export default class Dashboard {
  private readonly api = inject(DashboardApi);
  private readonly router = inject(Router);
  protected readonly store = inject(HogarStore);
  private readonly queryClient = inject(QueryClient);
  readonly mes = input<string>(); // ?mes=2026-10
  protected readonly mesActual = computed(() => this.mes() ?? mesDe(new Date()));

  /**
   * Una petición con todo (módulo 77). La caché del navegador + el ETag de la API hacen que volver a esta
   * pantalla cueste un 304 sin cuerpo; keepPreviousData evita el "parpadeo" al cambiar de mes.
   */
  protected readonly resumen = injectQuery(() => ({
    queryKey: ['hogar', this.store.activoId(), 'dashboard', this.mesActual()],
    queryFn: () => lastValueFrom(this.api.resumen(this.store.activoId()!, this.mesActual())),
    placeholderData: keepPreviousData,
  }));

  /** Módulo 97: los gráficos fijados desde el chat; si no hay, la sección no se pinta. */
  protected readonly fijados = injectQuery(() => ({
    queryKey: ['hogar', this.store.activoId(), 'graficos-fijados'],
    queryFn: () => lastValueFrom(this.api.graficosFijados(this.store.activoId()!)),
  }));

  protected async quitar(g: GraficoFijado) {
    await lastValueFrom(this.api.quitarGrafico(this.store.activoId()!, g.id));
    await this.queryClient.invalidateQueries({
      queryKey: ['hogar', this.store.activoId(), 'graficos-fijados'],
    });
  }

  /** Módulo 85: la tarjeta del servicio de estadísticas, con su propio resource (si cae, solo cae ella). */
  protected readonly diasSemana = this.api.diasSemana(computed(() => this.store.activoId()!));

  protected readonly porCategoria = computed<ChartData<'doughnut'>>(() => {
    const filas = this.resumen.data()?.por_categoria ?? [];
    return {
      labels: filas.map((f) => f.nombre),
      datasets: [
        { data: filas.map((f) => Number(f.total)), backgroundColor: filas.map((f) => f.color) },
      ],
    };
  });

  protected readonly acumulado = computed<ChartData<'line'>>(() => {
    const dias = this.resumen.data()?.acumulado ?? [];
    return {
      labels: dias.map((d) => Number(d.fecha.slice(8))),
      datasets: [
        {
          label: 'Acumulado (€)',
          data: dias.map((d) => Number(d.acumulado)),
          fill: true,
          tension: 0.2,
        },
      ],
    };
  });

  protected readonly evolucion = computed<ChartData<'bar'>>(() => {
    const meses = this.resumen.data()?.evolucion ?? [];
    return {
      labels: meses.map((m) => m.mes),
      datasets: [
        { label: 'Gastos', data: meses.map((m) => Number(m.gastos)), backgroundColor: '#e57373' },
        {
          label: 'Ingresos',
          data: meses.map((m) => Number(m.ingresos)),
          backgroundColor: '#81c784',
        },
      ],
    };
  });

  protected moverMes(delta: number) {
    const [a, m] = this.mesActual().split('-').map(Number);
    // sin replaceUrl: "atrás" vuelve al mes que se estaba viendo
    this.router.navigate([], { queryParams: { mes: mesDe(new Date(a, m - 1 + delta, 1)) } });
  }
}
