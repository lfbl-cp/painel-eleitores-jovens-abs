# -*- coding: utf-8 -*-
"""
Etapa 2 - Preparo: junta seção -> local, calcula abstenção 2024 (t1/t2), eleitores
por faixa 2026, abstenção por faixa 2024 (nível zona) e casa locais 2024<->2026.

Achados de layout confirmados em 16/09/2026 (ver painel eleitores jovens abs/plano.md):
- C (detalhe_votacao_secao) mistura a Eleição Suplementar de Cabedelo (CD_ELEICAO 6265);
  filtrar sempre por CD_ELEICAO em cfg.CD_ELEICAO_ORDINARIA.
- B (perfil_eleitor_secao_2026) já traz NR_LOCAL_VOTACAO; coluna de contagem é QT_ELEITORES.
- D (perfil_comparecimento_abstencao_2024) é agregado por município x zona, sem seção/local.
"""
from __future__ import annotations

import difflib
import sys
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
normalizar_txt = utils.normalizar_txt
parse_faixa = utils.parse_faixa


def ler_filtrado(nome: str) -> pd.DataFrame:
    return pd.read_csv(cfg.DIR_FILTRADOS / f"{nome}.csv", sep=";", dtype=str, encoding="utf-8")


def add_ids(df, mun="CD_MUNICIPIO", zona="NR_ZONA", secao="NR_SECAO", local="NR_LOCAL_VOTACAO"):
    if secao in df.columns:
        df["id_secao"] = df[mun].str.strip() + "-" + df[zona].str.strip() + "-" + df[secao].str.strip()
    if local in df.columns:
        df["id_local"] = df[mun].str.strip() + "-" + df[zona].str.strip() + "-" + df[local].str.strip()
    return df


# ---------------------------------------------------------------------------
# 1) Abstenção 2024 por local (fonte C), t1 e t2
# ---------------------------------------------------------------------------
def preparar_abstencao_2024():
    log("--- 1) Abstenção 2024 (C_detalhe_2024) ---")
    c = ler_filtrado("C_detalhe_2024")
    antes = len(c)
    c = c[c["CD_ELEICAO"].astype(int).isin(cfg.CD_ELEICAO_ORDINARIA)]
    log(f"filtro CD_ELEICAO ordinaria: {antes} -> {len(c)} linhas (removeu eleicao suplementar/outras)")
    c = c[c["DS_CARGO"] == "Prefeito"].copy()
    for col in ["QT_APTOS", "QT_COMPARECIMENTO", "QT_ABSTENCOES"]:
        c[col] = pd.to_numeric(c[col], errors="coerce").fillna(0)
    c = add_ids(c)

    agg = (c.groupby(["NR_TURNO", "id_local", "CD_MUNICIPIO", "NR_ZONA", "NR_LOCAL_VOTACAO",
                       "NM_LOCAL_VOTACAO", "DS_LOCAL_VOTACAO_ENDERECO"], as_index=False)
             .agg(aptos=("QT_APTOS", "sum"),
                  comparecimento=("QT_COMPARECIMENTO", "sum"),
                  abstencao=("QT_ABSTENCOES", "sum"),
                  n_secoes=("id_secao", "nunique")))

    t1 = agg[agg.NR_TURNO == "1"].drop(columns="NR_TURNO").rename(
        columns={"aptos": "aptos_2024", "comparecimento": "comparecimento_2024",
                 "abstencao": "abstencao_2024", "n_secoes": "n_secoes_2024"})
    t2 = agg[agg.NR_TURNO == "2"][["id_local", "aptos", "comparecimento", "abstencao"]].rename(
        columns={"aptos": "aptos_2024_t2", "comparecimento": "comparecimento_2024_t2",
                 "abstencao": "abstencao_2024_t2"})

    out = t1.merge(t2, on="id_local", how="left")
    out["taxa_abst_2024"] = out.abstencao_2024 / out.aptos_2024
    out["taxa_abst_2024_t2"] = out.abstencao_2024_t2 / out.aptos_2024_t2

    log(f"locais com abstencao 2024 (t1): {len(out)}")
    log(out.groupby("CD_MUNICIPIO").size().to_string())
    out.to_csv(cfg.DIR_PROCESSADOS / "abstencao_local_2024.csv", index=False, encoding="utf-8")
    return out


