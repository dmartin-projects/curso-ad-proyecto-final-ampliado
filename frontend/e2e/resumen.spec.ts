import { expect, test } from '@playwright/test';

import { entrar } from './ayuda';

// Módulo 108: el resumen responde primero "¿cuánto me queda y cómo voy?"
test('el resumen dice cuánto queda, con el estado en palabras y el gráfico del mes', async ({
  page,
}) => {
  await entrar(page);
  const resumen = page.getByRole('region', { name: 'Resumen' });
  await expect(resumen).toContainText(/Te quedan|Te has pasado en|Llevas gastado/);
  // si hay presupuestos, el estado va en texto (nunca solo el color) y la barra es un "meter" accesible
  if (await resumen.getByRole('meter').count()) {
    await expect(resumen).toContainText(/Vas bien|Va algo rápido|Te has pasado/);
  }

  const mes = page.getByRole('region', { name: 'Cómo va el mes' });
  await mes.scrollIntoViewIfNeeded();
  // Lightweight Charts pinta en canvas: lo que se comprueba es su descripción para lectores de pantalla
  await expect(mes.getByRole('img', { name: /Gasto acumulado del mes día a día/ })).toBeVisible();
  await expect(mes.locator('canvas').first()).toBeVisible();
});

test('al cambiar a un mes pasado, habla en pasado y sin "al día"', async ({ page }) => {
  await entrar(page);
  await page.getByRole('button', { name: 'Mes anterior' }).click();
  const resumen = page.getByRole('region', { name: 'Resumen' });
  await expect(resumen).toContainText(/Os sobraron|Os pasasteis en|Gastasteis/);
  await expect(resumen).not.toContainText('al día');
});
