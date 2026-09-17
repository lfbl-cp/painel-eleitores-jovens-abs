# Plano: Painel Eleitores Jovens × Abstenção (RMJP núcleo + Campina Grande)

## Contexto

Pré-campanha 2026 (PB) quer identificar onde há oportunidade de captar apoio: territórios com **alta abstenção em 2024** e **alta proporção de eleitores jovens em 2026**. Entrega: um **HTML autocontido** (abre offline, compartilhável por WhatsApp/e-mail) com mapas por bairro e por local de votação, correlação e LISA.

O projeto existente é todo em R (sf/spdep/leaflet/flexdashboard). O usuário decidiu que este novo painel será em **Python**, na pasta hoje vazia `painel eleitores jovens abs/`. Python 3.13 já tem pandas, geopandas 1.1, shapely 2.1, pyogrio, libpysal, esda, scipy, jinja2 3.1.6. Não tem plotly/folium/pyarrow (não serão usados).

### Decisões do usuário
| Tema | Decisão |
|---|---|
| Linguagem | Python (pipeline + gerador HTML) |
| Jovem | 16–29 padrão; painel permite selecionar **qualquer combinação** de faixas etárias TSE |
| Municípios | João Pessoa, Bayeux, Santa Rita, Cabedelo, Conde, Campina Grande |
| Abstenção | Somente 2024. 1º turno padrão; 2º turno opcional em JP e CG |
| Abstenção jovem | **Sim, na v1**, mas confirmado em 16/09/2026 que o arquivo TSE (`perfil_comparecimento_abstencao_2024`) é agregado por **município x zona**, sem seção nem local. A taxa por bairro/local herda o valor da zona correspondente, marcada como estimativa. |
| Conde (sem bairros IBGE) | Voronoi dos 11 locais de votação, recortado ao município, rotulado "área aproximada" |
| Marca | Neutro: "Elaboração própria com dados TSE e IBGE" |

### Fatos verificados
| Município | CD_MUNICIPIO TSE | CD_MUN IBGE | Seções 2024 | Locais 2024 | 2º turno | Bairros IBGE 2022 |
|---|---|---|---|---|---|---|
| João Pessoa | 20516 | 2507507 | 1 625 | 216 | Sim | 64 |
| Campina Grande | 19810 | 2504009 | 931 | 124 | Sim | 60 |
| Bayeux | 19372 | 2501807 | 238 | 37 | Não | 14 |
| Santa Rita | 21750 | 2513703 | 316 | 57 | Não | 18 |
| Cabedelo | 19658 | 2503209 | 156 | 30 | Não | 24 |
| Conde | 19933 | 2504603 | 74 | 11 | Não | 0 (100 setores, 2 distritos) |

- Malhas em disco (EPSG:4674): `dados/dados espaciais/pb_setores_censitarios2020/PB_bairros_CD2022.shp` (257 bairros PB), `dados/dados espaciais/PB_setores_CD2022/PB_setores_CD2022.shp` (9 639 setores; usar para dissolver o limite de Conde).
- `dados/eleitorais/votacao_secao_2024_PB.csv` em disco: usar para **validação cruzada** do comparecimento (Σ QT_VOTOS de Prefeito por seção) e como cadastro de locais 2024.
- `dados/linkador_bases.xlsx`: chave TSE↔IBGE (já usada para confirmar os códigos acima).
- **Portal TSE devolveu 403 para `requests` neste ambiente.** Download automático com User-Agent de navegador + caminho manual documentado (usuário baixa o zip e coloca em `dados_brutos/zips/`).
- Eleitorado 2026 já divulgado (jul/2026), então `perfil_eleitor_secao_2026_PB.zip` deve existir; fallback `perfil_eleitor_secao_ATUAL_PB.zip`.
- Paleta visual do usuário em `Mapeamento de liderancas/styles_v2.css` (navbar `#1a252f`, destaque `#2980b9`, texto `#2c3e50`, fundo `#f8f9fa`). LISA nos relatórios anteriores: HH `#B2182B`, LL `#2166AC`, LH `#67A9CF`, HL `#EF8A62`, ns `#cccccc`.
- Scripts R antigos hardcodam `~/Pré campanha flávio 2026` (com acento, caminho inexistente). Novo projeto: `pathlib` relativo ao próprio projeto, nunca caminhos absolutos.

---

## Estrutura de arquivos (tudo dentro de `painel eleitores jovens abs/`)

