import { Component, DestroyRef, inject } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router, RouterOutlet } from '@angular/router';

import { enfocarContenidoAlNavegar } from './foco';

@Component({ template: '<a href="/b">enlace</a><input aria-label="Buscar" />' })
class Pagina {}

@Component({
  imports: [RouterOutlet],
  template: '<main id="contenido" tabindex="-1"><router-outlet /></main>',
})
class Armazon {
  constructor() {
    enfocarContenidoAlNavegar(inject(Router), inject(DestroyRef));
  }
}

describe('enfocarContenidoAlNavegar (ejercicio 3)', () => {
  async function montar() {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([
          { path: 'a', component: Pagina },
          { path: 'b', component: Pagina },
        ]),
      ],
    });
    const fixture = TestBed.createComponent(Armazon);
    const router = TestBed.inject(Router);
    await router.navigateByUrl('/a');
    fixture.detectChanges();
    return { router, main: fixture.nativeElement.querySelector('main') as HTMLElement };
  }

  it('la primera navegación no mueve el foco', async () => {
    const { main } = await montar();
    expect(document.activeElement).not.toBe(main);
  });

  it('al cambiar de página, el foco va al contenido', async () => {
    const { router, main } = await montar();
    await router.navigateByUrl('/b');
    expect(document.activeElement).toBe(main);
  });

  it('una redirección (replaceUrl) no mueve el foco', async () => {
    const { router, main } = await montar();
    await router.navigateByUrl('/b', { replaceUrl: true });
    expect(document.activeElement).not.toBe(main);
  });

  it('si solo cambia la query (un filtro), el foco se queda donde está', async () => {
    const { router, main } = await montar();
    const buscador = main.querySelector('input')!;
    buscador.focus();
    await router.navigateByUrl('/a?q=pan');
    expect(document.activeElement).toBe(buscador);
  });
});
