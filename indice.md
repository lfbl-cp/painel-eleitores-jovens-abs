# Nota metodológica — Escore e nível de oportunidade

## O que o índice tenta responder

A pergunta é: dado um conjunto de bairros, quais se destacam por combinar duas coisas ao mesmo tempo — abstenção alta em 2024 e proporção alta de eleitores de uma faixa etária em 2026 (16–29 anos por padrão)? Um bairro que só tem uma das duas características não deveria ficar no topo. Um bairro com as duas deveria.

## Grupo de referência (bloco)

Abstenção e % na faixa etária de cada bairro são sempre comparadas dentro do seu **bloco**: todos os bairros da RMJP (João Pessoa, Bayeux, Santa Rita, Cabedelo e Conde) entre si, e todos os de Campina Grande entre si — nunca RMJP contra Campina Grande. Esse agrupamento é fixo: não muda se o painel estiver filtrado por município. Filtrar só decide o que é desenhado na tela; a média, o desvio-padrão, a mediana e os quartis usados no cálculo continuam sendo os do bloco inteiro.

## Escore de oportunidade

Para cada bairro, a taxa de abstenção e a % de eleitores na faixa etária selecionada são convertidas em z-score — quantos desvios-padrão acima ou abaixo da média do bloco cada variável está — e os dois z-scores são somados:

```
escore = z(taxa_abstenção) + z(%_na_faixa)
```

Um bairro na média nas duas variáveis tem escore perto de 0; acima da média nas duas, escore positivo; abaixo nas duas, negativo. É um indicador relativo de triagem — não tem unidade real (não se lê como "escore 5 = X% de algo") e não é uma métrica eleitoral oficial.

## Nível (Prioritária / Alta / Média / Baixa)

O escore ordena, mas não decide sozinho quem entra numa lista de prioridade — para isso, cada bairro recebe também um **nível**, calculado comparando abstenção e % na faixa etária contra a **mediana** do bloco (não a média: mediana e quartil reagem menos a valores muito extremos, como um bairro que concentra moradia estudantil e tem quase metade do eleitorado na faixa de 16–29 anos):

- **Prioritária** — as duas variáveis no quartil mais alto do bloco (top 25%) **ou** o bairro forma, com seus vizinhos, um agrupamento espacial estatisticamente significativo de abstenção e juventude altas (LISA bivariado, α = 0,05, contiguidade Queen).
- **Alta** — as duas variáveis acima da mediana do bloco, sem chegar ao quartil mais alto.
- **Média** — só uma das duas variáveis acima da mediana.
- **Baixa** — nenhuma das duas acima da mediana.

## Critério de recomendação

O Ranking de oportunidade, o Mapa — Bairros recomendados e o relatório síntese usam todos o mesmo corte: bairros classificados como nível **Alta** ou **Prioritária**. Dentro desse conjunto, a ordenação é por nível (Prioritária antes de Alta) e, dentro do mesmo nível, pelo escore.

## Limites do indicador

- Escore, nível e LISA são calculados para cada uma das faixas etárias oferecidas no painel (16–29, 30–39, 40–49, 50–59 e 60+ anos) e mudam quando a faixa muda; não há combinações livres de faixa.
- É um indicador de triagem para orientar o trabalho de campo, não uma métrica eleitoral oficial nem uma previsão de resultado.
- Bairros sem local de votação dentro do polígono, ou fora da malha de bairros do IBGE, não têm escore/nível — não é falha de coleta, é limitação da malha oficial (mais comum em Campina Grande e Santa Rita) ou ausência de urna naquele território.
