"""O script de atualização instala as regras novas sem perder dados."""
from app.db import conectar
from scripts.atualizar_banco import atualizar
from scripts.criar_banco import recriar

BANCO = "frota_pytest_atualizar"


def _gatilhos_e_contagens():
    c = conectar(BANCO)
    with c.cursor() as cur:
        cur.execute("SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=%s", (BANCO,))
        gat = {r["TRIGGER_NAME"] for r in cur.fetchall()}
        cur.execute("SELECT (SELECT COUNT(*) FROM viagem) v, (SELECT COUNT(*) FROM multa) m, (SELECT COUNT(*) FROM caminhao) c")
        cont = cur.fetchone()
    c.close()
    return gat, cont


def test_atualiza_banco_existente_sem_perder_dados():
    recriar(BANCO, com_dados=True, escala=0.05, verbose=False, salvar_gabarito=False)
    c = conectar(BANCO, autocommit=True)
    with c.cursor() as cur:   # simula banco antigo: sem os gatilhos de edição/exclusão
        for t in ("trg_viagem_bd", "trg_caminhao_bu", "trg_multa_bu", "trg_manut_ad"):
            cur.execute(f"DROP TRIGGER {t}")
    c.close()
    gat_antes, cont_antes = _gatilhos_e_contagens()
    assert "trg_viagem_bd" not in gat_antes
    res = atualizar(BANCO)
    gat_depois, cont_depois = _gatilhos_e_contagens()
    assert {"trg_viagem_bd", "trg_caminhao_bu", "trg_multa_bu", "trg_manut_ad"} <= gat_depois
    assert cont_antes == cont_depois and res["gatilhos"] == len(gat_depois)
    assert atualizar(BANCO)["gatilhos"] == len(gat_depois)          # pode rodar de novo sem erro
    c = conectar(None, autocommit=True)
    with c.cursor() as cur:
        cur.execute(f"DROP DATABASE {BANCO}")
    c.close()
