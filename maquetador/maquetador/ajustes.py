# maquetador/ajustes.py — configuración por variables de entorno MAQUETADOR_… (o un .env junto a pyproject.toml), con
# pydantic-settings (módulos 118, 119, 120 y 122). Solo la leen el composition root y la infraestructura.
import ipaddress
from functools import lru_cache
from pathlib import Path

from pydantic import AnyHttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    # Módulo 122: en desarrollo, también la contraseña de RabbitMQ (infra/local/rabbitmq/maquetador.env, fuera del
    # repositorio); lo que haya en .env o en el entorno manda
    model_config = SettingsConfigDict(
        env_file=("../infra/local/rabbitmq/maquetador.env", ".env"), env_prefix="MAQUETADOR_", extra="ignore"
    )

    # Quién puede pedir PDF (módulo 119): quien manda un JWT de servicio (RFC 9068) del authorization server de Gastos,
    # con `aud` = `audiencia` y el scope maquetador:maquetar (infrastructure/security). El emisor y su JWKS no tienen
    # valor por defecto: sin ellos, el servicio no arranca (no hay un «sin autenticación»)
    emisor: (
        str  # el `iss` exacto: el OAUTH_ISSUER de Django (el público, aunque las claves se pidan por la red interna)
    )
    jwks_url: AnyHttpUrl  # sus claves públicas, por la red interna: http://web:8000/api/oauth/.well-known/jwks.json
    audiencia: str = "https://maquetador.gastos.internal"  # el `resource` que pide Django: el `aud` de sus tokens
    # Dónde escucha el servidor gRPC. Por defecto, solo en este equipo; en un contenedor, 0.0.0.0:50051, y Compose lo
    # deja en una red interna sin publicar el puerto (compose.servicios.yaml)
    direccion: str = "127.0.0.1:50051"
    # mTLS (módulo 120): el directorio con ca.crt (las CA en las que confía), tls.crt y tls.key (su certificado y su
    # clave), como los deja infra/ca/crear.py. Sin valor por defecto: el servidor no tiene un modo sin TLS
    tls_dir: Path
    # Las identidades (el CN y el SAN del certificado de cliente) que pueden llamar: además del token, la conexión
    # tiene que venir de uno de ellos. Un certificado válido de la CA pero de otro servicio, PERMISSION_DENIED
    clientes: frozenset[str] = frozenset({"gastos-backend"})
    # La salud, sin TLS y solo en loopback: el healthcheck de Docker (maquetador/salud.py) no tiene certificado. Por
    # ese puerto solo responde grpc.health.v1: lo demás exige el certificado de un cliente permitido
    direccion_salud: str = "127.0.0.1:50052"
    # Ejercicio 1 del 120 (RFC 8705): solo tokens ligados al certificado de la conexión (`cnf`). Sin él, los que lo
    # traen se comprueban igual, y los que no, valen
    exigir_cnf: bool = False
    # Load shedding: cuántas llamadas atiende a la vez. La siguiente recibe RESOURCE_EXHAUSTED al momento, en vez de
    # esperar en una cola sin fondo hasta que venza su deadline
    concurrentes: int = 4
    procesos: int = 2  # cuántos PDF se maquetan a la vez (uno por núcleo: es CPU)
    # Si a una llamada le queda menos que esto de su deadline, ni empieza (DEADLINE_EXCEEDED): un PDF tarda 1-2 s, y
    # empezar uno que nadie va a recibir quita CPU a los que sí
    tiempo_minimo: float = 2.0
    trozo: int = 64 * 1024  # bytes por mensaje del stream
    # Reflection (grpcurl sin el .proto): enseña el contrato entero. Solo en desarrollo (.env.example), y con un token
    reflection: bool = False
    zona_horaria: str = "Europe/Madrid"  # la del «Generado el …», como TIME_ZONE de Django

    # ── La cola de encargos (módulo 122): python -m maquetador.cola ──
    # RabbitMQ con TLS (la CA de tls_dir: solo la nuestra, y el nombre comprobado) y SU usuario: solo puede leer
    # maquetador.encargos (y medir su DLQ) y escribir en las respuestas y en sus colas de reintentos
    # (infra/rabbitmq/definitions.json). Sin contraseña, el consumidor no arranca (el servidor gRPC no la necesita)
    rabbitmq_host: str = "localhost"
    rabbitmq_puerto: int = 5671
    rabbitmq_usuario: str = "maquetador"
    rabbitmq_contrasena: SecretStr | None = None
    rabbitmq_vhost: str = "/servicios"
    # Quién puede encargar: el user_id de los encargos, que RabbitMQ comprueba al publicar (el usuario del relay de
    # Django). Uno de otro usuario no se atiende aunque llegue a la cola
    emisores: frozenset[str] = frozenset({"gastos-comandos"})
    # A qué colas se contesta: el reply_to tiene que ser una de estas. Un encargo no decide adónde escribe
    responder_a: frozenset[str] = frozenset({"gastos.informes.respuestas"})
    # A qué URL se sube el PDF: la del encargo tiene que empezar por una de estas (el bucket de Django y su prefijo de
    # informes). Vacío: a ninguna. Sin la lista, una URL de un mensaje haría al maquetador pedir lo que fuera (SSRF)
    entregas: tuple[str, ...] = ()
    # Las esperas entre reintentos de lo que falla fuera (la subida), con las colas de espera de las definiciones:
    # después del último, MaquetacionFallida (reintentable) y el encargo a la DLQ
    reintentos: tuple[str, ...] = ("5s", "30s", "5m")
    # Cuántos encargos sin ack a la vez (prefetch): los que puede maquetar a la vez, uno por proceso del pool. Más
    # sería quitárselos a otra réplica para tenerlos esperando aquí
    prefetch: int | None = None  # None: `procesos`
    # Ejercicio 1: el JWKS de quien firma los encargos (las públicas de gastos-backend). Con él, una firma que llega se
    # comprueba; con exigir_firma, además, un encargo sin firma no se atiende
    firmantes: Path | None = None
    exigir_firma: bool = False
    # Quién firma (el `iss` del JWS): la identidad de servicio de Django (su cliente OAuth del 119), no su usuario de
    # RabbitMQ: la firma vale fuera del broker
    emisores_de_firma: frozenset[str] = frozenset({"gastos-backend"})

    @field_validator("direccion_salud")
    @classmethod
    def _solo_loopback(cls, valor: str) -> str:
        host = valor.rsplit(":", 1)[0].strip("[]")
        if host != "localhost" and not (_es_ip(host) and ipaddress.ip_address(host).is_loopback):
            raise ValueError(f"{valor}: la salud va sin TLS, así que solo en loopback (127.0.0.1:…)")
        return valor


def _es_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


@lru_cache
def ajustes() -> Ajustes:
    return Ajustes()
