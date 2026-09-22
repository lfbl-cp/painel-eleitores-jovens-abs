# -*- coding: utf-8 -*-
"""
Etapa 6 - Dashboard: monta o HTML autocontido a partir de saida/*.geojson|json,
embutindo Leaflet + Chart.js e os dados em formato compacto.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as cfg
from importlib.util import spec_from_file_location, module_from_spec

_spec = spec_from_file_location("utils00", Path(__file__).parent / "00_utils.py")
utils = module_from_spec(_spec)
_spec.loader.exec_module(utils)
log = utils.log

CORES_MUN = {
    20516: "#0072B2", 19810: "#E69F00", 21750: "#009E73",
    19372: "#CC79A7", 19658: "#D55E00", 19933: "#56B4E9",
}


def carregar_json(nome):
    return json.loads((cfg.DIR_SAIDA / nome).read_text(encoding="utf-8"))


def anexar_faixas_compactas(geo: dict, faixas_tidy: list, id_prop_candidatos: list, idx_por_faixa: dict):
    por_id = {}
    for row in faixas_tidy:
        por_id.setdefault(row["id"], {})[idx_por_faixa[row["faixa"]]] = row["qt_2026"]
    for feat in geo["features"]:
        p = feat["properties"]
        fid = None
        for c in id_prop_candidatos:
            if c in p and p[c] is not None:
                fid = p[c]
                break
        feat["properties"] = {k: v for k, v in p.items() if v is not None or k in ("id_bairro", "id_local")}
        feat["properties"]["f"] = por_id.get(fid, {})
    return geo


def montar_locais(geo: dict, faixas_tidy: list, idx_por_faixa: dict) -> dict:
    """Versão enxuta de locais.geojson para o mapa de círculos por local de votação:
    só o necessário para posicionar e dimensionar cada ponto por faixa etária (sem
    os campos de LISA/nível, que são calculados por bairro, não por local)."""
    por_id = {}
    for row in faixas_tidy:
        por_id.setdefault(row["id"], {})[idx_por_faixa[row["faixa"]]] = row["qt_2026"]
    feats = []
    for feat in geo["features"]:
        p = feat["properties"]
        feats.append({
            "type": "Feature",
            "geometry": feat["geometry"],
            "properties": {
                "id_local": p["id_local"],
                "cd_mun_tse": int(p["CD_MUNICIPIO"]),
                "nm": p["NM_LOCAL_VOTACAO"],
                "end": p.get("DS_ENDERECO"),
                "bairro": p.get("NM_BAIRRO"),
                "f": por_id.get(p["id_local"], {}),
            },
        })
    return {"type": "FeatureCollection", "features": feats}


def arredondar_geometria(geo: dict, casas=5):
    def rr(coords):
        if isinstance(coords[0], (int, float)):
            return [round(c, casas) for c in coords]
        return [rr(c) for c in coords]

    for feat in geo["features"]:
        geom = feat.get("geometry")
        if geom and geom.get("coordinates"):
            geom["coordinates"] = rr(geom["coordinates"])
    return geo


def main():
    log("--- Montando estrutura de dados do painel ---")
    resumo = carregar_json("resumo.json")
    bairros = carregar_json("bairros.geojson")
    municipios_geo = carregar_json("municipios.geojson")
    faixas_bairros = carregar_json("faixas_bairros.json")
    faixas_abst_zona = carregar_json("faixas_abst_zona.json")
    locais = carregar_json("locais.geojson")
    faixas_locais = carregar_json("faixas_locais.json")

    faixas_meta = resumo["faixas"]
    idx_por_faixa = {f["faixa"]: i for i, f in enumerate(faixas_meta)}

    # Abstenção por faixa etária, nível zona (único nível publicado pelo TSE) — agregada
    # por município para alimentar a seção "Abstenção por faixa etária" do painel.
    abst_zona_por_mun = {}
    for row in faixas_abst_zona:
        cd_mun = row["id_zona"].split("-")[0]
        idx = idx_por_faixa.get(row["DS_FAIXA_ETARIA"])
        if idx is None:
            continue
        acc = abst_zona_por_mun.setdefault(cd_mun, {}).setdefault(idx, {"aptos": 0, "abstencao": 0})
        acc["aptos"] += row["aptos"]
        acc["abstencao"] += row["abstencao"]

    presets = {}
    for nome, (lo, hi) in cfg.PRESETS.items():
        presets[nome] = [i for i, f in enumerate(faixas_meta)
                          if f["idade_min"] is not None and f["idade_min"] >= lo and f["idade_max"] <= hi]

    bairros = anexar_faixas_compactas(bairros, faixas_bairros, ["id_bairro"], idx_por_faixa)
    bairros = arredondar_geometria(bairros, 5)
    municipios_geo = arredondar_geometria(municipios_geo, 4)
    locais = montar_locais(locais, faixas_locais, idx_por_faixa)
    locais = arredondar_geometria(locais, 5)

    municipios = [{"cd_tse": cd, "nm": nome, "bloco": bloco, "cor": CORES_MUN.get(cd, "#888")}
                  for cd, (cd_ibge, nome, bloco) in cfg.MUNICIPIOS.items()]

    data = {
        "meta": {
            "gerado_em": resumo["gerado_em"],
            "avisos": resumo["avisos_metodologicos"],
            "parametros": resumo["parametros"],
        },
        "faixas": faixas_meta,
        "presets": presets,
        "municipios": municipios,
        "bairros": bairros,
        "municipios_geo": municipios_geo,
        "abstZonaPorMun": abst_zona_por_mun,
        "locais": locais,
    }

    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    data_json = data_json.replace("</script", "<\\/script")
    log(f"JSON de dados: {len(data_json)/1e6:.2f} MB")
    # valida que o JSON é reparseável antes de embutir
    json.loads(data_json)

    dash_dir = cfg.DIR_DASHBOARD
    leaflet_css = (dash_dir / "vendor" / "leaflet.css").read_text(encoding="utf-8")
    leaflet_js = (dash_dir / "vendor" / "leaflet.js").read_text(encoding="utf-8")
    chart_js = (dash_dir / "vendor" / "chart.js").read_text(encoding="utf-8")
    app_css = (dash_dir / "static" / "style.css").read_text(encoding="utf-8")
    app_js = (dash_dir / "static" / "app.js").read_text(encoding="utf-8")

    from jinja2 import Environment, FileSystemLoader
    env = Environment(loader=FileSystemLoader(str(dash_dir)), autoescape=False)
    tpl = env.get_template("template.html")
    html = tpl.render(leaflet_css=leaflet_css, leaflet_js=leaflet_js, chart_js=chart_js,
                       app_css=app_css, app_js=app_js, data_json=data_json,
                       gerado_em=resumo["gerado_em"])

    saida = cfg.DIR_SAIDA / "painel_eleitores_jovens_abstencao.html"
    saida.write_text(html, encoding="utf-8")
    tamanho_mb = saida.stat().st_size / 1e6
    log(f"Painel gerado: {saida} ({tamanho_mb:.2f} MB)")

    if tamanho_mb > 3.5:
        log("AVISO: arquivo acima de 3,5 MB; considerar aumentar a tolerância de simplificação.")

    import re
    externos = re.findall(r'(?:src|href)="(https?://[^"]+)"', html)
    permitidos = ("basemaps.cartocdn.com", "arcgisonline.com", "fonts.googleapis.com", "leafletjs.com")
    externos = [e for e in externos if not any(p in e for p in permitidos)]
    if externos:
        log(f"AVISO: referências externas inesperadas no HTML: {externos}")
    else:
        log("OK: nenhuma referência externa além dos tiles de mapa (esperado, requer internet só para o basemap).")

    log("Etapa 6 concluída.")


if __name__ == "__main__":
    main()
