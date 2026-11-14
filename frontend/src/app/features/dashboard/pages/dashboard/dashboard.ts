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
import { SerieTemporalChart } from '../../../../shared/components/serie-temporal/serie-temporal';
import { SerieTemporal } from '../../../../shared/interfaces/serie-temporal';
import { Importe } from '../../../../shared/components/importe/importe';
import { DiasSemanaCard } from '../../components/dias-semana/dias-semana';
import { PresupuestosRitmo } from '../../components/presupuestos-ritmo/presupuestos-ritmo';
import { RitmoDelMesCard } from '../../components/ritmo-del-mes/ritmo-del-mes';
import { GraficosFijados } from '../../components/graficos-fijados/graficos-fijados';
import { GraficoFijado } from '../../interfaces/dashboard.models';
import { DashboardApi } from '../../services/dashboard-api';
import { ritmoDelMes } from '../../services/ritmo-del-mes';

const mesDe = (fecha: Date) => fecha.toLocaleDateString('sv-SE').slice(0, 7); // AAAA-MM

/** Hoy (AAAA-MM-DD) en la zona del hogar: a las 00:30 en Madrid ya es mañana aunque el portátil esté en UTC. */
function hoyEn(zona: string | undefined): string {
  try {
    return new Date().toLocaleDateString('sv-SE', { timeZone: zona });
  } catch {
    return new Date().toLocaleDateString('sv-SE'); // zona desconocida para este navegador: la local
  }
}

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
    SerieTemporalChart,
    RitmoDelMesCard,
    PresupuestosRitmo,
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
  protected readonly diasSemana = this.api.diasSemana(this.store.activoId);

  protected readonly porCategoria = computed<ChartData<'doughnut'>>(() => {
    const filas = this.resumen.data()?.por_categoria ?? [];
    return {
      labels: filas.map((f) => f.nombre),
      datasets: [
        { data: filas.map((f) => Number(f.total)), backgroundColor: filas.map((f) => f.color) },
      ],
    };
  });

  /** Módulo 108: "te quedan…", el ritmo y los presupuestos, calculados de la misma respuesta (función pura). */
  protected readonly ritmo = computed(() => {
    const d = this.resumen.data();
    return d ? ritmoDelMes(d, hoyEn(this.store.activo()?.zona_horaria)) : null;
  });

  protected readonly seriesDelMes = computed<SerieTemporal[]>(() => {
    const r = this.ritmo();
    if (!r) return [];
    const series: SerieTemporal[] = [
      { tipo: 'histograma', nombre: '', datos: r.porDia, color: 'secundario' },
      { tipo: 'area', nombre: '', datos: r.acumulado, color: 'acento' },
    ];
    if (r.tipo === 'con-tope') {
      series.push({
        tipo: 'linea',
        nombre: '',
        datos: r.previsto,
        color: 'secundario',
        discontinua: true,
      });
    }
    return series;
  });

  /** Lo que el gráfico dice, en una frase, para quien no lo ve. */
  protected readonly descripcionDelMes = computed(() => {
    const r = this.ritmo();
    if (!r) return '';
    const fmt = new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR' });
    const base = `Gasto acumulado del mes día a día: ${fmt.format(r.gastado)} en total`;
    return r.tipo === 'con-tope'
      ? `${base}; en las categorías con presupuesto, ${fmt.format(r.gastadoEnPresupuestos)} frente a ${fmt.format(r.previstoHoy)} previstos hasta hoy (tope ${fmt.format(r.tope)}).`
      : `${base}.`;
  });

  protected readonly evolucion = computed<ChartData<'bar'>>(() => {
    const meses = this.resumen.data()?.evolucion ?? [];
    return {
      labels: meses.map((m) => m.mes),
      datasets: [
        {
          label: 'Gastos',
          data: meses.map((m) => Number(m.gastos)),
          backgroundColor: 'var(--color-gasto)',
          borderRadius: 4,
        },
        {
          label: 'Ingresos',
          data: meses.map((m) => Number(m.ingresos)),
          backgroundColor: 'var(--color-ingreso)',
          borderRadius: 4,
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
