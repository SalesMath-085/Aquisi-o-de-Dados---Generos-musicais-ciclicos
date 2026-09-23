# Fontes, termos e licenças

## Wikipédia

- Página: `https://en.wikipedia.org/wiki/List_of_Billboard_Year-End_number-one_singles_and_albums`
- Método: uma requisição HTTP e leitura direta das colunas de singles da tabela HTML consolidada.
- `robots.txt`: `https://en.wikipedia.org/robots.txt`, consultado e armazenado antes da coleta.
- Licença indicada nas páginas: Creative Commons Attribution-ShareAlike 4.0; termos adicionais podem se aplicar.
- Atribuição: Wikipedia contributors, página consolidada, URL e data no log de proveniência.

## MusicBrainz

- Endpoint: `https://musicbrainz.org/ws/2/`
- Método: busca de recording e lookup por MBID em JSON.
- Limite respeitado: uma requisição por vez, com intervalo mínimo de 1,10 segundo, cache e retentativas.
- Identificação: `User-Agent` com nome, versão e contato informado pelo responsável do projeto.
- Core data: CC0 1.0.
- Supplementary data, incluindo tags e associações de gênero: CC BY-NC-SA 3.0.

As URLs e os parâmetros efetivamente usados, horários UTC, status HTTP, hashes e caminhos dos arquivos são registrados em `proveniencia.csv`.

## Coleta exploratória preservada

As páginas anuais de 1960 e 1961 foram baixadas durante a validação inicial. O servidor passou a responder com limite de requisições, então a estratégia foi substituída pela página consolidada, que exige uma única requisição. Os dois HTML continuam em `dados_brutos/` e no log por transparência, mas não alimentam a base tratada.
