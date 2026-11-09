# Projetos de Lei da Câmara dos Deputados em grafo (Neo4j)

Coleta os dados abertos da Câmara dos Deputados, filtra os **Projetos de Lei (PL)** da 57ª
legislatura (2023–2026) e carrega deputados, partidos, UFs, frentes parlamentares, temas,
votações e votos num banco Neo4j.

Fonte: [Portal de Dados Abertos da Câmara](https://dadosabertos.camara.leg.br/swagger/api.html),
arquivos em lote de `https://dadosabertos.camara.leg.br/arquivos/<dataset>/csv/`.

## Scripts

| Arquivo | Para quê |
|---|---|
| `build.py` | Coleta: baixa os CSVs da Câmara para `data/raw/`, filtra os PL e gera CSVs limpos em `import/` |
| `load.py` | Importação: cria constraints e índices e carrega `import/*.csv` no Neo4j |
| `diagrama.py` | Gera `diagrama_modelo.png` com 2 exemplos reais de cada nó e relacionamento |
| `consultas.cypher` | Consultas de visualização e contagem do grafo |
| `perguntas.cypher` | As 5 perguntas de análise |

## Datasets usados

| Dataset da Câmara | Uso |
|---|---|
| `proposicoes-AAAA` | Projetos de Lei (filtro `siglaTipo = 'PL'`) |
| `proposicoesAutores-AAAA` | Quem é autor de cada PL |
| `proposicoesTemas-AAAA` | Temas de cada PL |
| `votacoesProposicoes-AAAA` | Liga cada votação ao PL votado |
| `votacoes-AAAA` | Dados da votação (data, órgão, resultado) |
| `votacoesVotos-AAAA` | Voto nominal de cada deputado |
| `deputados` | Cadastro dos deputados |
| `frentes`, `frentesDeputados` | Frentes parlamentares e seus membros |

## Modelo

```
(:Deputado)-[:FILIADO_A]->(:Partido)
(:Deputado)-[:REPRESENTA]->(:UF)
(:Deputado)-[:MEMBRO_DE {titulo}]->(:Frente)
(:Deputado)-[:AUTOR_DE {ordemAssinatura, proponente}]->(:ProjetoDeLei)
(:Deputado)-[:VOTOU {voto, dataHoraVoto, siglaPartido, siglaUf}]->(:Votacao)
(:Votacao)-[:SOBRE]->(:ProjetoDeLei)
(:ProjetoDeLei)-[:TEM_TEMA]->(:Tema)
```

`FILIADO_A` e `REPRESENTA` guardam o partido e a UF mais recentes do deputado. O partido no
momento de cada voto fica em `VOTOU.siglaPartido`, porque deputados trocam de partido durante o
mandato.

Resultado da carga (2023–2026): 43.703 nós e 453.497 relacionamentos.

## Como rodar

1. Instale as dependências:
   ```bash
   pip install -r requirements.txt
   ```
2. Baixe e prepare os dados (cerca de 644 MB de download):
   ```bash
   python3 build.py --anos 2023-2026
   ```
3. Com uma instância do Neo4j rodando (testado no Neo4j 2026.10.1), carregue os dados.
   O script pede a senha; `--limpar` apaga o que já existir no banco:
   ```bash
   python3 load.py --limpar
   ```
   Para outra porta ou usuário: `--uri neo4j://localhost:PORTA --user USUARIO`.
4. Gere o diagrama do modelo:
   ```bash
   python3 diagrama.py
   ```
5. Rode `consultas.cypher` e `perguntas.cypher` no Neo4j Browser.

Os downloads ficam em `data/raw/` e não são baixados de novo; apague a pasta para atualizar.

## Limitações

- Só votações nominais registram o voto de cada deputado (1.033 das 17.093 votações ligadas a PL).
- PLs apresentados antes de 2023, mas votados no período, entram sem autores e temas. Para
  incluí-los, amplie `--anos` (ex.: `--anos 2015-2026`).
- Autores que não são deputados (Senado, Executivo, comissões) ficam de fora de `AUTOR_DE`.
