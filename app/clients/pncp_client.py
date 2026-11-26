"""Cliente assíncrono para as APIs oficiais do PNCP (Portal Nacional de Contratações Públicas)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any, Optional

import httpx

from app.config import (
    HTTP_HEADERS,
    HTTP_TIMEOUT,
    MODALIDADES_PNCP,
    PNCP_CONSULTA_BASE,
    PNCP_INTEGRACAO_BASE,
    PNCP_SEARCH_URL,
)
from app.utils import clean_html_text


class PNCPClient:
    """Integração com PNCP Search API, Consulta v1 e Integração v1 (itens/arquivos)."""

    def __init__(self, timeout: float = HTTP_TIMEOUT) -> None:
        self.timeout = httpx.Timeout(connect=6.0, read=timeout, write=10.0, pool=6.0)

    async def _get_json(
        self,
        url: str,
        params: Optional[dict[str, Any]] = None,
        retries: int = 1,
    ) -> tuple[Optional[Any], Optional[str]]:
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
                        return [], None
                    if resp.status_code == 429:
                        last_err = "PNCP HTTP 429 (limite de requisições)"
                        await asyncio.sleep(0.8 * (attempt + 1))
                        continue
                    if resp.status_code >= 500:
                        last_err = f"PNCP HTTP {resp.status_code}"
                        await asyncio.sleep(0.6 * (attempt + 1))
                        continue
                    resp.raise_for_status()
                    if not resp.text.strip():
                        return [], None
                    return resp.json(), None
                except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                    return None, f"Sem conexão com PNCP: {exc}"
                except httpx.TimeoutException:
                    last_err = "Timeout ao consultar API do PNCP"
                except httpx.HTTPError as exc:
                    last_err = f"Erro HTTP PNCP: {exc}"
                except Exception as exc:
                    last_err = f"Erro ao processar resposta PNCP: {exc}"
                if attempt < retries:
                    await asyncio.sleep(0.5 * (attempt + 1))
        return None, last_err

    async def health_check(self) -> dict[str, Any]:
        data, err = await self._get_json(
            PNCP_SEARCH_URL,
            params={
                "q": "hospitalar",
                "tipos_documento": "edital",
                "status": "recebendo_proposta",
                "pagina": 1,
                "tam_pagina": 1,
            },
            retries=0,
        )
        return {
            "online": err is None and data is not None,
            "error": err,
            "endpoint": PNCP_SEARCH_URL,
        }

    async def buscar_editais_texto(
        self,
        q: str,
        status: str = "recebendo_proposta",
        tipos_documento: str = "edital",
        uf: Optional[str] = None,
        modalidade: Optional[str] = None,
        pagina: int = 1,
        tam_pagina: int = 25,
        ordenacao: str = "-data",
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        """Busca textual na API /api/search/ do PNCP (ideal para texto PDM, ex: 'Raio X')."""
        params: dict[str, Any] = {
            "q": q,
            "tipos_documento": tipos_documento,
            "ordenacao": ordenacao,
            "pagina": max(1, pagina),
            "tam_pagina": min(max(1, tam_pagina), 50),
        }
        if status and status != "todos":
            params["status"] = status
        if uf:
            params["ufs"] = uf.upper()
        if modalidade and str(modalidade).isdigit():
            params["modalidades"] = str(modalidade)

        data, err = await self._get_json(PNCP_SEARCH_URL, params=params)
        if err or data is None:
            return [], 0, err

        if isinstance(data, dict):
            items = data.get("items") or data.get("data") or []
            total = int(data.get("total") or len(items))
            return items, total, None
        if isinstance(data, list):
            return data, len(data), None
        return [], 0, None

    async def consultar_contratacoes_abertas(
        self,
        codigo_modalidade: int = 6,
        uf: Optional[str] = None,
        data_final: Optional[str] = None,
        pagina: int = 1,
        tamanho_pagina: int = 50,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        """Consulta oficial /api/consulta/v1/contratacoes/proposta (propostas em aberto)."""
        if not data_final:
            data_final = (datetime.now() + timedelta(days=90)).strftime("%Y%m%d")
        else:
            data_final = data_final.replace("-", "")

        params: dict[str, Any] = {
            "dataFinal": data_final,
            "codigoModalidadeContratacao": codigo_modalidade,
            "pagina": max(1, pagina),
            "tamanhoPagina": min(max(10, tamanho_pagina), 50),
        }
        if uf:
            params["uf"] = uf.upper()

        url = f"{PNCP_CONSULTA_BASE}/contratacoes/proposta"
        data, err = await self._get_json(url, params=params)
        if err or data is None:
            return [], 0, err
        if isinstance(data, dict):
            items = data.get("data") or []
            total = int(data.get("totalRegistros") or len(items))
            return items, total, None
        return [], 0, None

    async def consultar_contratacoes_publicacao(
        self,
        data_inicial: str,
        data_final: str,
        codigo_modalidade: int = 6,
        uf: Optional[str] = None,
        pagina: int = 1,
        tamanho_pagina: int = 50,
    ) -> tuple[list[dict[str, Any]], int, Optional[str]]:
        """Consulta oficial /api/consulta/v1/contratacoes/publicacao."""
        params: dict[str, Any] = {
            "dataInicial": data_inicial.replace("-", ""),
            "dataFinal": data_final.replace("-", ""),
            "codigoModalidadeContratacao": codigo_modalidade,
            "pagina": max(1, pagina),
            "tamanhoPagina": min(max(10, tamanho_pagina), 50),
        }
        if uf:
            params["uf"] = uf.upper()

        url = f"{PNCP_CONSULTA_BASE}/contratacoes/publicacao"
        data, err = await self._get_json(url, params=params)
        if err or data is None:
            return [], 0, err
        if isinstance(data, dict):
            items = data.get("data") or []
            total = int(data.get("totalRegistros") or len(items))
            return items, total, None
        return [], 0, None

    async def consultar_detalhe_compra(
        self, cnpj: str, ano: int, sequencial: int
    ) -> tuple[Optional[dict[str, Any]], Optional[str]]:
        cnpj_clean = "".join(ch for ch in str(cnpj) if ch.isdigit())
        url = f"{PNCP_CONSULTA_BASE}/orgaos/{cnpj_clean}/compras/{ano}/{sequencial}"
        data, err = await self._get_json(url)
        if err or not isinstance(data, dict):
            # fallback rota integração
            url_alt = f"{PNCP_INTEGRACAO_BASE}/orgaos/{cnpj_clean}/compras/{ano}/{sequencial}"
            data, err = await self._get_json(url_alt)
        return (data if isinstance(data, dict) else None), err

    async def consultar_itens_compra(
        self,
        cnpj: str,
        ano: int,
        sequencial: int,
        pagina: int = 1,
        tamanho_pagina: int = 100,
        max_paginas: int = 5,
    ) -> tuple[list[dict[str, Any]], Optional[str]]:
        cnpj_clean = "".join(ch for ch in str(cnpj) if ch.isdigit())
        url = f"{PNCP_INTEGRACAO_BASE}/orgaos/{cnpj_clean}/compras/{ano}/{sequencial}/itens"
        all_items: list[dict[str, Any]] = []
        last_err: Optional[str] = None

        for page in range(pagina, pagina + max_paginas):
            data, err = await self._get_json(
                url, params={"pagina": page, "tamanhoPagina": tamanho_pagina}
            )
            if err or data is None:
                last_err = err
                break
            batch = data if isinstance(data, list) else (data.get("data") or data.get("items") or []) if isinstance(data, dict) else []
            if not batch:
                break
            all_items.extend(batch)
            if len(batch) < tamanho_pagina:
                break

        return all_items, (last_err if not all_items else None)

    async def consultar_itens_preview(
        self, cnpj: str, ano: int, sequencial: int, tamanho_pagina: int = 100
    ) -> list[dict[str, Any]]:
        """Busca rápida (timeout curto, sem retries) da primeira página de itens para gerar prévias na listagem."""
        cnpj_clean = "".join(ch for ch in str(cnpj) if ch.isdigit())
        if not cnpj_clean or not ano or not sequencial:
            return []
        url = f"{PNCP_INTEGRACAO_BASE}/orgaos/{cnpj_clean}/compras/{ano}/{sequencial}/itens"
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(connect=3.0, read=4.0, write=3.0, pool=3.0),
                headers=HTTP_HEADERS,
                follow_redirects=True,
            ) as client:
                resp = await client.get(url, params={"pagina": 1, "tamanhoPagina": tamanho_pagina})
                if resp.status_code != 200 or not resp.text.strip():
                    return []
                data = resp.json()
                if isinstance(data, list):
                    return data
                if isinstance(data, dict):
                    return data.get("data") or data.get("items") or []
        except Exception:
            return []
        return []

    async def consultar_arquivos_compra(
        self, cnpj: str, ano: int, sequencial: int
    ) -> tuple[list[dict[str, Any]], Optional[str]]:
        cnpj_clean = "".join(ch for ch in str(cnpj) if ch.isdigit())
        url = f"{PNCP_INTEGRACAO_BASE}/orgaos/{cnpj_clean}/compras/{ano}/{sequencial}/arquivos"
        data, err = await self._get_json(url)
        if err or data is None:
            return [], err
        if isinstance(data, list):
            return data, None
        if isinstance(data, dict):
            return data.get("data") or data.get("items") or [], None
        return [], None

    @staticmethod
    def normalize_search_item(raw: dict[str, Any]) -> dict[str, Any]:
        """Normaliza um registro do /api/search/ do PNCP para o schema canônico MedLicita."""
        cnpj = "".join(ch for ch in str(raw.get("orgao_cnpj") or "") if ch.isdigit())
        ano = raw.get("ano")
        seq = raw.get("numero_sequencial")
        num_controle = str(raw.get("numero_controle_pncp") or "")

        # Extrair cnpj/ano/seq de numero_controle_pncp se ausentes (formato CNPJ-1-SEQ/ANO)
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

        url_pncp = ""
        if cnpj and ano and seq:
            url_pncp = f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}"
        elif raw.get("item_url"):
            item_url = str(raw["item_url"])
            url_pncp = item_url if item_url.startswith("http") else f"https://pncp.gov.br{item_url}"

        mod_id = raw.get("modalidade_licitacao_id")
        mod_nome = (
            raw.get("modalidade_licitacao_nome")
            or (MODALIDADES_PNCP.get(int(mod_id)) if mod_id and str(mod_id).isdigit() else None)
            or "Licitação"
        )

        valor = raw.get("valor_global")
        try:
            valor_float = float(valor) if valor is not None else 0.0
        except (TypeError, ValueError):
            valor_float = 0.0

        opp_id = num_controle or str(raw.get("id") or f"pncp-{cnpj}-{ano}-{seq}")
        objeto_txt = clean_html_text(raw.get("description") or raw.get("title") or "Objeto não informado")
        obj_low = objeto_txt.lower()
        srv_signals = (
            "prestação de serviço",
            "prestacao de servico",
            "contratação de empresa especializada",
            "contratacao de empresa especializada",
            "serviço de ",
            "serviços de ",
            "servico de ",
            "servicos de ",
            "manutenção preventiva",
            "manutencao preventiva",
            "manutenção corretiva",
            "manutencao corretiva",
            "engenharia clínica",
            "engenharia clinica",
            "calibração",
            "calibracao",
            "locação de ",
            "locacao de ",
            "telerradiologia",
            "credenciamento de prestadores",
            "execução de exames",
            "execucao de exames",
            "coleta e tratamento de resíduos",
            "coleta de resíduos",
            "esterilização",
            "esterilizacao",
        )
        mat_signals = (
            "aquisição de ",
            "aquisicao de ",
            "fornecimento de ",
            "compra de ",
            "registro de preços para aquisição",
            "registro de precos para aquisicao",
        )
        is_srv = any(s in obj_low for s in srv_signals)
        is_mat = any(m in obj_low for m in mat_signals)
        if is_srv and not is_mat:
            tipo_objeto = "Serviço"
        elif is_srv and ("manuten" in obj_low or "loca" in obj_low or "servi" in obj_low or "calibr" in obj_low or "telerradiolog" in obj_low):
            tipo_objeto = "Serviço"
        else:
            tipo_objeto = "Material"

        return {
            "id": opp_id,
            "numero_controle_pncp": num_controle,
            "cnpj": cnpj,
            "ano": int(ano) if ano and str(ano).isdigit() else None,
            "sequencial": int(seq) if seq and str(seq).isdigit() else None,
            "titulo": raw.get("title") or f"{mod_nome} {seq or ''}/{ano or ''}".strip(),
            "objeto": objeto_txt,
            "orgao_nome": raw.get("orgao_nome") or "Órgão Público",
            "unidade_nome": raw.get("unidade_nome") or "",
            "uf": (raw.get("uf") or "").upper(),
            "municipio": raw.get("municipio_nome") or "",
            "modalidade_id": int(mod_id) if mod_id and str(mod_id).isdigit() else None,
            "modalidade": mod_nome,
            "situacao": raw.get("situacao_nome") or "Divulgada no PNCP",
            "valor_estimado": valor_float,
            "data_publicacao": raw.get("data_publicacao_pncp") or raw.get("createdAt") or "",
            "data_abertura": raw.get("data_inicio_vigencia") or "",
            "data_encerramento": raw.get("data_fim_vigencia") or "",
            "url_pncp": url_pncp,
            "fonte": "PNCP",
            "fontes": ["PNCP"],
            "tipo_objeto": tipo_objeto,
            "classes_matched": [],
            "pdms_matched": [],
            "itens_destaque": [],
        }

    @staticmethod
    def normalize_consulta_item(raw: dict[str, Any]) -> dict[str, Any]:
        """Normaliza um registro do /api/consulta/v1/contratacoes/* para o schema canônico."""
        orgao = raw.get("orgaoEntidade") or {}
        unidade = raw.get("unidadeOrgao") or {}
        cnpj = "".join(ch for ch in str(orgao.get("cnpj") or "") if ch.isdigit())
        ano = raw.get("anoCompra")
        seq = raw.get("sequencialCompra")
        num_controle = str(raw.get("numeroControlePNCP") or "")

        url_pncp = (
            f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}"
            if cnpj and ano and seq
            else ""
        )
        mod_id = raw.get("modalidadeId")
        mod_nome = (
            raw.get("modalidadeNome")
            or (MODALIDADES_PNCP.get(int(mod_id)) if mod_id and str(mod_id).isdigit() else "Licitação")
        )
        try:
            valor_float = float(raw.get("valorTotalEstimado") or 0.0)
        except (TypeError, ValueError):
            valor_float = 0.0

        opp_id = num_controle or f"pncp-{cnpj}-{ano}-{seq}"
        return {
            "id": opp_id,
            "numero_controle_pncp": num_controle,
            "cnpj": cnpj,
            "ano": int(ano) if ano else None,
            "sequencial": int(seq) if seq else None,
            "titulo": clean_html_text(f"{mod_nome} nº {raw.get('numeroCompra') or seq}/{ano}"),
            "objeto": clean_html_text(raw.get("objetoCompra") or "Objeto não informado"),
            "orgao_nome": orgao.get("razaoSocial") or "Órgão Público",
            "unidade_nome": unidade.get("nomeUnidade") or "",
            "uf": (unidade.get("ufSigla") or "").upper(),
            "municipio": unidade.get("municipioNome") or "",
            "modalidade_id": int(mod_id) if mod_id else None,
            "modalidade": mod_nome,
            "situacao": raw.get("situacaoCompraNome") or "Divulgada no PNCP",
            "valor_estimado": valor_float,
            "data_publicacao": raw.get("dataPublicacaoPncp") or "",
            "data_abertura": raw.get("dataAberturaProposta") or "",
            "data_encerramento": raw.get("dataEncerramentoProposta") or "",
            "url_pncp": url_pncp,
            "fonte": "PNCP",
            "fontes": ["PNCP"],
            "classes_matched": [],
            "pdms_matched": [],
            "itens_destaque": [],
        }
