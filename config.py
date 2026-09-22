# -*- coding: utf-8 -*-
"""
Configuração central do projeto "Painel eleitores jovens x abstenção".
Todos os caminhos são relativos a esta pasta (nunca absolutos, nunca com acento).
"""
from pathlib import Path

BASE = Path(__file__).resolve().parent            # .../painel eleitores jovens abs
RAIZ = BASE.parent                                # .../Pre campanha flavio 2026

# --- pastas do projeto -------------------------------------------------------
DIR_BRUTOS      = BASE / "dados_brutos"
DIR_ZIPS        = DIR_BRUTOS / "zips"
DIR_EXTRAIDOS   = DIR_BRUTOS / "extraidos"
DIR_FILTRADOS   = DIR_BRUTOS / "filtrados"
DIR_CACHE       = DIR_BRUTOS / "cache"
DIR_MANUAL      = DIR_BRUTOS / "manual"
DIR_PROCESSADOS = BASE / "dados_processados"
DIR_SAIDA       = BASE / "saida"
DIR_DASHBOARD   = BASE / "dashboard"

# --- dados já existentes no projeto-mãe --------------------------------------
SHP_BAIRROS   = RAIZ / "dados" / "dados espaciais" / "pb_setores_censitarios2020" / "PB_bairros_CD2022.shp"
SHP_SETORES   = RAIZ / "dados" / "dados espaciais" / "PB_setores_CD2022" / "PB_setores_CD2022.shp"
CSV_VOTACAO_2024 = RAIZ / "dados" / "eleitorais" / "votacao_secao_2024_PB.csv"
XLSX_LINKADOR = RAIZ / "dados" / "linkador_bases.xlsx"

# --- municípios: CD_MUNICIPIO (TSE) -> (CD_MUN IBGE, nome, bloco) -------------
MUNICIPIOS = {
    20516: (2507507, "João Pessoa",    "RMJP"),
    19372: (2501807, "Bayeux",         "RMJP"),
    21750: (2513703, "Santa Rita",     "RMJP"),
    19658: (2503209, "Cabedelo",       "RMJP"),
    19933: (2504603, "Conde",          "RMJP"),
    19810: (2504009, "Campina Grande", "CG"),
}
CD_TSE = list(MUNICIPIOS.keys())
CD_IBGE = {v[0]: k for k, v in MUNICIPIOS.items()}          # IBGE -> TSE
NOME_MUN = {k: v[1] for k, v in MUNICIPIOS.items()}
BLOCO_MUN = {k: v[2] for k, v in MUNICIPIOS.items()}
BLOCOS = {"RMJP": [k for k, v in MUNICIPIOS.items() if v[2] == "RMJP"],
          "CG":   [k for k, v in MUNICIPIOS.items() if v[2] == "CG"]}
MUN_2TURNO_2024 = [20516, 19810]                           # JP e CG

# CONFIRMADO 16/09/2026: o arquivo "detalhe_votacao_secao_2024" inclui também a
# Eleição Suplementar de Cabedelo (CD_ELEICAO 6265, 12/04/2026, decorrente de
# anulação judicial do pleito de 2024) misturada com a eleição ordinária.
# Usar SEMPRE este filtro em CD_ELEICAO para manter só a eleição municipal ordinária.
CD_ELEICAO_ORDINARIA_1T = 619   # 06/10/2024, todos os 6 municípios
CD_ELEICAO_ORDINARIA_2T = 620   # 27/10/2024, só JP e CG
CD_ELEICAO_ORDINARIA = [CD_ELEICAO_ORDINARIA_1T, CD_ELEICAO_ORDINARIA_2T]

# --- parâmetros analíticos ----------------------------------------------------
FAIXA_JOVEM = (16, 29)
PRESETS = {                    # nome -> (idade_min, idade_max) inclusivas
    "16_29": (16, 29),
    "30_39": (30, 39),
    "40_49": (40, 49),
    "50_59": (50, 59),
    "60_mais": (60, 200),
}
K_VIZINHOS = 6
PERMUTACOES = 999
SEED = 42
ALPHA = 0.05
CRS_METRICO = 31985            # SIRGAS 2000 / UTM 25S
CRS_GEO = 4326
BBOX_PB = {"lat": (-8.4, -5.9), "lon": (-38.9, -34.7)}

