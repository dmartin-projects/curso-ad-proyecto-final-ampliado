import { provideHttpClient, withInterceptors, withXhr } from '@angular/common/http';
import { registerLocaleData } from '@angular/common';
import localeEs from '@angular/common/locales/es';
import {
  ApplicationConfig,
  DEFAULT_CURRENCY_CODE,
  inject,
  LOCALE_ID,
  provideAppInitializer,
  provideBrowserGlobalErrorListeners,
  isDevMode,
  ErrorHandler,
} from '@angular/core';
import { MatIconRegistry } from '@angular/material/icon';
import {
  provideRouter,
  withComponentInputBinding,
  withInMemoryScrolling,
  withNavigationErrorHandler,
} from '@angular/router';
import { provideTanStackQuery } from '@tanstack/angular-query-experimental';

import { routes } from './app.routes';
import { authInterceptor } from './core/auth/auth.interceptor';
import { AuthStore } from './core/auth/auth-store';
import { Tema } from './core/tema/tema';
import { reautenticacionInterceptor } from './core/auth/reautenticacion';
import { CLIENTE_CONSULTAS } from './core/errores/cliente-consultas';
import { ErroresGlobales } from './core/errores/errores-globales';
import { esFalloDeCarga, recargarUnaVez } from './core/errores/recarga';
import { cabecerasInterceptor } from './core/http/cabeceras';
import { erroresInterceptor } from './core/http/errores';
import { provideServiceWorker } from '@angular/service-worker';

registerLocaleData(localeEs);

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    { provide: ErrorHandler, useClass: ErroresGlobales }, // lo que nadie captura (módulo 51)
    provideRouter(
      routes,
      withComponentInputBinding(),
      withInMemoryScrolling({ scrollPositionRestoration: 'enabled' }),
      withNavigationErrorHandler((e) => {
        // tras un despliegue, el chunk de la ruta ya no existe: recargar (una vez) a esa URL (módulo 50)
        if (esFalloDeCarga(e.error) && recargarUnaVez(e.url)) return;
        console.error('Error de navegación', e.error);
      }),
    ),
    // withXhr: el progreso de SUBIDA de los tickets solo lo da XMLHttpRequest (fetch no lo informa, módulo 51)
    // Orden: la respuesta recorre la lista al revés → auth ve el 401 antes de que errores lo convierta en ErrorApi; y
    // antes que auth, reautenticacion (módulo 92): el 401 del step-up se resuelve (y se repite) donde nace
    provideHttpClient(
      withXhr(),
      withInterceptors([
        cabecerasInterceptor,
        erroresInterceptor,
        authInterceptor,
        reautenticacionInterceptor,
      ]),
    ),
    provideTanStackQuery(CLIENTE_CONSULTAS), // con los errores de las mutations para ErroresGlobales
    { provide: LOCALE_ID, useValue: 'es' },
    { provide: DEFAULT_CURRENCY_CODE, useValue: 'EUR' },
    // Módulo 108: los campos llevan appearance="outline" en cada plantilla, no MAT_FORM_FIELD_DEFAULT_OPTIONS aquí.
    // Importar ese token en la configuración mete @angular/material/form-field y @angular/forms en el bundle
    // inicial (+160 kB sin comprimir, por encima del presupuesto de 800 kB), como explica reautenticacion.ts.
    provideAppInitializer(() => {
      inject(MatIconRegistry).setDefaultFontSetClass('material-symbols-outlined');
      inject(Tema); // módulo 108: aplica el tema guardado antes de pintar nada
      return inject(AuthStore).restaurarSesion(); // F5 no cierra la sesión: la cookie de refresh la recupera
    }),
    provideServiceWorker('ngsw-worker.js', {
      enabled: !isDevMode(),
      registrationStrategy: 'registerWhenStable:30000',
    }),
  ],
};
