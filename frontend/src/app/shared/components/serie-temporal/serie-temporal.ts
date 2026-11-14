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
import type { IChartApi, ISeriesApi, SeriesType, Time } from 'lightweight-charts';

import { ColorDeSerie, SerieTemporal } from '../../interfaces/serie-temporal';

type Lw = typeof import('lightweight-charts');

/**
 * Módulo 108: series en el tiempo con TradingView Lightweight Charts (canvas; ~55 kB comprimido, en su propio chunk diferido).
 * Chart.js sigue para tartas y barras por categoría (módulo 61); esta librería está hecha para ejes de
 * fechas, zoom y cruceta, y es la que se ve en las webs de bolsa.
 *
 * - Se descarga solo al pintarse (import() dinámico + @defer en quien la usa), como Chart.js.
 * - El canvas no entiende var(--c-…): se resuelven los tokens a rgb() y se vuelven a resolver si cambia el
 *   tema (atributo data-tema de <html>) o el modo del sistema.
 * - La licencia (Apache 2.0 + aviso) pide atribuir a TradingView: el logo enlazado del propio gráfico
 *   (attributionLogo, activado por defecto) cumple; no se quita.
 */
@Component({
  selector: 'app-serie-temporal',
  template: `<div #lienzo class="size-full" role="img" [attr.aria-label]="etiqueta()"></div>`,
  host: { class: 'block relative' },
})
export class SerieTemporalChart {
  readonly series = input.required<SerieTemporal[]>();
  /** Descripción para lectores de pantalla: el canvas por sí solo no dice nada */
  readonly etiqueta = input.required<string>();

  private readonly lienzo = viewChild.required<ElementRef<HTMLDivElement>>('lienzo');
  private readonly locale = inject(LOCALE_ID);
  private lw?: Lw;
  private grafico?: IChartApi;
  private pintadas: ISeriesApi<SeriesType>[] = [];
  private destruido = false;

  constructor() {
    afterNextRender(async () => {
      const lw = await import('lightweight-charts');
      if (this.destruido) return;
      this.lw = lw;
      const moneda = new Intl.NumberFormat(this.locale, { style: 'currency', currency: 'EUR' });
      this.grafico = lw.createChart(this.lienzo().nativeElement, {
        autoSize: true,
        localization: { locale: this.locale, priceFormatter: (v: number) => moneda.format(v) },
        rightPriceScale: { borderVisible: false },
        timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true },
        handleScroll: false, // en el móvil, deslizar el dedo mueve la página, no el gráfico
        handleScale: false,
        crosshair: { mode: lw.CrosshairMode.Magnet },
      });
      this.aplicarColores();
      this.pintar(this.series());
      this.vigilarTema();
    });
    effect(() => {
      const series = this.series();
      if (this.grafico) this.pintar(series);
    });
    inject(DestroyRef).onDestroy(() => {
      this.destruido = true;
      this.observador?.disconnect();
      this.sistema?.removeEventListener('change', this.alCambiarTema);
      this.grafico?.remove();
    });
  }

  private pintar(series: SerieTemporal[]) {
    const { grafico, lw } = this;
    if (!grafico || !lw) return;
    this.pintadas.forEach((s) => grafico.removeSeries(s));
    this.pintadas = series.map((s) => {
      const color = this.color(s.color);
      const datos = s.datos.map((p) => ({ time: p.fecha as Time, value: p.valor }));
      let serie: ISeriesApi<SeriesType>;
      if (s.tipo === 'area') {
        serie = grafico.addSeries(lw.AreaSeries, {
          lineColor: color,
          topColor: transparente(color, 0.35),
          bottomColor: transparente(color, 0.02),
          lineWidth: 2,
        });
      } else if (s.tipo === 'linea') {
        serie = grafico.addSeries(lw.LineSeries, {
          color,
          lineWidth: 2,
          lineStyle: s.discontinua ? lw.LineStyle.Dashed : lw.LineStyle.Solid,
          crosshairMarkerVisible: false,
        });
      } else {
        // el histograma, en la franja de abajo con su propia escala: no aplasta el acumulado
        serie = grafico.addSeries(lw.HistogramSeries, { color, priceScaleId: 'dia' });
        serie.priceScale().applyOptions({ scaleMargins: { top: 0.78, bottom: 0 } });
      }
      serie.applyOptions({ title: s.nombre, lastValueVisible: false, priceLineVisible: false });
      serie.setData(datos);
      return serie;
    });
    grafico.timeScale().fitContent();
  }

  // --- Tema --------------------------------------------------------------------------------------

  private observador?: MutationObserver;
  private sistema?: MediaQueryList;
  private readonly alCambiarTema = () => {
    this.aplicarColores();
    this.pintar(this.series());
  };

  private vigilarTema() {
    this.observador = new MutationObserver(this.alCambiarTema);
    this.observador.observe(document.documentElement, { attributeFilter: ['data-tema'] });
    this.sistema = matchMedia('(prefers-color-scheme: dark)');
    this.sistema.addEventListener('change', this.alCambiarTema);
  }

  private aplicarColores() {
    this.grafico?.applyOptions({
      layout: {
        background: { color: 'transparent' },
        textColor: this.token('--c-secundario'),
        fontFamily: getComputedStyle(this.lienzo().nativeElement).fontFamily,
      },
      grid: {
        vertLines: { visible: false },
        horzLines: { color: this.token('--c-borde') },
      },
    });
  }

  private color(nombre: ColorDeSerie): string {
    return this.token(`--c-${nombre}`);
  }

  /** var(--c-x) → "rgb(r, g, b)": el navegador resuelve light-dark() al pintar un color de verdad. */
  private token(variable: string): string {
    const sonda = document.createElement('span');
    sonda.style.color = `var(${variable})`;
    this.lienzo().nativeElement.appendChild(sonda);
    const color = getComputedStyle(sonda).color;
    sonda.remove();
    return color;
  }
}

/** "rgb(1, 2, 3)" + 0.3 → "rgba(1, 2, 3, 0.3)" (el degradado del área). */
export function transparente(rgb: string, alfa: number): string {
  const [r, g, b] = rgb.match(/\d+(\.\d+)?/g) ?? ['0', '0', '0'];
  return `rgba(${r}, ${g}, ${b}, ${alfa})`;
}
