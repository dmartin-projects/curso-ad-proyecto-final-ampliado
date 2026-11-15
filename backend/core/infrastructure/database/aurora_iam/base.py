# core/infrastructure/database/aurora_iam/base.py — el backend de PostgreSQL, con IAM en vez de contraseña (módulo 86)
from django.db.backends.postgresql import base

from core.infrastructure.database.aurora_iam.conexion_con_token_iam import ConexionConTokenIam
from core.infrastructure.database.aurora_iam.token import token_de_iam


class DatabaseWrapper(base.DatabaseWrapper):
    """ENGINE = "core.infrastructure.database.aurora_iam". Dos caminos para abrir una conexión, y los dos con token:

    - Sin pool (workers de Celery, migrate, manage.py): Django llama a get_connection_params en CADA conexión nueva.
    - Con pool (la web): get_connection_params se llama una vez, al crear el pool; las conexiones las abre luego
      psycopg_pool, con ConexionConTokenIam."""

    def get_connection_params(self):
        params = super().get_connection_params()
        params["password"] = token_de_iam(params["host"], params.get("port", 5432), params["user"])
        return params

    @property
    def pool(self):
        opciones = self.settings_dict["OPTIONS"]
        if opciones.get("pool") is True:
            opciones["pool"] = {}
        if isinstance(opciones.get("pool"), dict):
            opciones["pool"].setdefault("connection_class", ConexionConTokenIam)
        return super().pool