```
README.md                    # como rodar, fontes, contrato de dados, download manual
requirements.txt
config.py                    # BASE=Path(__file__).parent; MUNICIPIOS; parâmetros; caminhos das malhas em ../dados
scripts/
  00_utils.py                # ler_tse(), normalizar_txt(), parse_faixa(), log()
  01_download.py             # baixa/cacheia zips TSE, extrai, filtra PB + 6 municípios → dados_brutos/filtrados/
  02_preparo.py              # seção→local; aptos/abst 2024 t1/t2; faixas 2026; abst por faixa 2024; casamento 2024↔2026
  03_geocodificacao.py       # coords TSE → fallbacks → locais_geo.csv + relatório de cobertura
  04_espacial.py             # sjoin bairros; Voronoi Conde; agregação; pesos; Moran/LISA/BV; correlações; tipologia
  05_exportar.py             # GeoJSON/JSON compactos + resumo.json + validacao.md
  06_dashboard.py            # gera o HTML autocontido
  run_all.py                 # 01→06, flags --skip-download --sem-perfil-abst
dashboard/
  template.html              # Jinja2
  static/style.css, static/app.js
  vendor/                    # leaflet-1.9.4.min.js/.css, chart-4.x.umd.min.js, VERSIONS.txt (URL + sha256)
  00_vendor.py               # baixa vendors uma vez
dados_brutos/  zips/  extraidos/  filtrados/  cache/  manual/coords_manual.csv
dados_processados/           # csv intermediários
saida/                       # bairros.geojson, locais.geojson, municipios.geojson, faixas_*.json, resumo.json, validacao.md
                             # painel_eleitores_jovens_abstencao.html
```

`config.py` essencial:
```python
MUNICIPIOS = {20516:(2507507,'João Pessoa','RMJP'), 19372:(2501807,'Bayeux','RMJP'),
              21750:(2513703,'Santa Rita','RMJP'), 19658:(2503209,'Cabedelo','RMJP'),
              19933:(2504603,'Conde','RMJP'), 19810:(2504009,'Campina Grande','CG')}
FAIXA_JOVEM=(16,29); K_VIZINHOS=6; PERMUTACOES=999; SEED=42; CRS_METRICO=31985; ALPHA=0.05
PRESETS = {'16_29':(16,29), '16_24':(16,24), '18_34':(18,34), 'todos':(16,200)}
```

---

## Etapa 1 — Dados TSE (`01_download.py`)

URLs no padrão `https://cdn.tse.jus.br/estatistica/sead/odsele/<pasta>/<arquivo>.zip`. CSV latin1, `;`, aspas, sentinelas `#NULO#`, `#NE#`, `-1`, `-3`. Ler com `dtype=str`, converter depois. **Assertar colunas essenciais** e imprimir divergências (layout pode variar).

| Id | Arquivo | Abrangência | Colunas essenciais | Uso |
|---|---|---|---|---|
| A | `eleitorado_locais_votacao/eleitorado_local_votacao_2024.zip` | Nacional (filtrar SG_UF=PB por chunk) | NR_TURNO, CD_MUNICIPIO, NR_ZONA, NR_SECAO, NR_LOCAL_VOTACAO, NM_LOCAL_VOTACAO, DS_ENDERECO, NM_BAIRRO, NR_CEP, NR_LATITUDE, NR_LONGITUDE, QT_ELEITOR_SECAO | Coordenadas, mapa seção→local, bairro TSE |
| B | `perfil_eleitor_secao/perfil_eleitor_secao_2026_PB.zip` (fallback `_ATUAL_PB`) | UF | CD_MUNICIPIO, NR_ZONA, NR_SECAO, [NR_LOCAL_VOTACAO], CD/DS_FAIXA_ETARIA, QT_ELEITORES_PERFIL | Eleitores 2026 por faixa |
| B' | `eleitorado_locais_votacao/eleitorado_local_votacao_2026.zip` | Nacional | como A | Locais 2026, casamento com 2024 |
| C | `detalhe_votacao_secao/detalhe_votacao_secao_2024_PB.zip` | UF | NR_TURNO, CD_MUNICIPIO, NR_ZONA, NR_SECAO, NR_LOCAL_VOTACAO, DS_CARGO, QT_APTOS, QT_COMPARECIMENTO, **QT_ABSTENCOES** | Abstenção total t1/t2 |
| D | `perfil_comparecimento_abstencao/perfil_comparecimento_abstencao_2024.zip` | Nacional, vários GB | NR_TURNO, SG_UF, CD_MUNICIPIO, NR_ZONA, NR_SECAO, CD/DS_FAIXA_ETARIA, QT_APTOS, QT_COMPARECIMENTO, **QT_ABSTENCAO** | Abstenção por faixa etária |

