import { expect, test } from '@playwright/test';

import { entrar } from './ayuda';

/**
 * Módulo 108, ejercicio 1: el contraste de los tokens, comprobado en el navegador y en los dos temas.
 * axe (en cada E2E) mira lo que hay pintado en esa pantalla; esto mira las parejas del sistema de diseño aunque
 * ninguna pantalla las use todavía. El navegador resuelve light-dark(): se lee el color que pinta de verdad.
 */

/** [texto, fondo, mínimo]: 4,5:1 para texto (WCAG 1.4.3), 3:1 para bordes de controles (WCAG 1.4.11) */
const PAREJAS: [string, string, number][] = [
  ...['--c-fondo', '--c-superficie', '--c-elevada'].flatMap((fondo): [string, string, number][] => [
    ['--c-texto', fondo, 4.5],
    ['--c-secundario', fondo, 4.5],
    ['--c-acento-texto', fondo, 4.5],
    ['--c-bien', fondo, 4.5],
    ['--c-rapido', fondo, 4.5],
    ['--c-pasado', fondo, 4.5],
    ['--c-contorno', fondo, 3],
  ]),
  ['--c-texto', '--c-acento-suave', 4.5], // el elemento activo del menú
  ['--c-acento-texto', '--c-acento-suave', 4.5],
  ['#ffffff', '--c-acento', 4.5], // el texto de los botones principales, sobre su relleno
];

for (const tema of ['oscuro', 'claro']) {
  test(`los tokens cumplen WCAG AA en el tema ${tema}`, async ({ page }) => {
    await page.addInitScript((t) => localStorage.setItem('gastos.tema', t), tema);
    await page.goto('/login');

    const ratios = await page.evaluate((parejas) => {
      const rgb = (variable: string) => {
        const sonda = document.createElement('span');
        sonda.style.color = variable.startsWith('--') ? `var(${variable})` : variable;
        document.body.appendChild(sonda);
        const [r, g, b] = getComputedStyle(sonda)
          .color.match(/\d+(\.\d+)?/g)!
          .map(Number);
        sonda.remove();
        return [r, g, b];
      };
      // Luminancia relativa (WCAG 2.2, definición 1.4.3)
      const lum = ([r, g, b]: number[]) => {
        const [R, G, B] = [r, g, b].map((c) => {
          const s = c / 255;
          return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * R + 0.7152 * G + 0.0722 * B;
      };
      return parejas.map(([texto, fondo, minimo]) => {
        const [a, b] = [lum(rgb(texto)), lum(rgb(fondo))].sort((x, y) => y - x);
        return { pareja: `${texto} sobre ${fondo}`, ratio: (a + 0.05) / (b + 0.05), minimo };
      });
    }, PAREJAS);

    // Todas a la vez: si falla, el mensaje dice cuáles y con cuánto
    const malas = ratios
      .filter((r) => r.ratio < r.minimo)
      .map((r) => `${r.pareja}: ${r.ratio.toFixed(2)}:1 (mínimo ${r.minimo}:1)`);
    expect(malas).toEqual([]);
  });
}

/**
 * Los campos con contorno van en cada plantilla (appearance="outline"), no con MAT_FORM_FIELD_DEFAULT_OPTIONS en
 * app.config.ts, que metería @angular/forms en el bundle inicial. Esto vigila que no se olvide en ninguno.
 */
test('todos los campos de formulario llevan contorno', async ({ page }) => {
  await page.goto('/login');
  const sinContorno = page.locator('mat-form-field:not(.mat-form-field-appearance-outline)');
  await expect(page.locator('mat-form-field').first()).toBeVisible();
  await expect(sinContorno).toHaveCount(0);

  await entrar(page);
  // entrar() vuelve en cuanto sale de /login; con un solo hogar, /hogares redirige después a él: hay que esperarlo,
  // o page.url() todavía es /hogares y el replace no cambia nada
  await expect(page).toHaveURL(/\/hogares\/\d+\//);
  for (const seccion of ['movimientos', 'presupuestos', 'categorias']) {
    await page.goto(page.url().replace(/(hogares\/\d+)\/.*/, `$1/${seccion}`));
    await expect(page.locator('mat-form-field').first()).toBeVisible();
    await expect(sinContorno).toHaveCount(0);
  }
});
