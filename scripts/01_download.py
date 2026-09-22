# -*- coding: utf-8 -*-
"""
Etapa 1 — Download e filtragem dos dados TSE.

Baixa (com cache) os zips do Portal de Dados Abertos do TSE, extrai e filtra
para os 6 municípios do projeto, gravando CSVs pequenos em dados_brutos/filtrados/.

IMPORTANTE: o CDN do TSE (cdn.tse.jus.br) bloqueia requisições automatizadas
deste ambiente com um "Access Denied" da Akamai (confirmado com requests, curl e
PowerShell em 16/09/2026). Quando isso acontecer, o script imprime a página do
dataset e o caminho exato onde salvar o zip baixado manualmente pelo navegador,
e prossegue assim que encontrar o arquivo em dados_brutos/zips/.

Uso:
    python 01_download.py                  # tenta baixar tudo, pula o que já existe
    python 01_download.py --sem-perfil-abst  # pula o arquivo D (nacional, pesado)
    python 01_download.py --so C_detalhe_2024,A_locais_2024
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import zipfile
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from importlib.util import spec_from_file_location, module_from_spec

_spec = spec_from_file_location("utils00", Path(__file__).parent / "00_utils.py")
utils = module_from_spec(_spec)
_spec.loader.exec_module(utils)
log = utils.log
ler_tse_csv = utils.ler_tse_csv


def baixar_zip(nome: str, info: dict) -> Path | None:
    destino = cfg.DIR_ZIPS / info["arquivo"]
    if destino.exists() and zipfile.is_zipfile(destino):
        log(f"[{nome}] já em cache: {destino.name} ({destino.stat().st_size/1e6:.1f} MB)")
        return destino

    urls = [info["url"]] + ([info["fallback"]] if "fallback" in info else [])
    headers = {"User-Agent": cfg.UA, "Accept": "*/*", "Accept-Language": "pt-BR,pt;q=0.9",
               "Referer": "https://dadosabertos.tse.jus.br/"}

    for url in urls:
        try:
            log(f"[{nome}] tentando baixar: {url}")
            with requests.get(url, headers=headers, stream=True, timeout=180) as r:
                if r.status_code != 200:
                    log(f"[{nome}] HTTP {r.status_code} em {url}")
                    continue
                tmp = destino.with_suffix(".part")
                tamanho = 0
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
                        tamanho += len(chunk)
                if zipfile.is_zipfile(tmp):
                    tmp.rename(destino)
                    log(f"[{nome}] OK: {destino.name} ({tamanho/1e6:.1f} MB)")
                    return destino
                else:
                    log(f"[{nome}] resposta não é um zip válido (bloqueio/HTML de erro); descartando.")
                    tmp.unlink(missing_ok=True)
        except requests.RequestException as e:
            log(f"[{nome}] falha de rede: {e}")

    log(f"[{nome}] NÃO FOI POSSÍVEL BAIXAR AUTOMATICAMENTE.")
    log(f"[{nome}] Baixe manualmente em: {info['pagina']}")
    log(f"[{nome}] e salve o arquivo como: {destino}")
    return None


def extrair(nome: str, zip_path: Path) -> list[Path]:
    alvo = cfg.DIR_EXTRAIDOS / nome
    alvo.mkdir(parents=True, exist_ok=True)
    csvs = list(alvo.glob("*.csv"))
    if csvs:
        log(f"[{nome}] já extraído: {[c.name for c in csvs]}")
        return csvs
    with zipfile.ZipFile(zip_path) as z:
        membros = [m for m in z.namelist() if m.lower().endswith((".csv", ".pdf"))]
        z.extractall(alvo, members=membros)
    csvs = list(alvo.glob("*.csv"))
    log(f"[{nome}] extraído: {[c.name for c in csvs]}")
    return csvs


def filtrar_pb_municipios(nome: str, info: dict, csvs: list[Path]) -> Path | None:
    saida = cfg.DIR_FILTRADOS / f"{nome}.csv"
    if saida.exists():
        log(f"[{nome}] filtrado já existe: {saida.name}")
        return saida
    if not csvs:
        return None
    # zips nacionais às vezes já vêm divididos por UF (ex.: ..._PB.csv); preferir o
    # arquivo específico da PB quando existir, em vez do primeiro em ordem alfabética.
    pb_csvs = [c for c in csvs if c.stem.upper().endswith("_PB")]
    csv_path = pb_csvs[0] if pb_csvs else csvs[0]
    if pb_csvs:
        log(f"[{nome}] usando arquivo já recortado por UF: {csv_path.name}")

    # valida colunas essenciais antes de processar
    import pandas as pd
    cols_amostra = pd.read_csv(csv_path, sep=cfg.TSE_SEP, encoding=cfg.TSE_ENCODING, nrows=5, dtype=str).columns
    faltantes = [c for c in info["colunas"] if c not in cols_amostra]
    if faltantes:
        log(f"[{nome}] AVISO: colunas essenciais ausentes no layout baixado: {faltantes}")
        log(f"[{nome}] colunas encontradas: {list(cols_amostra)}")

    primeiro = True
    total_linhas = 0
    chunksize = 500_000 if info.get("nacional") or info.get("pesado") else None
    reader = ler_tse_csv(csv_path, chunksize=chunksize) if chunksize else [ler_tse_csv(csv_path)]
    for chunk in reader:
        if "SG_UF" in chunk.columns:
            chunk = chunk[chunk["SG_UF"] == "PB"]
        if "CD_MUNICIPIO" in chunk.columns:
            chunk = chunk[chunk["CD_MUNICIPIO"].astype(str).str.strip().astype(int).isin(cfg.CD_TSE)]
        if len(chunk) == 0:
            continue
        chunk.to_csv(saida, mode="a", index=False, header=primeiro, sep=";", encoding="utf-8")
        primeiro = False
        total_linhas += len(chunk)
        if chunksize:
            log(f"[{nome}] ... {total_linhas} linhas filtradas até agora")

    log(f"[{nome}] filtrado: {saida.name} ({total_linhas} linhas, {saida.stat().st_size/1e6:.2f} MB)")
    return saida


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sem-perfil-abst", action="store_true",
                     help="pula o download do arquivo D (nacional, pesado)")
    ap.add_argument("--so", type=str, default=None, help="lista de ids separados por vírgula")
    args = ap.parse_args()

    utils.garantir_pastas()

    fontes = dict(cfg.FONTES)
    if args.sem_perfil_abst:
        fontes.pop("D_comp_abst_2024", None)
    if args.so:
        ids = set(args.so.split(","))
        fontes = {k: v for k, v in fontes.items() if k in ids}

    resultado = {}
    for nome, info in fontes.items():
        log(f"=== Fonte {nome} ===")
        saida_filtrada = cfg.DIR_FILTRADOS / f"{nome}.csv"
        if saida_filtrada.exists():
            log(f"[{nome}] filtrado já existe, pulando download/extração: {saida_filtrada.name}")
            resultado[nome] = {"status": "ok", "arquivo_filtrado": str(saida_filtrada)}
            continue
        zpath = baixar_zip(nome, info)
        if zpath is None:
            resultado[nome] = {"status": "manual_pendente", "pagina": info["pagina"],
                                "destino_esperado": str(cfg.DIR_ZIPS / info["arquivo"])}
            continue
        csvs = extrair(nome, zpath)
        fcsv = filtrar_pb_municipios(nome, info, csvs)
        resultado[nome] = {"status": "ok" if fcsv else "extraido_sem_filtrar",
                            "arquivo_filtrado": str(fcsv) if fcsv else None}
        # limpeza: os CSVs extraídos podem trazer todas as 27 UFs (GBs); o zip
        # original já fica em cache em dados_brutos/zips/ e é suficiente para
        # reextrair no futuro, então a pasta extraída não precisa persistir.
        if fcsv:
            pasta_extraida = cfg.DIR_EXTRAIDOS / nome
            if pasta_extraida.exists():
                tamanho_mb = sum(f.stat().st_size for f in pasta_extraida.rglob("*") if f.is_file()) / 1e6
                shutil.rmtree(pasta_extraida)
                log(f"[{nome}] limpeza: removidos {tamanho_mb:.0f} MB de dados_brutos/extraidos/{nome}/ "
                    f"(zip em cache é suficiente para reprocessar)")

    with open(cfg.DIR_PROCESSADOS / "fontes_status.json", "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=2)

    pendentes = [n for n, r in resultado.items() if r["status"] == "manual_pendente"]
    if pendentes:
        log("")
        log("=" * 70)
        log("DOWNLOAD MANUAL NECESSÁRIO para: " + ", ".join(pendentes))
        log("O CDN do TSE bloqueia downloads automatizados deste ambiente (Akamai).")
        log("Para cada fonte pendente, abra a página do dataset, baixe o zip e")
        log("salve-o exatamente no caminho 'destino_esperado' indicado em:")
        log(f"  {cfg.DIR_PROCESSADOS / 'fontes_status.json'}")
        log("Depois rode este script novamente (os já baixados serão reaproveitados).")
        log("=" * 70)

    log("Concluído.")


if __name__ == "__main__":
    main()

