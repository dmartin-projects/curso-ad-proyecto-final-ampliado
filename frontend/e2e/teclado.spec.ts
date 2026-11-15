import { expect, test } from '@playwright/test';

import { entrar } from './ayuda';

// Módulo 108, ejercicio 3: con teclado, lo primero es poder saltarse la navegación (WCAG 2.4.1)
test('el primer Tab ofrece saltar al contenido y el foco llega a la página', async ({ page }) => {
  await entrar(page);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());

  await page.keyboard.press('Tab');
  const saltar = page.getByRole('link', { name: 'Saltar al contenido' });
  await expect(saltar).toBeFocused();
  await expect(saltar).toBeInViewport(); // visible al recibir el foco, no solo presente

  await page.keyboard.press('Enter');
  await expect(page.locator('main')).toBeFocused();
  await expect(page).not.toHaveURL(/#contenido/); // lo resolvió el enlace, no el router

  // el siguiente Tab ya cae dentro del contenido, no en el menú lateral
  await page.keyboard.press('Tab');
  await expect(page.locator('main :focus')).toHaveCount(1);
});
