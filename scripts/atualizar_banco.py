"""
Atualiza as regras (gatilhos, procedimentos, funções, visões e índices) de um banco que
JÁ EXISTE, sem apagar os dados. Use depois de baixar uma versão nova do projeto.

Uso:
    py scripts/atualizar_banco.py              # atualiza o banco 'frota'
    py scripts/atualizar_banco.py --banco outro_nome
(No Linux/Mac, troque "py" por "python3".)
"""
import argparse
import sys
from pathlib import Path

import pymysql

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.db import BANCO_PRINCIPAL, conectar, dividir_script  # noqa: E402


def atualizar(nome: str) -> dict:
    conn = conectar(nome, autocommit=True)
    with conn.cursor() as cur:
        # 1. remove as regras antigas (os dados ficam intactos)
        cur.execute("SELECT TRIGGER_NAME n FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=%s", (nome,))
        for r in cur.fetchall():
            cur.execute(f"DROP TRIGGER `{r['n']}`")
        cur.execute("SELECT ROUTINE_NAME n, ROUTINE_TYPE t FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA=%s", (nome,))
        for r in cur.fetchall():
            cur.execute(f"DROP {r['t']} `{r['n']}`")
        cur.execute("SELECT TABLE_NAME n FROM information_schema.VIEWS WHERE TABLE_SCHEMA=%s", (nome,))
        for r in cur.fetchall():
            cur.execute(f"DROP VIEW `{r['n']}`")
        # 2. recria regras e visões; índices que já existem são mantidos
        for arq in ("02_gatilhos.sql", "03_views_indices.sql"):
            for cmd in dividir_script((RAIZ / "sql" / arq).read_text(encoding="utf-8")):
                try:
                    cur.execute(cmd)
                except pymysql.MySQLError as e:
                    if e.args[0] != 1061:        # 1061 = índice já existe
                        raise
        # índice antigo substituído pelo de cobertura em versões novas
        cur.execute("SELECT COUNT(*) n FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=%s "
                    "AND TABLE_NAME='abastecimento' AND INDEX_NAME='idx_abast_cam_data'", (nome,))
        if cur.fetchone()["n"]:
            cur.execute("DROP INDEX idx_abast_cam_data ON abastecimento")
        cur.execute("SELECT COUNT(*) n FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=%s", (nome,))
        n = cur.fetchone()["n"]
    conn.close()
    return {"banco": nome, "gatilhos": n, "mensagem": "Regras atualizadas; nenhum dado foi apagado"}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--banco", default=BANCO_PRINCIPAL)
    print(atualizar(ap.parse_args().banco))
