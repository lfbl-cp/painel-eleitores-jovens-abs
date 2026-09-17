# -*- coding: utf-8 -*-
"""
Etapa 5 - Exportação: monta o contrato de dados final para o dashboard.

Saídas em saida/:
  bairros.geojson, locais.geojson, municipios.geojson  (EPSG:4326, simplificados)
  faixas_bairros.json, faixas_locais.json               (tidy: id, faixa, qt_2026)
  faixas_abst_zona.json                                 (tidy: id_zona, faixa, aptos, abstencao)
  resumo.json                                            (KPIs, correlações, Moran, metadados)
  validacao.md                                           (relatório humano)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from importlib.util import spec_from_file_location, module_from_spec

_spec = spec_from_file_location("utils00", Path(__file__).parent / "00_utils.py")
utils = module_from_spec(_spec)
_spec.loader.exec_module(utils)
log = utils.log

PRESETS_LISA = [p for p in cfg.PRESETS if p != "todos"]


def _round_geom(gdf: gpd.GeoDataFrame, casas=5) -> gpd.GeoDataFrame:
    from shapely import set_precision
    gdf = gdf.copy()
    gdf["geometry"] = gdf["geometry"].apply(lambda g: set_precision(g, 10 ** -casas))
    return gdf


def carregar_stats(caminho: Path) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


def anexar_lisa_oportunidade(gdf: pd.DataFrame, id_col: str, stats: dict, bloco_col: str) -> pd.DataFrame:
    """Anexa colunas lisa_abst, lisa_jovem_<preset>, lisa_bv_<preset>,
    score_<preset>, nivel_<preset>, lendo do dicionário de stats por bloco (RMJP/CG)."""
    gdf = gdf.copy()
    gdf["lisa_abst"] = None
    for preset in PRESETS_LISA:
        gdf[f"lisa_jovem_{preset}"] = None
        gdf[f"lisa_bv_{preset}"] = None
        gdf[f"score_{preset}"] = np.nan
        gdf[f"nivel_{preset}"] = np.nan

    for bloco, blk_stats in stats.items():
        idx_bloco = gdf[bloco_col] == bloco
        if not idx_bloco.any():
            continue
        for preset in PRESETS_LISA:
            lisa = blk_stats.get("lisa", {}).get(preset)
            oport = blk_stats.get("oportunidade", {}).get(preset)
            if lisa is None:
                continue
            ids = gdf.loc[idx_bloco, id_col]
            gdf.loc[idx_bloco, f"lisa_jovem_{preset}"] = ids.map(lisa["jovem"])
            gdf.loc[idx_bloco, f"lisa_bv_{preset}"] = ids.map(lisa["bv"])
            if preset == PRESETS_LISA[0]:  # lisa_abst não depende de faixa; grava 1x
                gdf.loc[idx_bloco, "lisa_abst"] = ids.map(lisa["abst"])
            if oport:
                gdf.loc[idx_bloco, f"score_{preset}"] = ids.map(oport["score"])
                gdf.loc[idx_bloco, f"nivel_{preset}"] = ids.map(oport["nivel"])
    return gdf


def montar_faixas_tidy(cols_faixa: list, wide: pd.DataFrame, id_col: str) -> pd.DataFrame:
    linhas = []
    for c in cols_faixa:
        idade_min, idade_max = utils.parse_faixa(c)
        for _, row in wide[[id_col, c]].iterrows():
            if pd.isna(row[c]) or row[c] == 0:
                continue
            linhas.append({"id": row[id_col], "faixa": c, "idade_min": idade_min,
                            "idade_max": idade_max, "qt_2026": int(row[c])})
    return pd.DataFrame(linhas)


def main():
    utils.garantir_pastas()
    cols_faixa = json.loads((cfg.DIR_PROCESSADOS / "faixas_colunas.json").read_text(encoding="utf-8"))
    stats_bairros = carregar_stats(cfg.DIR_PROCESSADOS / "stats_bairros.json")
    stats_locais = carregar_stats(cfg.DIR_PROCESSADOS / "stats_locais.json")

    # ------------------------------------------------------------------ bairros
    log("--- Montando bairros.geojson ---")
    bairros = gpd.read_file(cfg.DIR_PROCESSADOS / "bairros_metricas.gpkg")
    bairros["bloco"] = bairros["cd_mun_tse"].map(cfg.BLOCO_MUN)
    bairros = anexar_lisa_oportunidade(bairros, "id_bairro", stats_bairros, "bloco")

    # abstenção jovem por zona: herdar via média ponderada dos locais do bairro
    locais_geo = pd.read_csv(cfg.DIR_PROCESSADOS / "locais_geo.csv", dtype={"CD_MUNICIPIO": str})
    locais_metr = gpd.read_file(cfg.DIR_PROCESSADOS / "locais_metricas.gpkg")
    lz = locais_metr[["id_local", "id_bairro", "aptos_2024", "taxa_abst_jovem_2024_zona"]].dropna(
        subset=["taxa_abst_jovem_2024_zona"])
    lz["peso"] = lz["aptos_2024"].fillna(0)

    def media_pond(g):
        if g["peso"].sum() == 0:
            return np.nan
        return float(np.average(g["taxa_abst_jovem_2024_zona"], weights=g["peso"]))

    abst_jov_bairro = lz.groupby("id_bairro").apply(media_pond, include_groups=False).rename("taxa_abst_jovem_2024_est")
    bairros = bairros.merge(abst_jov_bairro, on="id_bairro", how="left")

    faixas_wide_b = bairros[["id_bairro"] + cols_faixa].copy() if all(c in bairros.columns for c in cols_faixa) else None
    faixas_bairros_tidy = montar_faixas_tidy(cols_faixa, faixas_wide_b, "id_bairro") if faixas_wide_b is not None else pd.DataFrame()

    cols_manter_b = ["id_bairro", "nm_bairro", "tipo_poligono", "cd_mun_ibge", "cd_mun_tse", "nm_mun", "bloco",
                      "n_locais", "sem_local", "aptos_2024", "comparecimento_2024", "abstencao_2024",
                      "aptos_2024_t2", "comparecimento_2024_t2", "abstencao_2024_t2",
                      "taxa_abst_jovem_2024_est", "lisa_abst"]
    for preset in PRESETS_LISA:
        cols_manter_b += [f"lisa_jovem_{preset}", f"lisa_bv_{preset}", f"score_{preset}", f"nivel_{preset}"]
    bairros_out = bairros[cols_manter_b + ["geometry"]].copy()
    bairros_out = _round_geom(bairros_out.to_crs(cfg.CRS_GEO))
    bairros_out.to_file(cfg.DIR_SAIDA / "bairros.geojson", driver="GeoJSON")
    log(f"bairros.geojson: {len(bairros_out)} feições")

    # ------------------------------------------------------------------- locais
    log("--- Montando locais.geojson ---")
    locais_metr["bloco"] = locais_metr["CD_MUNICIPIO"].astype(int).map(cfg.BLOCO_MUN)
    locais_metr = anexar_lisa_oportunidade(locais_metr, "id_local", stats_locais, "bloco")
    locais_metr = locais_metr.rename(columns={"taxa_abst_jovem_2024_zona": "taxa_abst_jovem_2024_est"})

    faixas_wide_l = locais_metr[["id_local"] + cols_faixa].copy() if all(c in locais_metr.columns for c in cols_faixa) else None
    faixas_locais_tidy = montar_faixas_tidy(cols_faixa, faixas_wide_l, "id_local") if faixas_wide_l is not None else pd.DataFrame()

    cols_manter_l = ["id_local", "CD_MUNICIPIO", "NR_ZONA", "NR_LOCAL_VOTACAO", "NM_LOCAL_VOTACAO",
                      "DS_ENDERECO", "NM_BAIRRO", "id_bairro", "fora_bairro", "fonte_coord", "bloco",
                      "aptos_2024", "comparecimento_2024", "abstencao_2024",
                      "aptos_2024_t2", "comparecimento_2024_t2", "abstencao_2024_t2",
                      "taxa_abst_jovem_2024_est", "lisa_abst"]
    for preset in PRESETS_LISA:
        cols_manter_l += [f"lisa_jovem_{preset}", f"lisa_bv_{preset}", f"score_{preset}", f"nivel_{preset}"]
    locais_out = locais_metr[cols_manter_l + ["geometry"]].copy()
    locais_out = locais_out.set_crs(cfg.CRS_GEO, allow_override=True) if locais_out.crs is None else locais_out.to_crs(cfg.CRS_GEO)
    locais_out.to_file(cfg.DIR_SAIDA / "locais.geojson", driver="GeoJSON")
    log(f"locais.geojson: {len(locais_out)} feições")

    # -------------------------------------------------------------- municípios
    municipios = gpd.read_file(cfg.DIR_PROCESSADOS / "municipios.gpkg")
    municipios = _round_geom(municipios.to_crs(cfg.CRS_GEO), casas=4)
    municipios.to_file(cfg.DIR_SAIDA / "municipios.geojson", driver="GeoJSON")

    # -------------------------------------------------------------------- tidy
    faixas_bairros_tidy.to_json(cfg.DIR_SAIDA / "faixas_bairros.json", orient="records", force_ascii=False)
    faixas_locais_tidy.to_json(cfg.DIR_SAIDA / "faixas_locais.json", orient="records", force_ascii=False)

    faixa_zona = pd.read_csv(cfg.DIR_PROCESSADOS / "abstencao_faixa_zona_2024.csv")
    faixa_zona[["id_zona", "DS_FAIXA_ETARIA", "idade_min", "idade_max", "aptos", "abstencao"]].to_json(
        cfg.DIR_SAIDA / "faixas_abst_zona.json", orient="records", force_ascii=False)

    # -------------------------------------------------------------------- resumo
    log("--- Montando resumo.json ---")
    faixas_meta = []
    for c in cols_faixa:
        lo, hi = utils.parse_faixa(c)
        faixas_meta.append({"faixa": c, "idade_min": lo, "idade_max": hi})
    faixas_meta.sort(key=lambda d: d["idade_min"] if d["idade_min"] is not None else 999)

    mun_kpis = []
    for cd_tse, (cd_ibge, nome, bloco) in cfg.MUNICIPIOS.items():
        sub_l = locais_out[locais_out.CD_MUNICIPIO.astype(int) == cd_tse]
        aptos = float(sub_l.aptos_2024.sum())
        abst = float(sub_l.abstencao_2024.sum())
        elei26 = float(faixas_locais_tidy[faixas_locais_tidy.id.isin(sub_l.id_local)].qt_2026.sum())
        jov26 = float(faixas_locais_tidy[(faixas_locais_tidy.id.isin(sub_l.id_local)) &
                                          (faixas_locais_tidy.idade_min >= cfg.FAIXA_JOVEM[0]) &
                                          (faixas_locais_tidy.idade_max <= cfg.FAIXA_JOVEM[1])].qt_2026.sum())
        mun_kpis.append({
            "cd_mun_tse": cd_tse, "cd_mun_ibge": cd_ibge, "nm_mun": nome, "bloco": bloco,
            "teve_2turno": cd_tse in cfg.MUN_2TURNO_2024,
            "n_bairros": int((bairros_out.cd_mun_tse == cd_tse).sum()),
            "n_locais": int(len(sub_l)),
            "n_locais_geocod": int((sub_l.fonte_coord != "ausente").sum()),
            "aptos_2024": aptos, "abstencao_2024": abst,
            "taxa_abst_2024": round(abst / aptos, 4) if aptos else None,
            "eleitores_2026": elei26, "jovens_2026_16_29": jov26,
            "prop_jovem_2026_16_29": round(jov26 / elei26, 4) if elei26 else None,
        })

    def limpar_stats(stats):
        out = {}
        for bloco, s in stats.items():
            out[bloco] = {"correlacao": s.get("correlacao", {}), "moran_global": s.get("moran_global", {}),
                          "medias": s.get("medias", {})}
        return out

    resumo = {
        "gerado_em": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
        "parametros": {"faixa_jovem": list(cfg.FAIXA_JOVEM), "k_vizinhos_locais": cfg.K_VIZINHOS,
                        "permutacoes": cfg.PERMUTACOES, "seed": cfg.SEED, "alpha": cfg.ALPHA,
                        "turno_padrao": 1, "pesos_bairros": "queen", "pesos_locais": f"knn{cfg.K_VIZINHOS}",
                        "presets_lisa": PRESETS_LISA},
        "fontes": [{"id": k, "arquivo": v["arquivo"], "pagina": v["pagina"]} for k, v in cfg.FONTES.items()],
        "faixas": faixas_meta,
        "municipios": mun_kpis,
        "correlacao_moran_bairros": limpar_stats(stats_bairros),
        "correlacao_moran_locais": limpar_stats(stats_locais),
        "avisos_metodologicos": [
            "Abstenção 2024 refere-se ao 1º turno (06/10/2024) da eleição municipal ordinária; "
            "João Pessoa e Campina Grande tiveram 2º turno (27/10/2024), disponível como campo adicional.",
            "A Eleição Suplementar de Cabedelo (12/04/2026) foi excluída da base de abstenção.",
            "A abstenção específica de eleitores jovens só é publicada pelo TSE por zona eleitoral, "
            "não por seção/local; o valor em cada bairro/local é uma estimativa herdada da zona "
            "(média ponderada pelos locais, no caso dos bairros).",
            "Conde não possui bairros delimitados pelo IBGE; os polígonos usados são áreas aproximadas "
            "(diagrama de Voronoi) em torno de cada local de votação.",
            "A malha de bairros do IBGE cobre apenas uma fração do território de Campina Grande "
            "(~16%) e de Santa Rita (~5%): a zona rural e distritos (ex.: Catolé, Galante, São José "
            "da Mata em CG; Lerolândia, Tibiri, Forte Velho em Santa Rita) não são delimitados como "
            "bairro pelo IBGE. Por isso esses dois municípios concentram a maior parte dos bairros "
            "sem local de votação e dos locais fora de qualquer polígono de bairro — não é falha de "
            "coleta de dados, é limitação da malha oficial do IBGE (diagnóstico de 16/09/2026).",
            "36 locais de votação existem em 2026 mas não existiam (com o mesmo número) em 2024; "
            "eles entram no painel com abstenção 2024 nula. Até 16/09/2026 esses locais eram "
            "descartados do pipeline, subestimando o eleitorado 2026 em cerca de 4% (~45 mil "
            "eleitores) — número corrigido a partir dessa data.",
        ],
    }
    (cfg.DIR_SAIDA / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")

    # ----------------------------------------------------------------- validação
    linhas_val = ["# Validação — painel eleitores jovens x abstenção", "", f"Gerado em {resumo['gerado_em']}", ""]
    linhas_val.append("| Município | Locais | Geocodificados | Bairros | Aptos 2024 | Abstenção 2024 | Eleitores 2026 | % jovem 16-29 |")
    linhas_val.append("|---|---|---|---|---|---|---|---|")
    for m in mun_kpis:
        linhas_val.append(f"| {m['nm_mun']} | {m['n_locais']} | {m['n_locais_geocod']} | {m['n_bairros']} | "
                           f"{m['aptos_2024']:.0f} | {100*(m['taxa_abst_2024'] or 0):.1f}% | "
                           f"{m['eleitores_2026']:.0f} | {100*(m['prop_jovem_2026_16_29'] or 0):.1f}% |")
    linhas_val.append("")
    linhas_val.append("## Avisos metodológicos")
    for a in resumo["avisos_metodologicos"]:
        linhas_val.append(f"- {a}")
    (cfg.DIR_SAIDA / "validacao.md").write_text("\n".join(linhas_val), encoding="utf-8")

    for f in ["bairros.geojson", "locais.geojson", "municipios.geojson", "faixas_bairros.json",
              "faixas_locais.json", "faixas_abst_zona.json", "resumo.json"]:
        p = cfg.DIR_SAIDA / f
        log(f"  {f}: {p.stat().st_size/1e6:.2f} MB")

    log("Etapa 5 concluída.")


if __name__ == "__main__":
    main()
