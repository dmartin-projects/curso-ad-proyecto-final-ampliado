import { resolverColor, transparente } from './tokens';

describe('tokens del tema para los gráficos', () => {
  it('transparente añade la opacidad a un rgb() resuelto', () => {
    expect(transparente('rgb(59, 108, 255)', 0.35)).toBe('rgba(59, 108, 255, 0.35)');
    expect(transparente('rgba(10, 20, 30, 0.9)', 0.1)).toBe('rgba(10, 20, 30, 0.1)');
  });

  it('resolverColor deja pasar los colores que no son tokens', () => {
    expect(resolverColor('#e57373')).toBe('#e57373');
    expect(resolverColor(['#111111', '#222222'])).toEqual(['#111111', '#222222']);
    expect(resolverColor(undefined)).toBeUndefined();
  });

  it('resolverColor traduce var(--c-…) al color que calcula el navegador', () => {
    // jsdom no calcula colores: se simula getComputedStyle y se comprueba qué token pinta la sonda
    const pedidos: string[] = [];
    const espia = vi.spyOn(window, 'getComputedStyle').mockImplementation((el) => {
      pedidos.push((el as HTMLElement).style.color);
      return { color: 'rgb(1, 2, 3)' } as CSSStyleDeclaration;
    });
    expect(resolverColor('var(--c-pasado)')).toBe('rgb(1, 2, 3)');
    expect(resolverColor(['var(--c-bien)', '#fff'])).toEqual(['rgb(1, 2, 3)', '#fff']);
    expect(pedidos).toEqual(['var(--c-pasado)', 'var(--c-bien)']);
    expect(document.querySelectorAll('span[style]').length).toBe(0); // la sonda no se queda en el DOM
    espia.mockRestore();
  });
});
