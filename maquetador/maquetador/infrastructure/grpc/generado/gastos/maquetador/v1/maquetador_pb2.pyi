import datetime

from google.protobuf import timestamp_pb2 as _timestamp_pb2
from google.protobuf.internal import containers as _containers
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class MaquetarInformeRequest(_message.Message):
    __slots__ = ("datos", "idioma", "zona_horaria")
    DATOS_FIELD_NUMBER: _ClassVar[int]
    IDIOMA_FIELD_NUMBER: _ClassVar[int]
    ZONA_HORARIA_FIELD_NUMBER: _ClassVar[int]
    datos: DatosDelInforme
    idioma: str
    zona_horaria: str
    def __init__(self, datos: _Optional[_Union[DatosDelInforme, _Mapping]] = ..., idioma: _Optional[str] = ..., zona_horaria: _Optional[str] = ...) -> None: ...

class MaquetarInformeResponse(_message.Message):
    __slots__ = ("trozo",)
    TROZO_FIELD_NUMBER: _ClassVar[int]
    trozo: bytes
    def __init__(self, trozo: _Optional[bytes] = ...) -> None: ...

class DatosDelInforme(_message.Message):
    __slots__ = ("hogar", "resumen", "movimientos", "estadisticas", "estadisticas_no_disponibles")
    HOGAR_FIELD_NUMBER: _ClassVar[int]
    RESUMEN_FIELD_NUMBER: _ClassVar[int]
    MOVIMIENTOS_FIELD_NUMBER: _ClassVar[int]
    ESTADISTICAS_FIELD_NUMBER: _ClassVar[int]
    ESTADISTICAS_NO_DISPONIBLES_FIELD_NUMBER: _ClassVar[int]
    hogar: str
    resumen: ResumenDelInforme
    movimientos: _containers.RepeatedCompositeFieldContainer[MovimientoDelInforme]
    estadisticas: EstadisticasDelInforme
    estadisticas_no_disponibles: bool
    def __init__(self, hogar: _Optional[str] = ..., resumen: _Optional[_Union[ResumenDelInforme, _Mapping]] = ..., movimientos: _Optional[_Iterable[_Union[MovimientoDelInforme, _Mapping]]] = ..., estadisticas: _Optional[_Union[EstadisticasDelInforme, _Mapping]] = ..., estadisticas_no_disponibles: _Optional[bool] = ...) -> None: ...

class EstadisticasDelInforme(_message.Message):
    __slots__ = ("tendencia", "dia_de_mas_gasto")
    TENDENCIA_FIELD_NUMBER: _ClassVar[int]
    DIA_DE_MAS_GASTO_FIELD_NUMBER: _ClassVar[int]
    tendencia: _containers.RepeatedCompositeFieldContainer[MesDeTendencia]
    dia_de_mas_gasto: DiaDeMasGasto
    def __init__(self, tendencia: _Optional[_Iterable[_Union[MesDeTendencia, _Mapping]]] = ..., dia_de_mas_gasto: _Optional[_Union[DiaDeMasGasto, _Mapping]] = ...) -> None: ...

class MesDeTendencia(_message.Message):
    __slots__ = ("mes", "gastos", "ingresos", "ahorro")
    MES_FIELD_NUMBER: _ClassVar[int]
    GASTOS_FIELD_NUMBER: _ClassVar[int]
    INGRESOS_FIELD_NUMBER: _ClassVar[int]
    AHORRO_FIELD_NUMBER: _ClassVar[int]
    mes: Fecha
    gastos: Decimal
    ingresos: Decimal
    ahorro: Decimal
    def __init__(self, mes: _Optional[_Union[Fecha, _Mapping]] = ..., gastos: _Optional[_Union[Decimal, _Mapping]] = ..., ingresos: _Optional[_Union[Decimal, _Mapping]] = ..., ahorro: _Optional[_Union[Decimal, _Mapping]] = ...) -> None: ...

