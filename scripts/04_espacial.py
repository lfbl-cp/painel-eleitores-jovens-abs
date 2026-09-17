# -*- coding: utf-8 -*-
"""
Etapa 4 - Espacial: monta as camadas de bairros (com Voronoi para Conde) e locais,
faz o ponto-em-poligono, agrega métricas, monta pesos espaciais e calcula
Moran global, LISA (univariado e bivariado abstenção x jovens) e a tipologia
de oportunidade, por escopo (bloco RMJP, bloco CG, por município) e por preset
de faixa etária (16_29, 16_24, 18_34, todos).
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import MultiPoint
from shapely.ops import voronoi_diagram
from shapely.validation import make_valid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from importlib.util import spec_from_file_location, module_from_spec

_spec = spec_from_file_location("utils00", Path(__file__).parent / "00_utils.py")
utils = module_from_spec(_spec)
_spec.loader.exec_module(utils)
log = utils.log

warnings.filterwarnings("ignore", category=FutureWarning)


# ---------------------------------------------------------------------------
# Camadas geográficas
# ---------------------------------------------------------------------------
def carregar_bairros() -> gpd.GeoDataFrame:
    log("--- Carregando bairros IBGE (5 municípios, sem Conde) ---")
    b = gpd.read_file(cfg.SHP_BAIRROS)
    ibge_5 = [str(v[0]) for k, v in cfg.MUNICIPIOS.items() if k != 19933]
    b = b[b["CD_MUN"].isin(ibge_5)].copy()
    b["geometry"] = b["geometry"].apply(make_valid)
    b["id_bairro"] = "B-" + b["CD_MUN"] + "-" + b["CD_BAIRRO"].astype(str)
    b["nm_bairro"] = b["NM_BAIRRO"]
    b["cd_mun_ibge"] = b["CD_MUN"]
    b["cd_mun_tse"] = b["cd_mun_ibge"].astype(int).map(cfg.CD_IBGE)
    b["nm_mun"] = b["cd_mun_tse"].map(cfg.NOME_MUN)
    b["tipo_poligono"] = "bairro_ibge"
    b = b.dissolve(by="id_bairro", as_index=False, aggfunc="first")
    log(f"bairros IBGE carregados: {len(b)}")
    return b[["id_bairro", "nm_bairro", "cd_mun_ibge", "cd_mun_tse", "nm_mun", "tipo_poligono", "geometry"]]


def carregar_setores() -> gpd.GeoDataFrame:
    s = gpd.read_file(cfg.SHP_SETORES, columns=["CD_MUN", "NM_MUN", "geometry"])
    s["geometry"] = s["geometry"].apply(make_valid)
    return s


def construir_conde_voronoi(setores: gpd.GeoDataFrame, locais: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    log("--- Construindo pseudo-bairros de Conde (Voronoi) ---")
    cd_conde = str(cfg.MUNICIPIOS[19933][0])
    limite = setores[setores.CD_MUN == cd_conde].dissolve().geometry.iloc[0]
    pts = locais[(locais.CD_MUNICIPIO == "19933") & locais.geometry.notna()].copy()
    if len(pts) < 2:
        log("AVISO: menos de 2 locais com coordenada em Conde; sem Voronoi possível.")
        return gpd.GeoDataFrame(columns=["id_bairro", "nm_bairro", "cd_mun_ibge", "cd_mun_tse",
                                          "nm_mun", "tipo_poligono", "geometry"], crs=locais.crs)
    mp = MultiPoint(pts.geometry.tolist())
    vor = voronoi_diagram(mp, envelope=limite.buffer(2000))
    polys = []
    for poly in vor.geoms:
        poly_clip = poly.intersection(limite)
        if poly_clip.is_empty:
            continue
        # identifica a qual ponto (local) este polígono pertence
        for _, row in pts.iterrows():
            if poly.contains(row.geometry):
                polys.append({"id_local": row["id_local"], "geometry": poly_clip})
                break
    vdf = gpd.GeoDataFrame(polys, crs=locais.crs)
    vdf = vdf.merge(pts[["id_local", "NM_LOCAL_VOTACAO"]], on="id_local", how="left")
    vdf["id_bairro"] = "VOR-" + vdf["id_local"]
    vdf["nm_bairro"] = "Área do local " + vdf["NM_LOCAL_VOTACAO"].fillna(vdf["id_local"])
    vdf["cd_mun_ibge"] = cd_conde
    vdf["cd_mun_tse"] = 19933
    vdf["nm_mun"] = "Conde"
    vdf["tipo_poligono"] = "voronoi"
    log(f"pseudo-bairros de Conde criados: {len(vdf)}")
    return vdf[["id_bairro", "nm_bairro", "cd_mun_ibge", "cd_mun_tse", "nm_mun", "tipo_poligono", "geometry"]]


def carregar_municipios(setores: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    log("--- Dissolvendo contornos municipais ---")
    ibge_todos = [str(v[0]) for v in cfg.MUNICIPIOS.values()]
    s = setores[setores.CD_MUN.isin(ibge_todos)].copy()
    m = s.dissolve(by="CD_MUN", as_index=False)
    m["cd_mun_ibge"] = m["CD_MUN"]
    m["cd_mun_tse"] = m["cd_mun_ibge"].astype(int).map(cfg.CD_IBGE)
    m["nm_mun"] = m["cd_mun_tse"].map(cfg.NOME_MUN)
    return m[["cd_mun_ibge", "cd_mun_tse", "nm_mun", "geometry"]]


def carregar_locais() -> gpd.GeoDataFrame:
    log("--- Carregando locais geocodificados ---")
    df = pd.read_csv(cfg.DIR_PROCESSADOS / "locais_geo.csv", dtype={"CD_MUNICIPIO": str})
    geo = gpd.points_from_xy(df["lon"], df["lat"])
    g = gpd.GeoDataFrame(df, geometry=geo, crs=cfg.CRS_GEO)
    return g


def juntar_metricas(base: pd.DataFrame) -> pd.DataFrame:
    """Junta abstenção 2024, faixas 2026 e faixas de abstenção-jovem (via zona) num único df por id_local."""
    abst = pd.read_csv(cfg.DIR_PROCESSADOS / "abstencao_local_2024.csv", dtype={"id_local": str})
    faixas_local = pd.read_csv(cfg.DIR_PROCESSADOS / "faixas_local_2026.csv", dtype={"id_local": str})
    zona_jov = pd.read_csv(cfg.DIR_PROCESSADOS / "abstencao_jovem_zona_2024.csv", dtype={"id_zona": str})

    out = base.merge(abst[["id_local", "aptos_2024", "comparecimento_2024", "abstencao_2024",
                            "aptos_2024_t2", "comparecimento_2024_t2", "abstencao_2024_t2"]],
                      on="id_local", how="left")

    # faixas em formato largo: uma coluna por faixa (para presets no cliente)
    largo = faixas_local.pivot_table(index="id_local", columns="DS_FAIXA_ETARIA",
                                      values="QT_ELEITORES", aggfunc="sum", fill_value=0)
    out = out.merge(largo, on="id_local", how="left")

    out["id_zona"] = out["CD_MUNICIPIO"].astype(str) + "-" + out["NR_ZONA"].astype(str)
    out = out.merge(zona_jov[["id_zona", "taxa_abst_jovem_2024_zona", "taxa_abst_2024_zona"]],
                     on="id_zona", how="left")
    return out, largo.columns.tolist()


# ---------------------------------------------------------------------------
# Agregação para bairro
# ---------------------------------------------------------------------------
def agregar_bairros(bairros: gpd.GeoDataFrame, locais: gpd.GeoDataFrame, cols_faixa: list) -> gpd.GeoDataFrame:
    log("--- Ponto-em-polígono: locais -> bairros ---")
    locais_m = locais.to_crs(cfg.CRS_METRICO)
    bairros_m = bairros.to_crs(cfg.CRS_METRICO)
    j = gpd.sjoin(locais_m, bairros_m[["id_bairro", "geometry"]], how="left", predicate="within")
    j = j[~j.index.duplicated(keep="first")]  # ponto na fronteira de 2 polígonos: mantém o 1º
    locais["id_bairro"] = j["id_bairro"].values

    # Diagnóstico (16/09/2026, agente independente): a junção "within" já reproduz
    # sjoin_nearest e intersects para os casos genuinamente distantes (locais rurais fora
    # da malha de bairros do IBGE, >1 km de qualquer polígono). Mas alguns pontos "quase
    # dentro" (poucas dezenas de metros, precisão normal de geocodificação por endereço)
    # ficavam de fora por erro de arredondamento de fronteira. Fallback: sjoin_nearest com
    # limite de 50 m recupera só esses casos-limite, sem "puxar" locais realmente distantes
    # para o bairro mais próximo.
    faltantes = locais_m[locais["id_bairro"].isna()]
    if len(faltantes):
        prox = gpd.sjoin_nearest(faltantes, bairros_m[["id_bairro", "geometry"]],
                                  max_distance=50, distance_col="_dist_m")
        prox = prox[~prox.index.duplicated(keep="first")]
        n_recuperados = prox["id_bairro"].notna().sum()
        if n_recuperados:
            locais.loc[prox.index, "id_bairro"] = prox["id_bairro"].values
            log(f"recuperados por proximidade (<=50 m da fronteira): {n_recuperados}")

    locais["fora_bairro"] = locais["id_bairro"].isna()
    n_fora = locais["fora_bairro"].sum()
    log(f"locais fora de qualquer polígono de bairro (rurais/distritos fora da malha IBGE, "
        f"ou sem local geocodificado): {n_fora} / {len(locais)}")

    soma_cols = ["aptos_2024", "comparecimento_2024", "abstencao_2024",
                 "aptos_2024_t2", "comparecimento_2024_t2", "abstencao_2024_t2"] + cols_faixa
    df = locais.drop(columns="geometry")
    g = df.groupby("id_bairro", as_index=False)[soma_cols].sum(min_count=1)
    g["n_locais"] = df.groupby("id_bairro").size().values

    out = bairros.merge(g, on="id_bairro", how="left")
    out["sem_local"] = out["n_locais"].isna()
    out["n_locais"] = out["n_locais"].fillna(0).astype(int)
    log(f"bairros sem nenhum local: {out['sem_local'].sum()} / {len(out)}")
    return out, locais


# ---------------------------------------------------------------------------
# Pesos espaciais e estatística
# ---------------------------------------------------------------------------
def pesos_queen(gdf_m: gpd.GeoDataFrame):
    from libpysal.weights import Queen, KNN
    w = Queen.from_dataframe(gdf_m, use_index=True, silence_warnings=True)
    if len(w.islands) > 0:
        log(f"  ilhas na malha de bairros: {len(w.islands)} -> anexando via KNN(k=1)")
        knn1 = KNN.from_dataframe(gdf_m, k=1, silence_warnings=True)
        from libpysal.weights import w_union
        w = w_union(w, knn1)
    w.transform = "r"
    return w


def pesos_knn(gdf_m: gpd.GeoDataFrame, k: int):
    from libpysal.weights import KNN
    w = KNN.from_dataframe(gdf_m, k=k, silence_warnings=True)
    w.transform = "r"
    return w


def calcular_faixas_preset(df: pd.DataFrame, cols_faixa: list, preset: tuple) -> pd.Series:
    lo, hi = preset
    from importlib.util import spec_from_file_location as _sfl, module_from_spec as _mfs
    cols_sel = []
    for c in cols_faixa:
        idade_min, idade_max = utils.parse_faixa(c)
        if idade_min is not None and idade_min >= lo and idade_max <= hi:
            cols_sel.append(c)
    return df[cols_sel].sum(axis=1) if cols_sel else pd.Series(0, index=df.index)


def rodar_estatisticas(gdf: gpd.GeoDataFrame, cols_faixa: list, tipo_pesos: str, nome_escopo: str,
                        unidade: str, k: int | None = None) -> dict:
    """Para cada preset de faixa etária, filtra ao subconjunto válido (sem NaN) e
    reconstrói os pesos espaciais a partir desse subconjunto exato — um objeto W do
    libpysal não pode ser recortado depois de construído (não há .subset() genérico
    compatível com o índice), então a única forma correta é recalcular por preset."""
    from esda.moran import Moran, Moran_Local, Moran_Local_BV
    from scipy.stats import pearsonr, spearmanr

    resultado = {"lisa": {}, "moran_global": {}, "correlacao": {}}
    total_2026 = gdf[cols_faixa].sum(axis=1).replace(0, np.nan)
    taxa_abst = (gdf["abstencao_2024"] / gdf["aptos_2024"].replace(0, np.nan))
    validos = taxa_abst.notna() & (gdf["aptos_2024"].fillna(0) > 0)

    for nome_preset, preset in cfg.PRESETS.items():
        if nome_preset == "todos":
            # preset "todos" cobre toda faixa etária válida -> prop_jovem é sempre 100%
            # por construção (constante); LISA/correlação não fazem sentido nesse caso.
            # O painel mostra "todos" apenas como referência trivial (sem LISA).
            log(f"  [{nome_escopo}/{unidade}/{nome_preset}] pulando (jovens=100% por definição, sem variância).")
            continue
        jovens = calcular_faixas_preset(gdf, cols_faixa, preset)
        prop_jovem = jovens / total_2026
        m = validos & prop_jovem.notna() & (total_2026.fillna(0) > 0)
        n = int(m.sum())
        if n < 8:
            log(f"  [{nome_escopo}/{unidade}/{nome_preset}] n={n} insuficiente para LISA; pulando.")
            continue

        sub = gdf[m].reset_index(drop=True)
        ids_sub = sub["id_bairro"] if "id_bairro" in sub.columns else sub["id_local"]
        try:
            sub_w = pesos_queen(sub) if tipo_pesos == "queen" else pesos_knn(sub, k)
        except Exception as e:
            log(f"  [{nome_escopo}/{unidade}/{nome_preset}] ERRO ao montar pesos: {e}")
            continue

        x = (sub["abstencao_2024"] / sub["aptos_2024"]).values
        y = (calcular_faixas_preset(sub, cols_faixa, preset) / sub[cols_faixa].sum(axis=1)).values

        try:
            mi_x = Moran(x, sub_w, permutations=cfg.PERMUTACOES, seed=cfg.SEED)
            mi_y = Moran(y, sub_w, permutations=cfg.PERMUTACOES, seed=cfg.SEED)
            li_x = Moran_Local(x, sub_w, permutations=cfg.PERMUTACOES, seed=cfg.SEED)
            li_y = Moran_Local(y, sub_w, permutations=cfg.PERMUTACOES, seed=cfg.SEED)
            li_bv = Moran_Local_BV(x, y, sub_w, permutations=cfg.PERMUTACOES, seed=cfg.SEED)
        except Exception as e:
            log(f"  [{nome_escopo}/{unidade}/{nome_preset}] ERRO no cálculo espacial: {e}")
            continue

        quad_map = {1: "HH", 2: "LH", 3: "LL", 4: "HL"}

        def rotular(li):
            q = pd.Series(li.q, index=ids_sub.index).map(quad_map)
            p = pd.Series(li.p_sim, index=ids_sub.index)
            rotulo = q.where(p < cfg.ALPHA, "NS")
            return pd.Series(rotulo.values, index=ids_sub.values).to_dict()

        resultado["lisa"][nome_preset] = {
            "abst": rotular(li_x),
            "jovem": rotular(li_y),
            "bv": rotular(li_bv),
        }

        # Tipologia "oportunidade": combina abstenção alta + proporção jovem alta.
        z_x = (x - x.mean()) / x.std() if x.std() > 0 else np.zeros_like(x)
        z_y = (y - y.mean()) / y.std() if y.std() > 0 else np.zeros_like(y)
        score = z_x + z_y
        q3_x, q2_x = np.quantile(x, [0.75, 0.5])
        q3_y, q2_y = np.quantile(y, [0.75, 0.5])
        bv_hh = pd.Series(li_bv.q, index=ids_sub.index).eq(1) & pd.Series(li_bv.p_sim, index=ids_sub.index).lt(cfg.ALPHA)
        nivel = np.select(
            [bv_hh.values | ((x >= q3_x) & (y >= q3_y)),
             (x >= q2_x) & (y >= q2_y),
             (x >= q2_x) | (y >= q2_y)],
            [4, 3, 2], default=1)
        resultado.setdefault("oportunidade", {})[nome_preset] = {
            "score": dict(zip(ids_sub.values, np.round(score, 4).tolist())),
            "nivel": dict(zip(ids_sub.values, nivel.tolist())),
        }
        # Médias do grupo (mesma referência usada no z-score): permite ao painel filtrar
        # "acima da média nas duas variáveis" sem recalcular por município filtrado.
        resultado.setdefault("medias", {})[nome_preset] = {
            "abst": float(x.mean()), "jovem": float(y.mean())}
        pr, pp = pearsonr(x, y)
        sr, sp = spearmanr(x, y)
        resultado["correlacao"][nome_preset] = {"n": n, "pearson_r": round(float(pr), 4),
                                                  "pearson_p": round(float(pp), 4),
                                                  "spearman_rho": round(float(sr), 4),
                                                  "spearman_p": round(float(sp), 4)}
        resultado["moran_global"][nome_preset] = {
            "abst": {"I": round(float(mi_x.I), 4), "p_sim": round(float(mi_x.p_sim), 4), "n": n},
            "jovem": {"I": round(float(mi_y.I), 4), "p_sim": round(float(mi_y.p_sim), 4), "n": n},
        }
        log(f"  [{nome_escopo}/{unidade}/{nome_preset}] n={n} r={pr:.3f} (p={pp:.3f}) "
            f"Moran(abst)={mi_x.I:.3f} Moran(jovem)={mi_y.I:.3f}")

    return resultado


def main():
    utils.garantir_pastas()
    bairros_ibge = carregar_bairros()
    setores = carregar_setores()
    locais = carregar_locais()

    conde_vor = construir_conde_voronoi(setores, locais.to_crs(cfg.CRS_METRICO).to_crs(cfg.CRS_GEO)
                                         if False else locais)
    bairros = pd.concat([bairros_ibge, conde_vor.to_crs(bairros_ibge.crs)], ignore_index=True)
    bairros = gpd.GeoDataFrame(bairros, crs=bairros_ibge.crs)

    municipios = carregar_municipios(setores)

    locais_m, cols_faixa = juntar_metricas(locais)
    locais_m = gpd.GeoDataFrame(locais_m, geometry=locais.geometry, crs=locais.crs)

    bairros_agr, locais_com_bairro = agregar_bairros(bairros, locais_m, cols_faixa)

    log(f"faixas etárias disponíveis: {len(cols_faixa)}")

    # --- pesos e estatísticas: bairros, escopo bloco RMJP (5 mun. com bairro real) ---
    log("=== Estatísticas espaciais: BAIRROS, bloco RMJP ===")
    bairros_rmjp = bairros_agr[bairros_agr.cd_mun_tse.isin(cfg.BLOCOS["RMJP"])].copy()
    bairros_rmjp_m = bairros_rmjp.to_crs(cfg.CRS_METRICO).reset_index(drop=True)
    res_bairros_rmjp = rodar_estatisticas(bairros_rmjp_m, cols_faixa, "queen", "RMJP", "bairros")

    log("=== Estatísticas espaciais: BAIRROS, bloco CG ===")
    bairros_cg = bairros_agr[bairros_agr.cd_mun_tse.isin(cfg.BLOCOS["CG"])].copy()
    bairros_cg_m = bairros_cg.to_crs(cfg.CRS_METRICO).reset_index(drop=True)
    res_bairros_cg = rodar_estatisticas(bairros_cg_m, cols_faixa, "queen", "CG", "bairros")

    # --- locais: KNN k=6, mesmo agrupamento em blocos ---
    log("=== Estatísticas espaciais: LOCAIS, bloco RMJP ===")
    locais_validos = locais_com_bairro[locais_com_bairro.geometry.notna() &
                                        locais_com_bairro.CD_MUNICIPIO.astype(str).isin(
                                            [str(k) for k in cfg.BLOCOS["RMJP"]])].copy()
    locais_rmjp_m = locais_validos.to_crs(cfg.CRS_METRICO).reset_index(drop=True)
    res_locais_rmjp = rodar_estatisticas(locais_rmjp_m, cols_faixa, "knn", "RMJP", "locais", k=cfg.K_VIZINHOS)

    log("=== Estatísticas espaciais: LOCAIS, bloco CG ===")
    locais_cg = locais_com_bairro[locais_com_bairro.geometry.notna() &
                                   locais_com_bairro.CD_MUNICIPIO.astype(str).isin(
                                       [str(k) for k in cfg.BLOCOS["CG"]])].copy()
    locais_cg_m = locais_cg.to_crs(cfg.CRS_METRICO).reset_index(drop=True)
    res_locais_cg = rodar_estatisticas(locais_cg_m, cols_faixa, "knn", "CG", "locais", k=cfg.K_VIZINHOS)

    # --- salvar geometrias + métricas intermediárias para a etapa de exportação ---
    bairros_agr.to_file(cfg.DIR_PROCESSADOS / "bairros_metricas.gpkg", driver="GPKG")
    locais_com_bairro.drop(columns=[c for c in locais_com_bairro.columns if c not in
                                     ["id_local", "CD_MUNICIPIO", "NR_ZONA", "NR_LOCAL_VOTACAO",
                                      "NM_LOCAL_VOTACAO", "DS_ENDERECO", "NM_BAIRRO", "id_bairro",
                                      "fora_bairro", "fonte_coord", "aptos_2024", "comparecimento_2024",
                                      "abstencao_2024", "aptos_2024_t2", "comparecimento_2024_t2",
                                      "abstencao_2024_t2", "taxa_abst_jovem_2024_zona",
                                      "taxa_abst_2024_zona", "geometry"] + cols_faixa]
                            ).to_file(cfg.DIR_PROCESSADOS / "locais_metricas.gpkg", driver="GPKG")
    municipios.to_file(cfg.DIR_PROCESSADOS / "municipios.gpkg", driver="GPKG")

    import json
    stats_bairros = {"RMJP": res_bairros_rmjp, "CG": res_bairros_cg}
    stats_locais = {"RMJP": res_locais_rmjp, "CG": res_locais_cg}
    (cfg.DIR_PROCESSADOS / "stats_bairros.json").write_text(
        json.dumps(stats_bairros, ensure_ascii=False, indent=2), encoding="utf-8")
    (cfg.DIR_PROCESSADOS / "stats_locais.json").write_text(
        json.dumps(stats_locais, ensure_ascii=False, indent=2), encoding="utf-8")
    (cfg.DIR_PROCESSADOS / "faixas_colunas.json").write_text(
        json.dumps(cols_faixa, ensure_ascii=False, indent=2), encoding="utf-8")

    log("Etapa 4 concluída.")


if __name__ == "__main__":
    main()