def validar_comparecimento(abst2024: pd.DataFrame):
    """Cruza QT_COMPARECIMENTO de C com a soma de QT_VOTOS (Prefeito) do CSV ja em disco."""
    log("--- Validacao cruzada com votacao_secao_2024_PB.csv (em disco) ---")
    if not cfg.CSV_VOTACAO_2024.exists():
        log("AVISO: votacao_secao_2024_PB.csv nao encontrado; pulando validacao cruzada.")
        return
    soma = None
    for chunk in pd.read_csv(cfg.CSV_VOTACAO_2024, sep=cfg.TSE_SEP, encoding=cfg.TSE_ENCODING,
                              dtype=str, chunksize=300_000, low_memory=False):
        chunk = chunk[chunk["CD_MUNICIPIO"].astype(str).str.strip().astype(int).isin(cfg.CD_TSE)]
        chunk = chunk[chunk["CD_ELEICAO"].astype(str).str.strip().astype(int).isin(cfg.CD_ELEICAO_ORDINARIA)]
        chunk = chunk[chunk["DS_CARGO"] == "Prefeito"]
        if len(chunk) == 0:
            continue
        chunk["QT_VOTOS"] = pd.to_numeric(chunk["QT_VOTOS"], errors="coerce").fillna(0)
        chunk = add_ids(chunk)
        g = chunk.groupby(["NR_TURNO", "id_local"], as_index=False)["QT_VOTOS"].sum()
        soma = g if soma is None else pd.concat([soma, g]).groupby(["NR_TURNO", "id_local"], as_index=False).sum()

    soma1 = soma[soma.NR_TURNO == "1"][["id_local", "QT_VOTOS"]].rename(columns={"QT_VOTOS": "comp_check"})
    comp = abst2024[["id_local", "comparecimento_2024"]].merge(soma1, on="id_local", how="left")
    comp["dif"] = comp.comparecimento_2024 - comp.comp_check
    divergentes = comp[comp.dif.abs() > 0]
    log(f"locais checados: {len(comp)}; divergencias (QT_COMPARECIMENTO != soma QT_VOTOS Prefeito): {len(divergentes)}")
    if len(divergentes):
        log(divergentes.head(10).to_string())
    return comp


# ---------------------------------------------------------------------------
# 2) Coordenadas e cadastro dos locais (fonte A, 2024, turno 1)
# ---------------------------------------------------------------------------
def preparar_locais_2024():
    log("--- 2) Cadastro e coordenadas dos locais 2024 (A_locais_2024) ---")
    a = ler_filtrado("A_locais_2024")
    a = a[a.NR_TURNO == "1"].copy()
    a = add_ids(a)
    a = a.drop_duplicates("id_local").copy()

    lat = pd.to_numeric(a["NR_LATITUDE"].str.replace(",", ".", regex=False), errors="coerce")
    lon = pd.to_numeric(a["NR_LONGITUDE"].str.replace(",", ".", regex=False), errors="coerce")
    valido = (lat.notna() & lon.notna() & (lat != -1) & (lon != -1) &
              lat.between(*cfg.BBOX_PB["lat"]) & lon.between(*cfg.BBOX_PB["lon"]))
    a["lat"] = np.where(valido, lat, np.nan)
    a["lon"] = np.where(valido, lon, np.nan)
    a["fonte_coord"] = np.where(valido, "tse2024", "ausente")

    cols = ["id_local", "CD_MUNICIPIO", "NR_ZONA", "NR_LOCAL_VOTACAO", "NM_LOCAL_VOTACAO",
            "DS_ENDERECO", "NM_BAIRRO", "NR_CEP", "lat", "lon", "fonte_coord",
            "CD_SITU_LOCAL_VOTACAO", "DS_SITU_LOCAL_VOTACAO"]
    out = a[cols].copy()
    cobertura = out.groupby("CD_MUNICIPIO")["fonte_coord"].apply(lambda s: (s != "ausente").mean())
    log("cobertura de coordenadas TSE 2024 por municipio:\n" + (cobertura * 100).round(1).to_string())
    out.to_csv(cfg.DIR_PROCESSADOS / "locais_2024.csv", index=False, encoding="utf-8")
    return out


