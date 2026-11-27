import type { Dashboard } from '../../../core/api/tipos';
import type {
  MomentoDelMes,
  PresupuestoConRitmo,
  RitmoComun,
  RitmoDelMes,
} from '../interfaces/ritmo-del-mes.models';
import type { PuntoDeSerie } from '../../../shared/interfaces/serie-temporal';
import { diasDelMes as diasDe, estadoDe } from '../../../shared/utils/ritmo';

/**
 * Módulo 108: "¿cómo voy este mes?", calculado en el navegador con lo que ya da GET dashboard.
 * Función pura (sin Angular, sin fecha del sistema): todo lo que necesita entra por parámetro, así que se
 * prueba con Vitest sin TestBed ni relojes falsos.
 *
 * Se calcula en céntimos (enteros): sumar 1.10 + 2.20 en coma flotante da 3.3000000000000003.
 */

const centimos = (importe: string | number) => Math.round(Number(importe) * 100);
const euros = (c: number) => c / 100;

/**
 * Con menos de una semana de datos, un solo gasto grande (la compra del mes el día 2) dispara la previsión de fin
 * de mes. Antes de ese día no se enseña.
 */
export const DIAS_PARA_PREVER = 7;

const fechaDe = (mes: string, dia: number) => `${mes}-${String(dia).padStart(2, '0')}`;

/**
 * La API solo trae los días con gasto. Para que la línea no empiece "en el aire" ni se corte antes de hoy:
 * el día 1 vale 0 (antes del primer gasto no había nada) y hoy vale lo mismo que el último día con datos.
 */
function acumuladoHastaHoy(d: Dashboard, mes: string, dia: number): PuntoDeSerie[] {
  const puntos = d.acumulado.map((x) => ({ fecha: x.fecha, valor: Number(x.acumulado) }));
  if (dia === 0) return puntos; // mes futuro
  const primero = fechaDe(mes, 1);
  const hoy = fechaDe(mes, dia);
  if (!puntos.length || puntos[0].fecha > primero) puntos.unshift({ fecha: primero, valor: 0 });
  const ultimo = puntos.at(-1)!;
  if (ultimo.fecha < hoy) puntos.push({ fecha: hoy, valor: ultimo.valor });
  return puntos;
}

/**
 * @param d    la respuesta de GET /hogares/{id}/dashboard/?mes=AAAA-MM
 * @param hoy  la fecha de hoy (AAAA-MM-DD) en la zona del hogar; la pone quien llama
 */
export function ritmoDelMes(d: Dashboard, hoy: string): RitmoDelMes {
  const mes = d.mes.slice(0, 7);
  const diasDelMes = diasDe(mes);
  const mesDeHoy = hoy.slice(0, 7);
  // Comparar AAAA-MM como texto funciona: el orden alfabético coincide con el cronológico
  const momento: MomentoDelMes = mes < mesDeHoy ? 'pasado' : mes > mesDeHoy ? 'futuro' : 'actual';
  const dia =
    momento === 'pasado' ? diasDelMes : momento === 'futuro' ? 0 : Number(hoy.slice(8, 10));

  const gastadoC = centimos(d.gastos);
  const comun: RitmoComun = {
    momento,
    dia,
    diasDelMes,
    gastado: euros(gastadoC),
    acumulado: acumuladoHastaHoy(d, mes, dia),
    porDia: d.acumulado.map((x) => ({ fecha: x.fecha, valor: Number(x.gasto) })),
  };

  const topeC = d.presupuestos.reduce((suma, p) => suma + centimos(p.importe), 0);
  if (topeC === 0) {
    return { ...comun, tipo: 'sin-tope', mesAnterior: euros(centimos(d.gastos_mes_anterior)) };
  }

  const fraccion = dia / diasDelMes;
  const previstoHoyC = Math.round(topeC * fraccion);
  const enPresupuestosC = d.presupuestos.reduce((suma, p) => suma + centimos(p.gastado), 0);
  const quedanC = topeC - enPresupuestosC;
  const diasQueFaltan = diasDelMes - dia + 1; // hoy cuenta: aún se puede gastar hoy
  const alDia =
    momento === 'pasado' || quedanC <= 0 ? null : euros(Math.floor(quedanC / diasQueFaltan));

  // Si se sigue gastando como hasta hoy, ¿dónde acaba el mes? Solo tiene sentido en el mes en curso
  const alFinal =
    momento === 'actual' && dia >= DIAS_PARA_PREVER
      ? euros(Math.round((enPresupuestosC * diasDelMes) / dia))
      : null;

  // Ejercicio 2: el día en que, a este ritmo, lo gastado en presupuestos llega al tope (null si no llega este mes)
  const seAcabaEl =
    alFinal !== null && enPresupuestosC <= topeC && enPresupuestosC * diasDelMes > topeC * dia
      ? Math.ceil((topeC * dia) / enPresupuestosC)
      : null;

  const previsto: PuntoDeSerie[] = Array.from({ length: diasDelMes }, (_, i) => ({
    fecha: fechaDe(mes, i + 1),
    valor: euros(Math.round((topeC * (i + 1)) / diasDelMes)),
  }));

  const presupuestos = d.presupuestos
    .map((p): PresupuestoConRitmo => {
      const importeC = centimos(p.importe);
      const gastadoP = centimos(p.gastado);
      return {
        categoria: p.categoria,
        importe: euros(importeC),
        gastado: euros(gastadoP),
        porcentaje: p.porcentaje,
        hoy: Math.round(fraccion * 100),
        estado: estadoDe(gastadoP, importeC * fraccion, importeC),
        quedan: euros(importeC - gastadoP),
      };
    })
    // los que peor van, primero: así el móvil puede enseñar solo los tres primeros
    .sort((a, b) => b.porcentaje - a.porcentaje);

  return {
    ...comun,
    tipo: 'con-tope',
    tope: euros(topeC),
    gastadoEnPresupuestos: euros(enPresupuestosC),
    fueraDePresupuesto: euros(Math.max(0, gastadoC - enPresupuestosC)),
    quedan: euros(quedanC),
    alDia,
    previstoHoy: euros(previstoHoyC),
    alFinal,
    seAcabaEl,
    diferencia: euros(enPresupuestosC - previstoHoyC),
    estado: estadoDe(enPresupuestosC, previstoHoyC, topeC),
    previsto,
    presupuestos,
  };
}
