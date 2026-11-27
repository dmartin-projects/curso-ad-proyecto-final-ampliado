import { BreakpointObserver } from '@angular/cdk/layout';
import { Component, computed, DestroyRef, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { MatSidenavModule } from '@angular/material/sidenav';
import { MatToolbarModule } from '@angular/material/toolbar';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter, map } from 'rxjs';

import { AuthStore } from '../../auth/auth-store';
import { RUTA_HOGARES } from '../../config';
import { Campana } from '../../notificaciones/campana/campana';
import { Sincronizacion } from '../../tiempo-real/sincronizacion';
import { HogarStore } from '../../hogar/hogar-store';
import { ModoTema, Tema } from '../../tema/tema';
import { enfocarContenidoAlNavegar } from './foco';

const EN_BARRA = 4;

/** Las cuatro primeras van en la barra inferior del móvil; el resto, en "Más" (módulo 108). */
const SECCIONES: { ruta: string; icono: string; texto: string; corto?: string }[] = [
  { ruta: 'dashboard', icono: 'monitoring', texto: 'Resumen' },
  { ruta: 'movimientos', icono: 'receipt_long', texto: 'Movimientos' },
  { ruta: 'presupuestos', icono: 'savings', texto: 'Presupuestos' },
  { ruta: 'tickets', icono: 'photo_camera', texto: 'Tickets' },
  { ruta: 'importaciones', icono: 'upload_file', texto: 'Importar extracto' },
  { ruta: 'categorias', icono: 'category', texto: 'Categorías' },
  { ruta: 'informes', icono: 'picture_as_pdf', texto: 'Informes' },
  { ruta: 'asistente', icono: 'forum', texto: 'Asistente' }, // módulo 97
];

@Component({
  selector: 'app-shell',
  imports: [
    RouterOutlet,
    RouterLink,
    RouterLinkActive,
    MatToolbarModule,
    MatSidenavModule,
    MatIconModule,
    MatButtonModule,
    MatMenuModule,
    Campana,
  ],
  templateUrl: './shell.html',
  styleUrl: './shell.css',
})
export default class Shell {
  protected readonly store = inject(HogarStore);
  protected readonly auth = inject(AuthStore);
  private readonly router = inject(Router);
  protected readonly tema = inject(Tema);
  protected readonly secciones = SECCIONES;
  protected readonly principales = SECCIONES.slice(0, EN_BARRA);
  protected readonly resto = SECCIONES.slice(EN_BARRA);
  protected readonly modos: { modo: ModoTema; texto: string }[] = [
    { modo: 'oscuro', texto: 'Oscuro' },
    { modo: 'claro', texto: 'Claro' },
    { modo: 'sistema', texto: 'Como el sistema' },
  ];
  protected readonly hogar = this.store.activo;
  protected readonly movil = toSignal(
    inject(BreakpointObserver)
      .observe('(max-width: 767.98px)')
      .pipe(map((r) => r.matches)),
    { initialValue: false },
  );
  private readonly url = toSignal(
    this.router.events.pipe(
      filter((e) => e instanceof NavigationEnd),
      map(() => this.router.url),
    ),
    { initialValue: this.router.url },
  );
  /** La sección actual (/hogares/3/movimientos → "movimientos") para mantenerla al cambiar de hogar. */
  private readonly seccion = computed(() => this.url().split('?')[0].split('/')[3] ?? 'dashboard');
  /** En el móvil, "Más" se marca como activo si la sección actual es una de las suyas. */
  protected readonly enMas = computed(() => this.resto.some((s) => s.ruta === this.seccion()));

  constructor() {
    const destroyRef = inject(DestroyRef);
    inject(Sincronizacion).iniciar(destroyRef); // el WebSocket vive mientras el armazón (la sesión) existe
    enfocarContenidoAlNavegar(this.router, destroyRef); // ejercicio 3
  }

  /**
   * Mover el foco, no solo hacer scroll. Con <base href="/">, un href="#contenido" se resuelve a
   * /#contenido: el navegador saldría de la ruta actual y recargaría la app. Por eso se evita la navegación y el
   * foco se mueve a mano.
   */
  protected saltarAlContenido(evento: Event) {
    evento.preventDefault();
    document.getElementById('contenido')?.focus();
  }

  protected cambiarHogar(id: number) {
    this.router.navigate([RUTA_HOGARES, id, this.seccion()]);
  }
}
