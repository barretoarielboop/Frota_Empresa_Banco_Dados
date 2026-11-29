"""
Cria (ou recria) o banco da frota no MySQL.

Uso:
    py scripts/criar_banco.py              # cria o banco 'frota' com dados de exemplo
    py scripts/criar_banco.py --sem-dados  # só a estrutura
    py scripts/criar_banco.py --banco outro_nome
(No Linux/Mac, troque "py" por "python3".)

ATENÇÃO: apaga o banco indicado se ele já existir.
"""
import argparse
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.db import BANCO_PRINCIPAL, conectar, executar_script  # noqa: E402

SCRIPTS = ["01_schema.sql", "02_gatilhos.sql", "03_views_indices.sql"]


def recriar(nome: str, com_dados: bool = True, semente: int = 28, escala: float = 1.0, verbose: bool = True,
            salvar_gabarito: bool = True) -> dict:
    """Apaga e recria o banco `nome`; opcionalmente carrega os dados sintéticos. Retorna estatísticas."""
    if not nome.replace("_", "").isalnum():
        raise ValueError("nome de banco inválido")
    t0 = time.time()
    raiz = conectar(None, autocommit=True)
    with raiz.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS `{nome}`")
        cur.execute(f"CREATE DATABASE `{nome}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
    raiz.close()
    conn = conectar(nome)
    n = sum(executar_script(conn, RAIZ / "sql" / s) for s in SCRIPTS)
    est = {"banco": nome, "comandos_sql": n}
    if com_dados:
        from dados.gerar_dados import carregar, gerar
        dados = gerar(semente=semente, escala=escala)
        est.update(carregar(conn, dados, verbose=verbose, salvar_gabarito=salvar_gabarito))
    conn.close()
    est["segundos"] = round(time.time() - t0, 1)
    return est


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--banco", default=BANCO_PRINCIPAL)
    ap.add_argument("--sem-dados", action="store_true")
    a = ap.parse_args()
    print(recriar(a.banco, com_dados=not a.sem_dados))
