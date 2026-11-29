"""
Etapa 2 — Concorrência: várias conexões disputando o mesmo recurso no mesmo instante.
Usa registros próprios (gravados no frota_teste), em datas sem nenhuma outra viagem.
"""
import random
import threading
import time
from collections import Counter

from app.robo.base import codigo_erro, conexao_teste, cpf_valido, status
from app.robo.integridade import CAM, MAN, MOT, VIA


def _prepara(rng, n):
    c = conexao_teste()
    ids = {"cam": [], "mot": []}
    with c.cursor() as cur:
        for k in range(n + 3):
            cur.execute(CAM, (f"RBC{k // 26 % 10}{chr(65 + k % 26)}{k % 100:02d}", str(rng.randint(10**10, 10**11 - 1)),
                              "Robô", "Concorrência", 2022, "cavalo_mecanico", 700, 48000, "E"))
            ids["cam"].append(cur.lastrowid)
        for k in range(n + 2):
            cur.execute(MOT, (f"Motorista Robô {k + 1:02d}", cpf_valido(rng), str(rng.randint(10**10, 10**11 - 1)), "E", "2030-01-01"))
            ids["mot"].append(cur.lastrowid)
    c.commit()
    c.close()
    return ids


def _disputa(n, montar_args):
    """Dispara n conexões ao mesmo tempo (barreira) e conta resultados."""
    resultados, tempos, barreira = [], [], threading.Barrier(n)

    def tenta(k):
        conn = conexao_teste()
        try:
            barreira.wait()
            t0 = time.perf_counter()
            with conn.cursor() as cur:
                cur.execute(VIA, montar_args(k))
            conn.commit()
            resultados.append("ok")
        except Exception as e:      # noqa: BLE001
            conn.rollback()
            resultados.append(codigo_erro(e))
        finally:
            tempos.append((time.perf_counter() - t0) * 1000 if "t0" in locals() else 0)
            conn.close()

    ts = [threading.Thread(target=tenta, args=(k,)) for k in range(n)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    cont = Counter(resultados)
    return {"tentativas": n, "sucessos": cont.get("ok", 0), "recusas_pela_regra": cont.get(1644, 0),
            "erros_inesperados": sum(v for k, v in cont.items() if k not in ("ok", 1644)),
            "codigos": {str(k): v for k, v in cont.items()}, "tempo_max_ms": round(max(tempos), 1)}


def _sequencial_segurando(primeiro, segundo, segurar_s=1.0):
    """A grava e segura a transação aberta; B tenta no meio. Mede quanto B esperou e o resultado."""
    a, b = conexao_teste(), conexao_teste()
    res = {}
    with a.cursor() as cur:
        cur.execute(*primeiro)

    def sessao_b():
        t0 = time.perf_counter()
        try:
            with b.cursor() as cur:
                cur.execute(*segundo)
            b.commit()
            res["b"] = "ok"
        except Exception as e:      # noqa: BLE001
            b.rollback()
            res["b"] = codigo_erro(e)
            res["msg"] = str(e.args[1]) if len(getattr(e, "args", ())) > 1 else str(e)
        res["espera_ms"] = round((time.perf_counter() - t0) * 1000, 1)

    th = threading.Thread(target=sessao_b)
    th.start()
    time.sleep(segurar_s)
    res["b_bloqueada"] = th.is_alive()
    a.commit()
    th.join()
    a.close()
    b.close()
    return res


def executar(intensidade: str, rng: random.Random) -> dict:
    n = {"leve": 10, "medio": 25, "pesado": 50}[intensidade]
    ids = _prepara(rng, n)
    cam, mot = ids["cam"], ids["mot"]
    det = []

    r = _disputa(n, lambda k: (cam[0], mot[k], "2027-01-05 08:00", "2027-01-05 12:00", 0, 300, 30000))
    r.update(cenario=f"Reserva simultânea: {n} usuários, mesmo caminhão, mesmo horário",
             esperado="exatamente 1 sucesso, demais recusados pela regra")
    r["passou"] = r["sucessos"] == 1 and r["erros_inesperados"] == 0
    det.append(r)

    r = _disputa(n, lambda k: (cam[k + 1], mot[n], "2027-01-06 08:00", "2027-01-06 12:00", 0, 300, 30000))
    r.update(cenario=f"Motorista disputado: {n} caminhões querem o mesmo motorista",
             esperado="exatamente 1 sucesso, demais recusados pela regra")
    r["passou"] = r["sucessos"] == 1 and r["erros_inesperados"] == 0
    det.append(r)

    x = _sequencial_segurando(
        (VIA, (cam[n + 1], mot[n + 1], "2027-01-07 14:00", "2027-01-07 15:00", 2000, 2050, 0)),
        (VIA, (cam[n + 1], mot[0], "2027-01-07 15:30", "2027-01-07 16:30", 1500, 1560, 0)))
    det.append({"cenario": "Corrida de odômetro: A grava 2.050 km sem confirmar; B grava a viagem seguinte com 1.500 km",
                "esperado": "B espera A confirmar e é recusada (odômetro regressivo)", **x,
                "passou": x["b_bloqueada"] and x["b"] == 1644})

    x = _sequencial_segurando(
        (MAN, (cam[n + 2], "corretiva", "2027-01-08", None)),
        (VIA, (cam[n + 2], mot[1], "2027-01-08 10:00", "2027-01-08 12:00", 0, 100, 0)))
    det.append({"cenario": "Caminhão entra na oficina enquanto outra pessoa agenda uma viagem para ele",
                "esperado": "o agendamento espera e é recusado (caminhão indisponível)", **x,
                "passou": x["b_bloqueada"] and x["b"] == 1644})

    ok = sum(d["passou"] for d in det)
    nota = round(100 * ok / len(det))
    return {"nome": "Concorrência", "nota": nota, "status": status(nota),
            "resumo": {"cenarios": len(det), "aprovados": ok, "usuarios_simultaneos": n}, "detalhes": det}
