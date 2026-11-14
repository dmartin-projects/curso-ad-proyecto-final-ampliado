import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, computed, inject, input, signal } from '@angular/core';
import { disabled, form, FormField, FormRoot, min, required } from '@angular/forms/signals';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { injectQuery, QueryClient } from '@tanstack/angular-query-experimental';
import { firstValueFrom, lastValueFrom } from 'rxjs';

import { opcionesCategorias } from '../../../../core/hogar/consultas';
import { HogarStore } from '../../../../core/hogar/hogar-store';
import { HogaresApi } from '../../../../core/hogar/hogares-api';
import { erroresDelServidor } from '../../../../core/http/errores-formulario';
import { BarraPresupuesto } from '../../../../shared/components/barra-presupuesto/barra-presupuesto';
import { estadoDe, fraccionDelMes, hoyEn, TEXTO_ESTADO } from '../../../../shared/utils/ritmo';
import { PresupuestosApi } from '../../services/presupuestos-api';

@Component({
  selector: 'app-presupuestos',
  imports: [
    DatePipe,
    CurrencyPipe,
    FormField,
    FormRoot,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    BarraPresupuesto,
  ],
  templateUrl: './presupuestos.html',
})
export default class Presupuestos {
  protected readonly store = inject(HogarStore);
  private readonly api = inject(PresupuestosApi);
  private readonly hogaresApi = inject(HogaresApi);
  private readonly queryClient = inject(QueryClient);
  readonly mes = input<string>(); // los enlaces de las notificaciones traen ?mes=2026-10
  protected readonly mesActual = computed(
    () => this.mes() ?? new Date().toLocaleDateString('sv-SE').slice(0, 7),
  );
  private readonly hogarId = computed(() => this.store.activoId()!);

  protected readonly presupuestos = injectQuery(() => ({
    queryKey: ['hogar', this.hogarId(), 'presupuestos', this.mesActual()],
    queryFn: () => lastValueFrom(this.api.delMes(this.hogarId(), this.mesActual())),
  }));
  private readonly categorias = injectQuery(() =>
    opcionesCategorias(this.hogaresApi, this.hogarId()),
  );
  protected readonly categoriasGasto = computed(() =>
    (this.categorias.data() ?? []).filter((c) => !c.es_ingreso && !c.padre),
  );
  protected readonly textoEstado = TEXTO_ESTADO;
  /** Qué parte del mes ha pasado (en la zona del hogar): 1 en un mes pasado, 0 en uno futuro */
  private readonly fraccion = computed(() =>
    fraccionDelMes(this.mesActual(), hoyEn(this.store.activo()?.zona_horaria)),
  );
  /** La raya de "hoy" solo en el mes en curso */
  protected readonly hoy = computed(() => {
    const f = this.fraccion();
    return f > 0 && f < 1 ? Math.round(f * 100) : null;
  });
  /** Módulo 108: la API da lo gastado en negativo (es un gasto); aquí se trabaja en positivo */
  protected readonly filas = computed(() =>
    (this.presupuestos.data() ?? []).map((p) => {
      const importe = Number(p.importe);
      const gastado = Math.abs(Number(p.gastado));
      return {
        id: p.id,
        categoria: p.categoria,
        importe,
        gastado,
        estado: estadoDe(gastado, importe * this.fraccion(), importe),
      };
    }),
  );

  protected nombre(id: number) {
    return this.categorias.data()?.find((c) => c.id === id)?.nombre ?? '…';
  }

  protected readonly modelo = signal({
    categoria: null as number | null,
    importe: null as number | null,
  });
  protected readonly f = form(
    this.modelo,
    (r) => {
      // Sin categorías todavía, mat-select ni se abre (no tiene opciones) y un clic se pierde: desactivado hasta
      // que lleguen, para que se vea que aún no está listo
      disabled(r.categoria, { when: () => !this.categorias.isSuccess() });
      required(r.categoria);
      required(r.importe);
      min(r.importe, 1);
    },
    {
      submission: {
        action: async (f) => {
          try {
            const { categoria, importe } = this.modelo();
            await firstValueFrom(
              this.api.crear(this.hogarId(), {
                categoria,
                importe: importe!.toFixed(2),
                mes: `${this.mesActual()}-01`,
              }),
            );
            this.modelo.set({ categoria: null, importe: null });
            await this.queryClient.invalidateQueries({
              queryKey: ['hogar', this.hogarId(), 'presupuestos'],
            });
            return null;
          } catch (e) {
            return erroresDelServidor(e, f);
          }
        },
      },
    },
  );
}
