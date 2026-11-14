import { diasDelMes, estadoDe, fraccionDelMes, hoyEn } from './ritmo';

describe('ritmo de un presupuesto', () => {
  it.each([
    [100, 100, 300, 'bien'],
    [105, 100, 300, 'bien'], // dentro de la holgura
    [106, 100, 300, 'rapido'],
    [301, 100, 300, 'pasado'],
  ] as const)('%s gastados, %s previstos, tope %s → %s', (gastado, previsto, tope, estado) => {
    expect(estadoDe(gastado, previsto, tope)).toBe(estado);
  });

  it('días del mes, bisiestos incluidos', () => {
    expect(diasDelMes('2026-02')).toBe(28);
    expect(diasDelMes('2028-02')).toBe(29);
    expect(diasDelMes('2026-12')).toBe(31);
  });

  it('fracción del mes: pasado, actual y futuro', () => {
    expect(fraccionDelMes('2026-10', '2026-11-15')).toBe(1);
    expect(fraccionDelMes('2026-11', '2026-11-15')).toBe(0.5);
    expect(fraccionDelMes('2026-12', '2026-11-15')).toBe(0);
  });

  it('hoy en la zona del hogar, no en la del navegador', () => {
    const ahora = new Date('2026-11-14T23:30:00Z'); // en Madrid ya es día 15
    expect(hoyEn('Europe/Madrid', ahora)).toBe('2026-11-15');
    expect(hoyEn('America/New_York', ahora)).toBe('2026-11-14');
  });

  it('con una zona que el navegador no conoce, usa la local en vez de fallar', () => {
    expect(hoyEn('Marte/Olympus', new Date('2026-11-14T12:00:00Z'))).toMatch(/^2026-11-1[45]$/);
  });
});
