# Ciclos da música popular

Projeto de aquisição e integração de dados para investigar se gêneros musicais desaparecem ou retornam em novos ciclos na música popular.

## Pergunta motivadora

Os gêneros e estilos musicais realmente desaparecem ou reaparecem em novos ciclos? Como a presença de diferentes sonoridades muda, perde força e volta a aparecer na música popular ao longo do tempo?

## Fontes e integração

O projeto usa duas fontes heterogêneas e uma integração real:

1. **Raspagem HTML direta:** uma tabela consolidada da Wikipédia em inglês com os singles líderes anuais das categorias Pop, R&B/Soul/Hip-Hop e Country da Billboard, de 1946 a 2025. O HTML é preservado integralmente antes da extração.
2. **API web:** MusicBrainz Web Service 2, usado para localizar a gravação, obter seu MBID, data de lançamento, duração, ISRCs, gêneros, tags e lançamentos.
3. **Chave final:** `recording_mbid`. Título e artista normalizados são usados somente na etapa de busca e avaliados com similaridade textual e compatibilidade temporal.

Uma linha da base principal representa o single líder de uma categoria em um ano. A tabela de gêneros é muitos-para-muitos, pois uma gravação pode pertencer a vários gêneros.

## Estrutura

- `dados_brutos/`: HTML e JSON exatamente como recebidos.
- `dados_intermediarios/`: extrações e decisões de correspondência reproduzíveis.
- `dados_tratados/`: bases finais em CSV e Parquet.
- `metadados/`: proveniência, dicionário, mapa de macrogêneros e licenças.
- `relatorios/`: auditoria automática de qualidade.
- `notebooks/`: piloto e notebook principal executável.
- `src/`: código do pipeline.
- `manifesto_arquivos.csv`: tamanho e SHA-256 de cada arquivo entregue, excluindo ambiente e caches.

## Instalação

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Defina um contato real para os identificadores das fontes:

```bash
export MUSIC_DATA_CONTACT="seu_email_academico@exemplo.edu.br"
```

Esse contato é enviado somente no cabeçalho `User-Agent`; não é incluído nos dados tratados.

## Execução

```bash
.venv/bin/python run_pipeline.py wikipedia
.venv/bin/python run_pipeline.py musicbrainz
.venv/bin/python run_pipeline.py transform
.venv/bin/python run_pipeline.py validate
```

Também é possível executar tudo com `.venv/bin/python run_pipeline.py all`. O cache torna a execução retomável: arquivos brutos já coletados não são requisitados novamente.

## Metodologia resumida

### Correspondência MusicBrainz

Para cada par único de título e artista:

- busca inicial restringe `firstreleasedate` ao ano do ranking e aos três anos anteriores;
- se não houver candidatos, executa fallback sem restrição temporal, preservando ambas as respostas;
- calcula escore composto: 42% título, 36% artista, 12% escore do MusicBrainz e 10% compatibilidade temporal;
- aceita automaticamente apenas escore ≥ 0,88, similaridade de título ≥ 0,90 e de artista ≥ 0,82;
- casos intermediários vão para revisão e não entram como matches aceitos automaticamente.

Essa regra privilegia precisão. A taxa de cobertura pode ser ampliada por revisão manual documentada, sem alterar os JSON brutos.

### Gêneros e ciclos

Todos os gêneros aceitos são mantidos. Quando uma gravação tem `n` gêneros, cada um recebe peso `1/n`; assim, a soma daquela música permanece 1. Tags positivas são usadas apenas quando o campo de gênero está vazio. As análises sugeridas são:

- participação fracionária anual por macrogênero;
- presença anual por categoria e participação fracionária entre as gravações com gênero;
- idade da gravação no ano do ranking (`chart_year - first_release_year`);
- retorno de catálogo versus retorno estilístico;
- análise de sensibilidade com janelas de ausência de 5, 10 e 15 anos.

Um retorno estilístico deve ser definido como reaparecimento após ficar abaixo de um limiar de participação por uma janela mínima. O limiar final deve ser escolhido antes de olhar os resultados principais e acompanhado por análise de sensibilidade.

## Ética, legalidade e limitações

- O `robots.txt` da Wikipédia é consultado e preservado antes da raspagem.
- As requisições são sequenciais, identificadas, têm intervalo mínimo, timeout e retentativas com espera exponencial.
- O MusicBrainz limita clientes a aproximadamente uma requisição por segundo; o pipeline usa intervalo mínimo de 1,10 s.
- Dados centrais do MusicBrainz são CC0; gêneros e tags pertencem ao conjunto suplementar CC BY-NC-SA 3.0.
- O texto e as tabelas da Wikipédia são CC BY-SA 4.0.
- Não são coletados dados privados ou sensíveis; nomes artísticos e metadados profissionais já são públicos. Ainda assim, redistribuição deve manter atribuição e licenças aplicáveis.
- Os líderes anuais da Billboard medem êxito nos Estados Unidos, representam apenas o topo de três categorias editoriais e não representam toda a música popular mundial.
- MusicBrainz é colaborativo: cobertura de gêneros, datas e gravações varia, principalmente para obras antigas e créditos complexos.
- A Wikipédia é usada como hospedeira da tabela publicada; divergências devem ser verificadas contra a fonte editorial original quando a análise final depender de um caso isolado.

