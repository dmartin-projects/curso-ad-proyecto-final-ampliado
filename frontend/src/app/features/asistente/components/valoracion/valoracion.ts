import { Component, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';

import { CambioDeValoracion, ValorDeValoracion } from '../../interfaces/asistente.models';

/**
 * 👍 / 👎 de una respuesta (módulo 103). Pulsar el que ya está marcado lo quita. Un 👎 se guarda al pulsarlo y abre un
 * comentario opcional: la mayoría no escribe nada, y no hay que perder la señal por pedir demasiado.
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
    this.comentando.set(!quitar && valor === 'mal');
    this.comentario.set('');
    this.cambiar.emit({ valor: quitar ? null : valor, comentario: '' });
  }

  protected enviar() {
    this.comentando.set(false);
    const comentario = this.comentario().trim();
    if (comentario) this.cambiar.emit({ valor: 'mal', comentario });
  }
}
