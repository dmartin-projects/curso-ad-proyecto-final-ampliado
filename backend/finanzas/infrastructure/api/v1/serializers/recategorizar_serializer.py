# finanzas/infrastructure/api/v1/serializers/recategorizar_serializer.py (módulos 87 y 88)
from rest_framework import serializers

from core.infrastructure.api.serializers.regla import regla
from finanzas.domain.bo.movimiento import comprobar_en_bloque
from finanzas.infrastructure.database.models.categoria_model import Categoria as CategoriaModel
from hogares.infrastructure.api.base.del_hogar_mixin import DelHogarMixin


class RecategorizarSerializer(DelHogarMixin, serializers.Serializer):
    campos_del_hogar = {"categoria": CategoriaModel}
    ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)
    categoria = serializers.PrimaryKeyRelatedField(queryset=CategoriaModel.objects.none())

    def validate_ids(self, valor: list[int]) -> list[int]:
        return regla(comprobar_en_bloque, valor)  # el tope es del dominio: el use case lo vuelve a exigir
