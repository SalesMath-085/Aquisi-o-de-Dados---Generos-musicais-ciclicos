# Matriz de conformidade com o trabalho

| Requisito | Implementação | Evidência |
|---|---|---|
| Tema e pergunta motivadora | Tema definido e operacionalizado em retornos de catálogo e retornos estilísticos | `README.md`, `dataset_card.md` |
| Pelo menos duas fontes heterogêneas | HTML direto da Wikipédia e API JSON do MusicBrainz | `src/wikipedia.py`, `src/musicbrainz.py` |
| Pelo menos uma API Web | MusicBrainz Web Service 2 | JSON em `dados_brutos/musicbrainz/` |
| Pelo menos uma raspagem HTML direta | Tabela consolidada Billboard Year-End | HTML em `dados_brutos/wikipedia/` |
| Integração real por chave | `recording_mbid`; texto é usado apenas para busca dos candidatos | `dados_intermediarios/musicbrainz_matches.csv`, `dados_tratados/chart_tracks.*` |
| Preservação dos dados brutos | Cada HTML/JSON é salvo antes do parsing | `dados_brutos/` |
| Proveniência | URL, parâmetros, horário UTC, método, status, caminho, bytes, licença e SHA-256 | `metadados/proveniencia.csv` |
| Ética, termos, robots e limites | `robots.txt` preservado; User-Agent identificável; throttling e backoff | `metadados/fontes_licencas.md`, código das coletas |
| Limpeza e qualidade | Tipos, normalização auxiliar, deduplicação, match conservador, nulos preservados | `src/transform.py`, `relatorios/auditoria_qualidade.*` |
| Centenas de observações e cerca de dez colunas | 248 linhas e 25 colunas na base principal | `dados_tratados/chart_tracks.*` e auditoria |
| Formato eficiente | CSV para inspeção e Parquet para análise | `dados_tratados/` |
| Notebook reprodutível | Etapas separadas e executáveis com cache | `notebooks/02_aquisicao_integracao_completa.ipynb` |
| Dataset card | Finalidade, composição, usos, vieses, licenças e manutenção | `dataset_card.md` |
| Dicionário de dados | Campo, tipo, descrição e origem | `metadados/dicionario_dados.csv` |

## Observação metodológica

O projeto não afirma que um gênero “voltou” apenas porque uma gravação antiga reapareceu. `track_age_at_chart` identifica retorno de catálogo; a série `genre_year` mede presença estilística agregada. A conclusão final deve declarar previamente o limiar de baixa presença e comparar janelas de 5, 10 e 15 anos.