# --- fontes TSE ----------------------------------------------------------------
CDN = "https://cdn.tse.jus.br/estatistica/sead/odsele"
PORTAL = "https://dadosabertos.tse.jus.br/dataset"
FONTES = {
    # id: dict(url, pagina, nacional, colunas essenciais)
    "C_detalhe_2024": dict(
        arquivo="detalhe_votacao_secao_2024.zip",
        url=f"{CDN}/detalhe_votacao_secao/detalhe_votacao_secao_2024.zip",
        pagina=f"{PORTAL}/resultados-2024",
        nacional=True,  # confirmado: arquivo nacional, sem sufixo de UF (16/09/2026)
        colunas=["NR_TURNO", "CD_MUNICIPIO", "NR_ZONA", "NR_SECAO", "NR_LOCAL_VOTACAO",
                 "DS_CARGO", "QT_APTOS", "QT_COMPARECIMENTO", "QT_ABSTENCOES"]),
    "A_locais_2024": dict(
        arquivo="eleitorado_local_votacao_2024.zip",
        url=f"{CDN}/eleitorado_locais_votacao/eleitorado_local_votacao_2024.zip",
        pagina=f"{PORTAL}/eleitorado-2024",
        nacional=True,
        colunas=["NR_TURNO", "SG_UF", "CD_MUNICIPIO", "NR_ZONA", "NR_SECAO", "NR_LOCAL_VOTACAO",
                 "NM_LOCAL_VOTACAO", "DS_ENDERECO", "NM_BAIRRO", "NR_CEP",
                 "NR_LATITUDE", "NR_LONGITUDE", "QT_ELEITOR_SECAO"]),
    "B_perfil_2026": dict(
        arquivo="perfil_eleitor_secao_2026_PB.zip",
        url=f"{CDN}/perfil_eleitor_secao/perfil_eleitor_secao_2026_PB.zip",
        pagina=f"{PORTAL}/eleitorado-2026",
        nacional=False,
        fallback=f"{CDN}/perfil_eleitor_secao/perfil_eleitor_secao_ATUAL_PB.zip",
        colunas=["CD_MUNICIPIO", "NR_ZONA", "NR_SECAO", "NR_LOCAL_VOTACAO",
                 "CD_FAIXA_ETARIA", "DS_FAIXA_ETARIA", "QT_ELEITORES"]),
    "B2_locais_2026": dict(
        arquivo="eleitorado_local_votacao_2026.zip",
        url=f"{CDN}/eleitorado_locais_votacao/eleitorado_local_votacao_2026.zip",
        pagina=f"{PORTAL}/eleitorado-2026",
        nacional=True,
        colunas=["NR_TURNO", "SG_UF", "CD_MUNICIPIO", "NR_ZONA", "NR_SECAO", "NR_LOCAL_VOTACAO",
                 "NM_LOCAL_VOTACAO", "DS_ENDERECO", "NM_BAIRRO", "NR_LATITUDE", "NR_LONGITUDE",
                 "QT_ELEITOR_SECAO"]),
    "D_comp_abst_2024": dict(
        arquivo="perfil_comparecimento_abstencao_2024.zip",
        url=f"{CDN}/perfil_comparecimento_abstencao/perfil_comparecimento_abstencao_2024.zip",
        pagina=f"{PORTAL}/comparecimento-e-abstencao-2024",
        nacional=True,
        pesado=True,
        # CONFIRMADO 16/09/2026: este arquivo é agregado por município x zona
        # (sem NR_SECAO nem NR_LOCAL_VOTACAO) - abstenção jovem só existe no nível de zona.
        colunas=["NR_TURNO", "SG_UF", "CD_MUNICIPIO", "NR_ZONA",
                 "CD_FAIXA_ETARIA", "DS_FAIXA_ETARIA", "QT_APTOS", "QT_COMPARECIMENTO", "QT_ABSTENCAO"]),
}

# --- leitura TSE ----------------------------------------------------------------
TSE_ENCODING = "latin1"
TSE_SEP = ";"
TSE_NA = ["#NULO#", "#NE#", "#NULO", "#NE", ""]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/128.0 Safari/537.36")

# --- cores LISA (padrão dos relatórios anteriores) -----------------------------
CORES_LISA = {"HH": "#B2182B", "LL": "#2166AC", "LH": "#67A9CF", "HL": "#EF8A62", "NS": "#cccccc"}
