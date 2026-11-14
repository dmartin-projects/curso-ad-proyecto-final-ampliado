import type { Estado } from '../../interfaces/ritmo-del-mes.models';

/** El texto de cada estado: el color acompaña, nunca va solo (WCAG 1.4.1, módulo 108). */
export const TEXTO_ESTADO: Record<Estado, string> = {
  bien: 'Vas bien',
  rapido: 'Va algo rápido',
  pasado: 'Te has pasado',
};
