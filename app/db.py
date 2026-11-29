"""Conexão com o MySQL e execução de scripts SQL (com suporte a DELIMITER)."""
import os
import re
from pathlib import Path

import pymysql
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

BANCO_PRINCIPAL = os.getenv("MYSQL_DB", "frota")
BANCO_TESTE = "frota_teste"   # usado SOMENTE pelo robô de testes


def conectar(database: str | None = BANCO_PRINCIPAL, autocommit: bool = False) -> pymysql.connections.Connection:
    """Abre uma conexão. database=None conecta sem selecionar banco."""
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=database,
        charset="utf8mb4",
        autocommit=autocommit,
        cursorclass=pymysql.cursors.DictCursor,
        init_command="SET time_zone = '-03:00'",
    )


def dividir_script(texto: str) -> list[str]:
    """Divide um script SQL em comandos, respeitando 'DELIMITER $$' (como o MySQL Workbench)."""
    comandos, atual, delim = [], [], ";"
    for linha in texto.splitlines():
        m = re.match(r"^\s*DELIMITER\s+(\S+)\s*$", linha, re.IGNORECASE)
        if m:
            delim = m.group(1)
            continue
        if not atual and (not linha.strip() or linha.strip().startswith("--")):
            continue
        atual.append(linha)
        if linha.rstrip().endswith(delim):
            cmd = "\n".join(atual).rstrip()
            cmd = cmd[: -len(delim)].strip()
            if cmd:
                comandos.append(cmd)
            atual = []
    resto = "\n".join(atual).strip()
    if resto:
        comandos.append(resto)
    return comandos


def executar_script(conn, caminho: Path) -> int:
    """Executa todos os comandos de um arquivo .sql. Retorna quantos comandos rodaram."""
    cmds = dividir_script(Path(caminho).read_text(encoding="utf-8"))
    with conn.cursor() as cur:
        for c in cmds:
            cur.execute(c)
    conn.commit()
    return len(cmds)
