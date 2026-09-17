# -*- coding: utf-8 -*-
"""Funções utilitárias compartilhadas pelos scripts do pipeline."""
from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path
from datetime import datetime

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg


def log(msg: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def normalizar_txt(s) -> str:
    """Maiúsculas, sem acento, sem pontuação, espaços colapsados. Usada para casar
    nomes de locais/bairros entre bases diferentes."""
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return ""
    s = str(s).upper().strip()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


_FAIXA_RE = re.compile(r"^(\d+)\s*(?:A\s*(\d+))?\s*ANOS?(?:\s*OU\s*MAIS)?", re.IGNORECASE)


def parse_faixa(desc: str):
    """Converte um rótulo DS_FAIXA_ETARIA do TSE em (idade_min, idade_max).
    Retorna (None, None) para categorias inválidas ('Inválido', 'Não informado', etc.).
    Cobre tanto o layout '18 a 20 anos' quanto '18 anos'/'20 anos' e '100 anos ou mais'.
    """
    if desc is None or (isinstance(desc, float) and pd.isna(desc)):
        return None, None
    txt = normalizar_txt(desc)
    if not txt or "INVALID" in txt or "NAO INFORMAD" in txt or "NE" == txt:
        return None, None
    m = _FAIXA_RE.match(txt)
    if not m:
        return None, None
    lo = int(m.group(1))
    if "OU MAIS" in txt:
        return lo, 120
    hi = int(m.group(2)) if m.group(2) else lo
    return lo, hi


def faixa_em_preset(idade_min, idade_max, preset_lo, preset_hi) -> bool:
    """True se a faixa etária estiver inteiramente contida no preset [preset_lo, preset_hi]."""
    if idade_min is None or idade_max is None:
        return False
    return idade_min >= preset_lo and idade_max <= preset_hi


def ler_tse_csv(path: Path, usecols=None, dtype=str, chunksize=None, **kw):
    """Leitura padrão de CSV do TSE: latin1, ';', aspas, dtype=str por padrão."""
    return pd.read_csv(
        path,
        sep=cfg.TSE_SEP,
        encoding=cfg.TSE_ENCODING,
        dtype=dtype,
        na_values=cfg.TSE_NA,
        keep_default_na=False,
        usecols=usecols,
        chunksize=chunksize,
        low_memory=False,
        **kw,
    )


def to_num(series: pd.Series) -> pd.Series:
    """Converte série string TSE (vírgula decimal, sentinelas) para float."""
    s = series.astype(str).str.strip().str.replace(",", ".", regex=False)
    s = s.replace({"": None, "nan": None, "-1": None, "-3": None, "-4": None})
    return pd.to_numeric(s, errors="coerce")


def id_secao(cd_municipio, nr_zona, nr_secao) -> pd.Series:
    return (
        cd_municipio.astype(str).str.strip() + "-" +
        nr_zona.astype(str).str.strip() + "-" +
        nr_secao.astype(str).str.strip()
    )


def id_local(cd_municipio, nr_zona, nr_local) -> pd.Series:
    return (
        cd_municipio.astype(str).str.strip() + "-" +
        nr_zona.astype(str).str.strip() + "-" +
        nr_local.astype(str).str.strip()
    )


def garantir_pastas():
    for d in (cfg.DIR_ZIPS, cfg.DIR_EXTRAIDOS, cfg.DIR_FILTRADOS, cfg.DIR_CACHE,
              cfg.DIR_MANUAL, cfg.DIR_PROCESSADOS, cfg.DIR_SAIDA):
        d.mkdir(parents=True, exist_ok=True)
