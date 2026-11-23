"""Testes assíncronos de verificação da API MedLicita (Classe 6515, texto Raio X, preços, pipeline e exportação)."""
import asyncio
import httpx

from app.database import init_db
from app.main import app


async def run_tests() -> None:
    init_db()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Health & Metadata
        r = await client.get("/api/health")
        assert r.status_code == 200 and r.json()["status"] == "ok", r.text

        r = await client.get("/api/metadata")
        assert r.status_code == 200
        meta = r.json()
        assert "SP" in meta["ufs"]
        assert len(meta["modalidades"]) >= 10

        # 2. Catálogo CATMAT (Classe 6515 e busca por texto Raio X)
        r = await client.get("/api/catalog/classes?codigo_grupo=65&live=false")
        assert r.status_code == 200
        classes = r.json()["classes"]
        codes = {c["codigoClasse"] for c in classes}
        assert 6515 in codes and 6525 in codes

        r = await client.get("/api/catalog/pdms?q=Raio%20X&live=false")
        assert r.status_code == 200
        pdms = r.json()["pdms"]
        assert any("RAIO X" in p["nomePdm"].upper() for p in pdms), pdms

        # 3. Busca por Classe 6515 (demo)
        r = await client.get("/api/opportunities/search?codigo_classe=6515&demo=true")
        assert r.status_code == 200
        data_6515 = r.json()
        assert data_6515["total"] >= 3
        assert all(
            "Classe 6515" in o["classes_matched"] for o in data_6515["opportunities"]
        )

        # 4. Busca por texto "Raio X" (demo)
        r = await client.get("/api/opportunities/search?q=Raio%20X&demo=true")
        assert r.status_code == 200
        data_rx = r.json()
        assert data_rx["total"] >= 2
        assert all(
            "raio x" in (o["objeto"] + " " + " ".join(o["pdms_matched"])).lower()
            for o in data_rx["opportunities"]
        )

        # 5. Detalhes de contratação (itens + editais)
        first = data_rx["opportunities"][0]
        r = await client.get(
            f"/api/opportunities/{first['cnpj']}/{first['ano']}/{first['sequencial']}/details?demo=true"
        )
        assert r.status_code == 200
        det = r.json()
        assert len(det["itens"]) >= 1
        assert len(det["arquivos"]) >= 1

        # 6. Pesquisa de Preços (CATMAT 456468 - Raio X Digital)
        r = await client.get("/api/prices/benchmark?codigo_item_catalogo=456468&demo=true")
        assert r.status_code == 200
        pr = r.json()
        assert pr["stats"]["amostras"] >= 5
        assert pr["stats"]["mediana"] > 0

        # 7. Pipeline CRM CRUD
        r = await client.post(
            "/api/pipeline",
            json={
                "opportunity_id": first["id"],
                "numero_controle_pncp": first["numero_controle_pncp"],
                "orgao_nome": first["orgao_nome"],
                "uf": first["uf"],
                "objeto": first["objeto"],
                "valor_estimado": first["valor_estimado"],
                "stage": "prospeccao",
            },
        )
        assert r.status_code == 200

        r = await client.patch(
            f"/api/pipeline/{first['id']}",
            json={"stage": "analise_tecnica", "notes": "Verificar registro ANVISA"},
        )
        assert r.status_code == 200
        assert r.json()["item"]["stage"] == "analise_tecnica"

        r = await client.delete(f"/api/pipeline/{first['id']}")
        assert r.status_code == 200

        # 8. Exportação Excel & CSV
        r = await client.get("/api/export/excel?q=Raio%20X&demo=true")
        assert r.status_code == 200
        assert len(r.content) > 1000

        r = await client.get("/api/export/csv?codigo_classe=6515&demo=true")
        assert r.status_code == 200
        assert b"Numero_Controle_PNCP" in r.content

        # 9. Serviços (CATSER): classes, catálogo, busca por tipo_objeto=servico e preços CATSER
        r = await client.get("/api/catalog/service-classes?live=false")
        assert r.status_code == 200
        srv_codes = {c["codigoClasse"] for c in r.json()["classes"]}
        assert 9311 in srv_codes and 8715 in srv_codes

        r = await client.get("/api/catalog/services?codigo_classe=9311&live=false")
        assert r.status_code == 200
        assert len(r.json()["services"]) >= 3

        r = await client.get("/api/opportunities/search?tipo_objeto=servico&demo=true")
        assert r.status_code == 200
        srv_res = r.json()
        assert srv_res["total"] >= 4
        assert all(o["tipo_objeto"] == "Serviço" for o in srv_res["opportunities"])

        r = await client.get("/api/opportunities/search?tipo_objeto=servico&codigo_classe=8715&demo=true")
        assert r.status_code == 200
        assert r.json()["total"] >= 1

        r = await client.get("/api/prices/benchmark?codigo_item_catalogo=5703&tipo_catalogo=servico&demo=true")
        assert r.status_code == 200
        assert r.json()["stats"]["amostras"] >= 5

        # 10. Frontend SPA servido na raiz
        r = await client.get("/")
        assert r.status_code == 200
        assert "Serviços (CATSER)" in r.text

    print("ALL_TESTS_PASSED")


if __name__ == "__main__":
    asyncio.run(run_tests())
