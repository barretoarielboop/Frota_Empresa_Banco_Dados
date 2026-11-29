"""Formatos de entrada da API (validação de tipos antes de chegar ao banco)."""
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class CaminhaoIn(BaseModel):
    placa: str = Field(min_length=7, max_length=7)
    renavam: str
    marca: str
    modelo: str
    ano: int
    tipo: Literal["toco", "truck", "bitruck", "cavalo_mecanico"]
    capacidade_tanque_l: float
    carga_max_kg: int
    categoria_cnh_exigida: Literal["C", "D", "E"]
    intervalo_revisao_km: int = 20000
    data_aquisicao: date


class MotoristaIn(BaseModel):
    nome: str = Field(min_length=3, max_length=100)
    cpf: str
    cnh_numero: str
    cnh_categoria: Literal["C", "D", "E"]
    cnh_validade: date
    data_admissao: date


class ViagemIn(BaseModel):
    caminhao_id: int
    motorista_id: int
    saida: datetime
    chegada: Optional[datetime] = None
    km_saida: int = Field(ge=0)
    km_chegada: Optional[int] = Field(default=None, ge=0)
    origem: str
    destino: str
    carga_kg: int = Field(default=0, ge=0)
    descricao_carga: Optional[str] = None


class EncerrarViagemIn(BaseModel):
    chegada: datetime
    km_chegada: int = Field(ge=0)


class AbastecimentoIn(BaseModel):
    caminhao_id: int
    motorista_id: int
    data_hora: datetime
    combustivel: Literal["diesel_s10", "diesel_s500", "arla32"]
    litros: float
    preco_litro: float
    km_odometro: int = Field(ge=0)
    posto: str


class MultaIn(BaseModel):
    auto_infracao: str
    caminhao_id: int
    motorista_id: Optional[int] = None      # vazio = o banco identifica pela viagem
    data_hora_infracao: datetime
    enquadramento: str
    descricao: str
    gravidade: Literal["leve", "media", "grave", "gravissima"]
    fator: int = 1
    data_notificacao: date


class SituacaoMultaIn(BaseModel):
    situacao: Literal["aberta", "indicada", "paga", "recorrida"]


class ManutencaoIn(BaseModel):
    caminhao_id: int
    tipo: Literal["preventiva", "corretiva"]
    data_entrada: date
    data_saida: Optional[date] = None
    km_caminhao: int = Field(ge=0)
    descricao: str
    oficina: str
    custo: float = 0


class EncerrarManutencaoIn(BaseModel):
    data_saida: date
    custo: float = Field(ge=0)


# ------------------------------------------------------------------ edição (PUT)
class CaminhaoUpd(CaminhaoIn):
    status: Literal["ativo", "em_manutencao", "baixado"] = "ativo"


class MotoristaUpd(MotoristaIn):
    ativo: bool = True


class MultaUpd(MultaIn):
    situacao: Literal["aberta", "indicada", "paga", "recorrida"] = "aberta"
