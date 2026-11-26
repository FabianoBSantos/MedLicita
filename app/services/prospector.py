"""Motor unificado de prospecção, cruzamento CATMAT/PDM, scoring e exportação."""
from __future__ import annotations

import asyncio
import csv
import io
import statistics
import unicodedata
from datetime import datetime, timezone
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.clients.compras_client import ComprasGovClient
from app.clients.pncp_client import PNCPClient
from app.config import (
    MEDICAL_CLASSES,
    MEDICAL_CLASSES_MAP,
    MEDICAL_SERVICE_CLASSES,
    MEDICAL_SERVICE_CLASSES_MAP,
)
from app.services.demo_data import get_demo_opportunities, get_demo_price_benchmark
from app.utils import clean_html_text, extract_context_snippet


def _normalize_text(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()


def _parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        for fmt in ("%Y-%m-%d", "%Y%m%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(s[:10], fmt).replace(tzinfo=timezone.utc)
            except Exception:
                continue
    return None


def _compute_urgency_and_score(
    opp: dict[str, Any],
    query_terms: list[str],
    codigo_classe: Optional[int],
    codigo_pdm: Optional[int],
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    dt_end = _parse_iso_dt(opp.get("data_encerramento"))
    days_left: Optional[int] = None
    urgency = "indefinida"

    if dt_end is not None:
        delta = (dt_end - now).total_seconds() / 86400.0
        days_left = int(delta) if delta >= 0 else -1
        if delta < 0:
            urgency = "encerrada"
        elif delta <= 3:
            urgency = "critica"
        elif delta <= 7:
            urgency = "atencao"
        else:
            urgency = "aberta"
    else:
        sit = _normalize_text(opp.get("situacao", ""))
        if "recebendo" in sit or "divulgad" in sit or "abert" in sit:
            urgency = "aberta"
        elif "encerrad" in sit or "revog" in sit or "anulad" in sit:
            urgency = "encerrada"

    # Score de aderência (0 - 100)
    score = 45
    haystack = _normalize_text(
        f"{opp.get('titulo', '')} {opp.get('objeto', '')} "
        f"{' '.join(opp.get('pdms_matched') or [])} {' '.join(opp.get('classes_matched') or [])}"
    )

    matched_terms = 0
    for term in query_terms:
        t_norm = _normalize_text(term)
        if t_norm and t_norm in haystack:
            matched_terms += 1
    if query_terms:
        score += min(30, int(30 * (matched_terms / max(1, len(query_terms)))))
    else:
        score += 15

    if codigo_classe and f"classe {codigo_classe}" in haystack:
        score += 12
    if codigo_pdm:
        score += 10
    if urgency in ("critica", "atencao", "aberta"):
        score += 10
    elif urgency == "encerrada":
        score -= 20

    val = float(opp.get("valor_estimado") or 0)
    if val >= 500_000:
        score += 8
    elif val >= 50_000:
        score += 4

    if len(opp.get("fontes") or []) > 1:
        score += 5

    opp["dias_restantes"] = days_left
    opp["urgencia"] = urgency
    opp["score"] = max(10, min(100, score))
    return opp


class ProspectorService:
    """Orquestra consultas paralelas ao PNCP e Compras.gov.br por Texto PDM, Classe ou CATMAT."""

    def __init__(self) -> None:
        self.pncp = PNCPClient()
        self.compras = ComprasGovClient()

    async def check_apis_health(self) -> dict[str, Any]:
        pncp_status, compras_status = await asyncio.gather(
            self.pncp.health_check(),
            self.compras.health_check(),
        )
        return {
            "pncp": pncp_status,
            "compras_gov": compras_status,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    async def get_classes(self, codigo_grupo: int = 65, live: bool = True) -> dict[str, Any]:
        """Retorna classes CATMAT médicas enriquecidas com metadados + consulta ao Compras.gov.br."""
        live_items: list[dict[str, Any]] = []
        live_err: Optional[str] = None
        if live:
            live_items, _, live_err = await self.compras.consultar_classes(
                codigo_grupo=codigo_grupo, pagina=1, tamanho_pagina=100
            )

        merged: dict[int, dict[str, Any]] = {}
        for c in MEDICAL_CLASSES:
            merged[c["codigoClasse"]] = {**c, "origem": "curadoria_medica"}

        for row in live_items:
            cod = row.get("codigoClasse")
            if cod is None:
                continue
            cod_int = int(cod)
            if cod_int in merged:
                merged[cod_int]["nomeClasse"] = row.get("nomeClasse") or merged[cod_int]["nomeClasse"]
                merged[cod_int]["origem"] = "compras_gov_live"
            else:
                merged[cod_int] = {
                    "codigoClasse": cod_int,
                    "codigoGrupo": row.get("codigoGrupo") or codigo_grupo,
                    "nomeClasse": row.get("nomeClasse") or f"Classe {cod_int}",
                    "resumo": "Classe oficial do Catálogo de Materiais (CATMAT/Compras.gov.br).",
                    "keywords": [row.get("nomeClasse") or str(cod_int)],
                    "pdms_destaque": [],
                    "origem": "compras_gov_live",
                }

        classes_sorted = sorted(merged.values(), key=lambda x: x["codigoClasse"])
        return {
            "classes": classes_sorted,
            "live_synced": bool(live_items),
            "live_error": live_err,
        }

    async def search_pdms(
        self,
        codigo_classe: Optional[int] = None,
        q: Optional[str] = None,
        pagina: int = 1,
        tamanho_pagina: int = 100,
        live: bool = True,
    ) -> dict[str, Any]:
        """Busca PDMs por Classe CATMAT e/ou filtro textual (ex: 'Raio X')."""
        q_norm = _normalize_text(q or "")
        live_pdms: list[dict[str, Any]] = []
        live_err: Optional[str] = None
        total = 0

        if live and codigo_classe is not None:
            live_pdms, total, live_err = await self.compras.consultar_pdms(
                codigo_classe=codigo_classe,
                pagina=pagina,
                tamanho_pagina=tamanho_pagina,
            )
        elif live and q_norm:
            # Consulta grupo 65 (saúde) em paralelo ou paginação ampla para filtrar por texto
            live_pdms, total, live_err = await self.compras.consultar_pdms(
                codigo_grupo=65,
                pagina=pagina,
                tamanho_pagina=200,
            )

        # Fallback/enriquecimento com PDMs curados de destaque das classes médicas
        curated: list[dict[str, Any]] = []
        for cls in MEDICAL_CLASSES:
            if codigo_classe is not None and cls["codigoClasse"] != codigo_classe:
                continue
            for pdm in cls.get("pdms_destaque", []):
                curated.append(
                    {
                        "codigoPdm": pdm["codigoPdm"],
                        "nomePdm": pdm["nomePdm"],
                        "codigoClasse": cls["codigoClasse"],
                        "nomeClasse": cls["nomeClasse"],
                        "codigoGrupo": cls["codigoGrupo"],
                        "origem": "curadoria_medica",
                    }
                )

        by_code: dict[int, dict[str, Any]] = {}
        for item in curated:
            by_code[int(item["codigoPdm"])] = item

        for row in live_pdms:
            cod = row.get("codigoPdm")
            if cod is None:
                continue
            cod_int = int(cod)
            by_code[cod_int] = {
                "codigoPdm": cod_int,
                "nomePdm": row.get("nomePdm") or f"PDM {cod_int}",
                "codigoClasse": row.get("codigoClasse") or codigo_classe,
                "nomeClasse": row.get("nomeClasse")
                or (MEDICAL_CLASSES_MAP.get(int(row.get("codigoClasse") or 0), {}).get("nomeClasse", "")),
                "codigoGrupo": row.get("codigoGrupo") or 65,
                "origem": "compras_gov_live",
            }

        results = list(by_code.values())
        if q_norm:
            tokens = [t for t in q_norm.split() if len(t) >= 1]
            filtered = []
            for p in results:
                txt = _normalize_text(f"{p['codigoPdm']} {p['nomePdm']} {p.get('nomeClasse', '')}")
                if all(tok in txt for tok in tokens):
                    filtered.append(p)
            results = filtered

        results.sort(key=lambda x: (0 if x.get("origem") == "compras_gov_live" else 1, x["nomePdm"]))
        return {
            "pdms": results[:tamanho_pagina],
            "total": len(results) if q_norm else max(total, len(results)),
            "live_synced": bool(live_pdms),
            "live_error": live_err,
        }

    async def search_catmat_items(
        self,
        codigo_classe: Optional[int] = None,
        codigo_pdm: Optional[int] = None,
        codigo_item: Optional[int] = None,
        pagina: int = 1,
        tamanho_pagina: int = 50,
    ) -> dict[str, Any]:
        items, total, err = await self.compras.consultar_itens_material(
            codigo_classe=codigo_classe,
            codigo_pdm=codigo_pdm,
            codigo_item=codigo_item,
            pagina=pagina,
            tamanho_pagina=tamanho_pagina,
        )
        normalized = []
        for row in items:
            normalized.append(
                {
                    "codigoItem": row.get("codigoItem"),
                    "descricaoItem": row.get("descricaoItem") or row.get("descricao") or "",
                    "codigoPdm": row.get("codigoPdm") or codigo_pdm,
                    "nomePdm": row.get("nomePdm") or "",
                    "codigoClasse": row.get("codigoClasse") or codigo_classe,
                    "nomeClasse": row.get("nomeClasse") or "",
                    "statusItem": row.get("statusItem", True),
                }
            )
        return {
            "items": normalized,
            "total": total,
            "live_synced": bool(items),
            "live_error": err,
        }

    async def get_service_classes(self, live: bool = True) -> dict[str, Any]:
        """Retorna classes CATSER de serviços médico-hospitalares (Saúde 931, Manutenção 871, Locação 732, Calibração 835, RSS 942)."""
        merged: dict[int, dict[str, Any]] = {
            c["codigoClasse"]: {**c, "origem": "curadoria_medica"}
            for c in MEDICAL_SERVICE_CLASSES
        }
        live_synced = False
        live_err: Optional[str] = None

        if live:
            results = await asyncio.gather(
                self.compras.consultar_classes_servico(codigo_grupo=931),
                self.compras.consultar_classes_servico(codigo_grupo=871),
                return_exceptions=True,
            )
            for res in results:
                if isinstance(res, Exception):
                    live_err = str(res)
                    continue
                items, _, err = res
                if err:
                    live_err = err
                    continue
                if items:
                    live_synced = True
                for row in items:
                    cod = row.get("codigoClasse")
                    if cod is None:
                        continue
                    cod_int = int(cod)
                    if cod_int in merged:
                        merged[cod_int]["origem"] = "compras_gov_live"
                    elif row.get("codigoGrupo") == 931:
                        merged[cod_int] = {
                            "codigoClasse": cod_int,
                            "codigoGrupo": 931,
                            "nomeClasse": row.get("nomeClasse") or f"Classe Serviço {cod_int}",
                            "resumo": "Classe oficial CATSER de Serviços de Saúde Humana.",
                            "keywords": [row.get("nomeClasse") or str(cod_int)],
                            "servicos_destaque": [],
                            "origem": "compras_gov_live",
                        }

        return {
            "classes": sorted(merged.values(), key=lambda x: x["codigoClasse"]),
            "live_synced": live_synced,
            "live_error": live_err,
        }

    async def search_catser_items(
        self,
        codigo_grupo: Optional[int] = None,
        codigo_classe: Optional[int] = None,
        q: Optional[str] = None,
        pagina: int = 1,
        tamanho_pagina: int = 100,
        live: bool = True,
    ) -> dict[str, Any]:
        """Busca itens de serviço CATSER por classe, grupo ou texto livre."""
        q_norm = _normalize_text(q or "")
        cls_info = MEDICAL_SERVICE_CLASSES_MAP.get(codigo_classe) if codigo_classe else None
        effective_group = codigo_grupo or (cls_info["codigoGrupo"] if cls_info else None)

        live_items: list[dict[str, Any]] = []
        live_err: Optional[str] = None
        total = 0

        if live and (codigo_classe or effective_group):
            live_items, total, live_err = await self.compras.consultar_itens_servico(
                codigo_grupo=effective_group if not codigo_classe else None,
                codigo_classe=codigo_classe,
                pagina=pagina,
                tamanho_pagina=min(200, tamanho_pagina),
            )
            if not live_items and codigo_classe and effective_group:
                # Algumas classes CATSER têm itens indexados apenas pelo grupo
                live_items, total, live_err = await self.compras.consultar_itens_servico(
                    codigo_grupo=effective_group,
                    pagina=pagina,
                    tamanho_pagina=min(200, tamanho_pagina),
                )
        elif live and q_norm:
            # Busca nos principais grupos hospitalares (931 e 871)
            r1, r2 = await asyncio.gather(
                self.compras.consultar_itens_servico(codigo_grupo=931, pagina=1, tamanho_pagina=150),
                self.compras.consultar_itens_servico(codigo_grupo=871, pagina=1, tamanho_pagina=150),
            )
            live_items = (r1[0] or []) + (r2[0] or [])
            live_err = r1[2] or r2[2]

        by_code: dict[int, dict[str, Any]] = {}
        for cls in MEDICAL_SERVICE_CLASSES:
            if codigo_classe and cls["codigoClasse"] != codigo_classe:
                continue
            if effective_group and not codigo_classe and cls["codigoGrupo"] != effective_group:
                continue
            for srv in cls.get("servicos_destaque", []):
                by_code[int(srv["codigoServico"])] = {
                    "codigoServico": int(srv["codigoServico"]),
                    "nomeServico": srv["nomeServico"],
                    "codigoClasse": cls["codigoClasse"],
                    "codigoGrupo": cls["codigoGrupo"],
                    "nomeClasse": cls["nomeClasse"],
                    "origem": "curadoria_medica",
                }

        for row in live_items:
            cod = row.get("codigoServico")
            if cod is None:
                continue
            cod_int = int(cod)
            by_code[cod_int] = {
                "codigoServico": cod_int,
                "nomeServico": row.get("nomeServico") or f"Serviço CATSER {cod_int}",
                "codigoClasse": row.get("codigoClasse") or codigo_classe,
                "codigoGrupo": row.get("codigoGrupo") or effective_group,
                "nomeClasse": row.get("nomeClasse") or (cls_info["nomeClasse"] if cls_info else ""),
                "origem": "compras_gov_live",
            }

        results = list(by_code.values())
        if q_norm:
            tokens = [t for t in q_norm.split() if len(t) >= 1]
            results = [
                s
                for s in results
                if all(
                    tok in _normalize_text(f"{s['codigoServico']} {s['nomeServico']} {s.get('nomeClasse', '')}")
                    for tok in tokens
                )
            ]

        results.sort(key=lambda x: (0 if x.get("origem") == "compras_gov_live" else 1, x["nomeServico"]))
        return {
            "services": results[:tamanho_pagina],
            "total": len(results) if q_norm else max(total, len(results)),
            "live_synced": bool(live_items),
            "live_error": live_err,
        }

    async def search_opportunities(
        self,
        q: Optional[str] = None,
        codigo_classe: Optional[int] = None,
        codigo_grupo: Optional[int] = None,
        codigo_pdm: Optional[int] = None,
        cod_item_catalogo: Optional[int] = None,
        tipo_objeto: str = "todos",
        uf: Optional[str] = None,
        modalidade: Optional[str] = None,
        status: str = "recebendo_proposta",
        data_inicial: Optional[str] = None,
        data_final: Optional[str] = None,
        valor_min: Optional[float] = None,
        valor_max: Optional[float] = None,
        fonte: str = "todas",
        demo: bool = False,
        pagina: int = 1,
        tamanho_pagina: int = 25,
    ) -> dict[str, Any]:
        """Busca unificada em PNCP + Compras.gov.br para Materiais (CATMAT) e Serviços (CATSER)."""
        q_clean = (q or "").strip()
        tipo_norm = (tipo_objeto or "todos").lower()
        diagnostics: list[dict[str, Any]] = []
        matched_pdms_context: list[dict[str, Any]] = []

        # Se o usuário informou uma classe CATSER conhecida, ajusta automaticamente o contexto de serviço
        srv_cls_info = MEDICAL_SERVICE_CLASSES_MAP.get(codigo_classe) if codigo_classe else None
        if srv_cls_info and tipo_norm == "todos":
            tipo_norm = "servico"
        effective_grupo = codigo_grupo or (srv_cls_info["codigoGrupo"] if srv_cls_info else None)

        # Se o usuário ativou Modo Demo explicitamente
        if demo:
            opportunities = self._filter_demo_data(
                q=q_clean,
                codigo_classe=codigo_classe,
                codigo_grupo=effective_grupo,
                codigo_pdm=codigo_pdm,
                cod_item_catalogo=cod_item_catalogo,
                tipo_objeto=tipo_norm,
                uf=uf,
                modalidade=modalidade,
                valor_min=valor_min,
                valor_max=valor_max,
                fonte=fonte,
            )
            if q_clean:
                await self._enrich_item_previews(opportunities, q_clean, demo=True)
            diagnostics.append(
                {
                    "fonte": "Modo Demonstração",
                    "status": "ok",
                    "registros": len(opportunities),
                    "detalhe": f"Dados simulados realistas (filtro: {tipo_norm}).",
                }
            )
            return self._build_search_response(
                opportunities=opportunities,
                diagnostics=diagnostics,
                matched_pdms=matched_pdms_context,
                modo_dados="demo",
                query_terms=[q_clean] if q_clean else [],
                codigo_classe=codigo_classe,
                codigo_pdm=codigo_pdm,
                pagina=pagina,
                tamanho_pagina=tamanho_pagina,
            )

        # 1. Resolver contexto de Classe / Grupo / PDM / Serviço para expandir buscas no PNCP
        pncp_queries: list[str] = []
        if q_clean:
            if tipo_norm == "servico" and not any(
                k in _normalize_text(q_clean)
                for k in ("servic", "manutenc", "locac", "calibrac", "telerradiolog", "engenharia", "coleta", "exame", "plantao", "esterilizac")
            ):
                pncp_queries.append(f"servico {q_clean}")
                pncp_queries.append(f"manutencao {q_clean}")
            else:
                pncp_queries.append(q_clean)

        if codigo_pdm and tipo_norm != "servico":
            pdm_res = await self.compras.consultar_pdms(codigo_pdm=codigo_pdm, pagina=1, tamanho_pagina=5)
            pdm_rows = pdm_res[0]
            if pdm_rows:
                nome_pdm = pdm_rows[0].get("nomePdm")
                if nome_pdm:
                    matched_pdms_context.append({"codigoPdm": codigo_pdm, "nomePdm": nome_pdm})
                    if nome_pdm not in pncp_queries:
                        pncp_queries.append(nome_pdm)
            else:
                for cls in MEDICAL_CLASSES:
                    for p in cls.get("pdms_destaque", []):
                        if p["codigoPdm"] == codigo_pdm:
                            matched_pdms_context.append(p)
                            if p["nomePdm"] not in pncp_queries:
                                pncp_queries.append(p["nomePdm"])

        if codigo_classe and not q_clean and not codigo_pdm:
            if srv_cls_info:
                pncp_queries.extend(srv_cls_info["keywords"][:2])
                matched_pdms_context.extend(
                    [
                        {"codigoPdm": s["codigoServico"], "nomePdm": s["nomeServico"]}
                        for s in srv_cls_info.get("servicos_destaque", [])[:6]
                    ]
                )
            elif codigo_classe in MEDICAL_CLASSES_MAP:
                cls_info = MEDICAL_CLASSES_MAP[codigo_classe]
                pncp_queries.extend(cls_info["keywords"][:2])
                matched_pdms_context.extend(cls_info.get("pdms_destaque", [])[:6])
            elif tipo_norm == "servico":
                cls_rows, _, _ = await self.compras.consultar_classes_servico(codigo_classe=codigo_classe, pagina=1)
                if cls_rows and cls_rows[0].get("nomeClasse"):
                    pncp_queries.append(cls_rows[0]["nomeClasse"])
                else:
                    pncp_queries.append(f"servico hospitalar {codigo_classe}")
            else:
                cls_rows, _, _ = await self.compras.consultar_classes(
                    codigo_grupo=None, codigo_classe=codigo_classe, pagina=1, tamanho_pagina=5
                )
                if cls_rows and cls_rows[0].get("nomeClasse"):
                    pncp_queries.append(cls_rows[0]["nomeClasse"])
                else:
                    pncp_queries.append(f"classe {codigo_classe}")

        if not pncp_queries and not codigo_classe and not effective_grupo and not codigo_pdm and not cod_item_catalogo:
            if tipo_norm == "servico":
                pncp_queries = ["manutencao equipamento hospitalar", "servicos de saude hospitalar"]
            elif tipo_norm == "material":
                pncp_queries = ["equipamento hospitalar", "material medico"]
            else:
                pncp_queries = ["equipamento hospitalar", "manutencao equipamento hospitalar"]

        # 2. Disparar chamadas paralelas às APIs oficiais
        tasks = []
        task_labels: list[tuple[str, str]] = []

        use_pncp = fonte in ("todas", "pncp")
        use_compras = fonte in ("todas", "compras_gov")
        mat_ou_srv = "S" if tipo_norm == "servico" else ("M" if tipo_norm == "material" else None)

        if use_pncp and pncp_queries:
            pncp_sem = asyncio.Semaphore(1)

            async def _pncp_guarded(term_q: str, limit_n: int):
                async with pncp_sem:
                    return await self.pncp.buscar_editais_texto(
                        q=term_q,
                        status=status,
                        tipos_documento="edital",
                        uf=uf,
                        modalidade=modalidade,
                        pagina=pagina,
                        tam_pagina=limit_n,
                    )

            per_query = tamanho_pagina if len(pncp_queries) == 1 else max(12, tamanho_pagina // 2)
            for term in pncp_queries[:2]:
                tasks.append(_pncp_guarded(term, per_query))
                task_labels.append(("pncp_search", term))

        if use_compras and (codigo_classe or effective_grupo or codigo_pdm or cod_item_catalogo):
            # Para serviços CATSER, muitos itens no Compras.gov.br são filtrados por codigoGrupo + materialOuServico=S
            cg_classe = None if (tipo_norm == "servico" and effective_grupo and not cod_item_catalogo) else codigo_classe
            cg_grupo = effective_grupo if tipo_norm == "servico" else codigo_grupo
            tasks.append(
                self.compras.consultar_itens_contratacoes_14133(
                    codigo_classe=cg_classe,
                    codigo_grupo=cg_grupo,
                    codigo_pdm=codigo_pdm if tipo_norm != "servico" else None,
                    cod_item_catalogo=cod_item_catalogo,
                    material_ou_servico=mat_ou_srv,
                    data_inicial=data_inicial,
                    data_final=data_final,
                    pagina=pagina,
                    tamanho_pagina=min(100, tamanho_pagina * 3),
                )
            )
            task_labels.append(
                (
                    "compras_itens",
                    f"Tipo={mat_ou_srv or 'M+S'} Grupo={cg_grupo or '-'} Classe={cg_classe or '-'} Cat={cod_item_catalogo or '-'}",
                )
            )
        elif use_compras and tipo_norm == "servico":
            # Busca serviços de saúde humana (Grupo 931) no Compras.gov.br quando em modo Serviço
            inferred_srv_grp = self._infer_service_group_from_text(q_clean) or 931
            tasks.append(
                self.compras.consultar_itens_contratacoes_14133(
                    codigo_grupo=inferred_srv_grp,
                    material_ou_servico="S",
                    data_inicial=data_inicial,
                    data_final=data_final,
                    pagina=pagina,
                    tamanho_pagina=50,
                )
            )
            task_labels.append(
                ("compras_itens_inferred", f"Serviços CATSER Grupo={inferred_srv_grp}")
            )
        elif use_compras and q_clean:
            inferred_classe, inferred_pdm = self._infer_class_or_pdm_from_text(q_clean)
            if inferred_pdm or inferred_classe:
                tasks.append(
                    self.compras.consultar_itens_contratacoes_14133(
                        codigo_classe=inferred_classe if not inferred_pdm else None,
                        codigo_pdm=inferred_pdm,
                        material_ou_servico=mat_ou_srv,
                        data_inicial=data_inicial,
                        data_final=data_final,
                        pagina=pagina,
                        tamanho_pagina=50,
                    )
                )
                task_labels.append(
                    ("compras_itens_inferred", f"Inferido Classe={inferred_classe or '-'} PDM={inferred_pdm or '-'}")
                )

        results_raw = await asyncio.gather(*tasks, return_exceptions=True)

        merged: dict[str, dict[str, Any]] = {}
        any_live_success = False

        for (kind, label), res in zip(task_labels, results_raw):
            if isinstance(res, Exception):
                diagnostics.append(
                    {"fonte": kind, "query": label, "status": "erro", "registros": 0, "detalhe": str(res)}
                )
                continue

            items, total, err = res
            if err:
                diagnostics.append(
                    {"fonte": kind, "query": label, "status": "erro", "registros": 0, "detalhe": err}
                )
                continue

            any_live_success = True
            if kind == "pncp_search":
                accepted_pncp = 0
                for raw in items:
                    norm = self.pncp.normalize_search_item(raw)
                    # Filtra por tipo_objeto se usuário pediu estritamente Serviço ou Material
                    if tipo_norm == "servico" and norm.get("tipo_objeto") != "Serviço":
                        # Mantém se o próprio termo buscado for explicitamente de serviço
                        txt_chk = _normalize_text(norm.get("objeto", ""))
                        if not any(
                            w in txt_chk
                            for w in ("servic", "manutenc", "locac", "calibrac", "telerradiolog", "engenharia", "exame", "laudo", "coleta", "esterilizac", "credenciamento")
                        ):
                            continue
                        norm["tipo_objeto"] = "Serviço"
                    elif tipo_norm == "material" and norm.get("tipo_objeto") == "Serviço":
                        continue

                    if codigo_classe:
                        cls_tag = f"Classe {codigo_classe}"
                        if cls_tag not in norm["classes_matched"]:
                            norm["classes_matched"].append(cls_tag)
                    if q_clean and q_clean not in norm["pdms_matched"]:
                        norm["pdms_matched"].append(q_clean.upper())
                    self._merge_opportunity(merged, norm)
                    accepted_pncp += 1

                diagnostics.append(
                    {
                        "fonte": "PNCP (/api/search/)",
                        "query": label,
                        "status": "ok",
                        "registros": accepted_pncp,
                        "total_api": total,
                    }
                )
            else:
                grouped = self.compras.group_items_into_opportunities(items)
                filtered_cg = []
                for g in grouped:
                    if uf and g.get("uf") and g["uf"].upper() != uf.upper():
                        continue
                    if modalidade and str(modalidade).isdigit() and g.get("modalidade_id") and str(g["modalidade_id"]) != str(modalidade):
                        continue
                    if tipo_norm == "servico" and g.get("tipo_objeto") != "Serviço":
                        continue
                    if tipo_norm == "material" and g.get("tipo_objeto") != "Material":
                        continue
                    if q_clean and kind == "compras_itens_inferred":
                        txt = _normalize_text(
                            f"{g.get('objeto', '')} {' '.join(i.get('descricao', '') for i in g.get('itens_destaque', []))}"
                        )
                        if not any(tok in txt for tok in _normalize_text(q_clean).split() if len(tok) > 2):
                            continue
                    filtered_cg.append(g)

                diagnostics.append(
                    {
                        "fonte": "Compras.gov.br (Lei 14.133)",
                        "query": label,
                        "status": "ok",
                        "registros": len(filtered_cg),
                        "itens_brutos": len(items),
                        "total_api": total,
                    }
                )
                for norm in filtered_cg:
                    self._merge_opportunity(merged, norm)

        opportunities = list(merged.values())

        if valor_min is not None:
            opportunities = [o for o in opportunities if float(o.get("valor_estimado") or 0) >= valor_min]
        if valor_max is not None:
            opportunities = [
                o for o in opportunities
                if float(o.get("valor_estimado") or 0) <= valor_max
            ]

        query_terms = [t for t in ([q_clean] if q_clean else pncp_queries) if t]

        response = self._build_search_response(
            opportunities=opportunities,
            diagnostics=diagnostics,
            matched_pdms=matched_pdms_context,
            modo_dados="live" if any_live_success else "offline_error",
            query_terms=query_terms,
            codigo_classe=codigo_classe,
            codigo_pdm=codigo_pdm,
            pagina=pagina,
            tamanho_pagina=tamanho_pagina,
        )

        # Quando há busca textual (q), enriquece os primeiros resultados com prévia do item (5 palavras antes e 5 depois)
        if q_clean and response["opportunities"]:
            await self._enrich_item_previews(response["opportunities"], q_clean, demo=False)

        return response

    @staticmethod
    def _extract_item_previews_from_list(
        raw_items: list[dict[str, Any]], query: str, max_previews: int = 3
    ) -> tuple[list[dict[str, Any]], int]:
        previews: list[dict[str, Any]] = []
        total_matched = 0
        for it in raw_items:
            desc = clean_html_text(
                it.get("descricao") or it.get("descricaoResumida") or it.get("materialOuServicoNome") or ""
            )
            comp = clean_html_text(it.get("informacaoComplementar") or "")
            combined = f"{desc} {comp}".strip()
            snippet = extract_context_snippet(combined, query, words_before=5, words_after=5)
            if not snippet:
                continue
            total_matched += 1
            if len(previews) < max_previews:
                previews.append(
                    {
                        "numeroItem": it.get("numeroItem") or it.get("numero") or total_matched,
                        "snippet": snippet,
                        "codigoCatmat": it.get("codItemCatalogo") or it.get("codigo_catmat") or it.get("codigoProduto"),
                        "quantidade": it.get("quantidade") or 0,
                        "unidadeMedida": it.get("unidadeMedida") or it.get("unidade") or "UN",
                        "valorTotal": float(it.get("valorTotal") or it.get("valor_total") or 0),
                    }
                )
        return previews, total_matched

    async def _enrich_item_previews(
        self, opportunities: list[dict[str, Any]], query: str, demo: bool = False
    ) -> None:
        """Popula item_previews (5 palavras antes/depois) nas oportunidades retornadas pela busca textual."""
        pending_pncp: list[dict[str, Any]] = []

        for opp in opportunities:
            opp.setdefault("item_previews", [])
            opp.setdefault("total_matched_items", 0)
            opp["preview_query"] = query

            # 1. Tenta primeiro nos itens já conhecidos (Compras.gov.br / Demo)
            itens_destaque = opp.get("itens_destaque") or []
            if itens_destaque:
                previews, total_m = self._extract_item_previews_from_list(itens_destaque, query)
                if previews:
                    opp["item_previews"] = previews
                    opp["total_matched_items"] = total_m
                    continue

            # 2. Se for live PNCP com CNPJ/ano/sequencial, entra na fila de prévia rápida (top 15)
            if not demo and opp.get("cnpj") and opp.get("ano") and opp.get("sequencial"):
                if len(pending_pncp) < 15:
                    pending_pncp.append(opp)

        if not pending_pncp:
            return

        sem = asyncio.Semaphore(6)

        async def _fetch_one(opp: dict[str, Any]) -> None:
            async with sem:
                raw_items = await self.pncp.consultar_itens_preview(
                    cnpj=opp["cnpj"],
                    ano=int(opp["ano"]),
                    sequencial=int(opp["sequencial"]),
                    tamanho_pagina=100,
                )
                if not raw_items:
                    return
                previews, total_m = self._extract_item_previews_from_list(raw_items, query)
                if previews:
                    opp["item_previews"] = previews
                    opp["total_matched_items"] = total_m

        try:
            await asyncio.wait_for(
                asyncio.gather(*(_fetch_one(o) for o in pending_pncp), return_exceptions=True),
                timeout=6.0,
            )
        except asyncio.TimeoutError:
            pass

    async def get_item_preview_for_opportunity(
        self, cnpj: str, ano: int, sequencial: int, q: str, demo: bool = False
    ) -> dict[str, Any]:
        """Busca sob demanda a prévia (5 palavras antes/depois) do item correspondente em uma licitação."""
        if demo:
            for opp in get_demo_opportunities():
                if opp.get("cnpj") == cnpj and opp.get("ano") == ano and opp.get("sequencial") == sequencial:
                    previews, total_m = self._extract_item_previews_from_list(opp.get("itens_destaque") or [], q)
                    return {"item_previews": previews, "total_matched_items": total_m, "query": q}
            return {"item_previews": [], "total_matched_items": 0, "query": q}

        raw_items, _ = await self.pncp.consultar_itens_compra(
            cnpj=cnpj, ano=ano, sequencial=sequencial, pagina=1, tamanho_pagina=100, max_paginas=3
        )
        previews, total_m = self._extract_item_previews_from_list(raw_items, q)
        return {"item_previews": previews, "total_matched_items": total_m, "query": q}

    def _infer_service_group_from_text(self, text: str) -> Optional[int]:
        norm = _normalize_text(text)
        if not norm:
            return None
        if any(k in norm for k in ("manutenc", "reparo", "engenharia clinica", "assistencia tecnica")):
            return 871
        if any(k in norm for k in ("locac", "aluguel", "comodato", "leasing")):
            return 732
        if any(k in norm for k in ("calibrac", "ensaio", "qualificac", "controle qualidade")):
            return 835
        if any(k in norm for k in ("residuo", "lixo hospitalar", "rss", "incinerac")):
            return 942
        return 931

    def _infer_class_or_pdm_from_text(self, text: str) -> tuple[Optional[int], Optional[int]]:
        norm = _normalize_text(text)
        for cls in MEDICAL_CLASSES:
            for pdm in cls.get("pdms_destaque", []):
                pdm_norm = _normalize_text(pdm["nomePdm"])
                if norm in pdm_norm or pdm_norm in norm:
                    return cls["codigoClasse"], pdm["codigoPdm"]
        for cls in MEDICAL_CLASSES:
            for kw in cls.get("keywords", []):
                kw_norm = _normalize_text(kw)
                if norm in kw_norm or kw_norm in norm:
                    return cls["codigoClasse"], None
        return None, None

    @staticmethod
    def _merge_opportunity(merged: dict[str, dict[str, Any]], opp: dict[str, Any]) -> None:
        key = opp.get("numero_controle_pncp") or opp["id"]
        if key not in merged:
            merged[key] = opp
            return

        existing = merged[key]
        for f in opp.get("fontes") or []:
            if f not in existing["fontes"]:
                existing["fontes"].append(f)
        if len(existing["fontes"]) > 1:
            existing["fonte"] = "PNCP + Compras.gov.br"

        if (opp.get("valor_estimado") or 0) > (existing.get("valor_estimado") or 0):
            existing["valor_estimado"] = opp["valor_estimado"]
        if not existing.get("data_encerramento") and opp.get("data_encerramento"):
            existing["data_encerramento"] = opp["data_encerramento"]
        if not existing.get("uf") and opp.get("uf"):
            existing["uf"] = opp["uf"]
        if not existing.get("municipio") and opp.get("municipio"):
            existing["municipio"] = opp["municipio"]

        for cls_tag in opp.get("classes_matched") or []:
            if cls_tag not in existing["classes_matched"]:
                existing["classes_matched"].append(cls_tag)
        for pdm_tag in opp.get("pdms_matched") or []:
            if pdm_tag not in existing["pdms_matched"]:
                existing["pdms_matched"].append(pdm_tag)
        if opp.get("itens_destaque"):
            existing_nums = {i.get("numero") for i in existing["itens_destaque"]}
            for it in opp["itens_destaque"]:
                if it.get("numero") not in existing_nums:
                    existing["itens_destaque"].append(it)

    def _filter_demo_data(
        self,
        q: str,
        codigo_classe: Optional[int],
        codigo_pdm: Optional[int],
        cod_item_catalogo: Optional[int],
        uf: Optional[str],
        modalidade: Optional[str],
        valor_min: Optional[float],
        valor_max: Optional[float],
        fonte: str,
        codigo_grupo: Optional[int] = None,
        tipo_objeto: str = "todos",
    ) -> list[dict[str, Any]]:
        rows = get_demo_opportunities()
        q_norm = _normalize_text(q)
        filtered = []

        for opp in rows:
            opp_tipo = _normalize_text(opp.get("tipo_objeto") or "Material")
            if tipo_objeto == "servico" and opp_tipo != "servico":
                continue
            if tipo_objeto == "material" and opp_tipo != "material":
                continue
            if uf and opp.get("uf", "").upper() != uf.upper():
                continue
            if modalidade and str(modalidade).isdigit() and str(opp.get("modalidade_id")) != str(modalidade):
                continue
            if fonte == "pncp" and "PNCP" not in (opp.get("fontes") or []):
                continue
            if fonte == "compras_gov" and "Compras.gov.br" not in (opp.get("fontes") or []):
                continue
            if codigo_classe:
                cls_match = f"Classe {codigo_classe}" in (opp.get("classes_matched") or []) or any(
                    it.get("codigo_classe") == codigo_classe for it in opp.get("itens_destaque", [])
                )
                if not cls_match:
                    continue
            elif codigo_grupo:
                grp_match = f"Grupo {codigo_grupo}" in (opp.get("classes_matched") or []) or any(
                    it.get("codigo_grupo") == codigo_grupo for it in opp.get("itens_destaque", [])
                )
                if not grp_match:
                    continue
            if codigo_pdm:
                pdm_match = any(
                    it.get("codigo_pdm") == codigo_pdm for it in opp.get("itens_destaque", [])
                )
                if not pdm_match:
                    continue
            if cod_item_catalogo:
                item_match = any(
                    it.get("codigo_catmat") == cod_item_catalogo for it in opp.get("itens_destaque", [])
                )
                if not item_match:
                    continue
            if q_norm:
                blob = _normalize_text(
                    f"{opp.get('titulo', '')} {opp.get('objeto', '')} {opp.get('orgao_nome', '')} "
                    f"{' '.join(opp.get('pdms_matched') or [])} "
                    f"{' '.join(opp.get('classes_matched') or [])} "
                    f"{' '.join(it.get('descricao', '') for it in opp.get('itens_destaque', []))}"
                )
                tokens = [t for t in q_norm.split() if len(t) >= 1]
                if not all(tok in blob for tok in tokens):
                    continue
            val = float(opp.get("valor_estimado") or 0)
            if valor_min is not None and val < valor_min:
                continue
            if valor_max is not None and val > valor_max:
                continue
            filtered.append(opp)

        return filtered

    @staticmethod
    def _build_search_response(
        opportunities: list[dict[str, Any]],
        diagnostics: list[dict[str, Any]],
        matched_pdms: list[dict[str, Any]],
        modo_dados: str,
        query_terms: list[str],
        codigo_classe: Optional[int],
        codigo_pdm: Optional[int],
        pagina: int,
        tamanho_pagina: int,
    ) -> dict[str, Any]:
        enriched = [
            _compute_urgency_and_score(opp, query_terms, codigo_classe, codigo_pdm)
            for opp in opportunities
        ]
        # Ordenar por score + urgência ativa + valor
        urgency_rank = {"critica": 0, "atencao": 1, "aberta": 2, "indefinida": 3, "encerrada": 4}
        enriched.sort(
            key=lambda x: (
                urgency_rank.get(x.get("urgencia", "indefinida"), 3),
                -int(x.get("score") or 0),
                -float(x.get("valor_estimado") or 0),
            )
        )

        # Analytics agregados
        total_valor = sum(float(o.get("valor_estimado") or 0) for o in enriched)
        urgentes = sum(1 for o in enriched if o.get("urgencia") in ("critica", "atencao"))
        orgaos_unicos = len({o.get("cnpj") or o.get("orgao_nome") for o in enriched})

        by_uf: dict[str, dict[str, Any]] = {}
        by_modalidade: dict[str, int] = {}
        by_fonte: dict[str, int] = {}

        for o in enriched:
            uf_key = o.get("uf") or "N/I"
            if uf_key not in by_uf:
                by_uf[uf_key] = {"uf": uf_key, "count": 0, "valor": 0.0}
            by_uf[uf_key]["count"] += 1
            by_uf[uf_key]["valor"] += float(o.get("valor_estimado") or 0)

            mod = o.get("modalidade") or "Outras"
            by_modalidade[mod] = by_modalidade.get(mod, 0) + 1

            f = o.get("fonte") or "PNCP"
            by_fonte[f] = by_fonte.get(f, 0) + 1

        uf_chart = sorted(by_uf.values(), key=lambda x: (-x["count"], -x["valor"]))[:10]
        mod_chart = [
            {"modalidade": k, "count": v}
            for k, v in sorted(by_modalidade.items(), key=lambda x: -x[1])
        ]

        return {
            "modo_dados": modo_dados,
            "total": len(enriched),
            "pagina": pagina,
            "tamanho_pagina": tamanho_pagina,
            "kpis": {
                "total_oportunidades": len(enriched),
                "valor_total_estimado": round(total_valor, 2),
                "encerrando_breve": urgentes,
                "orgaos_unicos": orgaos_unicos,
            },
            "analytics": {
                "por_uf": uf_chart,
                "por_modalidade": mod_chart,
                "por_fonte": by_fonte,
            },
            "pdms_relacionados": matched_pdms[:12],
            "diagnostics": diagnostics,
            "opportunities": enriched,
        }

    async def get_opportunity_details(
        self, cnpj: str, ano: int, sequencial: int, demo: bool = False
    ) -> dict[str, Any]:
        """Busca detalhe completo, itens e arquivos (Edital/TR) diretamente do PNCP."""
        if demo:
            for opp in get_demo_opportunities():
                if opp.get("cnpj") == cnpj and opp.get("ano") == ano and opp.get("sequencial") == sequencial:
                    return {
                        "modo_dados": "demo",
                        "detalhe": opp,
                        "itens": [
                            {
                                "numeroItem": it["numero"],
                                "descricao": it["descricao"],
                                "quantidade": it["quantidade"],
                                "unidadeMedida": it["unidade"],
                                "valorUnitarioEstimado": it["valor_unitario"],
                                "valorTotal": it["valor_total"],
                                "codigoCatmat": it.get("codigo_catmat"),
                                "codigoClasse": it.get("codigo_classe"),
                                "nomePdm": it.get("nome_pdm"),
                            }
                            for it in opp.get("itens_destaque", [])
                        ],
                        "arquivos": [
                            {
                                "titulo": f"Edital_{opp['sequencial']}_{opp['ano']}.pdf",
                                "tipoDocumentoNome": "Edital",
                                "url": opp["url_pncp"],
                                "dataPublicacaoPncp": opp["data_publicacao"],
                            },
                            {
                                "titulo": f"Termo_de_Referencia_Tecnico_{opp['sequencial']}.pdf",
                                "tipoDocumentoNome": "Termo de Referência",
                                "url": opp["url_pncp"],
                                "dataPublicacaoPncp": opp["data_publicacao"],
                            },
                        ],
                        "errors": [],
                    }

        detalhe_res, itens_res, arquivos_res = await asyncio.gather(
            self.pncp.consultar_detalhe_compra(cnpj, ano, sequencial),
            self.pncp.consultar_itens_compra(cnpj, ano, sequencial),
            self.pncp.consultar_arquivos_compra(cnpj, ano, sequencial),
        )
        detalhe, err_d = detalhe_res
        itens_raw, err_i = itens_res
        arquivos_raw, err_a = arquivos_res

        errors = [e for e in (err_d, err_i, err_a) if e]

        itens = []
        for it in itens_raw:
            desc_clean = clean_html_text(it.get("descricao") or it.get("materialOuServicoNome") or "")
            comp_clean = clean_html_text(it.get("informacaoComplementar") or "")
            # Evita duplicação caso informacaoComplementar seja idêntica à descrição
            if comp_clean and comp_clean.lower() == desc_clean.lower():
                comp_clean = ""
            itens.append(
                {
                    "numeroItem": it.get("numeroItem"),
                    "descricao": desc_clean,
                    "informacaoComplementar": comp_clean,
                    "quantidade": it.get("quantidade") or 0,
                    "unidadeMedida": clean_html_text(it.get("unidadeMedida") or "UN"),
                    "valorUnitarioEstimado": float(it.get("valorUnitarioEstimado") or 0),
                    "valorTotal": float(it.get("valorTotal") or 0),
                    "codigoCatmat": it.get("codItemCatalogo") or it.get("codigoProduto"),
                    "criterioJulgamentoNome": it.get("criterioJulgamentoNome") or "",
                    "situacaoCompraItemNome": it.get("situacaoCompraItemNome") or "",
                }
            )

        arquivos = []
        cnpj_clean = "".join(ch for ch in str(cnpj) if ch.isdigit())
        for idx, arq in enumerate(arquivos_raw, start=1):
            seq_doc = arq.get("sequencialDocumento") or idx
            download_url = (
                arq.get("url")
                or arq.get("uri")
                or f"https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj_clean}/compras/{ano}/{sequencial}/arquivos/{seq_doc}"
            )
            arquivos.append(
                {
                    "titulo": arq.get("titulo") or f"Documento #{seq_doc}",
                    "tipoDocumentoNome": arq.get("tipoDocumentoNome") or "Anexo",
                    "url": download_url,
                    "dataPublicacaoPncp": arq.get("dataPublicacaoPncp") or "",
                }
            )

        return {
            "modo_dados": "live",
            "detalhe": self.pncp.normalize_consulta_item(detalhe) if detalhe else None,
            "itens": itens,
            "arquivos": arquivos,
            "errors": errors,
        }

    async def get_price_benchmark(
        self,
        codigo_item_catalogo: int,
        estado: Optional[str] = None,
        tipo_catalogo: str = "material",
        demo: bool = False,
    ) -> dict[str, Any]:
        """Consulta preços praticados no Compras.gov.br (Material CATMAT ou Serviço CATSER) e calcula estatísticas."""
        tipo_norm = (tipo_catalogo or "material").lower()
        if demo:
            rows = get_demo_price_benchmark(codigo_item_catalogo, tipo_catalogo=tipo_norm)
            if estado:
                rows = [r for r in rows if r.get("estado", "").upper() == estado.upper()]
            err = None
            modo = "demo"
        elif tipo_norm == "servico":
            rows, _, err = await self.compras.consultar_pesquisa_preco_servico(
                codigo_item_catalogo=codigo_item_catalogo,
                estado=estado,
                pagina=1,
                tamanho_pagina=50,
            )
            modo = "live"
        else:
            rows, _, err = await self.compras.consultar_pesquisa_preco_material(
                codigo_item_catalogo=codigo_item_catalogo,
                estado=estado,
                pagina=1,
                tamanho_pagina=50,
            )
            modo = "live"

        prices = []
        records = []
        for r in rows:
            p = r.get("precoUnitario")
            try:
                p_val = float(p)
            except (TypeError, ValueError):
                p_val = 0.0
            if p_val > 0:
                prices.append(p_val)
            records.append(
                {
                    "idCompra": r.get("idCompra") or "",
                    "codigoItemCatalogo": r.get("codigoItemCatalogo") or codigo_item_catalogo,
                    "descricaoItem": r.get("descricaoItem") or "",
                    "quantidade": r.get("quantidade") or 0,
                    "precoUnitario": p_val,
                    "codigoUasg": r.get("codigoUasg") or "",
                    "nomeUasg": r.get("nomeUasg") or f"UASG {r.get('codigoUasg') or '-'}",
                    "estado": r.get("estado") or "",
                    "dataCompra": r.get("dataCompra") or r.get("dataResultado") or "",
                    "nomeFornecedor": r.get("nomeFornecedor") or "",
                }
            )

        stats = {
            "amostras": len(prices),
            "minimo": round(min(prices), 2) if prices else 0.0,
            "mediana": round(statistics.median(prices), 2) if prices else 0.0,
            "media": round(statistics.mean(prices), 2) if prices else 0.0,
            "maximo": round(max(prices), 2) if prices else 0.0,
        }

        return {
            "modo_dados": modo,
            "tipo_catalogo": tipo_norm,
            "codigo_item_catalogo": codigo_item_catalogo,
            "descricao_referencia": records[0]["descricaoItem"] if records else "",
            "stats": stats,
            "records": records,
            "error": err,
        }

    @staticmethod
    def export_to_excel(opportunities: list[dict[str, Any]]) -> bytes:
        wb = Workbook()
        ws = wb.active
        ws.title = "Oportunidades MedLicita"

        headers = [
            "Score",
            "Tipo",
            "Urgência",
            "Fonte",
            "Número Controle PNCP",
            "Órgão",
            "UF",
            "Município",
            "Modalidade",
            "Situação",
            "Valor Estimado (R$)",
            "Data Encerramento",
            "Classes CATMAT/CATSER",
            "PDMs / Termos",
            "Objeto",
            "Link PNCP",
        ]
        ws.append(headers)

        header_fill = PatternFill(start_color="0B192C", end_color="0B192C", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, size=10)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        for opp in opportunities:
            ws.append(
                [
                    opp.get("score", ""),
                    opp.get("tipo_objeto", "Material"),
                    opp.get("urgencia", ""),
                    opp.get("fonte", ""),
                    opp.get("numero_controle_pncp", ""),
                    opp.get("orgao_nome", ""),
                    opp.get("uf", ""),
                    opp.get("municipio", ""),
                    opp.get("modalidade", ""),
                    opp.get("situacao", ""),
                    float(opp.get("valor_estimado") or 0),
                    opp.get("data_encerramento", ""),
                    ", ".join(opp.get("classes_matched") or []),
                    ", ".join(opp.get("pdms_matched") or []),
                    opp.get("objeto", ""),
                    opp.get("url_pncp", ""),
                ]
            )

        widths = [8, 11, 12, 20, 28, 38, 6, 18, 22, 20, 18, 22, 20, 28, 60, 42]
        for idx, w in enumerate(widths, start=1):
            col_letter = ws.cell(row=1, column=idx).column_letter
            ws.column_dimensions[col_letter].width = w

        for row in ws.iter_rows(min_row=2, min_col=11, max_col=11):
            for cell in row:
                cell.number_format = 'R$ #,##0.00'

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf.read()

    @staticmethod
    def export_to_csv(opportunities: list[dict[str, Any]]) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(
            [
                "Score",
                "Tipo",
                "Urgencia",
                "Fonte",
                "Numero_Controle_PNCP",
                "Orgao",
                "UF",
                "Municipio",
                "Modalidade",
                "Situacao",
                "Valor_Estimado_BRL",
                "Data_Encerramento",
                "Classes_Catalogo",
                "PDMs_Termos",
                "Objeto",
                "URL_PNCP",
            ]
        )
        for opp in opportunities:
            writer.writerow(
                [
                    opp.get("score", ""),
                    opp.get("tipo_objeto", "Material"),
                    opp.get("urgencia", ""),
                    opp.get("fonte", ""),
                    opp.get("numero_controle_pncp", ""),
                    opp.get("orgao_nome", ""),
                    opp.get("uf", ""),
                    opp.get("municipio", ""),
                    opp.get("modalidade", ""),
                    opp.get("situacao", ""),
                    f"{float(opp.get('valor_estimado') or 0):.2f}",
                    opp.get("data_encerramento", ""),
                    ", ".join(opp.get("classes_matched") or []),
                    ", ".join(opp.get("pdms_matched") or []),
                    (opp.get("objeto") or "").replace("\n", " "),
                    opp.get("url_pncp", ""),
                ]
            )
        return buf.getvalue().encode("utf-8-sig")
