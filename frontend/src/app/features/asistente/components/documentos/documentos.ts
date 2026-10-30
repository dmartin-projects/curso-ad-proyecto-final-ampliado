import { Component, input, output, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatExpansionModule } from '@angular/material/expansion';
import { MatIconModule } from '@angular/material/icon';

import { DocumentoDelHogar, VisibilidadDeDocumento } from '../../interfaces/asistente.models';

const ESTADOS: Record<string, string> = {
  pendiente: 'Leyéndolo…',
  indexado: '',
  ilegible: 'No se ha podido leer',
};

/**
 * Los documentos del hogar (módulo 100b): contratos, facturas y garantías para preguntarle al asistente. Cada uno se ve
 * en todo el hogar o solo por quien lo subió; eso decide también quién encuentra su texto al preguntar.
 */
@Component({
  selector: 'app-documentos',
  imports: [MatButtonModule, MatCheckboxModule, MatExpansionModule, MatIconModule],
  templateUrl: './documentos.html',
})
export class Documentos {
  readonly documentos = input.required<DocumentoDelHogar[]>();
  readonly usuarioId = input<number | null>(null);
  readonly puedeSubir = input(true); // un lector no sube
  readonly subir = output<{ archivo: File; visibilidad: VisibilidadDeDocumento }>();
  readonly cambiarVisibilidad = output<DocumentoDelHogar>();
  readonly borrar = output<DocumentoDelHogar>();
  readonly abrir = output<DocumentoDelHogar>();
  protected readonly privado = signal(false);

  protected estado(d: DocumentoDelHogar): string {
    return ESTADOS[d.estado] ?? d.estado;
  }

  protected esMio(d: DocumentoDelHogar): boolean {
    return d.subido_por_id !== null && d.subido_por_id === this.usuarioId();
  }

  protected elegido(entrada: HTMLInputElement) {
    const archivo = entrada.files?.[0];
    if (archivo) this.subir.emit({ archivo, visibilidad: this.privado() ? 'privado' : 'hogar' });
    entrada.value = ''; // el mismo archivo otra vez también avisa
  }
}
