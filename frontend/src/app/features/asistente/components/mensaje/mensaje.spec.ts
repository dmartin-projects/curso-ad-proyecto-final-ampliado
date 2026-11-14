import { TestBed } from '@angular/core/testing';

import { proveedoresDeTest } from '../../../../testing/proveedores';
import { MensajeChat } from '../../interfaces/asistente.models';
import { Mensaje } from './mensaje';

describe('Mensaje (módulo 97)', () => {
  function montar(mensaje: MensajeChat, ultimo = true) {
    TestBed.configureTestingModule({ providers: proveedoresDeTest() });
    const fixture = TestBed.createComponent(Mensaje);
    fixture.componentRef.setInput('mensaje', mensaje);
    fixture.componentRef.setInput('ultimo', ultimo);
    fixture.detectChanges();
    return fixture;
  }

  it('el texto del modelo, escapado: un <img onerror> es texto, no una etiqueta', () => {
    const el: HTMLElement = montar({
      rol: 'modelo',
      texto: '**776,59 €** <img src=x onerror=alert(1)>',
      datos: {},
    }).nativeElement;
    expect(el.querySelector('strong')?.textContent).toBe('776,59 €');
    expect(el.querySelector('img')).toBeNull();
  });

  it('una propuesta pendiente con sus botones, y las preguntas de seguimiento que se pueden pulsar', () => {
    const fixture = montar({
      rol: 'modelo',
      texto: 'Preparado.',
      datos: {
        propuestas: [
          { id: 4, tipo: 'movimiento', resumen: 'Gasto de 3,50 €', estado: 'pendiente' },
        ],
        seguimiento: ['¿Y en agosto?'],
      },
    });
    const confirmadas: number[] = [];
    const seguidas: string[] = [];
    fixture.componentInstance.confirmar.subscribe((p) => confirmadas.push(p.id));
    fixture.componentInstance.seguir.subscribe((s) => seguidas.push(s));
    const el: HTMLElement = fixture.nativeElement;
    (
      Array.from(el.querySelectorAll('button')).find((b) =>
        b.textContent?.includes('Confirmar'),
      ) as HTMLButtonElement
    ).click();
    (el.querySelector('mat-chip') as HTMLElement).click();
    expect([confirmadas, seguidas]).toEqual([[4], ['¿Y en agosto?']]);
  });

  it('las cifras de la respuesta, como tarjetas (módulo 97)', () => {
    const el: HTMLElement = montar({
      rol: 'modelo',
      texto: 'En septiembre, 776,59 €; en octubre, 505,14 €.',
      datos: {
        cifras: [
          { concepto: 'Septiembre', importe: '776,59 €' },
          { concepto: 'Octubre', importe: '505,14 €' },
        ],
      },
    }).nativeElement;
    const tarjetas = Array.from(
      el.querySelectorAll('dl[aria-label="Cifras de la respuesta"] > div'),
    );
    expect(
      tarjetas.map((t) => [t.querySelector('dt')?.textContent, t.querySelector('dd')?.textContent]),
    ).toEqual([
      ['Septiembre', '776,59 €'],
      ['Octubre', '505,14 €'],
    ]);
  });

  it('sin tarjetas si la respuesta no trae cifras', () => {
    const el: HTMLElement = montar({ rol: 'modelo', texto: 'x', datos: {} }).nativeElement;
    expect(el.querySelector('dl')).toBeNull();
  });

  it('sin seguimiento si no es la última respuesta', () => {
    const el: HTMLElement = montar(
      { rol: 'modelo', texto: 'x', datos: { seguimiento: ['¿Y?'] } },
      false,
    ).nativeElement;
    expect(el.querySelector('mat-chip')).toBeNull();
  });

  it('las secciones de la ayuda que ha usado (ejercicio 2 del 100)', () => {
    const el: HTMLElement = montar({
      rol: 'modelo',
      texto: 'Pulsa Generar.',
      datos: {
        fuentes: [
          { fuente: 'informes#Pedir uno a mano', titulo: 'Informes mensuales en PDF' },
          { fuente: 'informes#Quién puede', titulo: 'Informes mensuales en PDF' },
        ],
      },
    }).nativeElement;
    expect(
      el.querySelector('[aria-label="Fuentes"]')?.textContent?.replace(/\s+/g, ' ').trim(),
    ).toBe(
      'menu_book Según la ayuda: Informes mensuales en PDF › Pedir uno a mano;Informes mensuales en PDF › Quién puede',
    );
  });

  it('«Ver los datos»: la consulta SQL y sus filas (módulo 101)', () => {
    const el: HTMLElement = montar({
      rol: 'modelo',
      texto: 'Los sábados.',
      datos: {
        consultas: [
          {
            sql: 'select dia, sum(importe) from movimientos group by dia',
            columnas: ['dia', 'total'],
            filas: [
              ['sábado', '-851.60'],
              ['lunes', '-567.50'],
            ],
            recortado: false,
          },
        ],
      },
    }).nativeElement;
    expect(el.querySelector('summary')?.textContent?.trim()).toBe('Ver los datos (2 filas)');
    expect(el.querySelector('[aria-label="Consulta SQL"]')?.textContent).toContain('group by dia');
    expect([...el.querySelectorAll('td')].map((td) => td.textContent)).toEqual([
      'sábado',
      '-851.60',
      'lunes',
      '-567.50',
    ]);
  });

  it('el aviso de lo que se ha descartado por seguridad (módulo 102)', () => {
    const el: HTMLElement = montar({
      rol: 'modelo',
      texto: 'No he podido leer el documento.',
      datos: {
        avisos: ['He descartado el documento adjunto: contenía texto que parecía instrucciones.'],
      },
    }).nativeElement;
    expect(el.querySelector('[role="note"]')?.textContent).toContain(
      'He descartado el documento adjunto',
    );
  });
  it('las citas de documentos, con su página y un botón al documento (módulo 100b)', () => {
    const f = montar({
      rol: 'modelo',
      texto: 'Tres años [D1·p2].',
      datos: {
        fuentes: [
          {
            fuente: 'D1·p2',
            titulo: 'Garantía lavadora',
            documento: 1,
            pagina: 2,
            fragmento: 'Garantía: tres años desde la fecha de compra.',
          },
        ],
        citas_inventadas: ['D9·p4'],
      },
    });
    const abiertos: number[] = [];
    f.componentInstance.abrirDocumento.subscribe((id) => abiertos.push(id));
    const el = f.nativeElement as HTMLElement;
    expect(el.querySelector('[aria-label="Fuentes"]')).toBeNull(); // no son de la ayuda
    const cita = el.querySelector('[aria-label="Documentos citados"] button') as HTMLButtonElement;
    expect(cita.textContent?.trim()).toBe('[D1·p2] Garantía lavadora, pág. 2');
    expect(cita.title).toBe('Garantía: tres años desde la fecha de compra.'); // lo que dice, al pasar por encima
    cita.click();
    expect(abiertos).toEqual([1]);
    expect(el.querySelector('[role="note"]')?.textContent).toContain('Sin fuente: D9·p4');
  });
});
