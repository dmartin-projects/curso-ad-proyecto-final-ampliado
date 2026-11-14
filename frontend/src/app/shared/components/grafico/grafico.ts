import {
  afterNextRender,
  Component,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  input,
  LOCALE_ID,
  viewChild,
} from '@angular/core';
import type { Chart, ChartConfiguration, ChartData, ChartOptions, ChartType } from 'chart.js';

import { colorDeToken, resolverColor, vigilarTema } from '../../utils/tokens';

/**
 * Envoltorio mínimo de Chart.js (módulo 61). Chart.js se descarga solo cuando se pinta el primer gráfico.
 * Módulo 108: textos, rejilla y bordes salen de los tokens del tema, y los colores "var(--c-…)" de los
 * datasets se traducen al pintar; al cambiar de tema se vuelve a pintar con los colores nuevos.
 */
@Component({
  selector: 'app-grafico',
  templateUrl: './grafico.html',
  host: { class: 'block relative' },
})
export class Grafico {
  readonly tipo = input<ChartType>('bar');
  readonly datos = input.required<ChartData<ChartType>>();
  readonly opciones = input<ChartOptions<ChartType>>({});
  readonly etiqueta = input('Gráfico');

  private readonly lienzo = viewChild.required<ElementRef<HTMLCanvasElement>>('lienzo');
  private grafico?: Chart;
  private readonly locale = inject(LOCALE_ID);
  private destruido = false;
  private dejarDeVigilar?: () => void;

  constructor() {
    afterNextRender(async () => {
      const { Chart, registerables } = await import('chart.js');
      if (this.destruido) return; // el usuario se fue mientras se descargaba (módulo 61 §7)
      Chart.register(...registerables);
      Chart.defaults.locale = this.locale; // 2.500 y no 2,500 en los ejes
      this.aplicarTema(Chart);
      const config: ChartConfiguration = {
        type: this.tipo(),
        data: this.conColores(this.datos()),
        options: { responsive: true, maintainAspectRatio: false, ...this.opciones() },
      };
      this.grafico = new Chart(this.lienzo().nativeElement, config);
      this.dejarDeVigilar = vigilarTema(() => {
        this.aplicarTema(Chart);
        if (this.grafico) {
          this.grafico.data = this.conColores(this.datos());
          this.grafico.update('none');
        }
      });
    });
    effect(() => {
      const datos = this.datos();
      if (this.grafico) {
        this.grafico.data = this.conColores(datos);
        this.grafico.update();
      }
    });
    inject(DestroyRef).onDestroy(() => {
      this.destruido = true;
      this.dejarDeVigilar?.();
      this.grafico?.destroy();
    });
  }

  /** Los valores por defecto de Chart.js (texto, rejilla, bordes de la tarta) desde los tokens. */
  private aplicarTema(chart: typeof Chart) {
    const lienzo = this.lienzo().nativeElement;
    chart.defaults.color = colorDeToken('--c-secundario', lienzo);
    chart.defaults.borderColor = colorDeToken('--c-borde', lienzo);
    chart.defaults.font.family = getComputedStyle(lienzo).fontFamily;
    chart.defaults.elements.arc.borderColor = colorDeToken('--c-superficie', lienzo);
  }

  /** Una copia de los datos con "var(--c-…)" traducido a rgb() (Chart.js no lee variables CSS). */
  private conColores(datos: ChartData<ChartType>): ChartData<ChartType> {
    const lienzo = this.lienzo().nativeElement;
    return {
      ...datos,
      // (el cast: TypeScript no puede comprobar la unión de los 8 tipos de dataset campo a campo)
      datasets: datos.datasets.map((d) => ({
        ...d,
        backgroundColor: resolverColor(d.backgroundColor, lienzo),
        borderColor: resolverColor(d.borderColor, lienzo),
      })) as ChartData<ChartType>['datasets'],
    };
  }
}
