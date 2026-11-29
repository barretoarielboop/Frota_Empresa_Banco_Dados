"""Tradução dos erros do MySQL em mensagens que o gestor da frota entende."""
import re

import pymysql

RESTRICOES = {
    "ck_caminhao_placa": "Placa inválida: use o padrão antigo (ABC1234) ou Mercosul (ABC1D23), em maiúsculas",
    "ck_caminhao_renavam": "RENAVAM deve ter 11 dígitos",
    "ck_caminhao_ano": "Ano de fabricação fora do intervalo aceito (1990–2100)",
    "ck_caminhao_tanque": "Capacidade do tanque deve estar entre 0 e 1.500 L",
    "ck_caminhao_carga": "Carga máxima deve estar entre 1.000 e 74.000 kg",
    "ck_caminhao_revisao": "Intervalo de revisão deve estar entre 1.000 e 100.000 km",
    "ck_motorista_cpf": "CPF deve ter 11 dígitos",
    "ck_motorista_cnh": "Número da CNH deve ter 11 dígitos",
    "ck_viagem_tempo": "A chegada precisa ser depois da saída",
    "ck_viagem_km": "O km de chegada não pode ser menor que o km de saída",
    "ck_viagem_fechamento": "Para encerrar a viagem informe a chegada e o km de chegada juntos",
    "ck_abast_litros": "A quantidade de litros deve ser maior que zero",
    "ck_abast_preco": "Preço por litro fora do intervalo aceito",
    "ck_multa_fator": "Fator multiplicador só é permitido em infração gravíssima (1, 2, 3, 5, 10, 20 ou 60)",
    "ck_multa_notif": "A notificação não pode ser anterior à data da infração",
    "ck_multa_indicada": "Só é possível marcar como indicada uma multa com condutor definido",
    "ck_manut_datas": "A saída da oficina não pode ser antes da entrada",
    "ck_manut_custo": "O custo não pode ser negativo",
}
DUPLICADOS = {"uq_caminhao_placa": "placa", "uq_caminhao_renavam": "RENAVAM", "uq_motorista_cpf": "CPF",
              "uq_motorista_cnh": "número de CNH", "uq_multa_auto": "auto de infração"}


def traduz(e: pymysql.MySQLError) -> str:
    codigo, msg = (e.args + ("",))[:2]
    msg = str(msg)
    if codigo == 1644:                                 # SIGNAL dos gatilhos: já vem em português
        return msg
    if codigo == 3819:
        m = re.search(r"'(\w+)'", msg)
        return RESTRICOES.get(m.group(1) if m else "", f"Valor fora das regras do banco ({msg})")
    if codigo == 1062:
        m = re.search(r"for key '[\w.]*?(uq_\w+)'", msg)
        campo = DUPLICADOS.get(m.group(1) if m else "", "registro")
        return f"Já existe um cadastro com esse {campo}"
    if codigo == 1452:
        return "Referência inexistente: confira o caminhão ou o motorista escolhido"
    if codigo == 1451:
        return "Não é possível excluir: há viagens, abastecimentos ou multas ligados a este registro"
    if codigo == 1048:
        m = re.search(r"Column '(\w+)'", msg)
        return f"Campo obrigatório não preenchido: {m.group(1) if m else ''}".strip()
    if codigo in (1265, 1366, 1292):
        m = re.search(r"column '(\w+)'", msg)
        return f"Valor inválido no campo {m.group(1) if m else ''}".strip()
    return f"Erro do banco de dados ({codigo}): {msg}"
