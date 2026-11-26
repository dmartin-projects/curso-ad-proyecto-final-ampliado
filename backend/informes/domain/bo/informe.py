# informes/domain/bo/informe.py — el informe mensual en PDF (módulos 78, 88 y 122)
from dataclasses import dataclass
from datetime import datetime

from core.domain.vo.mes import Mes
from informes.domain.enums.estado_del_informe import EstadoDelInforme

EN_CURSO = (EstadoDelInforme.PENDIENTE, EstadoDelInforme.ENCARGADO)


@dataclass(eq=False)
class Informe:
    """Uno por hogar y mes: regenerarlo reemplaza su PDF (el nombre del archivo cambia: la caché no sirve el viejo).

    Módulo 122: también es el process manager del encargo al maquetador por la cola (EstadoDelInforme). Mientras un
    encargo está en curso, el PDF anterior (si lo había) sigue siendo el que se descarga."""

    hogar_id: int
    mes: Mes
    archivo: str = ""
    tamano: int = 0
    generado_por_id: int | None = None  # None: lo generó Celery Beat, el día 1
    enviado_en: datetime | None = None  # cuándo se mandó a los miembros
    id: int | None = None
    # ── El encargo (módulo 122) ──
    estado: EstadoDelInforme = EstadoDelInforme.LISTO
    trabajo_id: str | None = None  # el del encargo en curso, o el del último
    encargado_en: datetime | None = None  # el último envío: desde aquí cuenta el timeout
    intentos: int = 0  # envíos del trabajo en curso
    pedido_por_id: int | None = None  # quién pidió el encargo en curso (None: Beat)
    enviar_al_terminar: bool = False  # por email a los miembros, cuando esté
    motivo: str = ""  # por qué falló el último

    @property
    def automatico(self) -> bool:
        return self.generado_por_id is None

    @property
    def en_curso(self) -> bool:
        return self.estado in EN_CURSO

    def mandar(self, pedido: bool, ahora: datetime) -> bool:
        """¿Se manda ahora a los miembros? Si lo pide alguien, cada vez que lo pide; el automático, una sola vez:
        la coordinadora relanzada o una tarea que se vuelve a entregar lo generan otra vez, pero el email no sale
        dos veces."""
        if not pedido or (self.automatico and self.enviado_en is not None):
            return False
        self.enviado_en = ahora
        return True

    # ── El process manager (módulo 122) ──
    def encargar(self, trabajo_id: str, *, usuario_id: int | None, enviar: bool, ahora: datetime) -> bool:
        """Empieza un trabajo nuevo (PENDIENTE). Si ya hay uno en curso, no: la coordinadora relanzada, una tarea que
        se entrega dos veces o dos personas pidiéndolo a la vez acaban en el MISMO trabajo (un encargo, no dos). Solo se
        suma lo de mandarlo por email. Devuelve si hay que mandar un encargo."""
        if self.en_curso:
            self.enviar_al_terminar |= enviar
            return False
        self.estado, self.trabajo_id, self.encargado_en, self.intentos = (
            EstadoDelInforme.PENDIENTE,
            trabajo_id,
            ahora,
            1,
        )
        self.pedido_por_id, self.enviar_al_terminar, self.motivo = usuario_id, enviar, ""
        return True

    def confirmar_encargo(self) -> bool:
        """El broker ya tiene el encargo: PENDIENTE → ENCARGADO. En cualquier otro estado, nada (llega tarde)."""
        if self.estado != EstadoDelInforme.PENDIENTE:
            return False
        self.estado = EstadoDelInforme.ENCARGADO
        return True

    def acepta(self, trabajo_id: str) -> bool:
        """¿Es la respuesta que espera? Solo la del trabajo en curso: una repetida (ya LISTO), una de un trabajo
        anterior o una de un trabajo que ya se dio por fallido se descartan (el inbox)."""
        return self.en_curso and self.trabajo_id == trabajo_id

    def vencido(self, ahora: datetime, timeout: float) -> bool:
        return self.en_curso and self.encargado_en is not None and (ahora - self.encargado_en).total_seconds() > timeout

    def reenviar(self, ahora: datetime) -> None:
        """Otro intento del MISMO trabajo (sin respuesta a tiempo, o un fallo que se puede reintentar): vuelve a
        PENDIENTE con un encargo nuevo en el outbox. Una respuesta del intento anterior que llegue ahora también vale."""
        self.estado, self.encargado_en, self.intentos = EstadoDelInforme.PENDIENTE, ahora, self.intentos + 1

    def terminar(self, archivo: str, tamano: int, ahora: datetime) -> bool:
        """LISTO con el PDF nuevo. Devuelve si hay que mandarlo a los miembros (como `mandar`)."""
        self.estado, self.archivo, self.tamano, self.motivo = EstadoDelInforme.LISTO, archivo, tamano, ""
        self.generado_por_id = self.pedido_por_id
        return self.mandar(self.enviar_al_terminar, ahora)

    def fallar(self, motivo: str) -> None:
        """FALLIDO: el encargo no va a salir. El PDF anterior, si lo había, sigue ahí."""
        self.estado, self.motivo = EstadoDelInforme.FALLIDO, motivo[:200]