class DiaDeMasGasto(_message.Message):
    __slots__ = ("dia", "gasto_medio")
    DIA_FIELD_NUMBER: _ClassVar[int]
    GASTO_MEDIO_FIELD_NUMBER: _ClassVar[int]
    dia: int
    gasto_medio: Decimal
    def __init__(self, dia: _Optional[int] = ..., gasto_medio: _Optional[_Union[Decimal, _Mapping]] = ...) -> None: ...

class ResumenDelInforme(_message.Message):
    __slots__ = ("mes", "gastos", "ingresos", "balance", "variacion", "por_categoria", "presupuestos")
    MES_FIELD_NUMBER: _ClassVar[int]
    GASTOS_FIELD_NUMBER: _ClassVar[int]
    INGRESOS_FIELD_NUMBER: _ClassVar[int]
    BALANCE_FIELD_NUMBER: _ClassVar[int]
    VARIACION_FIELD_NUMBER: _ClassVar[int]
    POR_CATEGORIA_FIELD_NUMBER: _ClassVar[int]
    PRESUPUESTOS_FIELD_NUMBER: _ClassVar[int]
    mes: Fecha
    gastos: Decimal
    ingresos: Decimal
    balance: Decimal
    variacion: Decimal
    por_categoria: _containers.RepeatedCompositeFieldContainer[CategoriaDelInforme]
    presupuestos: _containers.RepeatedCompositeFieldContainer[PresupuestoDelInforme]
    def __init__(self, mes: _Optional[_Union[Fecha, _Mapping]] = ..., gastos: _Optional[_Union[Decimal, _Mapping]] = ..., ingresos: _Optional[_Union[Decimal, _Mapping]] = ..., balance: _Optional[_Union[Decimal, _Mapping]] = ..., variacion: _Optional[_Union[Decimal, _Mapping]] = ..., por_categoria: _Optional[_Iterable[_Union[CategoriaDelInforme, _Mapping]]] = ..., presupuestos: _Optional[_Iterable[_Union[PresupuestoDelInforme, _Mapping]]] = ...) -> None: ...

class CategoriaDelInforme(_message.Message):
    __slots__ = ("nombre", "color", "total", "porcentaje")
    NOMBRE_FIELD_NUMBER: _ClassVar[int]
    COLOR_FIELD_NUMBER: _ClassVar[int]
    TOTAL_FIELD_NUMBER: _ClassVar[int]
    PORCENTAJE_FIELD_NUMBER: _ClassVar[int]
    nombre: str
    color: str
    total: Decimal
    porcentaje: Decimal
    def __init__(self, nombre: _Optional[str] = ..., color: _Optional[str] = ..., total: _Optional[_Union[Decimal, _Mapping]] = ..., porcentaje: _Optional[_Union[Decimal, _Mapping]] = ...) -> None: ...

class PresupuestoDelInforme(_message.Message):
    __slots__ = ("categoria", "importe", "gastado", "porcentaje")
    CATEGORIA_FIELD_NUMBER: _ClassVar[int]
    IMPORTE_FIELD_NUMBER: _ClassVar[int]
    GASTADO_FIELD_NUMBER: _ClassVar[int]
    PORCENTAJE_FIELD_NUMBER: _ClassVar[int]
    categoria: str
    importe: Decimal
    gastado: Decimal
    porcentaje: int
    def __init__(self, categoria: _Optional[str] = ..., importe: _Optional[_Union[Decimal, _Mapping]] = ..., gastado: _Optional[_Union[Decimal, _Mapping]] = ..., porcentaje: _Optional[int] = ...) -> None: ...