- Cache: pular se `zipfile.is_zipfile(zip)`. Em 403/404: mensagem com a página do dataset e o caminho onde salvar; continuar quando o arquivo aparecer.
- D: `read_csv(chunksize=1_000_000, usecols=...)`, filtrar PB, gravar `dados_brutos/cache/perfil_comp_abst_2024_PB.csv.gz`; nunca reler o nacional. Flag `--sem-perfil-abst` para pular.
- Registrar `DT_GERACAO` de cada fonte em `dados_processados/fontes.json`.

`parse_faixa(DS_FAIXA_ETARIA)` por regex `^(\d+)(?: a (\d+))? anos`; `100 anos ou mais`→(100,120); `Inválido`/`-3`→NaN (fora do denominador, contado em resumo). Cobre tanto `18 a 20 anos` quanto `18/19/20 anos` separados.

## Etapa 2 — Preparo (`02_preparo.py`)

Chaves: `id_secao = CD_MUNICIPIO-NR_ZONA-NR_SECAO`, `id_local = CD_MUNICIPIO-NR_ZONA-NR_LOCAL_VOTACAO` (numeração de local é por zona).

1. **Abstenção 2024 (C):** filtrar `DS_CARGO == 'Prefeito'` (evita duplicar por cargo); agregar por `NR_TURNO × id_local` (seções agregadas podem zerar comparecimento na seção agregada, por isso agregar antes de calcular taxa). Pivot t1 (padrão) e t2 (JP/CG). Validar `aptos_t1 == aptos_t2` por município.
2. **Validação cruzada:** `Σ QT_VOTOS` de Prefeito por seção em `votacao_secao_2024_PB.csv` deve igualar `QT_COMPARECIMENTO` de C (tolerância 0; listar diferenças).
3. **Coordenadas (A, t1):** `drop_duplicates(id_local)`; vírgula decimal → ponto; inválido se `-1`/NaN/fora do bbox PB (lat −8.4..−5.9, lon −38.9..−34.7); detectar lat/lon trocados.
4. **Faixas 2026 (B [+B']):** agregar `QT_ELEITORES_PERFIL` por `id_local_2026 × faixa`. Se B não tiver NR_LOCAL_VOTACAO, juntar com B' por `id_secao`. `eleitores_2026` = soma das faixas válidas; `jovens` = faixas com 16 ≤ min e max ≤ 29.
5. **Abstenção por faixa 2024 (D, t1):** agregar `QT_APTOS`, `QT_ABSTENCAO` por `id_local × faixa`. Validar Σ aptos ≈ QT_APTOS de C (1%).
6. **Casamento 2024↔2026:** merge por `id_local`; não casados do mesmo município: `difflib.SequenceMatcher` sobre nome normalizado (≥0.90) ou endereço (≥0.85). `status_match ∈ {ok, nome, endereco, extinto_2026, novo_2026}`. Unidade final = local 2024 (precisa das duas variáveis); locais só de 2026 entram com abstenção `null`.

Saídas: `locais_master.csv`, `faixas_local_2026.csv`, `faixas_abst_local_2024.csv`, `secoes_2024.csv`.

## Etapa 3 — Geocodificação (`03_geocodificacao.py`)

Prioridade por local: (1) TSE 2024 válida; (2) TSE 2026 do local casado; (3) `dados_brutos/manual/coords_manual.csv`; (4) geocodificação online do endereço via ArcGIS `findAddressCandidates` (mesmo provedor que o usuário usou no R via tidygeocoder), aceitando só candidatos dentro do polígono do município; (5) `fonte_coord='ausente'` → fora do LISA de pontos; entra no bairro só se `NM_BAIRRO` TSE casar com bairro IBGE por nome. Imprimir tabela `fonte_coord × município`; alerta se cobertura < 95%. Só acionar (4) depois de ver o relatório.

## Etapa 4 — Espacial (`04_espacial.py`)

**Camadas** (tudo em EPSG:31985 para cálculo):
- Bairros: `PB_bairros_CD2022.shp` filtrado aos 5 municípios (180 polígonos), `make_valid`.
- **Conde:** limite = dissolve dos setores `CD_MUN=='2504603'`; `shapely.voronoi_polygons(MultiPoint(locais Conde), extend_to=envelope)` → clip ao município → `id_bairro='VOR-<id_local>'`, `nm_bairro='Área do local <nome>'`, `tipo_poligono='voronoi'`.
- `municipios.geojson`: dissolve de setores por município (contorno para o mapa offline).
- Locais: `points_from_xy(lon, lat)`.

**Ponto-em-polígono:** `sjoin(locais, bairros, predicate='within', how='left')`. Checar: duplicata por fronteira (manter 1º), polígono de outro município (coordenada suspeita → próximo fallback), NaN → `fora_bairro=True` e tentativa por nome TSE↔IBGE. Locais rurais de CG/Santa Rita fora de bairro: apenas flag, sem polígono.

**Agregação para bairro:** somas de aptos/abst/eleitores/jovens/faixas → taxas (média ponderada implícita). Bairro sem local → indicadores `null` (nunca 0) e `sem_local=True`, excluído do LISA.

**Pesos:** bairros `Queen.from_dataframe`, ilhas anexadas via `attach_islands(KNN k=1)`, `transform='r'`. Locais `KNN k=6` (densidade heterogênea inviabiliza banda fixa). Escopos: **bloco RMJP** (5 municípios contíguos), **bloco CG**, e **por município** (flag `n_pequeno` se < 10 unidades). Dashboard alterna escopo bloco/município.

**Estatística** (por escopo × unidade × preset de faixas):
```python
Moran(x, w, permutations=999)                      # global, abst e prop_jovem
Moran_Local(x, w, permutations=999, seed=SEED)     # .q 1=HH 2=LH 3=LL 4=HL; .p_sim
Moran_BV / Moran_Local_BV(tx_abst, prop_jovem, w)  # x=abstenção em i, y=jovens nos vizinhos → HH = alvo
pearsonr, spearmanr (+ Pearson ponderado por aptos)
```
`lisa_abst` não depende de faixa; `lisa_jovem` e `lisa_bv` calculados para os 4 presets (`16_29`, `16_24`, `18_34`, `todos`). Variante com `taxa_abst_jovem` (D) × `prop_jovem`.

**Tipologia "oportunidade"** (dentro do escopo): `score = z_abst + z_jov`; `nivel`: 4 Prioritária (HH bivariado p<0.05 **ou** ambos > Q3), 3 Alta (ambos > mediana), 2 Média (um > mediana), 1 Baixa. Colunas `*_j` para a versão com abstenção jovem.

## Etapa 5 — Exportação (`05_exportar.py`)

EPSG:4326; simplificar bairros com `shapely.coverage_simplify(tolerance≈15 m em 31985)` (preserva bordas compartilhadas), depois `set_precision(1e-5)`; JSON via `json.loads(gdf.to_json(na='null'))` + `dump(separators=(',',':'), ensure_ascii=False)`.

- `bairros.geojson`: `id_bairro, nm_bairro, tipo_poligono, cd_mun_tse, cd_mun_ibge, nm_mun, bloco, n_locais, sem_local, aptos_2024, abstencao_2024, aptos_2024_t2, abstencao_2024_t2, aptos_jovem_2024, abst_jovem_2024, eleitores_2026, jovens_2026, lisa_{bloco,mun}_abst, lisa_{bloco,mun}_jovem_<preset>, lisa_{bloco,mun}_bv_<preset>, z_*, oportunidade_{nivel,score}_{bloco,mun}, n_pequeno`.
- `locais.geojson`: idem + `id_local, id_local_2026, status_match, nr_zona, nm_local, endereco, bairro_tse, fonte_coord, id_bairro, nm_bairro, fora_bairro, n_secoes, comparecimento_2024`.
- `faixas_bairros.json`, `faixas_locais.json` (tidy): `{id, cd_faixa, ordem, idade_min, idade_max, qt_2026, aptos_2024, abst_2024}` — o cliente recalcula proporção e abstenção para qualquer seleção.
- `resumo.json`: parâmetros, fontes (URL, DT_GERACAO), lista de faixas, KPIs por município, correlações e Moran global por escopo×unidade×preset, contagens LISA, `validacoes[]`.
- `validacao.md`: relatório humano (ver Verificação).

Taxas (`tx_abst`, `prop_jovem`) **não** são gravadas: derivam-se no cliente dos totais, evitando inconsistência.

## Etapa 6 — Dashboard (`06_dashboard.py` + `dashboard/`)

**Stack:** Leaflet 1.9.4 + Chart.js 4 (scatter é o único gráfico), vanilla JS, **tudo embutido** (offline). Estimativa 1,2–1,9 MB (o painel anterior do usuário tinha 2 MB). Rejeitados: CDN (quebra offline), Plotly full (3,5 MB), folium (sem controle do filtro de faixas). Dados em `<script type="application/json" id="data">` em **formato colunar**; `</` escapado como `<\/`. No `leaflet.css`, remover `url(images/...)`.

**Basemap:** contornos de municípios e bairros sempre desenhados (legível offline); tiles CartoDB Positron como realce com `tileerror` → aviso discreto e ocultar camada. Botão satélite (Esri). `preferCanvas:true` para os ~475 circleMarkers.

**Layout desktop:** topbar (título neutro, seletor município, Bairros|Locais, seletor variável, escopo bloco|município, turno 1º|2º quando JP/CG) → linha de faixas (presets 16–29 / 16–24 / 18–34 / Todos + chips por faixa) → KPIs (aptos, abstenção %, jovens %, abstenção jovem %, r Pearson, Moran I) → mapa 60% | scatter 40% + ranking (busca sem acento, ordenável, top N, "Baixar CSV" com BOM e `;`) → "Como ler este painel" (collapsible) → rodapé com fontes e data. Mobile empilhado; chips com scroll horizontal. Brushing mapa↔scatter↔tabela via `state.selectedId`. Estado na URL hash.

**Recomputação no cliente** ao mudar faixas: `pct_jovem`, `tx_abst_jovem`, score de oportunidade (percentis no escopo), Pearson/Spearman/OLS, quebras quantílicas. LISA fica **precomputado para os 4 presets**; combinação personalizada + variável LISA → aviso amarelo "LISA disponível só para presets". LISA client-side fica como v2.

**Cores** (colorblind-safe): abstenção `YlOrBr` 5 classes; % jovens `Blues`; oportunidade `PuOr` divergente; LISA nas cores dos relatórios do usuário; municípios Okabe-Ito. UI na paleta de `styles_v2.css`. Números via `Intl.NumberFormat('pt-BR')`.

**Gerador:** ler `saida/*.geojson|json`, validar contrato (20+ faixas, LISA ∈ {HH,LH,LL,HL,NS}, soma faixas = total), colunarizar, Jinja2 `autoescape=False`, inlinar vendors, gravar `saida/painel_eleitores_jovens_abstencao.html`, logar tamanho e re-parsear o JSON embutido. Flag `--mun` para gerar um HTML por município se o tamanho estourar.

---

## Ordem de implementação
1. `config.py`, `00_utils.py`, `requirements.txt`, `README.md` esqueleto; testar leitura com `votacao_secao_2024_PB.csv`.
2. `01_download.py`: C primeiro (leve) → A, B, B' → D (chunks). Se 403, documentar download manual e seguir.
3. `02_preparo.py` + validação cruzada com CSV em disco.
4. `03_geocodificacao.py` → relatório de cobertura → decidir fallback online.
5. `04_espacial.py` (sjoin, Voronoi Conde, pesos, Moran/LISA/BV, tipologia).
6. `05_exportar.py` + `validacao.md` + `run_all.py`.
7. `00_vendor.py`; `template.html`/`style.css` com dados fictícios para fechar layout; `app.js` (derive, mapa, scatter, KPIs, tabela, CSV, hash, "Como ler").
8. `06_dashboard.py` com dados reais; ajustar tolerância/tamanho.

## Verificação
- **Pipeline:** contagens = tabela de fatos (3 340 seções, 475 locais; t2 só JP/CG); Σ aptos por município ≈ TSE 2024 (1%) e consistente entre A, C e D; comparecimento C == Σ votos Prefeito do CSV em disco; Σ eleitores 2026 ≈ divulgado (JP 585 279); cobertura de coordenadas ≥ 95%; `bairro_outro_municipio == 0`; lista de bairros sem local e locais fora de bairro; `w.islands == []` e sem NaN no esda; casamento 2024↔2026 ≥ 90%; GeoJSON sem `NaN`. Tudo em `resumo.validacoes` e `validacao.md`.
- **Dashboard:** `python scripts/06_dashboard.py` sem erro, tamanho ≤ 2,5 MB; abrir em Edge/Chrome via `start saida\...html`, console sem erros (só aviso de tiles offline, testar com Wi-Fi desligado); preset 16–29 → r e Moran I no cliente coincidem com `resumo.json` (exibir ambos, destacar divergência > 0,001); "Todos" → % jovens = 100%; nenhuma faixa → aviso; combinação custom + LISA → aviso amarelo; alternar município/unidade/escopo/turno sem quebras degeneradas (Conde, Cabedelo); brushing mapa↔scatter↔tabela; CSV abre no Excel pt-BR; layout 375 px no DevTools; `re.search(r'src="http|href="http')` no HTML final → só URL de tiles.

## Riscos
- Portal TSE 403: pode exigir download manual dos 5 zips (D é o pesado, centenas de MB).
- Layout de colunas TSE 2026 pode divergir; scripts assertam e reportam.
- Cobertura de coordenadas TSE em Conde/Santa Rita rural; fallback ArcGIS/manual.
