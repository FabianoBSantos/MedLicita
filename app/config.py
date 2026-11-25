"""Configurações, tabelas de domínio PNCP/CATMAT e catálogo médico-hospitalar."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
_default_data_dir = "/tmp/medlicita_data" if os.getenv("VERCEL") else str(BASE_DIR / "data")
DATA_DIR = Path(os.getenv("MEDLICITA_DATA_DIR", _default_data_dir))
DB_PATH = DATA_DIR / "medlicita.db"

# Conexão PostgreSQL (Neon / Vercel Storage) — se ausente, usa SQLite automaticamente
DATABASE_URL = (
    os.getenv("DATABASE_URL")
    or os.getenv("POSTGRES_URL")
    or os.getenv("NEON_DATABASE_URL")
    or ""
).strip()

# Endpoints oficiais das APIs governamentais brasileiras
PNCP_SEARCH_URL = "https://pncp.gov.br/api/search/"
PNCP_CONSULTA_BASE = "https://pncp.gov.br/api/consulta/v1"
PNCP_INTEGRACAO_BASE = "https://pncp.gov.br/api/pncp/v1"
COMPRAS_GOV_BASE = "https://dadosabertos.compras.gov.br"

HTTP_TIMEOUT = 22.0
HTTP_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Referer": "https://pncp.gov.br/app/editais",
}

# Principais Classes CATMAT (Grupo 65 - Equipamentos e Artigos Médicos, Dentários e Veterinários + Laboratório)
MEDICAL_CLASSES = [
    {
        "codigoClasse": 6515,
        "codigoGrupo": 65,
        "nomeClasse": "Instrumentos, equipamentos e suprimentos médicos e cirúrgicos",
        "resumo": "Monitores, ventiladores pulmonares, bisturis, cateteres, seringas, desfibriladores, bombas de infusão, endoscópios e instrumental cirúrgico.",
        "keywords": [
            "equipamento medico",
            "equipamento hospitalar",
            "material medico hospitalar",
            "monitor multiparametro",
            "ventilador pulmonar",
            "bisturi eletrico",
            "desfibrilador",
            "bomba de infusao",
            "cateter",
            "instrumental cirurgico",
        ],
        "pdms_destaque": [
            {"codigoPdm": 15221, "nomePdm": "MONITOR MULTIPARÂMETRO"},
            {"codigoPdm": 16903, "nomePdm": "VENTILADOR PULMONAR"},
            {"codigoPdm": 14191, "nomePdm": "DESFIBRILADOR / CARDIOVERSOR"},
            {"codigoPdm": 10305, "nomePdm": "BOMBA DE INFUSÃO"},
            {"codigoPdm": 11521, "nomePdm": "BISTURI ELÉTRICO"},
            {"codigoPdm": 10855, "nomePdm": "OXÍMETRO DE PULSO"},
            {"codigoPdm": 11859, "nomePdm": "ELETROCARDIÓGRAFO"},
            {"codigoPdm": 14517, "nomePdm": "APARELHO DE ANESTESIA"},
            {"codigoPdm": 13562, "nomePdm": "CATETER INTRAVENOSO"},
            {"codigoPdm": 12490, "nomePdm": "SERINGA DESCARTÁVEL"},
            {"codigoPdm": 16125, "nomePdm": "LUVA PARA PROCEDIMENTO NÃO CIRÚRGICO"},
            {"codigoPdm": 19518, "nomePdm": "VIDEOLAPAROSCÓPIO / ENDOSCÓPIO"},
        ],
    },
    {
        "codigoClasse": 6525,
        "codigoGrupo": 65,
        "nomeClasse": "Equipamentos e suprimentos de raios-X de uso médico, dentário e veterinário",
        "resumo": "Aparelhos de Raio-X fixo e móvel, arco cirúrgico (C-Arm), tomógrafos, mamógrafos, ultrassom diagnóstico, ressonância magnética e detectores DR.",
        "keywords": [
            "raio x",
            "raios x",
            "radiografia",
            "tomografo",
            "mamografo",
            "ultrassom",
            "ultrassonografia",
            "arco cirurgico",
            "ressonancia magnetica",
            "diagnostico por imagem",
        ],
        "pdms_destaque": [
            {"codigoPdm": 17850, "nomePdm": "APARELHO RAIO X"},
            {"codigoPdm": 18215, "nomePdm": "APARELHO RAIO X MÓVEL"},
            {"codigoPdm": 17854, "nomePdm": "ARCO CIRÚRGICO"},
            {"codigoPdm": 18412, "nomePdm": "TOMÓGRAFO COMPUTADORIZADO"},
            {"codigoPdm": 17910, "nomePdm": "APARELHO ULTRASSONOGRAFIA"},
            {"codigoPdm": 17865, "nomePdm": "MAMÓGRAFO"},
            {"codigoPdm": 18620, "nomePdm": "DETECTOR DIGITAL RADIOGRAFIA (DR)"},
            {"codigoPdm": 18305, "nomePdm": "AVENTAL PLUMBÍFERO"},
        ],
    },
    {
        "codigoClasse": 6530,
        "codigoGrupo": 65,
        "nomeClasse": "Mobiliário, equipamentos, utensílios e suprimentos hospitalares",
        "resumo": "Camas hospitalares elétricas/UTI, macas, focos cirúrgicos, mesas cirúrgicas, autoclaves, lavadoras termodesinfectoras e carros de emergência.",
        "keywords": [
            "cama hospitalar",
            "mesa cirurgica",
            "foco cirurgico",
            "autoclave hospitalar",
            "maca hospitalar",
            "mobiliario hospitalar",
            "carro de emergencia",
            "esterilizacao hospitalar",
        ],
        "pdms_destaque": [
            {"codigoPdm": 11214, "nomePdm": "CAMA HOSPITALAR"},
            {"codigoPdm": 14412, "nomePdm": "MESA CIRÚRGICA"},
            {"codigoPdm": 13920, "nomePdm": "FOCO CIRÚRGICO"},
            {"codigoPdm": 10940, "nomePdm": "AUTOCLAVE HOSPITALAR"},
            {"codigoPdm": 12780, "nomePdm": "MACA HOSPITALAR"},
            {"codigoPdm": 13315, "nomePdm": "CARRO DE EMERGÊNCIA"},
        ],
    },
    {
        "codigoClasse": 6510,
        "codigoGrupo": 65,
        "nomeClasse": "Materiais cirúrgicos para curativos",
        "resumo": "Gaze estéril, ataduras, curativos hidrocoloides, compressas cirúrgicas, esparadrapos, fitas microporosas e curativos antimicrobianos.",
        "keywords": [
            "curativo",
            "compressa de gaze",
            "atadura",
            "curativo hidrocoloide",
            "material de curativo",
            "fita cirurgica",
        ],
        "pdms_destaque": [
            {"codigoPdm": 10415, "nomePdm": "COMPRESSA GAZE"},
            {"codigoPdm": 11902, "nomePdm": "CURATIVO HIDROCOLÓIDE"},
            {"codigoPdm": 10220, "nomePdm": "ATADURA CREPOM"},
            {"codigoPdm": 12610, "nomePdm": "ESPARADRAPO / FITA MICROPOROSA"},
        ],
    },
    {
        "codigoClasse": 6505,
        "codigoGrupo": 65,
        "nomeClasse": "Drogas e medicamentos",
        "resumo": "Medicamentos hospitalares, anestésicos, antibióticos, hemoderivados, contrastes radiológicos e soluções parenterais.",
        "keywords": [
            "medicamentos",
            "contraste radiologico",
            "anestesico",
            "solucao parenteral",
            "insumos farmaceuticos",
        ],
        "pdms_destaque": [
            {"codigoPdm": 10012, "nomePdm": "MEIO DE CONTRASTE RADIOLÓGICO"},
            {"codigoPdm": 10185, "nomePdm": "SOLUÇÃO FISIOLÓGICA"},
            {"codigoPdm": 10540, "nomePdm": "ANESTÉSICO INJETÁVEL"},
        ],
    },
    {
        "codigoClasse": 6520,
        "codigoGrupo": 65,
        "nomeClasse": "Instrumentos, equipamentos e suprimentos dentários",
        "resumo": "Consultórios odontológicos, cadeiras odontológicas, raio-X odontológico, fotopolimerizadores, turbinas e autoclaves odontológicas.",
        "keywords": [
            "equipamento odontologico",
            "cadeira odontologica",
            "raio x odontologico",
            "consultorio odontologico",
            "material odontologico",
        ],
        "pdms_destaque": [
            {"codigoPdm": 15810, "nomePdm": "CONSULTÓRIO ODONTOLÓGICO"},
            {"codigoPdm": 15945, "nomePdm": "APARELHO RAIO X ODONTOLÓGICO"},
            {"codigoPdm": 15620, "nomePdm": "FOTOPOLIMERIZADOR"},
        ],
    },
    {
        "codigoClasse": 6550,
        "codigoGrupo": 65,
        "nomeClasse": "Substâncias para diagnóstico in vitro, reagentes, conjuntos e jogos para teste",
        "resumo": "Reagentes laboratoriais, kits diagnóstico in vitro, testes rápidos, hematologia, bioquímica clínica e biologia molecular (PCR).",
        "keywords": [
            "diagnostico in vitro",
            "reagente laboratorial",
            "teste rapido",
            "hematologia",
            "bioquimica clinica",
            "kit diagnostico",
        ],
        "pdms_destaque": [
            {"codigoPdm": 19110, "nomePdm": "REAGENTE PARA DIAGNÓSTICO CLÍNICO"},
            {"codigoPdm": 19240, "nomePdm": "TESTE RÁPIDO DIAGNÓSTICO"},
            {"codigoPdm": 19380, "nomePdm": "CONJUNTO REAGENTES HEMATOLOGIA"},
        ],
    },
    {
        "codigoClasse": 6540,
        "codigoGrupo": 65,
        "nomeClasse": "Instrumentos, equipamentos e suprimentos oftalmológicos",
        "resumo": "Lâmpadas de fenda, facoemulsificadores, tonômetros, microscópios cirúrgicos oftalmológicos, lentes intraoculares e autorrefratores.",
        "keywords": [
            "equipamento oftalmologico",
            "lente intraocular",
            "facoemulsificador",
            "lampada de fenda",
            "oftalmologia",
        ],
        "pdms_destaque": [
            {"codigoPdm": 17120, "nomePdm": "LÂMPADA DE FENDA"},
            {"codigoPdm": 17240, "nomePdm": "FACOEMULSIFICADOR"},
            {"codigoPdm": 17350, "nomePdm": "LENTE INTRAOCULAR"},
        ],
    },
    {
        "codigoClasse": 6545,
        "codigoGrupo": 65,
        "nomeClasse": "Jogos, conjuntos e estojos médicos de campanha",
        "resumo": "Kits de primeiros socorros, estojos cirúrgicos completos, kits de atendimento pré-hospitalar (SAMU) e imobilização.",
        "keywords": [
            "kit primeiros socorros",
            "atendimento pre hospitalar",
            "prancha imobilizacao",
            "estojo medico",
        ],
        "pdms_destaque": [
            {"codigoPdm": 17610, "nomePdm": "ESTOJO PRIMEIROS SOCORROS"},
            {"codigoPdm": 17680, "nomePdm": "CONJUNTO IMOBILIZAÇÃO RESGATE"},
        ],
    },
    {
        "codigoClasse": 6640,
        "codigoGrupo": 66,
        "nomeClasse": "Equipamentos e artigos de laboratório",
        "resumo": "Centrífugas laboratoriais, microscópios, analisadores hematológicos, cabines de segurança biológica, pipetas e estufas.",
        "keywords": [
            "equipamento de laboratorio",
            "centrifuga laboratorial",
            "microscopio",
            "analisador hematologico",
            "cabine seguranca biologica",
        ],
        "pdms_destaque": [
            {"codigoPdm": 14820, "nomePdm": "CENTRÍFUGA LABORATORIAL"},
            {"codigoPdm": 14950, "nomePdm": "MICROSCÓPIO BIOLÓGICO"},
            {"codigoPdm": 15110, "nomePdm": "ANALISADOR AUTOMÁTICO BIOQUÍMICA"},
        ],
    },
]

MEDICAL_CLASSES_MAP = {c["codigoClasse"]: c for c in MEDICAL_CLASSES}

# Principais Classes/Grupos CATSER para Serviços Médico-Hospitalares
MEDICAL_SERVICE_CLASSES = [
    {
        "codigoClasse": 9311,
        "codigoGrupo": 931,
        "nomeClasse": "Serviços Hospitalares (Exames, Imagem, UTI, Hemodiálise)",
        "resumo": "Prestação de serviços hospitalares, exames de imagem (tomografia, ressonância, raio-X), telerradiologia, hemodiálise e análises clínicas.",
        "keywords": [
            "servico hospitalar",
            "telerradiologia",
            "exames de imagem",
            "hemodialise",
            "tomografia computadorizada",
            "analises clinicas",
        ],
        "servicos_destaque": [
            {"codigoServico": 5703, "nomeServico": "DIAGNOSE E TERAPIA - TOMOGRAFIA COMPUTADORIZADA"},
            {"codigoServico": 5487, "nomeServico": "ANÁLISE CLÍNICA, ANATOMIA PATOLÓGICA E CITOPATOLOGIA"},
            {"codigoServico": 6203, "nomeServico": "NEFROLOGIA - HEMODIÁLISE"},
            {"codigoServico": 6270, "nomeServico": "NEFROLOGIA - HEMODIÁLISE CRÔNICA"},
            {"codigoServico": 5924, "nomeServico": "EXAME DE OTORRINOLARINGOLOGIA"},
        ],
    },
    {
        "codigoClasse": 9312,
        "codigoGrupo": 931,
        "nomeClasse": "Serviços Médicos e Odontológicos (Plantões, Cirurgias, Especialidades)",
        "resumo": "Contratação de serviços médicos especializados, plantões em pronto-socorro/UTI, anestesiologia, radiologia médica e odontologia.",
        "keywords": [
            "servicos medicos",
            "plantao medico",
            "anestesiologia",
            "radiologia medica",
            "servicos odontologicos",
        ],
        "servicos_destaque": [
            {"codigoServico": 8818, "nomeServico": "MEDICINA DO TRABALHO - PERÍCIA / SERVIÇO MÉDICO"},
        ],
    },
    {
        "codigoClasse": 9319,
        "codigoGrupo": 931,
        "nomeClasse": "Outros Serviços de Saúde Humana (Ambulância, Esterilização, Enfermagem)",
        "resumo": "Remoção e transporte de pacientes (UTI móvel/ambulância), esterilização de materiais médico-hospitalares (CME), enfermagem e fisioterapia.",
        "keywords": [
            "esterilizacao hospitalar",
            "transporte de pacientes",
            "ambulancia uti movel",
            "servicos de enfermagem",
            "servicos de saude",
        ],
        "servicos_destaque": [],
    },
    {
        "codigoClasse": 8715,
        "codigoGrupo": 871,
        "nomeClasse": "Engenharia Clínica e Manutenção de Equipamentos Médico-Hospitalares",
        "resumo": "Manutenção preventiva e corretiva de equipamentos biomédicos, raio-X, tomógrafos, ultrassons, ventiladores pulmonares, autoclaves e microscópios.",
        "keywords": [
            "manutencao equipamento hospitalar",
            "engenharia clinica",
            "manutencao equipamento medico",
            "manutencao raio x",
            "manutencao preventiva corretiva hospitalar",
        ],
        "servicos_destaque": [
            {"codigoServico": 12742, "nomeServico": "MANUTENÇÃO EM MICROSCÓPIO ÓPTICO"},
            {"codigoServico": 1996, "nomeServico": "MANUTENÇÃO / INSTALAÇÃO INSTRUMENTAÇÃO DE CONTROLE"},
        ],
    },
    {
        "codigoClasse": 7323,
        "codigoGrupo": 732,
        "nomeClasse": "Locação / Comodato de Equipamentos e Mobiliário Hospitalar",
        "resumo": "Locação de equipamentos médico-hospitalares, camas hospitalares, ventiladores, concentradores de oxigênio, torres de vídeo e equipamentos de laboratório.",
        "keywords": [
            "locacao equipamento hospitalar",
            "locacao equipamento medico",
            "locacao mobiliario hospitalar",
            "locacao equipamento laboratorio",
            "locacao concentrador oxigenio",
        ],
        "servicos_destaque": [
            {"codigoServico": 20877, "nomeServico": "LOCAÇÃO DE MOBILIÁRIO HOSPITALAR"},
            {"codigoServico": 14206, "nomeServico": "LOCAÇÃO DE EQUIPAMENTO DE LABORATÓRIO"},
        ],
    },
    {
        "codigoClasse": 8356,
        "codigoGrupo": 835,
        "nomeClasse": "Calibração, Qualificação Térmica e Ensaios Laboratoriais",
        "resumo": "Calibração rastreável RBC de equipamentos médico-hospitalares, qualificação térmica de autoclaves/câmaras frias, dosimetria e controle de qualidade.",
        "keywords": [
            "calibracao equipamento hospitalar",
            "qualificacao termica autoclave",
            "dosimetria radiologica",
            "controle qualidade laboratorio",
            "calibracao equipamento medico",
        ],
        "servicos_destaque": [
            {"codigoServico": 19127, "nomeServico": "CONTROLE QUALIDADE - LABORATÓRIO"},
            {"codigoServico": 18830, "nomeServico": "LABORATÓRIO - ANÁLISE QUÍMICA"},
            {"codigoServico": 20737, "nomeServico": "LABORATÓRIO - ANÁLISE BIOLÓGICA / MONITORAMENTO SANITÁRIO"},
        ],
    },
    {
        "codigoClasse": 9422,
        "codigoGrupo": 942,
        "nomeClasse": "Coleta, Tratamento e Destinação de Resíduos de Saúde (RSS)",
        "resumo": "Coleta especializada, transporte, tratamento (autoclave/incineração) e destinação final de resíduos de serviços de saúde (lixo hospitalar).",
        "keywords": [
            "residuos servicos de saude",
            "residuos hospitalares",
            "coleta lixo hospitalar",
            "tratamento residuos saude",
        ],
        "servicos_destaque": [],
    },
]

MEDICAL_SERVICE_CLASSES_MAP = {c["codigoClasse"]: c for c in MEDICAL_SERVICE_CLASSES}

# Presets populares de códigos CATMAT para Pesquisa de Preços (Compras.gov.br)
PRICE_BENCHMARK_PRESETS = [
    {"codigo": 279863, "nome": "Conjunto Diálise Peritoneal (Ao Vivo)", "classe": 6515},
    {"codigo": 443435, "nome": "Monitor Multiparâmetro Hospitalar", "classe": 6515},
    {"codigo": 456468, "nome": "Aparelho Raio X Fixo Digital", "classe": 6525},
    {"codigo": 441982, "nome": "Ventilador Pulmonar Microprocessado UTI", "classe": 6515},
    {"codigo": 438105, "nome": "Bomba de Infusão Volumétrica", "classe": 6515},
    {"codigo": 435912, "nome": "Desfibrilador / Cardioversor Bifásico", "classe": 6515},
    {"codigo": 449210, "nome": "Aparelho de Ultrassonografia Diagnóstica", "classe": 6525},
    {"codigo": 439840, "nome": "Cama Hospitalar Elétrica tipo Fowler / UTI", "classe": 6530},
    {"codigo": 428115, "nome": "Autoclave Hospitalar Horizontal a Vapor", "classe": 6530},
    {"codigo": 439022, "nome": "Luva para Procedimento Não Cirúrgico", "classe": 6515},
]

# Presets populares de códigos CATSER para Pesquisa de Preços de Serviços
SERVICE_PRICE_BENCHMARK_PRESETS = [
    {"codigo": 8818, "nome": "Medicina do Trabalho / Perícia Médica", "grupo": 931},
    {"codigo": 5703, "nome": "Exame de Tomografia Computadorizada", "grupo": 931},
    {"codigo": 5487, "nome": "Análises Clínicas e Anatomia Patológica", "grupo": 931},
    {"codigo": 6203, "nome": "Nefrologia — Hemodiálise", "grupo": 931},
    {"codigo": 12742, "nome": "Manutenção em Microscópio Óptico", "grupo": 871},
    {"codigo": 20877, "nome": "Locação de Mobiliário Hospitalar", "grupo": 732},
    {"codigo": 14206, "nome": "Locação de Equipamento de Laboratório", "grupo": 732},
    {"codigo": 19127, "nome": "Controle de Qualidade Laboratorial", "grupo": 835},
]

MODALIDADES_PNCP = {
    1: "Leilão - Eletrônico",
    2: "Diálogo Competitivo",
    3: "Concurso",
    4: "Concorrência - Eletrônica",
    5: "Concorrência - Presencial",
    6: "Pregão - Eletrônico",
    7: "Pregão - Presencial",
    8: "Dispensa de Licitação",
    9: "Inexigibilidade",
    10: "Manifestação de Interesse",
    11: "Pré-qualificação",
    12: "Credenciamento",
    13: "Leilão - Presencial",
}

UFS_BRASIL = [
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO",
    "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI", "PR",
    "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO",
]

PIPELINE_STAGES = [
    "prospeccao",
    "analise_tecnica",
    "apto_disputa",
    "proposta_enviada",
    "descartada",
]
