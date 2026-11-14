import { Component, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';

import { CambioDeValoracion, ValorDeValoracion } from '../../interfaces/asistente.models';

/**
 * 👍 / 👎 de una respuesta (módulo 103). Pulsar el que ya está marcado lo quita. Un 👍 se guarda al pulsarlo. Un 👎
 * no: abre el formulario con el aviso de que alguien del equipo podrá leer la pregunta y la respuesta, y se guarda al
 * pulsar "Enviar" (el comentario es opcional). El aviso tiene que llegar ANTES de que la respuesta entre en la cola de
 * revisión, no después; "Cancelar" no guarda nada.
 */
@Component({
  selector: 'app-valoracion',
  imports: [FormsModule, MatButtonModule, MatFormFieldModule, MatIconModule, MatInputModule],
  templateUrl: './valoracion.html',
  host: { class: 'flex flex-col gap-2' },
})
export class ValoracionDeRespuesta {
  readonly valor = input<ValorDeValoracion | null | undefined>(null);
  readonly cambiar = output<CambioDeValoracion>();
  protected readonly comentando = signal(false);
  protected readonly comentario = signal('');

  protected pulsar(valor: ValorDeValoracion) {
    const quitar = this.valor() === valor;
    this.comentario.set('');
    if (valor === 'mal' && !quitar) {
      this.comentando.set(true); // primero el aviso; se guarda al enviar
      return;
    }
    this.comentando.set(false);
    this.cambiar.emit({ valor: quitar ? null : valor, comentario: '' });
  }

  protected enviar() {
    this.comentando.set(false);
    this.cambiar.emit({ valor: 'mal', comentario: this.comentario().trim() });
  }
}