def preparar_locais_2026():
    log("--- 2b) Cadastro e coordenadas dos locais 2026 (B2_locais_2026) ---")
    b2 = ler_filtrado("B2_locais_2026")
    b2 = b2[b2.NR_TURNO == "1"].copy()
    b2 = add_ids(b2)
    b2 = b2.drop_duplicates("id_local").copy()
    # ACHADO 16/09/2026: ao contrário de A (2024), o arquivo 2026 usa vírgula decimal.
    lat = pd.to_numeric(b2["NR_LATITUDE"].str.replace(",", ".", regex=False), errors="coerce")
    lon = pd.to_numeric(b2["NR_LONGITUDE"].str.replace(",", ".", regex=False), errors="coerce")
    valido = (lat.notna() & lon.notna() & (lat != -1) & (lon != -1) &
              lat.between(*cfg.BBOX_PB["lat"]) & lon.between(*cfg.BBOX_PB["lon"]))
    b2["lat"] = np.where(valido, lat, np.nan)
    b2["lon"] = np.where(valido, lon, np.nan)
    cols = ["id_local", "CD_MUNICIPIO", "NR_ZONA", "NR_LOCAL_VOTACAO", "NM_LOCAL_VOTACAO",
            "DS_ENDERECO", "NM_BAIRRO", "lat", "lon"]
    out = b2[cols].rename(columns={"id_local": "id_local_2026", "lat": "lat_2026", "lon": "lon_2026",
                                    "NM_LOCAL_VOTACAO": "NM_LOCAL_VOTACAO_2026",
                                    "DS_ENDERECO": "DS_ENDERECO_2026"})
    log(f"locais 2026 (turno 1): {len(out)}")
    out.to_csv(cfg.DIR_PROCESSADOS / "locais_2026.csv", index=False, encoding="utf-8")
    return out


# ---------------------------------------------------------------------------
# 3) Faixas etarias 2026 por local (fonte B)
# ---------------------------------------------------------------------------
def preparar_faixas_2026():
    log("--- 3) Eleitores por faixa etaria 2026 (B_perfil_2026) ---")
    b = ler_filtrado("B_perfil_2026")
    b = add_ids(b)
    b["QT_ELEITORES"] = pd.to_numeric(b["QT_ELEITORES"], errors="coerce").fillna(0)
    faixas = (b.groupby(["id_local", "CD_MUNICIPIO", "DS_FAIXA_ETARIA"], as_index=False)
                ["QT_ELEITORES"].sum())
    faixas[["idade_min", "idade_max"]] = faixas["DS_FAIXA_ETARIA"].apply(
        lambda d: pd.Series(parse_faixa(d)))
    invalidas = faixas[faixas.idade_min.isna()]
    if len(invalidas):
        log(f"faixas invalidas/nao classificadas: {invalidas['DS_FAIXA_ETARIA'].unique().tolist()} "
            f"({invalidas.QT_ELEITORES.sum():.0f} eleitores excluidos do denominador)")
    faixas_validas = faixas[faixas.idade_min.notna()].copy()

    total_local = faixas_validas.groupby("id_local", as_index=False)["QT_ELEITORES"].sum().rename(
        columns={"QT_ELEITORES": "eleitores_2026"})
    jlo, jhi = cfg.FAIXA_JOVEM
    jovens = faixas_validas[(faixas_validas.idade_min >= jlo) & (faixas_validas.idade_max <= jhi)]
    jovens_local = jovens.groupby("id_local", as_index=False)["QT_ELEITORES"].sum().rename(
        columns={"QT_ELEITORES": "jovens_2026"})

    resumo = total_local.merge(jovens_local, on="id_local", how="left")
    resumo["jovens_2026"] = resumo["jovens_2026"].fillna(0)
    resumo["prop_jovem_2026"] = resumo.jovens_2026 / resumo.eleitores_2026

    log(f"locais com eleitorado 2026: {len(resumo)}; total eleitores: {resumo.eleitores_2026.sum():.0f}; "
        f"total jovens 16-29: {resumo.jovens_2026.sum():.0f}")

    faixas_validas.to_csv(cfg.DIR_PROCESSADOS / "faixas_local_2026.csv", index=False, encoding="utf-8")
    resumo.to_csv(cfg.DIR_PROCESSADOS / "resumo_faixas_local_2026.csv", index=False, encoding="utf-8")
    return faixas_validas, resumo


