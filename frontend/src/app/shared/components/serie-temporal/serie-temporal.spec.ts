import { transparente } from './serie-temporal';

describe('transparente', () => {
  it('añade la opacidad a un rgb() resuelto del tema', () => {
    expect(transparente('rgb(59, 108, 255)', 0.35)).toBe('rgba(59, 108, 255, 0.35)');
  });
  it('acepta también un rgba() (descarta su alfa)', () => {
    expect(transparente('rgba(10, 20, 30, 0.9)', 0.1)).toBe('rgba(10, 20, 30, 0.1)');
  });
});
