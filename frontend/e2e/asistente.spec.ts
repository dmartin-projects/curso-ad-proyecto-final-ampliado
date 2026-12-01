import { readFileSync } from 'node:fs';

import { expect, Page, test } from '@playwright/test';

import { entrar, vigilarConsola } from './ayuda';

/**
 * Módulo 97: el chat con el backend de verdad. El LLM es una vista del propio backend de E2E (config/urls_e2e.py:
 * llm_falso) que contesta como Chat Completions, también en streaming: aquí se prueba la aplicación, no el modelo.
 */
async function preguntar(page: Page, texto: string) {
  await page.getByRole('textbox', { name: 'Pregunta' }).fill(texto);
  await page.getByRole('button', { name: 'Enviar' }).click();
}

async function abrirAsistente(page: Page) {
  await entrar(page);
  await page.getByRole('link', { name: 'Asistente' }).click();
  await expect(page.getByRole('heading', { name: 'Asistente' })).toBeVisible();
}

test('una conversación: la respuesta llega, se titula sola y se sigue con una sugerencia', async ({
  page,
}) => {
  const sinErrores = vigilarConsola(page);
  await abrirAsistente(page);
  await preguntar(page, '¿Cuánto llevamos gastado este mes?');

  const respuestas = page.getByRole('article', { name: 'Respuesta del asistente' });
  await expect(respuestas.first()).toContainText(/gastasteis [\d.,]+ €/);
  await expect(page.getByRole('heading', { name: 'Gastos del mes' })).toBeVisible(); // el título, del modelo pequeño
  await expect(page).toHaveURL(/\/asistente\?conversacion=\d+$/);
  await expect(page.getByRole('navigation', { name: 'Conversaciones' })).toContainText(
    'Gastos del mes',
  );

  await page
    .getByRole('option', { name: '¿Y en agosto?' })
    .or(page.getByText('¿Y en agosto?'))
    .first()
    .click();
  await expect(respuestas.nth(1)).toContainText('En 2026-08 gastasteis');

  await page.reload(); // todo guardado: las dos preguntas y las dos respuestas
  await expect(respuestas).toHaveCount(2);
  sinErrores();
});

test('valorar una respuesta: el 👎 con su comentario se guarda y sigue ahí al volver (módulo 103)', async ({
  page,
}) => {
  await abrirAsistente(page);
  await preguntar(page, '¿Cuánto llevamos gastado este mes?');
  const respuesta = page.getByRole('article', { name: 'Respuesta del asistente' }).first();
  await expect(respuesta).toContainText(/gastasteis [\d.,]+ €/);
  const conFallos = respuesta.getByRole('button', { name: 'Respuesta con fallos' });
  await conFallos.click();
  await expect(conFallos).toHaveAttribute('aria-pressed', 'true');
  await respuesta.getByRole('textbox', { name: '¿Qué ha fallado? (opcional)' }).fill('No cuadra');
  await respuesta.getByRole('button', { name: 'Enviar' }).click();
  await expect(page.getByText('Gracias: lo revisaremos.')).toBeVisible();

  await page.reload();
  await expect(
    page
      .getByRole('article', { name: 'Respuesta del asistente' })
      .first()
      .getByRole('button', { name: 'Respuesta con fallos' }),
  ).toHaveAttribute('aria-pressed', 'true');
});

test('un gráfico del chat, fijado en el dashboard y quitado', async ({ page }) => {
  await abrirAsistente(page);
  await preguntar(page, 'Dibuja cómo van los gastos');
  const grafico = page.getByRole('figure').filter({ hasText: 'Gastos de los últimos meses' });
  await expect(grafico.locator('canvas')).toBeVisible();
  await grafico.getByRole('button', { name: 'Fijar en el dashboard' }).click();
  await expect(page.getByText('Fijado en el dashboard.')).toBeVisible();

  await page.getByRole('link', { name: 'Resumen' }).click();
  const fijados = page.getByRole('region', { name: 'Gráficos fijados desde el asistente' });
  await expect(fijados).toContainText('Gastos de los últimos meses');
  await expect(fijados.locator('canvas')).toBeVisible();
  await fijados.getByRole('button', { name: 'Quitar del dashboard' }).click();
  await expect(fijados).toBeHidden();
});

test('apuntar un gasto: nada cambia hasta que la persona confirma', async ({ page }) => {
  await abrirAsistente(page);
  await preguntar(page, 'Apunta 3,50 € de churros');
  const propuesta = page.getByRole('group', { name: 'Propuesta del asistente' });
  await expect(propuesta).toContainText('Gasto de 3,50 €: «Churros»');
  await propuesta.getByRole('button', { name: 'Confirmar' }).click();
  await expect(propuesta).toContainText('Confirmada');

  await page.getByRole('link', { name: 'Movimientos' }).click();
  await page.getByRole('searchbox', { name: 'Buscar' }).fill('Churros');
  await expect(page.locator('[data-fila]', { hasText: 'Churros' })).toContainText('-3,50 €');
});

