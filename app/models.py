"""Modelos Pydantic para entrada e saída da API MedLicita."""
from typing import Any, Optional
from pydantic import BaseModel, Field


class PipelineCreateRequest(BaseModel):
    opportunity_id: str
    numero_controle_pncp: Optional[str] = ""
    orgao_nome: str
    uf: Optional[str] = ""
    municipio: Optional[str] = ""
    modalidade: Optional[str] = ""
    objeto: str
    valor_estimado: Optional[float] = 0.0
    data_encerramento: Optional[str] = ""
    url_pncp: Optional[str] = ""
    fonte: Optional[str] = "PNCP"
    stage: str = "prospeccao"
    priority: str = "media"
    notes: str = ""
    tags: list[str] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class PipelineUpdateRequest(BaseModel):
    stage: Optional[str] = None
    priority: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[list[str]] = None


class MonitorCreateRequest(BaseModel):
    nome: str
    query_text: Optional[str] = ""
    codigo_classe: Optional[int] = None
    codigo_pdm: Optional[int] = None
    uf: Optional[str] = ""
    modalidade: Optional[str] = ""
    status_filtro: Optional[str] = "recebendo_proposta"
    fonte: Optional[str] = "todas"
    tipo_objeto: Optional[str] = "todos"
