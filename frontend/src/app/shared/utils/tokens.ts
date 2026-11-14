/**
 * Módulo 108: los gráficos pintan en <canvas>, que no entiende var(--c-…) ni light-dark().
 * Estas utilidades traducen un token del tema a un color de verdad y avisan cuando el tema cambia.
 */

/**
 * var(--c-x) → "rgb(r, g, b)". El navegador solo resuelve light-dark() al pintar un color real, así que se
 * pinta una sonda invisible y se lee su color calculado.
 */
export function colorDeToken(variable: string, dentroDe: HTMLElement = document.body): string {
  const sonda = document.createElement('span');
  sonda.style.color = `var(${variable})`;
  sonda.style.display = 'none';
  dentroDe.appendChild(sonda);
  const color = getComputedStyle(sonda).color;
  sonda.remove();
  return color;
}

/** "var(--c-pasado)" → su rgb(); cualquier otro color (los hex de las categorías) pasa tal cual. */
export function resolverColor<T>(valor: T, dentroDe?: HTMLElement): T {
  if (typeof valor === 'string' && valor.startsWith('var(--')) {
    return colorDeToken(valor.slice(4, -1).trim(), dentroDe) as T;
  }
  if (Array.isArray(valor)) return valor.map((v) => resolverColor(v, dentroDe)) as T;
  return valor;
}

/** "rgb(1, 2, 3)" + 0.3 → "rgba(1, 2, 3, 0.3)" (el degradado de un área). */
export function transparente(rgb: string, alfa: number): string {
  const [r, g, b] = rgb.match(/\d+(\.\d+)?/g) ?? ['0', '0', '0'];
  return `rgba(${r}, ${g}, ${b}, ${alfa})`;
}

/**
 * Llama a `alCambiar` cuando cambia el tema: la persona elige otro (data-tema en <html>) o, en "como el
 * sistema", el sistema pasa de claro a oscuro. Devuelve la función que deja de vigilar.
 */
export function vigilarTema(alCambiar: () => void): () => void {
  const observador = new MutationObserver(alCambiar);
  observador.observe(document.documentElement, { attributeFilter: ['data-tema'] });
  const sistema = matchMedia('(prefers-color-scheme: dark)');
  sistema.addEventListener('change', alCambiar);
  return () => {
    observador.disconnect();
    sistema.removeEventListener('change', alCambiar);
  };
}
