/** Un punto de una serie diaria (módulo 108). */
export interface PuntoDeSerie {
  /** AAAA-MM-DD */
  fecha: string;
  valor: number;
}

/** Los colores salen de los tokens del tema (--c-*), nunca de un hexadecimal suelto. */
export type ColorDeSerie = 'acento' | 'secundario' | 'bien' | 'rapido' | 'pasado';

/** Una serie para app-serie-temporal. */
export interface SerieTemporal {
  tipo: 'area' | 'linea' | 'histograma';
  nombre: string;
  datos: PuntoDeSerie[];
  color: ColorDeSerie;
  /** Línea discontinua (p. ej. "lo previsto") */
  discontinua?: boolean;
}
