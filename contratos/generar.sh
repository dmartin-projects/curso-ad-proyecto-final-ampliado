#!/bin/sh
# contratos/generar.sh — el código de gRPC y de los mensajes de cada lado, generado desde el .proto (módulos 118 y
# 122). Desde la raíz:
#   sh contratos/generar.sh                # los dos
#   sh contratos/generar.sh maquetador     # solo uno (el CI de cada servicio comprueba el suyo con git diff)
#
# Con el grpcio-tools de CADA proyecto (su grupo dev): el código generado comprueba al importarse que el grpcio y el
# protobuf instalados no son más viejos que los que lo generaron. Va solo en infrastructure/: el dominio y la
# aplicación no saben que existe gRPC (import-linter). `-I<paquete>=../contratos` coloca el .proto «dentro» del
# paquete de destino, así el import que escribe protoc (from <paquete>.gastos.maquetador.v1 import …) funciona sin
# retocar los archivos generados.
set -eu
cd "$(dirname "$0")/.."

generar() { # $1: el proyecto (la carpeta de su pyproject.toml); $2: el paquete donde va el código generado
    rm -rf "${1:?}/${2:?}" # :? por si acaso: con los dos vacíos, sería rm -rf /
    mkdir -p "$1/$2"
    (cd "$1" && uv run --frozen python -m grpc_tools.protoc -I"$2=../contratos" \
        --python_out=. --pyi_out=. --grpc_python_out=. ../contratos/gastos/maquetador/v1/maquetador.proto)
    find "$1/$2" -type d -exec sh -c 'printf "# Generado por contratos/generar.sh: no lo edites\n" > "$0/__init__.py"' {} \;
}

[ $# -gt 0 ] || set -- maquetador backend
for lado in "$@"; do
    case "$lado" in
        maquetador) generar maquetador maquetador/infrastructure/grpc/generado ;;
        backend) generar backend informes/infrastructure/grpc/generado ;;
        *) echo "¿$lado? maquetador o backend" >&2; exit 2 ;;
    esac
done
