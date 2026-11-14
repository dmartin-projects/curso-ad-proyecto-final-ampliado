# asistente/infrastructure/api/v1/serializers/documento_serializer.py (módulo 100b)
import codecs
import io
import re
import zipfile

from rest_framework import serializers

from asistente.domain.bo.documento_del_hogar import MAX_BYTES, MAX_NOMBRE
from asistente.domain.enums.tipo_de_documento import TipoDeDocumento
from asistente.domain.enums.visibilidad_de_documento import VisibilidadDeDocumento

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TIPOS = [t.value for t in TipoDeDocumento]  # con nombre propio en el esquema (ENUM_NAME_OVERRIDES)
VISIBILIDADES = [v.value for v in VisibilidadDeDocumento]
ETIQUETAS_HTML = re.compile(r"<(!doctype\s+html|html|head|body|div|p|span|table|script|style|iframe)\b", re.IGNORECASE)


def detectar_tipo(contenido: bytes) -> str | None:
    """Por el contenido ("magic bytes", como los tickets del módulo 74), no por la extensión ni el Content-Type."""
    if contenido.startswith(b"%PDF-"):
        return "application/pdf"
    if contenido.startswith(b"PK\x03\x04"):  # un ZIP: es un .docx si lleva word/document.xml
        try:
            with zipfile.ZipFile(io.BytesIO(contenido)) as z:
                return DOCX if "word/document.xml" in z.namelist() else None
        except zipfile.BadZipFile:
            return None
    try:
        # Los primeros 4 KB, con un decodificador incremental: si el byte 4096 cae en mitad de una "ñ", el carácter a
        # medias se queda esperando y no es un error (con .decode() lo sería: un texto bueno rechazado)
        texto = codecs.getincrementaldecoder("utf-8")().decode(contenido[:4096])
    except UnicodeDecodeError:
        return None
    if "\x00" in texto:
        return None
    # HTML si hay etiquetas de HTML en cualquier sitio del principio, no solo si empieza por <html: con un BOM, un
    # comentario delante o un fragmento (<div>…) también lo es, y como texto se indexarían sus <script> y lo oculto
    return "text/html" if ETIQUETAS_HTML.search(texto) else "text/plain"


class DocumentoSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    nombre = serializers.CharField(read_only=True)
    tipo = serializers.ChoiceField(choices=TIPOS, read_only=True)
    formato = serializers.CharField(read_only=True)
    visibilidad = serializers.ChoiceField(choices=VISIBILIDADES, read_only=True)
    estado = serializers.CharField(read_only=True)
    motivo = serializers.CharField(read_only=True)
    paginas = serializers.IntegerField(read_only=True)
    tamano = serializers.IntegerField(read_only=True)
    subido_por_id = serializers.IntegerField(read_only=True, allow_null=True)
    subido_por = serializers.CharField(read_only=True)
    creado = serializers.DateTimeField(read_only=True)


class SubirDocumentoSerializer(serializers.Serializer):
    archivo = serializers.FileField()
    nombre = serializers.CharField(max_length=MAX_NOMBRE, required=False)  # si no, el del archivo
    tipo = serializers.ChoiceField(choices=TIPOS, default=TipoDeDocumento.OTRO.value)
    visibilidad = serializers.ChoiceField(choices=VISIBILIDADES, default=VisibilidadDeDocumento.HOGAR.value)

    def validate_archivo(self, archivo):
        if archivo.size > MAX_BYTES:
            raise serializers.ValidationError(f"El archivo no puede superar los {MAX_BYTES // 2**20} MB.")
        contenido = archivo.read()
        tipo = detectar_tipo(contenido)
        if tipo is None:
            raise serializers.ValidationError("Sube un PDF, un Word (.docx), una página HTML o un texto.")
        self.context["contenido"], self.context["tipo_mime"] = contenido, tipo
        return archivo


class CambiarDocumentoSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=MAX_NOMBRE, required=False)
    tipo = serializers.ChoiceField(choices=TIPOS, required=False)
    visibilidad = serializers.ChoiceField(choices=VISIBILIDADES, required=False)


class UrlDocumentoSerializer(serializers.Serializer):
    url = serializers.CharField(read_only=True)