# ---------------------------------------------------------------------------
# 4) Abstencao por faixa etaria 2024, nivel zona (fonte D)
# ---------------------------------------------------------------------------
def preparar_abstencao_faixa_zona():
    log("--- 4) Abstencao por faixa etaria 2024, nivel zona (D_comp_abst_2024) ---")
    d = ler_filtrado("D_comp_abst_2024")
    d = d[d.NR_TURNO == "1"].copy()
    for col in ["QT_APTOS", "QT_COMPARECIMENTO", "QT_ABSTENCAO"]:
        d[col] = pd.to_numeric(d[col], errors="coerce").fillna(0)
    d["id_zona"] = d.CD_MUNICIPIO.str.strip() + "-" + d.NR_ZONA.str.strip()

    faixas = (d.groupby(["id_zona", "CD_MUNICIPIO", "DS_FAIXA_ETARIA"], as_index=False)
                .agg(aptos=("QT_APTOS", "sum"), comparecimento=("QT_COMPARECIMENTO", "sum"),
                     abstencao=("QT_ABSTENCAO", "sum")))
    faixas[["idade_min", "idade_max"]] = faixas["DS_FAIXA_ETARIA"].apply(
        lambda x: pd.Series(parse_faixa(x)))
    faixas_validas = faixas[faixas.idade_min.notna()].copy()

    jlo, jhi = cfg.FAIXA_JOVEM
    jov = faixas_validas[(faixas_validas.idade_min >= jlo) & (faixas_validas.idade_max <= jhi)]
    jov_zona = jov.groupby("id_zona", as_index=False).agg(
        aptos_jovem_2024=("aptos", "sum"), abst_jovem_2024=("abstencao", "sum"))
    jov_zona["taxa_abst_jovem_2024_zona"] = jov_zona.abst_jovem_2024 / jov_zona.aptos_jovem_2024

    tot_zona = faixas_validas.groupby("id_zona", as_index=False).agg(
        aptos_zona=("aptos", "sum"), abstencao_zona=("abstencao", "sum"))
    tot_zona["taxa_abst_2024_zona"] = tot_zona.abstencao_zona / tot_zona.aptos_zona

    zona = tot_zona.merge(jov_zona, on="id_zona", how="left")
    log(f"zonas com abstencao por faixa: {len(zona)}")
    faixas_validas.to_csv(cfg.DIR_PROCESSADOS / "abstencao_faixa_zona_2024.csv", index=False, encoding="utf-8")
    zona.to_csv(cfg.DIR_PROCESSADOS / "abstencao_jovem_zona_2024.csv", index=False, encoding="utf-8")
    return faixas_validas, zona


