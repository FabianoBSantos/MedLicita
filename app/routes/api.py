"""Endpoints REST da API MedLicita (Prospecção, CATMAT, Preços, Pipeline e Exportação)."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.config import (
    MODALIDADES_PNCP,
    PIPELINE_STAGES,
    PRICE_BENCHMARK_PRESETS,
    SERVICE_PRICE_BENCHMARK_PRESETS,
    UFS_BRASIL,
)
from app.database import (
    create_monitor,
    delete_monitor,
    delete_pipeline_item,
    get_db_status,
    list_monitors,
    list_pipeline,
    update_monitor_run,
    update_pipeline_item,
    upsert_pipeline_item,
)
from app.models import (
    MonitorCreateRequest,
    PipelineCreateRequest,
    PipelineUpdateRequest,
)
from app.services.prospector import ProspectorService

router = APIRouter(prefix="/api", tags=["MedLicita API"])
prospector = ProspectorService()


@router.get("/health")
async def health(check_external: bool = Query(False)):
    base = {
        "status": "ok",
        "service": "MedLicita API",
        "version": "1.0.0",
        "database": get_db_status(),
        "timestamp": datetime.now().isoformat(),
    }
    if check_external:
        base["external_apis"] = await prospector.check_apis_health()
    return base


@router.get("/metadata")
async def get_metadata():
    return {
        "ufs": UFS_BRASIL,
        "modalidades": [{"id": k, "nome": v} for k, v in MODALIDADES_PNCP.items()],
        "pipeline_stages": PIPELINE_STAGES,
        "price_presets": PRICE_BENCHMARK_PRESETS,
        "service_price_presets": SERVICE_PRICE_BENCHMARK_PRESETS,
    }


# --- CATÁLOGO CATMAT (Classes, PDMs e Itens) ---

@router.get("/catalog/classes")
async def catalog_classes(
    codigo_grupo: int = Query(65, description="Grupo CATMAT (65 = Equipamentos e artigos médicos)"),
    live: bool = Query(True),
):
    return await prospector.get_classes(codigo_grupo=codigo_grupo, live=live)


@router.get("/catalog/pdms")
async def catalog_pdms(
    codigo_classe: Optional[int] = Query(None, description="Código da classe CATMAT (ex: 6515, 6525)"),
    q: Optional[str] = Query(None, description="Texto para buscar PDM (ex: Raio X, Monitor)"),
    pagina: int = Query(1, ge=1),
    tamanho_pagina: int = Query(100, ge=1, le=500),
    live: bool = Query(True),
):
    return await prospector.search_pdms(
        codigo_classe=codigo_classe,
        q=q,
        pagina=pagina,
        tamanho_pagina=tamanho_pagina,
        live=live,
    )


@router.get("/catalog/items")
async def catalog_items(
    codigo_classe: Optional[int] = Query(None),
    codigo_pdm: Optional[int] = Query(None),
    codigo_item: Optional[int] = Query(None),
    pagina: int = Query(1, ge=1),
    tamanho_pagina: int = Query(50, ge=1, le=200),
):
    return await prospector.search_catmat_items(
        codigo_classe=codigo_classe,
        codigo_pdm=codigo_pdm,
        codigo_item=codigo_item,
        pagina=pagina,
        tamanho_pagina=tamanho_pagina,
    )


# --- CATÁLOGO CATSER (Serviços Médico-Hospitalares) ---

@router.get("/catalog/service-classes")
async def catalog_service_classes(live: bool = Query(True)):
    return await prospector.get_service_classes(live=live)


@router.get("/catalog/services")
async def catalog_services(
    codigo_grupo: Optional[int] = Query(None, description="Grupo CATSER (ex: 931, 871, 732, 835, 942)"),
    codigo_classe: Optional[int] = Query(None, description="Classe CATSER (ex: 9311, 8715, 9422)"),
    q: Optional[str] = Query(None, description="Texto para buscar serviço CATSER"),
    pagina: int = Query(1, ge=1),
    tamanho_pagina: int = Query(100, ge=1, le=200),
    live: bool = Query(True),
):
    return await prospector.search_catser_items(
        codigo_grupo=codigo_grupo,
        codigo_classe=codigo_classe,
        q=q,
        pagina=pagina,
        tamanho_pagina=tamanho_pagina,
        live=live,
    )


# --- PROSPECÇÃO DE LICITAÇÕES (PNCP + COMPRAS.GOV.BR) ---

@router.get("/opportunities/search")
async def search_opportunities(
    q: Optional[str] = Query(None, description="Texto PDM/Serviço ou palavra-chave (ex: Raio X, Engenharia Clínica)"),
    codigo_classe: Optional[int] = Query(None, description="Código da Classe CATMAT (ex: 6515) ou CATSER (ex: 8715, 9311)"),
    codigo_grupo: Optional[int] = Query(None, description="Código do Grupo CATSER (ex: 931, 871)"),
    codigo_pdm: Optional[int] = Query(None, description="Código numérico do PDM"),
    cod_item_catalogo: Optional[int] = Query(None, description="Código do item CATMAT ou CATSER"),
    tipo_objeto: str = Query("todos", description="todos, material ou servico"),
    uf: Optional[str] = Query(None, description="UF (ex: SP, MG, RJ)"),
    modalidade: Optional[str] = Query(None, description="Código modalidade PNCP (ex: 6 = Pregão Eletrônico)"),
    status: str = Query("recebendo_proposta", description="recebendo_proposta, todos, encerradas"),
    data_inicial: Optional[str] = Query(None, description="YYYY-MM-DD"),
    data_final: Optional[str] = Query(None, description="YYYY-MM-DD"),
    valor_min: Optional[float] = Query(None),
    valor_max: Optional[float] = Query(None),
    fonte: str = Query("todas", description="todas, pncp, compras_gov"),
    demo: bool = Query(False, description="Usar base demonstrativa local"),
    pagina: int = Query(1, ge=1),
    tamanho_pagina: int = Query(25, ge=5, le=100),
    monitor_id: Optional[int] = Query(None),
):
    result = await prospector.search_opportunities(
        q=q,
        codigo_classe=codigo_classe,
        codigo_grupo=codigo_grupo,
        codigo_pdm=codigo_pdm,
        cod_item_catalogo=cod_item_catalogo,
        tipo_objeto=tipo_objeto,
        uf=uf,
        modalidade=modalidade,
        status=status,
        data_inicial=data_inicial,
        data_final=data_final,
        valor_min=valor_min,
        valor_max=valor_max,
        fonte=fonte,
        demo=demo,
        pagina=pagina,
        tamanho_pagina=tamanho_pagina,
    )
    if monitor_id is not None:
        update_monitor_run(monitor_id, result["total"])
    return result


@router.get("/opportunities/{cnpj}/{ano}/{sequencial}/details")
async def opportunity_details(
    cnpj: str,
    ano: int,
    sequencial: int,
    demo: bool = Query(False),
):
    return await prospector.get_opportunity_details(
        cnpj=cnpj, ano=ano, sequencial=sequencial, demo=demo
    )


@router.get("/opportunities/{cnpj}/{ano}/{sequencial}/item-preview")
async def opportunity_item_preview(
    cnpj: str,
    ano: int,
    sequencial: int,
    q: str = Query(..., min_length=1, description="Termo buscado para extrair prévia (5 palavras antes e depois)"),
    demo: bool = Query(False),
):
    return await prospector.get_item_preview_for_opportunity(
        cnpj=cnpj, ano=ano, sequencial=sequencial, q=q, demo=demo
    )


# --- INTELIGÊNCIA DE PREÇOS (Pesquisa de Preços Compras.gov.br — CATMAT & CATSER) ---

@router.get("/prices/benchmark")
async def price_benchmark(
    codigo_item_catalogo: int = Query(..., description="Código do item CATMAT ou CATSER"),
    estado: Optional[str] = Query(None, description="UF opcional (ex: SP)"),
    tipo_catalogo: str = Query("material", description="material (CATMAT) ou servico (CATSER)"),
    demo: bool = Query(False),
):
    return await prospector.get_price_benchmark(
        codigo_item_catalogo=codigo_item_catalogo,
        estado=estado,
        tipo_catalogo=tipo_catalogo,
        demo=demo,
    )


# --- EXPORTAÇÃO (Excel .xlsx e CSV) ---

@router.get("/export/excel")
async def export_excel(
    q: Optional[str] = Query(None),
    codigo_classe: Optional[int] = Query(None),
    codigo_grupo: Optional[int] = Query(None),
    codigo_pdm: Optional[int] = Query(None),
    cod_item_catalogo: Optional[int] = Query(None),
    tipo_objeto: str = Query("todos"),
    uf: Optional[str] = Query(None),
    modalidade: Optional[str] = Query(None),
    status: str = Query("recebendo_proposta"),
    data_inicial: Optional[str] = Query(None),
    data_final: Optional[str] = Query(None),
    valor_min: Optional[float] = Query(None),
    valor_max: Optional[float] = Query(None),
    fonte: str = Query("todas"),
    demo: bool = Query(False),
):
    res = await prospector.search_opportunities(
        q=q,
        codigo_classe=codigo_classe,
        codigo_grupo=codigo_grupo,
        codigo_pdm=codigo_pdm,
        cod_item_catalogo=cod_item_catalogo,
        tipo_objeto=tipo_objeto,
        uf=uf,
        modalidade=modalidade,
        status=status,
        data_inicial=data_inicial,
        data_final=data_final,
        valor_min=valor_min,
        valor_max=valor_max,
        fonte=fonte,
        demo=demo,
        pagina=1,
        tamanho_pagina=50,
    )
    content = prospector.export_to_excel(res["opportunities"])
    filename = f"medlicita_oportunidades_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/csv")
async def export_csv(
    q: Optional[str] = Query(None),
    codigo_classe: Optional[int] = Query(None),
    codigo_grupo: Optional[int] = Query(None),
    codigo_pdm: Optional[int] = Query(None),
    cod_item_catalogo: Optional[int] = Query(None),
    tipo_objeto: str = Query("todos"),
    uf: Optional[str] = Query(None),
    modalidade: Optional[str] = Query(None),
    status: str = Query("recebendo_proposta"),
    data_inicial: Optional[str] = Query(None),
    data_final: Optional[str] = Query(None),
    valor_min: Optional[float] = Query(None),
    valor_max: Optional[float] = Query(None),
    fonte: str = Query("todas"),
    demo: bool = Query(False),
):
    res = await prospector.search_opportunities(
        q=q,
        codigo_classe=codigo_classe,
        codigo_grupo=codigo_grupo,
        codigo_pdm=codigo_pdm,
        cod_item_catalogo=cod_item_catalogo,
        tipo_objeto=tipo_objeto,
        uf=uf,
        modalidade=modalidade,
        status=status,
        data_inicial=data_inicial,
        data_final=data_final,
        valor_min=valor_min,
        valor_max=valor_max,
        fonte=fonte,
        demo=demo,
        pagina=1,
        tamanho_pagina=50,
    )
    content = prospector.export_to_csv(res["opportunities"])
    filename = f"medlicita_oportunidades_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- FUNIL / PIPELINE DE PROSPECÇÃO (CRM) ---

@router.get("/pipeline")
async def get_pipeline():
    return {"items": list_pipeline()}


@router.post("/pipeline")
async def add_to_pipeline(payload: PipelineCreateRequest):
    if payload.stage not in PIPELINE_STAGES:
        raise HTTPException(status_code=400, detail="Estágio de funil inválido.")
    saved = upsert_pipeline_item(payload.model_dump())
    return {"item": saved}


@router.patch("/pipeline/{opportunity_id:path}")
async def patch_pipeline_item(opportunity_id: str, payload: PipelineUpdateRequest):
    if payload.stage is not None and payload.stage not in PIPELINE_STAGES:
        raise HTTPException(status_code=400, detail="Estágio de funil inválido.")
    updated = update_pipeline_item(
        opportunity_id=opportunity_id,
        stage=payload.stage,
        priority=payload.priority,
        notes=payload.notes,
        tags=payload.tags,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Oportunidade não encontrada no funil.")
    return {"item": updated}


@router.delete("/pipeline/{opportunity_id:path}")
async def remove_pipeline_item(opportunity_id: str):
    deleted = delete_pipeline_item(opportunity_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Oportunidade não encontrada no funil.")
    return {"deleted": True}


# --- MONITORES DE BUSCA SALVOS ---

@router.get("/monitors")
async def get_monitors():
    return {"monitors": list_monitors()}


@router.post("/monitors")
async def add_monitor(payload: MonitorCreateRequest):
    created = create_monitor(payload.model_dump())
    return {"monitor": created}


@router.delete("/monitors/{monitor_id}")
async def remove_monitor(monitor_id: int):
    deleted = delete_monitor(monitor_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Monitor não encontrado.")
    return {"deleted": True}
