# core/infrastructure/security/token_backend_con_kid.py — el TokenBackend de simplejwt, con la cabecera `kid` (módulo 85)
from functools import cached_property

import jwt
from rest_framework_simplejwt.backends import TokenBackend

from core.infrastructure.security.claves_jwt import jwk_de


class TokenBackendConKid(TokenBackend):
    """Firma como el de simplejwt y añade `kid` a la cabecera: con varias claves publicadas (al rotar, módulo 90),
    quien verifica sabe con cuál comprobar la firma sin probarlas todas."""

    @cached_property
    def kid(self) -> str:
        return jwk_de(self.verifying_key)["kid"]

    def encode(self, payload: dict) -> str:
        datos = dict(payload)
        if self.audience is not None:
            datos["aud"] = self.audience
        if self.issuer is not None:
            datos["iss"] = self.issuer
        return jwt.encode(
            datos,
            self.prepared_signing_key,
            algorithm=self.algorithm,
            json_encoder=self.json_encoder,
            headers={"kid": self.kid},
        )

    @classmethod
    def instalar(cls) -> None:
        """simplejwt crea su backend en `rest_framework_simplejwt.state` y cada token lo busca ahí al usarse: se
        sustituye por este, con los mismos ajustes. En CoreConfig.ready(), antes de emitir ningún token."""
        from rest_framework_simplejwt import state
        from rest_framework_simplejwt.settings import api_settings as s

        state.token_backend = cls(
            s.ALGORITHM, s.SIGNING_KEY, s.VERIFYING_KEY, s.AUDIENCE, s.ISSUER, s.JWK_URL, s.LEEWAY, s.JSON_ENCODER
        )
