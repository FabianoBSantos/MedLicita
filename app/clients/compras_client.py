"""Cliente assíncrono para a API de Dados Abertos do Compras.gov.br (CATMAT, Contratações 14.133 e Preços)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any, Optional

import httpx

from app.config import COMPRAS_GOV_BASE, HTTP_HEADERS, HTTP_TIMEOUT, MODALIDADES_PNCP
from app.database import get_cache, set_cache
from app.utils import clean_html_text


class ComprasGovClient:
    """Integração com dadosabertos.compras.gov.br (modulo-material, modulo-contratacoes e modulo-pesquisa-preco)."""

    def __init__(self, timeout: float = HTTP_TIMEOUT) -> None:
        self.timeout = httpx.Timeout(connect=6.0, read=timeout, write=10.0, pool=6.0)

    async def _get_json(
        self,
        path: str,
        params: Optional[dict[str, Any]] = None,
        retries: int = 1,
    ) -> tuple[Optional[dict[str, Any]], Optional[str]]:
        url = f"{COMPRAS_GOV_BASE}{path}"
        last_err: Optional[str] = None
        async with httpx.AsyncClient(
            timeout=self.timeout,
            headers=HTTP_HEADERS,
            follow_redirects=True,
        ) as client:
            for attempt in range(retries + 1):
                try:
                    resp = await client.get(url, params=params)
                    if resp.status_code == 204:
                        return {"resultado": [], "totalRegistros": 0, "totalPaginas": 0}, None
                    if resp.status_code == 429:
                        last_err = "Compras.gov.br HTTP 429 (rate limit)"
                        await asyncio.sleep(0.9 * (attempt + 1))
                        continue
                    if resp.status_code >= 500:
                        last_err = f"Compras.gov.br HTTP {resp.status_code}"
                        await asyncio.sleep(0.6 * (attempt + 1))
                        continue
                    resp.raise_for_status()
                    if not resp.text.strip():
                        return {"resultado": [], "totalRegistros": 0, "totalPaginas": 0}, None
                    return resp.json(), None
                except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                    return None, f"Sem conexão com Compras.gov.br: {exc}"
                except httpx.TimeoutException:
                    last_err = "Timeout ao consultar Dados Abertos Compras.gov.br"
                except httpx.HTTPError as exc:
                    last_err = f"Erro HTTP Compras.gov.br: {exc}"
                except Exception as exc:
                    last_err = f"Erro ao processar resposta Compras.gov.br: {exc}"
                if attempt < retries:
                    await asyncio.sleep(0.5 * (attempt + 1))
        return None, last_err

    async def health_check(self) -> dict[str, Any]:
        data, err = await self._get_json(
            "/modulo-material/2_consultarClasseMaterial",
            params={"pagina": 1, "tamanhoPagina": 1, "codigoClasse": 6515},
            retries=0,
        )
        return {
            "online": err is None and data is not None,
            "error": err,
            "endpoint": f"{COMPRAS_GOV_BASE}/modulo-material/2_consultarClasseMaterial",
        }

    # --- MÓDULO MATERIAL (CATMAT: Classe -> PDM -> Item) ---

    async def consultar_classes(
        self,
        codigo_grupo: Optional[int] = 65,
        codigo_classe: Optional[int] = None,
        bps: Optional[bool] = None,
        pagina: int = 1,
        tamanho_pagina: int = 50,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        cache_key = f"classes:{codigo_grupo}:{codigo_classe}:{bps}:{pagina}:{tamanho_pagina}"
        cached = get_cache(cache_key, max_age_seconds=86400)
        if cached is not None:
            return cached["items"], cached["total"], None

        params: dict[str, Any] = {
            "pagina": max(1, pagina),
            "tamanhoPagina": min(max(10, tamanho_pagina), 500),
            "statusClasse": "true",
        }
        if codigo_grupo is not None:
            params["codigoGrupo"] = codigo_grupo
        if codigo_classe is not None:
            params["codigoClasse"] = codigo_classe
        if bps is not None:
            params["bps"] = str(bps).lower()

        data, err = await self._get_json("/modulo-material/2_consultarClasseMaterial", params=params)
        if err or not data:
            return [], 0, err

        items = data.get("resultado") or []
        total = int(data.get("totalRegistros") or len(items))
        if items:
            set_cache(cache_key, {"items": items, "total": total})
        return items, total, None

    async def consultar_pdms(
        self,
        codigo_classe: Optional[int] = None,
        codigo_pdm: Optional[int] = None,
        codigo_grupo: Optional[int] = None,
        bps: Optional[bool] = None,
        pagina: int = 1,
        tamanho_pagina: int = 100,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        cache_key = f"pdms:{codigo_grupo}:{codigo_classe}:{codigo_pdm}:{bps}:{pagina}:{tamanho_pagina}"
        cached = get_cache(cache_key, max_age_seconds=43200)
        if cached is not None:
            return cached["items"], cached["total"], None

        params: dict[str, Any] = {
            "pagina": max(1, pagina),
            "tamanhoPagina": min(max(10, tamanho_pagina), 500),
        }
        if codigo_classe is not None:
            params["codigoClasse"] = codigo_classe
        if codigo_pdm is not None:
            params["codigoPdm"] = codigo_pdm
        if codigo_grupo is not None:
            params["codigoGrupo"] = codigo_grupo
        if bps is not None:
            params["bps"] = str(bps).lower()

        data, err = await self._get_json("/modulo-material/3_consultarPdmMaterial", params=params)
        if err or not data:
            return [], 0, err

        items = data.get("resultado") or []
        total = int(data.get("totalRegistros") or len(items))
        if items:
            set_cache(cache_key, {"items": items, "total": total})
        return items, total, None

    async def consultar_itens_material(
        self,
        codigo_classe: Optional[int] = None,
        codigo_pdm: Optional[int] = None,
        codigo_item: Optional[int] = None,
        pagina: int = 1,
        tamanho_pagina: int = 50,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        cache_key = f"mat_items:{codigo_classe}:{codigo_pdm}:{codigo_item}:{pagina}:{tamanho_pagina}"
        cached = get_cache(cache_key, max_age_seconds=43200)
        if cached is not None:
            return cached["items"], cached["total"], None

        params: dict[str, Any] = {
            "pagina": max(1, pagina),
            "tamanhoPagina": min(max(10, tamanho_pagina), 500),
            "statusItem": "true",
        }
        if codigo_classe is not None:
            params["codigoClasse"] = codigo_classe
        if codigo_pdm is not None:
            params["codigoPdm"] = codigo_pdm
        if codigo_item is not None:
            params["codigoItem"] = codigo_item

        data, err = await self._get_json("/modulo-material/4_consultarItemMaterial", params=params)
        if err or not data:
            return [], 0, err

        items = data.get("resultado") or []
        total = int(data.get("totalRegistros") or len(items))
        if items:
            set_cache(cache_key, {"items": items, "total": total})
        return items, total, None

    # --- MÓDULO SERVIÇO (CATSER: Grupo -> Classe -> Item Serviço) ---

    async def consultar_classes_servico(
        self,
        codigo_grupo: Optional[int] = None,
        codigo_classe: Optional[int] = None,
        pagina: int = 1,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        cache_key = f"srv_classes:{codigo_grupo}:{codigo_classe}:{pagina}"
        cached = get_cache(cache_key, max_age_seconds=86400)
        if cached is not None:
            return cached["items"], cached["total"], None

        params: dict[str, Any] = {"pagina": max(1, pagina)}
        if codigo_grupo is not None:
            params["codigoGrupo"] = codigo_grupo
        if codigo_classe is not None:
            params["codigoClasse"] = codigo_classe

        data, err = await self._get_json("/modulo-servico/4_consultarClasseServico", params=params)
        if err or not data:
            return [], 0, err
        items = data.get("resultado") or []
        total = int(data.get("totalRegistros") or len(items))
        if items:
            set_cache(cache_key, {"items": items, "total": total})
        return items, total, None

    async def consultar_itens_servico(
        self,
        codigo_grupo: Optional[int] = None,
        codigo_classe: Optional[int] = None,
        codigo_servico: Optional[int] = None,
        pagina: int = 1,
        tamanho_pagina: int = 100,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        cache_key = f"srv_items:{codigo_grupo}:{codigo_classe}:{codigo_servico}:{pagina}:{tamanho_pagina}"
        cached = get_cache(cache_key, max_age_seconds=43200)
        if cached is not None:
            return cached["items"], cached["total"], None

        params: dict[str, Any] = {
            "pagina": max(1, pagina),
            "tamanhoPagina": min(max(10, tamanho_pagina), 500),
            "statusServico": "true",
        }
        if codigo_grupo is not None:
            params["codigoGrupo"] = codigo_grupo
        if codigo_classe is not None:
            params["codigoClasse"] = codigo_classe
        if codigo_servico is not None:
            params["codigoServico"] = codigo_servico

        data, err = await self._get_json("/modulo-servico/6_consultarItemServico", params=params)
        if err or not data:
            return [], 0, err
        items = data.get("resultado") or []
        total = int(data.get("totalRegistros") or len(items))
        if items:
            set_cache(cache_key, {"items": items, "total": total})
        return items, total, None

    # --- MÓDULO CONTRATAÇÕES PNCP 14.133 (Itens com Material/Serviço, Grupo, Classe, PDM, CATMAT/CATSER) ---

    async def consultar_itens_contratacoes_14133(
        self,
        codigo_classe: Optional[int] = None,
        codigo_grupo: Optional[int] = None,
        codigo_pdm: Optional[int] = None,
        cod_item_catalogo: Optional[int] = None,
        material_ou_servico: Optional[str] = None,
        data_inicial: Optional[str] = None,
        data_final: Optional[str] = None,
        pagina: int = 1,
        tamanho_pagina: int = 50,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        """Consulta itens de contratações da Lei 14.133 no Compras.gov.br por Material (M) ou Serviço (S)."""
        if not data_final:
            data_final = datetime.now().strftime("%Y-%m-%d")
        if not data_inicial:
            data_inicial = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")

        params: dict[str, Any] = {
            "pagina": max(1, pagina),
            "tamanhoPagina": min(max(10, tamanho_pagina), 500),
            "dataInclusaoPncpInicial": data_inicial,
            "dataInclusaoPncpFinal": data_final,
        }
        if material_ou_servico in ("M", "S"):
            params["materialOuServico"] = material_ou_servico
        if codigo_classe is not None:
            params["codigoClasse"] = codigo_classe
        if codigo_grupo is not None:
            params["codigoGrupo"] = codigo_grupo
        if codigo_pdm is not None:
            params["codigoPdm"] = str(codigo_pdm)
        if cod_item_catalogo is not None:
            params["codItemCatalogo"] = cod_item_catalogo

        data, err = await self._get_json(
            "/modulo-contratacoes/2_consultarItensContratacoes_PNCP_14133",
            params=params,
        )
        if err or not data:
            return [], 0, err

        items = data.get("resultado") or []
        total = int(data.get("totalRegistros") or len(items))
        return items, total, None

    async def consultar_contratacoes_14133(
        self,
        data_inicial: Optional[str] = None,
        data_final: Optional[str] = None,
        codigo_modalidade: int = 6,
        uf: Optional[str] = None,
        pagina: int = 1,
        tamanho_pagina: int = 50,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        if not data_final:
            data_final = datetime.now().strftime("%Y-%m-%d")
        if not data_inicial:
            data_inicial = (datetime.now() - timedelta(days=15)).strftime("%Y-%m-%d")

        params: dict[str, Any] = {
            "pagina": max(1, pagina),
            "tamanhoPagina": min(max(10, tamanho_pagina), 500),
            "dataPublicacaoPncpInicial": data_inicial,
            "dataPublicacaoPncpFinal": data_final,
            "codigoModalidade": codigo_modalidade,
        }
        if uf:
            params["unidadeOrgaoUfSigla"] = uf.upper()

        data, err = await self._get_json(
            "/modulo-contratacoes/1_consultarContratacoes_PNCP_14133",
            params=params,
        )
        if err or not data:
            return [], 0, err
        items = data.get("resultado") or []
        total = int(data.get("totalRegistros") or len(items))
        return items, total, None

    # --- MÓDULO PESQUISA DE PREÇOS (Preços Praticados por CATMAT ou PDM) ---

    async def consultar_pesquisa_preco_material(
        self,
        codigo_item_catalogo: int,
        estado: Optional[str] = None,
        tipo: str = "codigoItemCatalogo",
        pagina: int = 1,
        tamanho_pagina: int = 50,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        params: dict[str, Any] = {
            "pagina": max(1, pagina),
            "tamanhoPagina": min(max(10, tamanho_pagina), 500),
            "tipo": tipo,
            "codigo": str(codigo_item_catalogo),
        }
        if estado:
            params["estado"] = estado.upper()

        data, err = await self._get_json(
            "/modulo-pesquisa-preco/1_consultarMaterial",
            params=params,
        )
        if err or not data:
            return [], 0, err
        items = data.get("resultado") or []
        total = int(data.get("totalRegistros") or len(items))
        return items, total, None

    async def consultar_pesquisa_preco_servico(
        self,
        codigo_item_catalogo: int,
        estado: Optional[str] = None,
        pagina: int = 1,
        tamanho_pagina: int = 50,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        params: dict[str, Any] = {
            "pagina": max(1, pagina),
            "tamanhoPagina": min(max(10, tamanho_pagina), 500),
            "codigoItemCatalogo": codigo_item_catalogo,
        }
        if estado:
            params["estado"] = estado.upper()

        data, err = await self._get_json(
            "/modulo-pesquisa-preco/3_consultarServico",
            params=params,
        )
        if err or not data:
            return [], 0, err
        items = data.get("resultado") or []
        total = int(data.get("totalRegistros") or len(items))
        return items, total, None

    @staticmethod
    def group_items_into_opportunities(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Agrupa itens retornados de 2_consultarItensContratacoes_PNCP_14133 em oportunidades por contratação."""
        grouped: dict[str, dict[str, Any]] = {}

        for row in raw_items:
            num_controle = str(
                row.get("idContratacaoPNCP")
                or row.get("numeroControlePNCPCompra")
                or row.get("numeroControlePNCP")
                or row.get("numeroControlePncp")
                or row.get("idCompra")
                or ""
            )
            cnpj = "".join(
                ch
                for ch in str(
                    row.get("orgaoEntidadeCnpj")
                    or row.get("cnpjOrgao")
                    or ""
                )
                if ch.isdigit()
            )
            ano = row.get("anoCompraPncp") or row.get("anoCompra")
            seq = row.get("sequencialCompraPncp") or row.get("sequencialCompra")

            if (not cnpj or not ano or not seq) and num_controle and "-" in num_controle and "/" in num_controle:
                try:
                    left, ano_part = num_controle.split("/", 1)
                    parts = left.split("-")
                    if len(parts) >= 3:
                        cnpj = cnpj or parts[0]
                        seq = seq or int(parts[2])
                        ano = ano or int(ano_part)
                except Exception:
                    pass

            key = num_controle or f"cg-{cnpj}-{ano}-{seq}-{row.get('idCompra', '')}"
            val_item = 0.0
            try:
                val_item = float(
                    row.get("valorTotal")
                    or row.get("valorTotalEstimado")
                    or (float(row.get("valorUnitarioEstimado") or 0) * float(row.get("quantidade") or 1))
                )
            except (TypeError, ValueError):
                val_item = 0.0

            mat_or_srv = str(row.get("materialOuServico") or "").upper()
            tipo_obj = "Serviço" if mat_or_srv == "S" else "Material"

            item_summary = {
                "numero": row.get("numeroItemPncp") or row.get("numeroItem") or 1,
                "descricao": clean_html_text(row.get("descricaoResumida") or row.get("descricao") or row.get("descItem") or "Item Catálogo"),
                "codigo_catmat": row.get("codItemCatalogo") or row.get("codigoItemCatalogo"),
                "codigo_classe": row.get("codigoClasse"),
                "codigo_grupo": row.get("codigoGrupo"),
                "nome_classe": row.get("nomeClasse") or "",
                "codigo_pdm": row.get("codigoPdm"),
                "nome_pdm": row.get("nomePdm") or "",
                "tipo_objeto": tipo_obj,
                "quantidade": row.get("quantidade") or 1,
                "unidade": row.get("unidadeMedida") or "UN",
                "valor_unitario": float(row.get("valorUnitarioEstimado") or 0),
                "valor_total": val_item,
            }

            if key not in grouped:
                url_pncp = (
                    f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}"
                    if cnpj and ano and seq
                    else ""
                )
                mod_id = row.get("codigoModalidade") or row.get("modalidadeId")
                mod_nome = (
                    row.get("modalidadeNome")
                    or (MODALIDADES_PNCP.get(int(mod_id)) if mod_id and str(mod_id).isdigit() else "Lei 14.133 / Compras.gov.br")
                )
                uf = str(row.get("unidadeOrgaoUfSigla") or row.get("ufSigla") or row.get("uf") or "").upper()
                uasg_code = row.get("unidadeOrgaoCodigoUnidade") or row.get("codigoUasg") or ""
                orgao_label = (
                    row.get("orgaoEntidadeRazaoSocial")
                    or row.get("nomeOrgao")
                    or row.get("nomeUasg")
                    or (f"Órgão CNPJ {cnpj} (UASG {uasg_code})" if cnpj and uasg_code else f"UASG {uasg_code or 'Compras.gov.br'}")
                )
                tag_prefix = item_summary["nome_pdm"] or (f"CATSER {item_summary['codigo_catmat']}" if tipo_obj == "Serviço" else "CATMAT")
                grouped[key] = {
                    "id": key,
                    "numero_controle_pncp": num_controle,
                    "cnpj": cnpj,
                    "ano": int(ano) if ano and str(ano).isdigit() else None,
                    "sequencial": int(seq) if seq and str(seq).isdigit() else None,
                    "titulo": f"{mod_nome} — {orgao_label}",
                    "objeto": clean_html_text(row.get("objetoCompra")) or f"[{tag_prefix}] {item_summary['descricao']}",
                    "orgao_nome": orgao_label,
                    "unidade_nome": row.get("nomeUasg") or (f"UASG {uasg_code}" if uasg_code else ""),
                    "uf": uf,
                    "municipio": row.get("unidadeOrgaoMunicipioNome") or row.get("municipioNome") or "",
                    "modalidade_id": int(mod_id) if mod_id and str(mod_id).isdigit() else None,
                    "modalidade": mod_nome,
                    "situacao": row.get("situacaoCompraItemNome") or row.get("situacaoCompraNome") or "Publicada (Compras.gov.br)",
                    "valor_estimado": val_item,
                    "data_publicacao": row.get("dataInclusaoPncp") or row.get("dataAtualizacaoPncp") or "",
                    "data_abertura": row.get("dataAberturaProposta") or "",
                    "data_encerramento": row.get("dataEncerramentoProposta") or "",
                    "url_pncp": url_pncp,
                    "fonte": "Compras.gov.br",
                    "fontes": ["Compras.gov.br"],
                    "tipo_objeto": tipo_obj,
                    "classes_matched": [],
                    "pdms_matched": [],
                    "itens_destaque": [item_summary],
                }
            else:
                grouped[key]["valor_estimado"] += val_item
                if len(grouped[key]["itens_destaque"]) < 15:
                    grouped[key]["itens_destaque"].append(item_summary)

            if item_summary["codigo_classe"]:
                cls_tag = f"Classe {item_summary['codigo_classe']}"
                if cls_tag not in grouped[key]["classes_matched"]:
                    grouped[key]["classes_matched"].append(cls_tag)
            elif item_summary.get("codigo_grupo"):
                grp_tag = f"Grupo {item_summary['codigo_grupo']}"
                if grp_tag not in grouped[key]["classes_matched"]:
                    grouped[key]["classes_matched"].append(grp_tag)
            if item_summary["nome_pdm"]:
                if item_summary["nome_pdm"] not in grouped[key]["pdms_matched"]:
                    grouped[key]["pdms_matched"].append(item_summary["nome_pdm"])

        return list(grouped.values())
