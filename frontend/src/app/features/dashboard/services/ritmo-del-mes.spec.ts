import type { Dashboard } from '../../../core/api/tipos';
import type { RitmoConTope, RitmoSinTope } from '../interfaces/ritmo-del-mes.models';
import { DIAS_PARA_PREVER, ritmoDelMes } from './ritmo-del-mes';

/** Un dashboard mínimo de noviembre de 2026 (30 días); cada test cambia solo lo que le importa. */
function dashboard(cambios: Partial<Dashboard> = {}): Dashboard {
  return {
    mes: '2026-11-01',
    gastos: '0.00',
    ingresos: '0.00',
    balance: '0.00',
    num_movimientos: 0,
    gastos_mes_anterior: '0.00',
    variacion: null,
    por_categoria: [],
    acumulado: [],
    evolucion: [],
    top_comercios: [],
    presupuestos: [],
    pendientes_revision: 0,
    ...cambios,
  };
}

const presupuesto = (categoria: string, importe: string, gastado: string) => ({
  categoria,
  importe,
  gastado,
  porcentaje: Math.round((Number(gastado) / Number(importe)) * 100),
});

describe('ritmoDelMes', () => {
  it('con presupuestos: el tope es su suma y "te quedan" es el tope menos lo gastado', () => {
    const r = ritmoDelMes(
      dashboard({
        gastos: '450.00',
        presupuestos: [
          presupuesto('Súper', '600.00', '300.00'),
          presupuesto('Ocio', '300.00', '150.00'),
        ],
      }),
      '2026-11-15',
    ) as RitmoConTope;
    expect(r.tipo).toBe('con-tope');
    expect(r.tope).toBe(900);
    expect(r.quedan).toBe(450);
    expect(r.previstoHoy).toBe(450); // 900 × 15/30
    expect(r.diferencia).toBe(0);
    expect(r.estado).toBe('bien');
  });

  it('"al día" reparte lo que queda entre los días que faltan, hoy incluido', () => {
    const r = ritmoDelMes(
      dashboard({ gastos: '100.00', presupuestos: [presupuesto('Súper', '400.00', '100.00')] }),
      '2026-11-21', // faltan 10 días contando hoy
    ) as RitmoConTope;
    expect(r.alDia).toBe(30);
  });

  it('suma en céntimos: 1,10 + 2,20 son 3,30 exactos (en coma flotante, 3,3000000000000003)', () => {
    const r = ritmoDelMes(
      dashboard({
        presupuestos: [presupuesto('A', '1.10', '0.00'), presupuesto('B', '2.20', '0.00')],
      }),
      '2026-11-01',
    ) as RitmoConTope;
    expect(r.tope).toBe(3.3);
  });

  it.each([
    ['bien', '300.00'], // justo lo previsto (300 a día 10 con 900 de tope)
    ['bien', '314.00'], // dentro de la holgura del 5 %
    ['rapido', '320.00'],
    ['pasado', '900.01'],
  ])('estado %s con %s € gastados a día 10', (estado, gastos) => {
    const r = ritmoDelMes(
      dashboard({ gastos, presupuestos: [presupuesto('Todo', '900.00', gastos)] }),
      '2026-11-10',
    ) as RitmoConTope;
    expect(r.estado).toBe(estado);
  });

  it('si ya no queda nada, no propone un gasto diario', () => {
    const r = ritmoDelMes(
      dashboard({ gastos: '950.00', presupuestos: [presupuesto('Todo', '900.00', '950.00')] }),
      '2026-11-20',
    ) as RitmoConTope;
    expect(r.quedan).toBe(-50);
    expect(r.alDia).toBeNull();
  });

  it('un mes pasado se mira entero y sin "al día"', () => {
    const r = ritmoDelMes(
      dashboard({
        mes: '2026-10-01',
        gastos: '500.00',
        presupuestos: [presupuesto('Todo', '600.00', '500.00')],
      }),
      '2026-11-14',
    ) as RitmoConTope;
    expect(r.momento).toBe('pasado');
    expect(r.dia).toBe(31);
    expect(r.previstoHoy).toBe(600);
    expect(r.alDia).toBeNull();
  });

  it('la línea de lo previsto tiene un punto por día y acaba en el tope', () => {
    const r = ritmoDelMes(
      dashboard({ mes: '2026-02-01', presupuestos: [presupuesto('Todo', '280.00', '0.00')] }),
      '2026-02-01',
    ) as RitmoConTope;
    expect(r.previsto).toHaveLength(28);
    expect(r.previsto[0]).toEqual({ fecha: '2026-02-01', valor: 10 });
    expect(r.previsto.at(-1)).toEqual({ fecha: '2026-02-28', valor: 280 });
  });

  it('ordena los presupuestos de peor a mejor y marca dónde cae hoy', () => {
    const r = ritmoDelMes(
      dashboard({
        presupuestos: [
          presupuesto('Ocio', '100.00', '20.00'),
          presupuesto('Súper', '100.00', '80.00'),
        ],
      }),
      '2026-11-15',
    ) as RitmoConTope;
    expect(r.presupuestos.map((p) => p.categoria)).toEqual(['Súper', 'Ocio']);
    expect(r.presupuestos[0]).toMatchObject({ hoy: 50, estado: 'rapido', quedan: 20 });
    expect(r.presupuestos[1]).toMatchObject({ estado: 'bien', quedan: 80 });
  });

  it('sin presupuestos no inventa un tope: compara con el mes anterior', () => {
    const r = ritmoDelMes(
      dashboard({ gastos: '120.50', gastos_mes_anterior: '980.00' }),
      '2026-11-14',
    ) as RitmoSinTope;
    expect(r.tipo).toBe('sin-tope');
    expect(r.gastado).toBe(120.5);
    expect(r.mesAnterior).toBe(980);
    expect('tope' in r).toBe(false);
  });

  it('el ritmo se mide solo con lo gastado en categorías con presupuesto', () => {
    // 516,90 de gasto total, pero solo 339,13 en Supermercado (la única con presupuesto, de 400)
    const r = ritmoDelMes(
      dashboard({
        gastos: '516.90',
        presupuestos: [presupuesto('Supermercado', '400.00', '339.13')],
      }),
      '2026-11-15',
    ) as RitmoConTope;
    expect(r.gastadoEnPresupuestos).toBe(339.13);
    expect(r.quedan).toBe(60.87); // y no "te has pasado en 116,90"
    expect(r.fueraDePresupuesto).toBe(177.77);
    expect(r.diferencia).toBe(139.13); // 339,13 − 200 previstos a mitad de mes
    expect(r.estado).toBe('rapido');
  });

  it('el acumulado empieza el día 1 en 0 y llega hasta hoy con el último valor', () => {
    const r = ritmoDelMes(
      dashboard({
        acumulado: [
          { fecha: '2026-11-02', gasto: '10.00', acumulado: '10.00' },
          { fecha: '2026-11-05', gasto: '5.50', acumulado: '15.50' },
        ],
      }),
      '2026-11-14',
    );
    expect(r.acumulado).toEqual([
      { fecha: '2026-11-01', valor: 0 },
      { fecha: '2026-11-02', valor: 10 },
      { fecha: '2026-11-05', valor: 15.5 },
      { fecha: '2026-11-14', valor: 15.5 },
    ]);
    expect(r.porDia.map((p) => p.valor)).toEqual([10, 5.5]); // las barras, solo los días con gasto
  });

  it('en un mes futuro el acumulado no se inventa puntos', () => {
    expect(ritmoDelMes(dashboard({ mes: '2026-12-01' }), '2026-11-14').acumulado).toEqual([]);
  });

  describe('a este ritmo, ¿dónde acaba el mes?', () => {
    const conGasto = (gastado: string) =>
      dashboard({ gastos: gastado, presupuestos: [presupuesto('Todo', '600.00', gastado)] });

    it('extrapola lo gastado en presupuestos a los días del mes', () => {
      // 240 en 10 días de 30 → 720 a final de mes
      expect((ritmoDelMes(conGasto('240.00'), '2026-11-10') as RitmoConTope).alFinal).toBe(720);
    });

    it('redondea a céntimos: 100 en 7 días de 30 son 428,57', () => {
      expect((ritmoDelMes(conGasto('100.00'), '2026-11-07') as RitmoConTope).alFinal).toBe(428.57);
    });

    it(`no se atreve antes del día ${DIAS_PARA_PREVER}`, () => {
      expect((ritmoDelMes(conGasto('300.00'), '2026-11-06') as RitmoConTope).alFinal).toBeNull();
    });

    it('un mes pasado no se prevé: ya se sabe cómo acabó', () => {
      const r = ritmoDelMes(
        dashboard({
          mes: '2026-10-01',
          gastos: '500.00',
          presupuestos: [presupuesto('Todo', '600.00', '500.00')],
        }),
        '2026-11-14',
      ) as RitmoConTope;
      expect(r.alFinal).toBeNull();
    });
  });

  describe('ejercicio 2: ¿qué día se acaba el presupuesto?', () => {
    const conGasto = (gastado: string, hoy: string) =>
      ritmoDelMes(
        dashboard({ gastos: gastado, presupuestos: [presupuesto('Súper', '400.00', gastado)] }),
        hoy,
      ) as RitmoConTope;

    it('el día en que, a este ritmo, se llega al tope', () => {
      // 339,13 en 15 días: 22,61 al día; los 400 se alcanzan el día 17,69 → el 18
      expect(conGasto('339.13', '2026-11-15').seAcabaEl).toBe(18);
    });

    it('si se llega justo a fin de mes, o después, no se acaba: null', () => {
      expect(conGasto('200.00', '2026-11-15').seAcabaEl).toBeNull(); // 400 el día 30: justo
      expect(conGasto('100.00', '2026-11-15').seAcabaEl).toBeNull(); // 200 a fin de mes
    });

    it('si ya se ha pasado, tampoco: lo dice el estado', () => {
      expect(conGasto('420.00', '2026-11-15').seAcabaEl).toBeNull();
    });

    it(`sin previsión (antes del día ${DIAS_PARA_PREVER}), sin día`, () => {
      expect(conGasto('300.00', '2026-11-06').seAcabaEl).toBeNull();
    });
  });
});
