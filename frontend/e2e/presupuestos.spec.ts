import { expect, test } from '@playwright/test';

import { entrar } from './ayuda';

// Módulo 108: la pantalla de presupuestos usa la misma barra y los mismos estados que el resumen
test('añadir un presupuesto: aparece con su barra, su estado en palabras y lo que queda', async ({
  page,
}) => {
  await entrar(page);
  await page.getByRole('link', { name: 'Presupuestos' }).click();
  await expect(page.getByRole('heading', { name: 'Presupuestos', level: 1 })).toBeVisible();

  const categoria = page.getByRole('combobox', { name: 'Categoría' });
  await expect(categoria).toBeEnabled(); // hasta que llegan las categorías está desactivado
  await categoria.click();
  await page.getByRole('option', { name: 'Educación' }).click();
  await page.getByLabel('Límite (€)').fill('150');
  await page.getByRole('button', { name: 'Añadir' }).click();

  const lista = page.getByRole('region', { name: 'Presupuestos del mes' });
  const fila = lista.getByRole('listitem').filter({ hasText: 'Educación' });
  await expect(fila.getByRole('meter', { name: 'Gastado de Educación' })).toBeVisible();
  await expect(fila).toContainText(/Vas bien|Va algo rápido|Te has pasado/);
  await expect(fila).toContainText(/quedan|te has pasado/);
});
