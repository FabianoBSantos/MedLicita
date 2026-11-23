# MedLicita — Radar de Licitações Médico-Hospitalares (PNCP & Compras.gov.br)

Aplicação web full-stack (FastAPI + Dashboard Web + SQLite) para **prospecção, filtragem e inteligência de licitações de materiais e equipamentos médico-hospitalares** integrada diretamente às APIs oficiais do **PNCP** e do **Portal de Dados Abertos do Compras.gov.br**.

## Arquitetura

```text
medlicita/
├── app/
│   ├── main.py                  # Entrypoint FastAPI + Static SPA + OpenAPI (/docs)
│   ├── config.py                # Endpoints Gov.br, Classes CATMAT (Grupo 65), Modalidades PNCP
│   ├── database.py              # Persistência SQLite (Cache CATMAT, Funil CRM, Monitores)
│   ├── models.py                # Schemas Pydantic
│   ├── clients/
│   │   ├── pncp_client.py       # PNCP Search (/api/search), Consulta v1 e Integração v1 (itens/editais)
│   │   └── compras_client.py    # Dados Abertos Compras.gov.br (CATMAT, Contratações 14.133, Preços)
│   ├── services/
│   │   ├── prospector.py        # Motor de busca unificada, cruzamento Classe/PDM, scoring e exportação
│   │   └── demo_data.py         # Base demonstrativa opcional (ativada apenas via toggle)
│   └── routes/
│       └── api.py               # Endpoints REST (/api/*)
├── static/
│   ├── index.html               # Dashboard Web (4 módulos)
│   ├── styles.css               # UI clínica-executiva responsiva
│   └── app.js                   # Controlador SPA
├── data/                        # Banco SQLite gerado automaticamente (medlicita.db)
├── run.py                       # Script de inicialização
└── requirements.txt
```

## Endpoints Governamentais Integrados

1. **PNCP (`pncp.gov.br`)**
   - `GET /api/search/` — Busca textual por PDM ou palavra-chave (ex.: `"Raio X"`, `"Monitor Multiparâmetro"`), filtro por UF, modalidade e status (`recebendo_proposta`).
   - `GET /api/consulta/v1/contratacoes/proposta` e `/publicacao` — Consultas estruturadas oficiais.
   - `GET /api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{sequencial}/itens` — Detalhamento de itens da licitação.
   - `GET /api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{sequencial}/arquivos` — Download direto de Editais e Termos de Referência.

2. **Compras.gov.br Dados Abertos (`dadosabertos.compras.gov.br`)**
   - `GET /modulo-material/2_consultarClasseMaterial` — Consulta de Classes CATMAT (ex.: Classe `6515`, `6525`, `6530`).
   - `GET /modulo-material/3_consultarPdmMaterial` — Consulta de PDMs (Padrão Descritivo de Material) por classe ou texto.
   - `GET /modulo-material/4_consultarItemMaterial` — Especificações técnicas e códigos CATMAT.
   - `GET /modulo-contratacoes/2_consultarItensContratacoes_PNCP_14133` — Itens de licitações da Lei 14.133 filtráveis por `codigoClasse`, `codigoPdm` e `codItemCatalogo`.
   - `GET /modulo-pesquisa-preco/1_consultarMaterial` — Histórico de preços homologados por item CATMAT (mínimo, mediana, média e máximo).

## Como Executar Localmente

```bash
cd C:\Users\Setup\.gemini\antigravity\scratch\medlicita
python run.py
```

Acesse no navegador:
- **Dashboard Web:** `http://127.0.0.1:8000`
- **Documentação Swagger (API REST):** `http://127.0.0.1:8000/docs`

## Publicação Online (Produção)

O projeto já inclui todos os manifestos de deploy (`Dockerfile`, `railway.json`, `render.yaml`, `Procfile`, compressão GZip e healthcheck em `/api/health`):

- **Railway (Recomendado):** conecte este repositório ou use o plugin do Railway para publicar com HTTPS automático. Para persistir o Funil CRM e Monitores entre deploys, monte um Volume em `/app/data`.
- **Render:** suba para o GitHub e crie um *Blueprint* apontando para `render.yaml`.
- **Docker / Google Cloud Run / VPS:**
  ```bash
  docker build -t medlicita .
  docker run -p 8000:8000 -v medlicita_data:/app/data medlicita
  ```
