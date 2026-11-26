"""Módulo 124: un Backend for Frontend (BFF) pequeño y ejecutable, fuera del código de Gastos.

    uv run python -m bff.demostrar     # arranca el proveedor y el BFF (HTTPS en localhost) y enseña lo que ve cada uno
    uv run pytest                      # los tests (en memoria, sin red)

bff.py es el BFF; proveedor.py, lo que tiene detrás (un authorization server y una API, de juguete).
"""
