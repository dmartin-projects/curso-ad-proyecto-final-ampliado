/**
 * Módulo 108: "¿cómo va este presupuesto?", compartido por el resumen y la pantalla de Presupuestos.
 * Funciones puras: la fecha de hoy entra por parámetro.
 */

import type { Estado } from '../interfaces/estado-presupuesto';

export type { Estado };

/** El texto de cada estado: el color acompaña, nunca va solo (WCAG 1.4.1). */
export const TEXTO_ESTADO: Record<Estado, string> = {
  bien: 'Vas bien',
  rapido: 'Va algo rápido',
  pasado: 'Te has pasado',
};

/** Holgura antes de avisar de "rápido": ir un 5 % por encima de lo previsto aún es ir bien. */
export const HOLGURA = 1.05;

export function estadoDe(gastado: number, previsto: number, tope: number): Estado {
  if (gastado > tope) return 'pasado';
  if (gastado > previsto * HOLGURA) return 'rapido';
  return 'bien';
}

export function diasDelMes(mes: string): number {
  const [a, m] = mes.split('-').map(Number);
  return new Date(Date.UTC(a, m, 0)).getUTCDate(); // día 0 del mes siguiente = último de este
}

/**
 * Qué parte del mes (AAAA-MM) ha pasado a fecha de `hoy` (AAAA-MM-DD): 1 si ya acabó, 0 si no ha empezado.
 * Comparar AAAA-MM como texto funciona: el orden alfabético coincide con el cronológico.
 */
export function fraccionDelMes(mes: string, hoy: string): number {
  const mesDeHoy = hoy.slice(0, 7);
  if (mes < mesDeHoy) return 1;
  if (mes > mesDeHoy) return 0;
  return Number(hoy.slice(8, 10)) / diasDelMes(mes);
}

/** Hoy (AAAA-MM-DD) en la zona del hogar: a las 00:30 en Madrid ya es mañana aunque el portátil esté en UTC. */
export function hoyEn(zona: string | undefined, ahora = new Date()): string {
  try {
    return ahora.toLocaleDateString('sv-SE', { timeZone: zona });
  } catch {
    return ahora.toLocaleDateString('sv-SE'); // zona desconocida para este navegador: la local
  }
}
