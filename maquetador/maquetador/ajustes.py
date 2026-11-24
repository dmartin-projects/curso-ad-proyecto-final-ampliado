# maquetador/ajustes.py — configuración por variables de entorno MAQUETADOR_… (o un .env junto a pyproject.toml), con
# pydantic-settings (módulo 118). Solo la leen el composition root y la infraestructura.
from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# El secreto de .env.example y compose.servicios.yaml: está en el repositorio, así que solo vale en desarrollo
SECRETO_DE_DESARROLLO = "desarrollo-no-es-un-secreto"


class Ajustes(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MAQUETADOR_", extra="ignore")

    # "desarrollo" solo donde lo dice .env.example o compose.servicios.yaml; sin decir nada, el entorno es de verdad y
    # se exige un secreto de verdad
    entorno: str = "produccion"
    # Quién puede pedir PDF: quien manda `authorization: Bearer <secreto>` (infrastructure/security). Sin valor por
    # defecto: sin él, el servicio no arranca. Un secreto compartido, estático y (sin TLS) en claro: la identidad de
    # servicio de verdad, un JWT por llamada, llega en el 119, y mTLS en el 120
    secreto: SecretStr
    # Dónde escucha el servidor gRPC. Por defecto, solo en este equipo; en un contenedor, 0.0.0.0:50051, y Compose lo
    # deja en una red interna sin publicar el puerto (compose.servicios.yaml)
    direccion: str = "127.0.0.1:50051"
    # Load shedding: cuántas llamadas atiende a la vez. La siguiente recibe RESOURCE_EXHAUSTED al momento, en vez de
    # esperar en una cola sin fondo hasta que venza su deadline
    concurrentes: int = 4
    procesos: int = 2  # cuántos PDF se maquetan a la vez (uno por núcleo: es CPU)
    # Si a una llamada le queda menos que esto de su deadline, ni empieza (DEADLINE_EXCEEDED): un PDF tarda 1-2 s, y
    # empezar uno que nadie va a recibir quita CPU a los que sí
    tiempo_minimo: float = 2.0
    trozo: int = 64 * 1024  # bytes por mensaje del stream
    # Reflection (grpcurl sin el .proto): enseña el contrato entero. Solo en desarrollo (.env.example), y con el secreto
    reflection: bool = False
    zona_horaria: str = "Europe/Madrid"  # la del «Generado el …», como TIME_ZONE de Django

    @model_validator(mode="after")
    def _secreto_de_verdad(self) -> "Ajustes":
        """Fuera de desarrollo, ni el secreto del repositorio ni uno corto: el servicio no llega a arrancar."""
        if self.entorno != "desarrollo":
            secreto = self.secreto.get_secret_value()
            if secreto == SECRETO_DE_DESARROLLO:
                raise ValueError("MAQUETADOR_SECRETO: el de desarrollo (está en el repositorio) fuera de desarrollo")
            if len(secreto) < 32:
                # uno bueno: python -c "import secrets; print(secrets.token_urlsafe(32))"
                raise ValueError("MAQUETADOR_SECRETO: al menos 32 caracteres")
        return self


@lru_cache
def ajustes() -> Ajustes:
    return Ajustes()