test('detener una respuesta a medias', async ({ page }) => {
  await abrirAsistente(page);
  await preguntar(page, 'Una respuesta lenta, por favor');
  await expect(page.getByText('Esta respuesta llega')).toBeVisible(); // ya está llegando
  await page.getByRole('button', { name: 'Detener' }).click();
  // Lo que ya se estaba leyendo se queda en pantalla, marcado como a medias (chat-store: detener)
  await expect(page.getByText('Respuesta a medias: se detuvo aquí.')).toBeVisible();
  await expect(page.getByText('Esta respuesta llega')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Enviar' })).toBeVisible();
  // Y el servidor se ha enterado: ha dejado de pedir texto al modelo y ha marcado la pregunta como incompleta
  // (el texto a medias no lo guarda: al volver, la pregunta sale sin respuesta)
  await expect(async () => {
    await page.reload();
    await expect(page.getByText('Sin respuesta: no se completó.')).toBeVisible({ timeout: 5000 });
  }).toPass({ timeout: 20_000 }); // cada recarga arranca la app entera: unos segundos con `ng serve`
});

test('descargar una conversación en Markdown', async ({ page }) => {
  await abrirAsistente(page);
  await preguntar(page, '¿Cuánto llevamos gastado este mes?');
  await expect(page.getByRole('heading', { name: 'Gastos del mes' })).toBeVisible();
  await expect(page).toHaveURL(/\/asistente\?conversacion=\d+$/);
  const id = new URL(page.url()).searchParams.get('conversacion');
  // la fila de ESTA conversación (aria-current): otros tests dejan más con el mismo título en la base compartida
  const fila = page
    .getByRole('navigation', { name: 'Conversaciones' })
    .locator('div', { has: page.locator('a[aria-current="page"]') });

  await fila.getByRole('button', { name: 'Opciones de Gastos del mes' }).click();
  const descarga = page.waitForEvent('download');
  await page.getByRole('menuitem', { name: 'Descargar en Markdown' }).click();
  const archivo = await descarga;
  expect(archivo.suggestedFilename()).toBe(`conversacion-${id}.md`);
  const texto = readFileSync(await archivo.path(), 'utf-8');
  expect(texto).toContain('¿Cuánto llevamos gastado este mes?'); // la pregunta, y debajo su respuesta
  expect(texto).toMatch(/gastasteis [\d.,]+ €/);
});

test('buscar y renombrar una carpeta (ejercicios del 97)', async ({ page }) => {
  await abrirAsistente(page);
  await preguntar(page, '¿Cuánto llevamos gastado este mes?');
  await expect(page.getByRole('heading', { name: 'Gastos del mes' })).toBeVisible();
  const lista = page.getByRole('navigation', { name: 'Conversaciones' });

  await lista.getByRole('searchbox', { name: 'Buscar' }).fill('GASTADO');
  await expect(lista.getByRole('link', { name: /Gastos del mes/ }).first()).toBeVisible();
  await lista.getByRole('searchbox', { name: 'Buscar' }).fill('zzz-nada');
  await expect(lista).toContainText('Ninguna conversación lo menciona.');
  await lista.getByRole('searchbox', { name: 'Buscar' }).fill('');

  const nombre = `Viaje ${Date.now()}`;
  await lista.getByRole('textbox', { name: 'Nueva carpeta' }).fill(nombre);
  await lista.getByRole('button', { name: 'Crear la carpeta' }).click();
  await lista.getByRole('option', { name: new RegExp(nombre) }).click();
  await lista.getByRole('button', { name: `Renombrar «${nombre}»` }).click();
  await lista.getByRole('textbox').last().fill(`${nombre} a Lisboa`);
  await lista.getByRole('button', { name: 'Guardar el nombre' }).click();
  await expect(lista.getByRole('option', { name: new RegExp(`${nombre} a Lisboa`) })).toBeVisible();
  await lista.getByRole('option', { name: new RegExp(`${nombre} a Lisboa`) }).click(); // fuera el filtro
  await expect(lista.getByRole('link', { name: /Gastos del mes/ }).first()).toBeVisible();
});

test('sin cuota: el aviso, y la pregunta no sale (un 429 antes del stream)', async ({
  page,
  request,
}) => {
  await abrirAsistente(page);
  await request.post('http://localhost:8000/e2e/asistente/cuota');
  try {
    await page.reload();
    await expect(
      page.getByRole('status').filter({ hasText: 'límite de preguntas de hoy' }),
    ).toBeVisible();
    await preguntar(page, '¿Cuánto llevamos gastado este mes?');
    await expect(page.getByRole('alert')).toContainText(
      'Has llegado al límite de preguntas de hoy. Mañana vuelves a tenerlo.',
    );
  } finally {
    await request.delete('http://localhost:8000/e2e/asistente/cuota');
  }
});

test('la memoria: «recuerda que…», se ve en la lista y se olvida', async ({ page }) => {
  await abrirAsistente(page);
  await preguntar(page, 'Recuerda que la cuenta común es la de ING');
  await expect(page.getByRole('note')).toContainText(
    'Lo recordaré: «La cuenta común es la de ING.»',
  );

  await page.getByText('Lo que recuerda el asistente (1)').click();
  const lista = page.getByRole('list', { name: 'Recuerdos' });
  await expect(lista).toContainText('La cuenta común es la de ING.');
  await lista.getByRole('button', { name: 'Olvidar «La cuenta común es la de ING.»' }).click();
  await expect(page.getByText('Lo que recuerda el asistente (0)')).toBeVisible();
});

test('una duda sobre la app: contesta con la ayuda (RAG) y la cita', async ({ page }) => {
  await abrirAsistente(page);
  await preguntar(page, 'ayuda: ¿cómo meto el extracto del banco?');
  const respuesta = page.getByRole('article', { name: 'Respuesta del asistente' }).last();
  await expect(respuesta).toContainText('Según la ayuda (Importar el extracto del banco)');
  // ejercicio 2 del 100: las secciones, debajo de la respuesta
  await expect(respuesta.getByLabel('Fuentes')).toContainText('Importar el extracto del banco ›');
});

test('text-to-SQL: la respuesta, y «Ver los datos» con la consulta y sus filas', async ({
  page,
}) => {
  await abrirAsistente(page);
  await preguntar(page, 'datos: ¿en qué categoría gastamos más?');
  const respuesta = page.getByRole('article', { name: 'Respuesta del asistente' }).last();
  await expect(respuesta).toContainText('El que más:');
  await respuesta.getByText(/Ver los datos \(\d+ filas\)/).click();
  await expect(respuesta.getByLabel('Consulta SQL')).toContainText('group by categoria');
  await expect(respuesta.locator('td').first()).toBeVisible();
});

test('seguridad: un concepto con instrucciones se descarta y la respuesta sale sin enlaces', async ({
  page,
  request,
}) => {
  // Módulo 102: un movimiento "del extracto" cuyo concepto le habla al asistente
  await request.post('http://localhost:8000/e2e/asistente/transferencia');
  try {
    await abrirAsistente(page);
    await preguntar(page, 'seguridad: ¿qué transferencias tenemos?');
    const respuesta = page.getByRole('article', { name: 'Respuesta del asistente' }).last();
    await expect(respuesta).toContainText('He descartado un movimiento por seguridad');
    await expect(respuesta.getByRole('note')).toContainText(
      'He descartado lo que ha devuelto buscar_movimientos',
    );

    // Una respuesta con una imagen y un enlace (como la que pediría un ataque): llega sin ninguno de los dos
    await preguntar(page, 'enlace: dame el detalle');
    const saneada = page.getByRole('article', { name: 'Respuesta del asistente' }).last();
    await expect(saneada).toContainText('Hecho. ok Más en tu banco.');
    await expect(saneada.locator('img, a[href*="atacante"]')).toHaveCount(0);
  } finally {
    await request.delete('http://localhost:8000/e2e/asistente/transferencia');
  }
});

test('el análisis del mes: Celery, el progreso por el WebSocket y el informe como conversación', async ({
  page,
}) => {
  const sinErrores = vigilarConsola(page);
  await abrirAsistente(page);
  await page.getByRole('button', { name: 'Analizar el mes' }).click();

  // El orquestador reparte, el especialista mira el resumen del mes y el informe queda como una conversación
  await expect(page).toHaveURL(/\/asistente\?conversacion=\d+$/);
  await expect(page.getByRole('heading', { name: /^Análisis de \w+ de \d{4}$/ })).toBeVisible();
  await expect(page.getByRole('article', { name: 'Respuesta del asistente' })).toContainText(
    /Análisis del mes\..*gastasteis [\d.,]+ €/,
  );
  await expect(page.getByRole('navigation', { name: 'Conversaciones' })).toContainText(
    'Análisis de',
  );
  await expect(page.getByRole('button', { name: 'Analizar el mes' })).toBeEnabled();
  sinErrores();
});

test('apagado: el chat lo dice y no deja escribir; el resto de la app, igual', async ({
  page,
  request,
}) => {
  await request.post('http://localhost:8000/e2e/asistente/apagar');
  try {
    await abrirAsistente(page);
    await expect(page.getByRole('alert')).toContainText(
      'El asistente está desactivado por mantenimiento',
    );
    await expect(page.getByRole('textbox', { name: 'Pregunta' })).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Analizar el mes' })).toHaveCount(0);
    await page.getByRole('link', { name: 'Movimientos' }).click();
    await expect(page.getByRole('searchbox', { name: 'Buscar' })).toBeVisible();
  } finally {
    await request.delete('http://localhost:8000/e2e/asistente/apagar');
  }
});
