# Validação — painel eleitores jovens x abstenção

Gerado em 2026-09-16 22:52

| Município | Locais | Geocodificados | Bairros | Aptos 2024 | Abstenção 2024 | Eleitores 2026 | % jovem 16-29 |
|---|---|---|---|---|---|---|---|
| João Pessoa | 236 | 236 | 64 | 566290 | 19.3% | 583050 | 21.0% |
| Bayeux | 38 | 38 | 14 | 75831 | 14.7% | 74483 | 22.5% |
| Santa Rita | 60 | 60 | 18 | 101702 | 14.5% | 103411 | 23.6% |
| Cabedelo | 36 | 36 | 24 | 54561 | 20.7% | 54149 | 21.6% |
| Conde | 14 | 14 | 14 | 27264 | 14.1% | 27306 | 25.3% |
| Campina Grande | 131 | 131 | 60 | 298888 | 15.6% | 304174 | 22.0% |

## Avisos metodológicos
- Abstenção 2024 refere-se ao 1º turno (06/10/2024) da eleição municipal ordinária; João Pessoa e Campina Grande tiveram 2º turno (27/10/2024), disponível como campo adicional.
- A Eleição Suplementar de Cabedelo (12/04/2026) foi excluída da base de abstenção.
- A abstenção específica de eleitores jovens só é publicada pelo TSE por zona eleitoral, não por seção/local; o valor em cada bairro/local é uma estimativa herdada da zona (média ponderada pelos locais, no caso dos bairros).
- Conde não possui bairros delimitados pelo IBGE; os polígonos usados são áreas aproximadas (diagrama de Voronoi) em torno de cada local de votação.
- A malha de bairros do IBGE cobre apenas uma fração do território de Campina Grande (~16%) e de Santa Rita (~5%): a zona rural e distritos (ex.: Catolé, Galante, São José da Mata em CG; Lerolândia, Tibiri, Forte Velho em Santa Rita) não são delimitados como bairro pelo IBGE. Por isso esses dois municípios concentram a maior parte dos bairros sem local de votação e dos locais fora de qualquer polígono de bairro — não é falha de coleta de dados, é limitação da malha oficial do IBGE (diagnóstico de 16/09/2026).
- 36 locais de votação existem em 2026 mas não existiam (com o mesmo número) em 2024; eles entram no painel com abstenção 2024 nula. Até 16/09/2026 esses locais eram descartados do pipeline, subestimando o eleitorado 2026 em cerca de 4% (~45 mil eleitores) — número corrigido a partir dessa data.