# ---------------------------------------------------------------------------
# 5) Casamento locais 2024 <-> 2026
# ---------------------------------------------------------------------------
def casar_locais(loc24: pd.DataFrame, loc26: pd.DataFrame):
    log("--- 5) Casamento de locais 2024 <-> 2026 ---")
    m = loc24.merge(loc26, left_on="id_local", right_on="id_local_2026", how="outer", indicator=True)
    m["status_match"] = m["_merge"].map({"both": "ok", "left_only": "extinto_2026", "right_only": "novo_2026"})
    m = m.drop(columns="_merge")

    nao_casados = m[m.status_match != "ok"].copy()
    log(f"casados diretamente por id_local: {(m.status_match == 'ok').sum()} / {len(loc24)} locais 2024 "
        f"({100 * (m.status_match == 'ok').sum() / max(len(loc24), 1):.1f}%)")

    # 2a passada: tentar casar extinto_2026 x novo_2026 do mesmo municipio por nome
    ext = nao_casados[nao_casados.status_match == "extinto_2026"].copy()
    nov = nao_casados[nao_casados.status_match == "novo_2026"].copy()
    ext["nm_norm"] = ext["NM_LOCAL_VOTACAO"].apply(normalizar_txt)
    nov["nm_norm"] = nov["NM_LOCAL_VOTACAO_2026"].apply(normalizar_txt)
    casamentos_extra = []
    for mun, grupo_ext in ext.groupby("CD_MUNICIPIO_x"):
        grupo_nov = nov[nov.CD_MUNICIPIO_y == mun]
        for _, row in grupo_ext.iterrows():
            if not row["nm_norm"]:
                continue
            melhor, melhor_score = None, 0.0
            for _, cand in grupo_nov.iterrows():
                score = difflib.SequenceMatcher(None, row["nm_norm"], cand["nm_norm"]).ratio()
                if score > melhor_score:
                    melhor, melhor_score = cand, score
            if melhor is not None and melhor_score >= 0.90:
                casamentos_extra.append((row["id_local"], melhor["id_local_2026"], melhor_score))

    log(f"casamentos adicionais por nome (>=0.90): {len(casamentos_extra)}")
    ids_2026_consumidos = []
    for id_local, id_local_2026, score in casamentos_extra:
        m.loc[m.id_local == id_local, "status_match"] = "nome"
        vals = loc26[loc26.id_local_2026 == id_local_2026].iloc[0]
        for col in loc26.columns:
            if col != "id_local_2026":
                m.loc[m.id_local == id_local, col] = vals[col]
        m.loc[m.id_local == id_local, "id_local_2026"] = id_local_2026
        ids_2026_consumidos.append(id_local_2026)

    # remove a linha "novo_2026" avulsa que sobra quando ela foi casada por nome acima
    # (senão o mesmo local físico entraria duas vezes: uma como "nome", outra como "novo_2026")
    if ids_2026_consumidos:
        m = m[~((m.status_match == "novo_2026") & (m.id_local_2026.isin(ids_2026_consumidos)))].copy()

    # locais sem par em 2024 (novo_2026 que não casou por nome) ainda não têm "id_local" —
    # usamos o próprio id_local_2026 como identidade única, para que entrem no pipeline
    # espacial em vez de serem descartados (achado 16/09/2026: ~4% do eleitorado 2026
    # ficava de fora por não existir um local de votação com o mesmo número em 2024).
    sem_id = m["id_local"].isna()
    m.loc[sem_id, "id_local"] = m.loc[sem_id, "id_local_2026"]
    log(f"locais novos em 2026 incorporados com id próprio: {int(sem_id.sum())}")

    resumo_status = m.status_match.value_counts()
    log("status final:\n" + resumo_status.to_string())
    m.to_csv(cfg.DIR_PROCESSADOS / "locais_master.csv", index=False, encoding="utf-8")
    return m


def main():
    utils.garantir_pastas()
    abst = preparar_abstencao_2024()
    validar_comparecimento(abst)
    loc24 = preparar_locais_2024()
    loc26 = preparar_locais_2026()
    preparar_faixas_2026()
    preparar_abstencao_faixa_zona()
    casar_locais(loc24, loc26)
    log("Etapa 2 concluida.")


if __name__ == "__main__":
    main()
