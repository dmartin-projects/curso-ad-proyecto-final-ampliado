import type { PuntoDeSerie } from '../../../shared/interfaces/serie-temporal';
import type { Estado } from '../../../shared/interfaces/estado-presupuesto';

/** Módulo 108: el resultado de ritmoDelMes() (services/ritmo-del-mes.ts). */

export type MomentoDelMes = 'pasado' | 'actual' | 'futuro';

export interface PresupuestoConRitmo {
  categoria: string;
  importe: number; // en euros, para pintar
  gastado: number;
  /** 0-100+ (lo que viene de la API) */
  porcentaje: number;
  /** Dónde cae "hoy" en la barra, 0-100 */
  hoy: number;
  estado: Estado;
  /** Positivo: lo que queda; negativo: lo que se ha pasado */
  quedan: number;
}

export interface RitmoComun {
  momento: MomentoDelMes;
  /** Día del mes que se toma como "hoy" (0 en un mes futuro; el último en uno pasado) */
  dia: number;
  diasDelMes: number;
  gastado: number;
  /** Gasto acumulado día a día (todo el gasto), desde el día 1 hasta hoy (o el último día del mes) */
  acumulado: PuntoDeSerie[];
  /** Gasto de cada día */
  porDia: PuntoDeSerie[];
}

/** Con presupuestos: hay un tope y un ritmo con el que comparar. */
export interface RitmoConTope extends RitmoComun {
  tipo: 'con-tope';
  tope: number;
  /**
   * Lo gastado en las categorías CON presupuesto: es lo que se compara con el tope. Comparar el gasto total
   * con la suma de los presupuestos daría "te has pasado" solo por gastar en una categoría sin presupuesto.
   */
  gastadoEnPresupuestos: number;
  /** Lo gastado en categorías sin presupuesto (se enseña aparte, no cuenta para el ritmo) */
  fueraDePresupuesto: number;
  /** Positivo: lo que queda; negativo: lo que se ha pasado */
  quedan: number;
  /** Lo que se puede gastar cada día que falta (null si el mes ya acabó o ya no queda nada) */
  alDia: number | null;
  /** Lo que se habría gastado a estas alturas yendo al ritmo justo */
  previstoHoy: number;
  /**
   * Dónde acabará el mes si se sigue al ritmo de hoy (lo gastado en presupuestos × días del mes / día).
   * null en meses pasados o futuros y en la primera semana (DIAS_PARA_PREVER).
   */
  alFinal: number | null;
  /**
   * Ejercicio 2: el día del mes en que, a este ritmo, lo gastado en presupuestos llega al tope. null si no llega
   * antes de fin de mes, si ya se ha pasado (lo dice el estado) o cuando no hay previsión (alFinal null).
   */
  seAcabaEl: number | null;
  /** gastadoEnPresupuestos − previstoHoy: positivo, se va por encima */
  diferencia: number;
  estado: Estado;
  /** Línea de "lo previsto": el tope repartido por igual, del día 1 al último */
  previsto: PuntoDeSerie[];
  presupuestos: PresupuestoConRitmo[];
}

/** Sin presupuestos no se inventa un tope: se compara con el mes anterior. */
export interface RitmoSinTope extends RitmoComun {
  tipo: 'sin-tope';
  mesAnterior: number;
}

export type RitmoDelMes = RitmoConTope | RitmoSinTope;
