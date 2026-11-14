import { expect, test } from '@playwright/test';

import { entrar } from './ayuda';

// Módulo 108: por debajo de 768 px la navegación es una barra inferior; lo que no cabe, en "Más"
test('en el móvil se navega con la barra inferior @movil', async ({ page }) => {
  await entrar(page);
  const barra = page.getByRole('navigation', { name: 'Secciones' });
  await expect(barra).toBeVisible();
  await expect(barra.getByRole('link', { name: 'Resumen' })).toHaveAttribute(
    'aria-current',
    'page',
  );

  await barra.getByRole('link', { name: 'Movimientos' }).click();
  await expect(page.getByRole('heading', { name: 'Movimientos' })).toBeVisible();
  await expect(barra.getByRole('link', { name: 'Movimientos' })).toHaveAttribute(
    'aria-current',
    'page',
  );

  await barra.getByRole('button', { name: 'Más' }).click();
  await page.getByRole('menuitem', { name: 'Categorías' }).click();
  await expect(page.getByRole('heading', { name: 'Categorías' })).toBeVisible();
});

test('el tema claro se elige en Apariencia y se recuerda al recargar', async ({ page }) => {
  await entrar(page);
  const html = page.locator('html');
  await expect(html).not.toHaveAttribute('data-tema', /.*/); // oscuro por defecto
  await page.getByRole('button', { name: 'Mi cuenta' }).click();
  await page.getByRole('menuitem', { name: 'Apariencia' }).click();
  await page.getByRole('menuitemradio', { name: 'Claro' }).click();
  await expect(html).toHaveAttribute('data-tema', 'claro');
  await page.reload();
  await expect(html).toHaveAttribute('data-tema', 'claro');
});
