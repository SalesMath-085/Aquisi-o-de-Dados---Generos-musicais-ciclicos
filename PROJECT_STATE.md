# Estado do projeto

Tema: ciclos da música popular — ascensão, queda e retorno de gêneros e estilos ao longo das décadas.

## Decisões consolidadas

- Fonte HTML: tabela consolidada dos singles líderes anuais de Pop, R&B/Soul/Hip-Hop e Country da Billboard, publicada na Wikipédia em inglês, de 1946 a 2025.
- Fonte API: MusicBrainz Web Service 2.
- Unidade principal: o single líder de uma categoria em um ano (`chart_year`, `chart_category`).
- Integração: `recording_mbid`, obtido por busca controlada e validado por título, artista e compatibilidade temporal.
- Gêneros: relação muitos-para-muitos, preservando todos os gêneros/tags aceitos. Agregações usam peso fracionário `1/n` para não contar uma faixa várias vezes.
- Arquivos brutos nunca são alterados. Cada resposta é acompanhada por URL, parâmetros, horário UTC, status HTTP e SHA-256.
- Saídas principais: CSV e Parquet, mais relatório de qualidade, dicionário de dados e dataset card.

## Identificação das requisições

O MusicBrainz recebeu um `User-Agent` identificável com contato fornecido pelo responsável. O valor foi usado pela variável `MUSIC_DATA_CONTACT` e não foi gravado nos dados ou na documentação.

## Resultado verificado em 2026-09-22

- HTML consolidado e `robots.txt` coletados e preservados.
- 248 faixas extraídas de 1946 a 2025; 236 pares únicos de título e artista.
- Compactos de lado duplo e múltiplas entradas numa célula foram separados, preservando o título-fonte.
- Zero nulos nos dez campos da extração e zero duplicatas na chave do evento.
- Notebooks validados e cinco testes automatizados aprovados.
- Ambiente isolado `.venv` criado com dependências fixadas.
- 233 linhas integradas automaticamente ao MusicBrainz (93,95%).
- 225 linhas com gênero ou fallback de artista (90,73%).
- CSV e Parquet finais gerados; todos os controles da auditoria passaram.

## Execução prevista

1. `python run_pipeline.py wikipedia`
2. `python run_pipeline.py musicbrainz`
3. `python run_pipeline.py transform`
4. `python run_pipeline.py validate`
5. `python run_pipeline.py all`
