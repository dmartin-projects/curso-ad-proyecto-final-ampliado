# maquetador/grpc.py — el punto de entrada del servidor gRPC: `python -m maquetador.grpc` (CMD del Dockerfile, 118)
#
# El código está en infrastructure/grpc. El `if __name__` no es un adorno: los procesos del pool de PDF se crean con
# "spawn" y vuelven a importar este módulo, y sin él cada uno arrancaría otro servidor.
from maquetador.infrastructure.grpc.servidor import main

if __name__ == "__main__":
    main()
