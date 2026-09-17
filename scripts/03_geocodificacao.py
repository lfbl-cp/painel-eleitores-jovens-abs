# -*- coding: utf-8 -*-
"""
Etapa 3 - Geocodificação: resolve coordenadas para todos os locais conhecidos (locais 2024
+ locais que só existem em 2026, via locais_master.csv), na ordem:
  1) TSE 2024 (para quem já votava em 2024)
  2) TSE 2026 (do local casado, ou nativo para quem só existe em 2026)
  3) dados_brutos/manual/coords_manual.csv (override humano, id_local;lat;lon;fonte;obs)
  4) geocodificação online do endereço via ArcGIS World Geocoding Service, só para o que sobrar
  5) fonte_coord='ausente'

Achado de diagnóstico (16/09/2026): quando o nome de um local de votação não é único na
PB (ex.: "Câmara Municipal de Vereadores"), o geocodificador por nome+endereço pode casar
com um local de mesmo nome em OUTRO município, ignorando o contexto do endereço. Um caso
real: um local de Conde foi geocodificado a 112 km de distância, na Câmara de Sumé. Por
isso, todo candidato de geocodificação online passa por uma checagem de distância ao
centróide do próprio município antes de ser aceito (ver DIST_MAX_CENTROIDE_KM).

Achado de diagnóstico (16/09/2026, #2): a etapa usava só os locais de 2024 como universo de
análise, então qualquer local de votação novo em 2026 (sem numeração igual em 2024) era
descartado silenciosamente — cerca de 4% do eleitorado 2026 (45 mil pessoas nos 6
municípios) não entrava em nenhum mapa, KPI ou escore. Agora o universo parte de
locais_master.csv (2024 ∪ 2026); locais só de 2026 entram com abstenção 2024 nula.

Gera dados_processados/locais_geo.csv e imprime cobertura por município.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from importlib.util import spec_from_file_location, module_from_spec

_spec = spec_from_file_location("utils00", Path(__file__).parent / "00_utils.py")
utils = module_from_spec(_spec)
_spec.loader.exec_module(utils)
log = utils.log

DIST_MAX_CENTROIDE_KM = 40  # maior município (Santa Rita) tem ~15 km do centróide à borda


def dist_km(lat1, lon1, lat2, lon2):
    """Distância aproximada (equirretangular), suficiente para uma checagem de sanidade."""
    r = 6371.0
    dlat = np.radians(lat2 - lat1)
    dlon = np.radians(lon2 - lon1) * np.cos(np.radians((lat1 + lat2) / 2))
    return r * np.sqrt(dlat ** 2 + dlon ** 2)


def carregar_centroides_municipios() -> dict:
    """cd_mun_tse -> (lat, lon) do centróide, a partir da malha de setores censitários."""
    import geopandas as gpd
    s = gpd.read_file(cfg.SHP_SETORES, columns=["CD_MUN", "geometry"])
    cents = {}
    for cd_ibge_str, grupo in s.groupby("CD_MUN"):
        cd_ibge = int(cd_ibge_str)
        if cd_ibge not in cfg.CD_IBGE:
            continue
        c = grupo.union_all().centroid if hasattr(grupo, "union_all") else grupo.unary_union.centroid
        cents[cfg.CD_IBGE[cd_ibge]] = (c.y, c.x)
    return cents


def carregar_manual() -> pd.DataFrame:
    p = cfg.DIR_MANUAL / "coords_manual.csv"
    if not p.exists():
        cols = ["id_local", "lat", "lon", "fonte", "obs"]
        pd.DataFrame(columns=cols).to_csv(p, index=False, encoding="utf-8")
        log(f"criado modelo vazio em {p} (preencha manualmente se precisar)")
        return pd.DataFrame(columns=["id_local", "lat", "lon"])
    m = pd.read_csv(p, dtype=str)
    if len(m) == 0:
        return pd.DataFrame(columns=["id_local", "lat", "lon"])
    m["lat"] = pd.to_numeric(m["lat"], errors="coerce")
    m["lon"] = pd.to_numeric(m["lon"], errors="coerce")
    return m[["id_local", "lat", "lon"]]


# Mesma padronização de abreviações usada em C:\Users\felip\Documents\Geoprocessamento R
# (geocodificacao_locais_votacao.R e geodocificacao igrejas rj.R), para manter consistência
# metodológica entre os projetos do usuário.
_ABREVIACOES = [
    (r"\bAV\.?\b", "AVENIDA"), (r"\bR\.?\b", "RUA"), (r"\bTV\.?\b", "TRAVESSA"),
    (r"\bROD\.?\b", "RODOVIA"), (r"\bP[ÇC]\.?\b", "PRAÇA"), (r"\bESTR\.?\b", "ESTRADA"),
    (r"\bDR\.?\b", "DOUTOR"), (r"\bPE\.?\b", "PADRE"), (r"\bPROF\.?\b", "PROFESSOR"),
]


def padronizar_endereco(nm_local: str, ds_endereco: str, nm_municipio: str) -> str:
    import re
    partes = [p for p in [nm_local, ds_endereco, f"{nm_municipio}, Paraíba, Brasil"] if p and str(p) != "nan"]
    endereco = ", ".join(str(p) for p in partes).upper()
    for padrao, completo in _ABREVIACOES:
        endereco = re.sub(padrao, completo, endereco)
    endereco = re.sub(r"\s+", " ", endereco).strip()
    return endereco


def geocodificar_arcgis(enderecos: pd.DataFrame, centroides: dict, limite: int = 60) -> dict:
    """Geocodifica no máximo `limite` endereços via ArcGIS World Geocoding Service
    (mesmo provedor e mesma padronização de endereço usados em
    C:\\Users\\felip\\Documents\\Geoprocessamento R, via tidygeocoder::geocode(method='arcgis')).
    Retorna {id_local: (lat, lon)} apenas para candidatos dentro do bbox da PB E a menos de
    DIST_MAX_CENTROIDE_KM do centróide do próprio município (evita aceitar um local de mesmo
    nome geocodificado em outro município, como aconteceu com uma Câmara Municipal)."""
    import requests

    resultado = {}
    alvo = enderecos.head(limite)
    if len(alvo) == 0:
        return resultado
    log(f"geocodificação online: tentando {len(alvo)} endereços via ArcGIS World Geocoding Service...")
    url = "https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates"
    for _, row in alvo.iterrows():
        endereco = padronizar_endereco(row["NM_LOCAL_VOTACAO"], row["DS_ENDERECO"], row["NM_MUNICIPIO"])
        try:
            r = requests.get(url, params={"SingleLine": endereco, "f": "json",
                                           "outFields": "Match_addr,Addr_type",
                                           "maxLocations": 1}, timeout=20)
            js = r.json()
            candidatos = js.get("candidates", [])
            if candidatos:
                c0 = candidatos[0]
                lon, lat = c0["location"]["x"], c0["location"]["y"]
                score = c0.get("score", 0)
                cd_mun = int(row["CD_MUNICIPIO"])
                dist = None
                if cd_mun in centroides:
                    clat, clon = centroides[cd_mun]
                    dist = dist_km(lat, lon, clat, clon)
                dentro_bbox = (cfg.BBOX_PB["lat"][0] <= lat <= cfg.BBOX_PB["lat"][1] and
                                cfg.BBOX_PB["lon"][0] <= lon <= cfg.BBOX_PB["lon"][1])
                if score >= 60 and dentro_bbox and (dist is None or dist <= DIST_MAX_CENTROIDE_KM):
                    resultado[row["id_local"]] = (lat, lon)
                elif dist is not None and dist > DIST_MAX_CENTROIDE_KM:
                    log(f"  candidato REJEITADO (score={score}, {dist:.0f} km do centróide do "
                        f"município — provável casamento com local de mesmo nome em outro "
                        f"município) para '{endereco}'")
                else:
                    log(f"  candidato descartado (score={score}) para '{endereco}'")
        except Exception as e:
            log(f"  falha ao geocodificar '{endereco}': {e}")
    log(f"geocodificação online: {len(resultado)}/{len(alvo)} endereços resolvidos (ArcGIS)")
    return resultado


def main(usar_online: bool = False, limite_online: int = 60):
    utils.garantir_pastas()
    master = pd.read_csv(cfg.DIR_PROCESSADOS / "locais_master.csv", dtype={"id_local": str, "id_local_2026": str})
    manual = carregar_manual()

    # Universo = locais_master (2024 ∪ 2026). Para quem só existe em 2026 ("novo_2026"),
    # os campos "nativos" de 2024 vêm vazios — usamos os equivalentes 2026 como identidade.
    # CD_MUNICIPIO/NR_ZONA/NR_LOCAL_VOTACAO chegam como float (NaN em algum dos lados força
    # isso no CSV) — volta para string de inteiro para não virar "19372.0" no resultado.
    def coalesce_num_str(a, b):
        return a.fillna(b).astype(float).astype("Int64").astype(str)

    df = master.copy()
    df["CD_MUNICIPIO"] = coalesce_num_str(df["CD_MUNICIPIO_x"], df["CD_MUNICIPIO_y"])
    df["NR_ZONA"] = coalesce_num_str(df["NR_ZONA_x"], df["NR_ZONA_y"])
    df["NR_LOCAL_VOTACAO"] = coalesce_num_str(df["NR_LOCAL_VOTACAO_x"], df["NR_LOCAL_VOTACAO_y"])
    df["NM_LOCAL_VOTACAO"] = df["NM_LOCAL_VOTACAO"].fillna(df["NM_LOCAL_VOTACAO_2026"])
    df["DS_ENDERECO"] = df["DS_ENDERECO"].fillna(df["DS_ENDERECO_2026"])
    df["NM_BAIRRO"] = df["NM_BAIRRO_x"].fillna(df["NM_BAIRRO_y"])

    df["lat_final"] = df["lat"]
    df["lon_final"] = df["lon"]
    df["fonte_coord"] = np.where(df["lat"].notna(), "tse2024", "ausente")

    # 2) fallback TSE 2026 (local casado sem coordenada em 2024, ou local que só existe em 2026)
    falta = df["lat_final"].isna() & df["lat_2026"].notna()
    df.loc[falta, "lat_final"] = df.loc[falta, "lat_2026"]
    df.loc[falta, "lon_final"] = df.loc[falta, "lon_2026"]
    df.loc[falta, "fonte_coord"] = "tse2026"
    log(f"preenchidos via TSE 2026: {falta.sum()}")

    # 3) manual
    if len(manual):
        df = df.merge(manual, on="id_local", how="left", suffixes=("", "_man"))
        falta = df["lat_final"].isna() & df["lat_man"].notna()
        df.loc[falta, "lat_final"] = df.loc[falta, "lat_man"]
        df.loc[falta, "lon_final"] = df.loc[falta, "lon_man"]
        df.loc[falta, "fonte_coord"] = "manual"
        log(f"preenchidos via coords_manual.csv: {falta.sum()}")
        df = df.drop(columns=["lat_man", "lon_man"])

    # 4) online (opcional, off por padrão)
    if usar_online:
        log("carregando centróides municipais para checagem de sanidade da geocodificação...")
        centroides = carregar_centroides_municipios()
        pendentes = df[df["lat_final"].isna()][["id_local", "DS_ENDERECO", "CD_MUNICIPIO"]].copy()
        pendentes["NM_MUNICIPIO"] = pendentes["CD_MUNICIPIO"].astype(int).map(cfg.NOME_MUN)
        pendentes["NM_LOCAL_VOTACAO"] = df.set_index("id_local").loc[pendentes["id_local"], "NM_LOCAL_VOTACAO"].values
        achados = geocodificar_arcgis(pendentes, centroides, limite=limite_online)
        for id_local, (lat, lon) in achados.items():
            df.loc[df.id_local == id_local, ["lat_final", "lon_final", "fonte_coord"]] = [lat, lon, "geocod_online"]

    df.loc[df["lat_final"].isna(), "fonte_coord"] = "ausente"

    cobertura = df.groupby("CD_MUNICIPIO")["fonte_coord"].apply(lambda s: (s != "ausente").mean() * 100).round(1)
    log("cobertura final de coordenadas por município (%):\n" + cobertura.to_string())
    log("por fonte:\n" + df["fonte_coord"].value_counts().to_string())

    cols_finais = ["id_local", "CD_MUNICIPIO", "NR_ZONA", "NR_LOCAL_VOTACAO", "NM_LOCAL_VOTACAO",
                   "DS_ENDERECO", "NM_BAIRRO", "NR_CEP", "lat_final", "lon_final", "fonte_coord"]
    out = df[cols_finais].rename(columns={"lat_final": "lat", "lon_final": "lon"})
    out.to_csv(cfg.DIR_PROCESSADOS / "locais_geo.csv", index=False, encoding="utf-8")
    log(f"gravado dados_processados/locais_geo.csv ({len(out)} locais)")
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--online", action="store_true", help="tenta geocodificação online (Nominatim) para o que sobrar")
    ap.add_argument("--limite-online", type=int, default=60)
    args = ap.parse_args()
    main(usar_online=args.online, limite_online=args.limite_online)