## Reprodutibilidade

O log `metadados/proveniencia.csv` registra fonte, entidade, URL exata, parâmetros, método, horário UTC, status HTTP, tipo de conteúdo, caminho bruto, tamanho, licença e SHA-256. O relatório `relatorios/auditoria_qualidade.json` recalcula contagens, duplicatas da chave do evento, cobertura e hashes dos arquivos brutos.

## Resultado da execução completa

- 248 linhas e 25 colunas na base principal, cobrindo 1946–2025.
- 233 linhas integradas automaticamente ao MusicBrainz: 93,95%.
- 225 linhas com classificação de gênero: 90,73%.
- 1.138 relações faixa–gênero e 436 agregações anuais.
- 626 arquivos brutos com proveniência; nenhum arquivo sem registro e nenhum hash divergente.
- 13 correspondências aguardam revisão manual e 2 permanecem sem candidato adequado. Esses casos continuam na base, mas não recebem MBID automaticamente.
- Nenhuma idade negativa de gravação e nenhuma duplicata da chave do evento.
- Todos os nove controles da auditoria passaram e os cinco testes automatizados foram aprovados.

## Rankings anuais da Hot 100 (2000–2025)

A tabela `dados_intermediarios/hot100_anual.csv` contém o Top 100 de fim de ano dos EUA, com ano, posição, título, artista e a página anual da Wikipédia. Uma faixa pode figurar em mais de um ano. A chave desta tabela é `chart_year, rank`.

A etapa adicional usa os CSVs incluídos no repositório e funciona offline:

```bash
.venv/bin/python run_pipeline.py hot100
```

- `dados_tratados/chart_tracks_combinado.csv` reúne todas as posições anuais e as linhas da tabela histórica. As 25 colunas da base original são preservadas. Filtre `chart_scope` por `hot100_anual` ou `lider_categoria` antes de calcular participações. A mesma música pode ter eventos nas duas amostras.
- `dados_tratados/hot100_top20.csv` contém 520 posições para análise de estilos. `genres_json` registra os rótulos do MusicBrainz. Em `genre_source`, `genre` indica gênero da gravação e valores com `artist_` indicam classificação do artista herdada da base histórica. `genres_wikipedia_json` registra separadamente os gêneros publicados na ficha da canção. Listas vazias representam informação ausente.
- `dados_intermediarios/hot100_musicbrainz.csv` e `hot100_generos_wikipedia.csv` guardam os vínculos por ano e posição, com título, artista e URL de evidência. Os MBIDs de séries anuais foram comparados com título e crédito do ranking. Correspondências ambíguas e datas conhecidas posteriores ao ranking ficaram de fora.
- `matched` informa se a correspondência ao MusicBrainz foi aceita. Para a amostra histórica, alguns candidatos em revisão também têm MBID: use o indicador antes de analisar gravações. `outside_top20` indica posição fora do recorte para novas consultas. Uma faixa fora do Top 20 ainda pode herdar um vínculo histórico exato.
- As fontes de gênero descrevem estilos atribuídos à faixa. Um rótulo não documenta por si só uma influência, sample ou referência visual. A coleta anual também não mede semanas na parada.

Para repetir a raspagem, configure `MUSIC_DATA_CONTACT` conforme a seção de instalação e execute `.venv/bin/python run_pipeline.py hot100 --atualizar-ranking`. O coletor baixa cada página anual, remove notas, expande células de artista compartilhadas e exige as posições de 1 a 100 antes de substituir a tabela. Os HTMLs de uma nova coleta são preservados em `dados_brutos/wikipedia/hot100/` com proveniência. O snapshot distribuído contém os dados tabulares e as URLs de origem.

Para consultar candidatos e gravar detalhes adicionais pelo Web Service 2, execute `.venv/bin/python run_pipeline.py hot100 --consultar-musicbrainz`. Esta opção reutiliza o cache e os critérios de correspondência originais. Resultados intermediários novos ficam em `dados_intermediarios/hot100_consultas/`. Os CSVs históricos continuam disponíveis.

A cobertura por ano está em `relatorios/cobertura_hot100.csv`. A coluna `with_genre` conta uma posição apenas uma vez quando há classificação em pelo menos uma fonte. Antes de comparar períodos, consulte essa cobertura. A coluna `genre_mb` inclui os fallbacks históricos identificados em `genre_source`; para análise estrita use apenas registros com `genre_source == "genre"`.
