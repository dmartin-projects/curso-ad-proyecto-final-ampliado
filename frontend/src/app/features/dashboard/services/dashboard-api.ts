import { HttpClient, HttpContext, httpResource } from '@angular/common/http';
import { inject, Service, Signal } from '@angular/core';

import { Dashboard } from '../../../core/api/tipos';
import { APP_CONFIG } from '../../../core/config';
import { SIN_AVISO_ERROR } from '../../../core/http/contexto';
import { DiasSemana, GraficoFijado } from '../interfaces/dashboard.models';

@Service()
export class DashboardApi {
  private readonly http = inject(HttpClient);
  private readonly api = inject(APP_CONFIG).apiUrl;
  private readonly estadisticas = inject(APP_CONFIG).estadisticasUrl;

  /** Todo el resumen del mes (AAAA-MM) en una petición (módulo 77). */
  resumen(hogarId: number, mes: string) {
    return this.http.get<Dashboard>(`${this.api}/hogares/${hogarId}/dashboard/`, {
      params: { mes },
    });
  }

  /**
   * Del servicio de estadísticas (módulo 85), no de Django: un httpResource propio, que se vuelve a pedir solo
   * cuando cambia el hogar. Crea un resource: se llama en el contexto de inyección de quien lo usa (una page).
   */
  diasSemana(hogarId: Signal<number | null>) {
    return httpResource<DiasSemana>(() => {
      const id = hogarId();
      if (id === null) return undefined; // sin hogar activo no pide (la URL sería /hogares/null/…, un 422)
      return {
        url: `${this.estadisticas}/hogares/${id}/dias-semana`,
        // Sin el aviso global de error (snackbar): si el servicio cae, lo dice SU tarjeta y nadie más
        context: new HttpContext().set(SIN_AVISO_ERROR, true),
      };
    });
  }

  /** Módulo 97: los gráficos del chat fijados aquí, recalculados en el servidor con los datos de hoy. */
  graficosFijados(hogarId: number) {
    return this.http.get<GraficoFijado[]>(
      `${this.api}/hogares/${hogarId}/asistente/graficos-fijados/`,
    );
  }

  quitarGrafico(hogarId: number, id: number) {
    return this.http.delete<void>(
      `${this.api}/hogares/${hogarId}/asistente/graficos-fijados/${id}/`,
    );
  }
}
