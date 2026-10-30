import { TestBed } from '@angular/core/testing';

import { proveedoresDeTest } from '../../../../testing/proveedores';
import { DocumentoDelHogar } from '../../interfaces/asistente.models';
import { Documentos } from './documentos';

const doc = (cambios: Partial<DocumentoDelHogar>): DocumentoDelHogar => ({
  id: 1,
  nombre: 'Contrato de la luz',
  tipo: 'contrato',
  formato: 'pdf',
  visibilidad: 'hogar',
  estado: 'indexado',
  motivo: '',
  paginas: 2,
  tamano: 1200,
  subido_por_id: 7,
  subido_por: 'Ana',
  creado: '2026-10-30T10:00:00Z',
  ...cambios,
});

function montar(documentos: DocumentoDelHogar[], usuarioId = 7) {
  TestBed.configureTestingModule({ providers: proveedoresDeTest() });
  const f = TestBed.createComponent(Documentos);
  f.componentRef.setInput('documentos', documentos);
  f.componentRef.setInput('usuarioId', usuarioId);
  f.detectChanges();
  return f;
}

describe('Documentos (módulo 100b)', () => {
  it('el estado de cada uno y, si es tuyo, cambiar quién lo ve o borrarlo', () => {
    const f = montar([
      doc({ id: 1 }),
      doc({
        id: 2,
        nombre: 'Escaneo',
        estado: 'ilegible',
        motivo: 'El PDF está dañado.',
        subido_por_id: 8,
      }),
    ]);
    const el = f.nativeElement as HTMLElement;
    expect(el.textContent).toContain('Documentos del hogar (2)');
    expect(el.textContent).toContain('No se ha podido leer: El PDF está dañado.');
    const cambiados: DocumentoDelHogar[] = [];
    f.componentInstance.cambiarVisibilidad.subscribe((d) => cambiados.push(d));
    (
      el.querySelector(
        'button[aria-label="Hacer privado «Contrato de la luz»"]',
      ) as HTMLButtonElement
    ).click();
    expect(cambiados.map((d) => d.id)).toEqual([1]);
    expect(el.querySelector('button[aria-label="Borrar «Escaneo»"]')).toBeNull(); // lo subió otro
  });

  it('subir: con «Solo para mí», privado', () => {
    const f = montar([]);
    const subidos: { archivo: File; visibilidad: string }[] = [];
    f.componentInstance.subir.subscribe((s) => subidos.push(s));
    const el = f.nativeElement as HTMLElement;
    (el.querySelector('mat-checkbox input') as HTMLInputElement).click();
    const entrada = el.querySelector('input[type=file]') as HTMLInputElement;
    const archivo = new File(['%PDF-1.7'], 'garantia.pdf', { type: 'application/pdf' });
    Object.defineProperty(entrada, 'files', { value: [archivo] });
    entrada.dispatchEvent(new Event('change'));
    expect(subidos).toEqual([{ archivo, visibilidad: 'privado' }]);
  });
});