class MovimientoDelInforme(_message.Message):
    __slots__ = ("fecha", "concepto", "cuenta", "importe", "categoria")
    FECHA_FIELD_NUMBER: _ClassVar[int]
    CONCEPTO_FIELD_NUMBER: _ClassVar[int]
    CUENTA_FIELD_NUMBER: _ClassVar[int]
    IMPORTE_FIELD_NUMBER: _ClassVar[int]
    CATEGORIA_FIELD_NUMBER: _ClassVar[int]
    fecha: Fecha
    concepto: str
    cuenta: str
    importe: Decimal
    categoria: str
    def __init__(self, fecha: _Optional[_Union[Fecha, _Mapping]] = ..., concepto: _Optional[str] = ..., cuenta: _Optional[str] = ..., importe: _Optional[_Union[Decimal, _Mapping]] = ..., categoria: _Optional[str] = ...) -> None: ...

class Decimal(_message.Message):
    __slots__ = ("valor",)
    VALOR_FIELD_NUMBER: _ClassVar[int]
    valor: str
    def __init__(self, valor: _Optional[str] = ...) -> None: ...

class Fecha(_message.Message):
    __slots__ = ("anio", "mes", "dia")
    ANIO_FIELD_NUMBER: _ClassVar[int]
    MES_FIELD_NUMBER: _ClassVar[int]
    DIA_FIELD_NUMBER: _ClassVar[int]
    anio: int
    mes: int
    dia: int
    def __init__(self, anio: _Optional[int] = ..., mes: _Optional[int] = ..., dia: _Optional[int] = ...) -> None: ...

class MaquetarInformeEncargo(_message.Message):
    __slots__ = ("trabajo_id", "peticion", "generado_en", "entrega", "atender_antes_de")
    TRABAJO_ID_FIELD_NUMBER: _ClassVar[int]
    PETICION_FIELD_NUMBER: _ClassVar[int]
    GENERADO_EN_FIELD_NUMBER: _ClassVar[int]
    ENTREGA_FIELD_NUMBER: _ClassVar[int]
    ATENDER_ANTES_DE_FIELD_NUMBER: _ClassVar[int]
    trabajo_id: str
    peticion: MaquetarInformeRequest
    generado_en: _timestamp_pb2.Timestamp
    entrega: Entrega
    atender_antes_de: _timestamp_pb2.Timestamp
    def __init__(self, trabajo_id: _Optional[str] = ..., peticion: _Optional[_Union[MaquetarInformeRequest, _Mapping]] = ..., generado_en: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., entrega: _Optional[_Union[Entrega, _Mapping]] = ..., atender_antes_de: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class Entrega(_message.Message):
    __slots__ = ("url", "clave")
    URL_FIELD_NUMBER: _ClassVar[int]
    CLAVE_FIELD_NUMBER: _ClassVar[int]
    url: str
    clave: str
    def __init__(self, url: _Optional[str] = ..., clave: _Optional[str] = ...) -> None: ...

class InformeMaquetado(_message.Message):
    __slots__ = ("trabajo_id", "clave", "tamano", "sha256")
    TRABAJO_ID_FIELD_NUMBER: _ClassVar[int]
    CLAVE_FIELD_NUMBER: _ClassVar[int]
    TAMANO_FIELD_NUMBER: _ClassVar[int]
    SHA256_FIELD_NUMBER: _ClassVar[int]
    trabajo_id: str
    clave: str
    tamano: int
    sha256: str
    def __init__(self, trabajo_id: _Optional[str] = ..., clave: _Optional[str] = ..., tamano: _Optional[int] = ..., sha256: _Optional[str] = ...) -> None: ...

class MaquetacionFallida(_message.Message):
    __slots__ = ("trabajo_id", "motivo", "reintentable")
    TRABAJO_ID_FIELD_NUMBER: _ClassVar[int]
    MOTIVO_FIELD_NUMBER: _ClassVar[int]
    REINTENTABLE_FIELD_NUMBER: _ClassVar[int]
    trabajo_id: str
    motivo: str
    reintentable: bool
    def __init__(self, trabajo_id: _Optional[str] = ..., motivo: _Optional[str] = ..., reintentable: _Optional[bool] = ...) -> None: ...
