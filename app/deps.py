"""Dependência de conexão por requisição (substituída nos testes)."""
from app.db import BANCO_PRINCIPAL, conectar


def get_conn():
    conn = conectar(BANCO_PRINCIPAL)
    try:
        yield conn
    finally:
        conn.close()
