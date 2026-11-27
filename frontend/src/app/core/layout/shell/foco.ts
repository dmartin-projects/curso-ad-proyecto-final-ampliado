import { DestroyRef } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router } from '@angular/router';
import { filter } from 'rxjs';

/** La ruta sin query ni fragmento: /hogares/3/movimientos?q=pan → /hogares/3/movimientos */
const ruta = (url: string) => url.split(/[?#]/)[0];

/**
 * Ejercicio 3 del módulo 108: al cambiar de página, el foco va al contenido (#contenido), como con "Saltar al
 * contenido". Si no, se queda en el enlace del menú que se pulsó, y un lector de pantalla no anuncia nada nuevo.
 * Solo si cambia la ruta: los filtros de Movimientos cambian la query mientras se escribe, y robar el foco del
 * buscador en cada letra lo dejaría inservible. Tampoco en la primera navegación: al cargar, el primer Tab tiene
 * que seguir llegando a "Saltar al contenido".
 */
export function enfocarContenidoAlNavegar(router: Router, destroyRef: DestroyRef): void {
  let anterior: string | null = null;
  router.events
    .pipe(
      filter((e) => e instanceof NavigationEnd),
      takeUntilDestroyed(destroyRef),
    )
    .subscribe((e) => {
      const actual = ruta(e.urlAfterRedirects);
      if (anterior !== null && actual !== anterior) document.getElementById('contenido')?.focus();
      anterior = actual;
    });
}
