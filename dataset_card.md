# Dataset Card — Ciclos da Música Popular

## Identificação

- **Nome:** Ciclos da Música Popular — Billboard Year-End + MusicBrainz
- **Versão:** 1.0
- **Idioma dos metadados:** português; títulos e créditos preservados como publicados
- **Período pretendido:** 1946–2025
- **Granularidade principal:** o single líder de uma categoria Billboard em um ano

## Finalidade

Base acadêmica para estudar ascensão, queda e possível retorno de gêneros e estilos na música popular. O desenho separa retorno de uma gravação antiga ao ranking de retorno agregado de uma sonoridade.

## Composição

- `chart_tracks`: eventos anuais do ranking integrados aos metadados da gravação.
- `track_genres`: ponte muitos-para-muitos entre gravação, gênero e macrogênero.
- `genre_year`: série anual agregada com presença fracionária por macrogênero.

Na versão 1.0, `chart_tracks` possui 248 linhas e 25 colunas; 93,95% das linhas receberam MBID automaticamente e 90,73% possuem classificação de gênero direta ou por fallback documentado.

CSV prioriza inspeção e interoperabilidade; Parquet preserva tipos e é recomendado para análise.

## Processo de criação

A tabela consolidada é extraída de um único HTML preservado. Título e artista são normalizados apenas para a busca. O MusicBrainz retorna até dez candidatos; um escore local combina similaridade de título, similaridade de artista, relevância do serviço e data de lançamento. Apenas correspondências conservadoras são integradas automaticamente.

## Usos adequados

- análise descritiva de tendências por ano e década;
- comparação entre categorias editoriais e presença estilística obtida no MusicBrainz;
- identificação de hipóteses de ressurgimento para investigação qualitativa;
- ensino de aquisição, proveniência, integração e limpeza.

## Usos inadequados

- inferir preferência mundial a partir de um ranking dos Estados Unidos;
- tratar ausência de gênero no MusicBrainz como ausência real de estilo;
- atribuir causalidade cultural somente com esta base;
- classificar identidade pessoal, etnia ou características sensíveis de artistas;
- redistribuir dados sem observar as licenças de cada fonte.

## Vieses e limitações

As categorias e a metodologia histórica da Billboard mudaram ao longo do tempo. Usar apenas o líder anual reduz bastante a diversidade observada e exige conclusões conservadoras. A cobertura colaborativa do MusicBrainz é desigual. Rótulos de gênero são socialmente construídos, sobrepostos e variáveis. O mapa de macrogêneros simplifica nuances e por isso é versionado separadamente.

## Licenças e atribuição

- Wikipédia: CC BY-SA 4.0.
- MusicBrainz core data: CC0 1.0.
- MusicBrainz supplementary data, incluindo tags e gêneros: CC BY-NC-SA 3.0.

Consulte `metadados/proveniencia.csv` para URLs, datas e hashes de cada objeto coletado.

## Manutenção

A execução é retomável e não sobrescreve os brutos existentes. Mudanças nos limites de match ou no mapa de macrogêneros exigem nova versão da base tratada e registro no histórico do projeto.
