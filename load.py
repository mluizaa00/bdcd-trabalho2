import argparse
import csv
import getpass
import os
from itertools import islice
from pathlib import Path

from neo4j import GraphDatabase

IMPORT_DIR = Path(__file__).resolve().parent / "import"
BATCH_SIZE = 5000

SCHEMA = [
    "CREATE CONSTRAINT deputado_id IF NOT EXISTS FOR (n:Deputado) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT projeto_id IF NOT EXISTS FOR (n:ProjetoDeLei) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT votacao_id IF NOT EXISTS FOR (n:Votacao) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT frente_id IF NOT EXISTS FOR (n:Frente) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT partido_sigla IF NOT EXISTS FOR (n:Partido) REQUIRE n.sigla IS UNIQUE",
    "CREATE CONSTRAINT uf_sigla IF NOT EXISTS FOR (n:UF) REQUIRE n.sigla IS UNIQUE",
    "CREATE CONSTRAINT tema_codigo IF NOT EXISTS FOR (n:Tema) REQUIRE n.codigo IS UNIQUE",
    "CREATE INDEX projeto_ano IF NOT EXISTS FOR (n:ProjetoDeLei) ON (n.ano)",
    "CREATE INDEX votacao_data IF NOT EXISTS FOR (n:Votacao) ON (n.data)",
    "CREATE FULLTEXT INDEX projeto_texto IF NOT EXISTS FOR (n:ProjetoDeLei) ON EACH [n.ementa, n.ementaDetalhada, n.keywords]",
]

STEPS = [
    ("deputados.csv", """
        UNWIND $rows AS row
        MERGE (d:Deputado {id: toInteger(row.id)})
        SET d.nome = row.nome,
            d.nomeCivil = row.nomeCivil,
            d.sexo = row.sexo,
            d.dataNascimento = date(row.dataNascimento),
            d.ufNascimento = row.ufNascimento,
            d.municipioNascimento = row.municipioNascimento,
            d.idLegislaturaInicial = toInteger(row.idLegislaturaInicial),
            d.idLegislaturaFinal = toInteger(row.idLegislaturaFinal),
            d.siglaPartido = row.siglaPartido,
            d.siglaUf = row.siglaUf,
            d.urlFoto = row.urlFoto
        FOREACH (_ IN CASE WHEN row.siglaPartido IS NULL THEN [] ELSE [1] END |
            MERGE (p:Partido {sigla: row.siglaPartido})
            MERGE (d)-[:FILIADO_A]->(p))
        FOREACH (_ IN CASE WHEN row.siglaUf IS NULL THEN [] ELSE [1] END |
            MERGE (u:UF {sigla: row.siglaUf})
            MERGE (d)-[:REPRESENTA]->(u))
    """),
    ("projetos_lei.csv", """
        UNWIND $rows AS row
        MERGE (p:ProjetoDeLei {id: toInteger(row.id)})
        SET p.siglaTipo = row.siglaTipo,
            p.numero = toInteger(row.numero),
            p.ano = toInteger(row.ano),
            p.titulo = row.titulo,
            p.ementa = row.ementa,
            p.ementaDetalhada = row.ementaDetalhada,
            p.keywords = row.keywords,
            p.dataApresentacao = date(row.dataApresentacao),
            p.situacao = row.situacao,
            p.siglaOrgaoAtual = row.siglaOrgaoAtual,
            p.urlInteiroTeor = row.urlInteiroTeor
    """),
    ("autores.csv", """
        UNWIND $rows AS row
        MATCH (d:Deputado {id: toInteger(row.idDeputado)})
        MATCH (p:ProjetoDeLei {id: toInteger(row.idProposicao)})
        MERGE (d)-[r:AUTOR_DE]->(p)
        SET r.ordemAssinatura = toInteger(row.ordemAssinatura),
            r.proponente = row.proponente = '1'
    """),
    ("temas.csv", """
        UNWIND $rows AS row
        MERGE (t:Tema {codigo: toInteger(row.codTema)})
        SET t.nome = row.tema
    """),
    ("projetos_temas.csv", """
        UNWIND $rows AS row
        MATCH (p:ProjetoDeLei {id: toInteger(row.idProposicao)})
        MATCH (t:Tema {codigo: toInteger(row.codTema)})
        MERGE (p)-[:TEM_TEMA]->(t)
    """),
    ("votacoes.csv", """
        UNWIND $rows AS row
        MERGE (v:Votacao {id: row.id})
        SET v.data = date(row.data),
            v.dataHoraRegistro = localdatetime(row.dataHoraRegistro),
            v.siglaOrgao = row.siglaOrgao,
            v.aprovada = CASE row.aprovacao WHEN '1' THEN true WHEN '0' THEN false END,
            v.votosSim = toInteger(row.votosSim),
            v.votosNao = toInteger(row.votosNao),
            v.votosOutros = toInteger(row.votosOutros),
            v.descricao = row.descricao
    """),
    ("votacoes_proposicoes.csv", """
        UNWIND $rows AS row
        MATCH (v:Votacao {id: row.idVotacao})
        MATCH (p:ProjetoDeLei {id: toInteger(row.idProposicao)})
        MERGE (v)-[:SOBRE]->(p)
    """),
    ("votos.csv", """
        UNWIND $rows AS row
        MATCH (d:Deputado {id: toInteger(row.idDeputado)})
        MATCH (v:Votacao {id: row.idVotacao})
        MERGE (d)-[r:VOTOU]->(v)
        SET r.voto = row.voto,
            r.dataHoraVoto = localdatetime(row.dataHoraVoto),
            r.siglaPartido = row.siglaPartido,
            r.siglaUf = row.siglaUf
    """),
    ("frentes.csv", """
        UNWIND $rows AS row
        MERGE (f:Frente {id: toInteger(row.id)})
        SET f.titulo = row.titulo,
            f.dataCriacao = date(left(row.dataCriacao, 10)),
            f.idLegislatura = toInteger(row.idLegislatura),
            f.situacao = row.situacao,
            f.keywords = row.keywords,
            f.urlWebsite = row.urlWebsite
    """),
    ("frentes_deputados.csv", """
        UNWIND $rows AS row
        MATCH (d:Deputado {id: toInteger(row.idDeputado)})
        MATCH (f:Frente {id: toInteger(row.idFrente)})
        MERGE (d)-[r:MEMBRO_DE]->(f)
        SET r.titulo = row.titulo,
            r.dataInicio = date(left(row.dataInicio, 10)),
            r.dataFim = date(left(row.dataFim, 10))
    """),
]


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            yield {k: (v if v != "" else None) for k, v in row.items()}


def batches(iterable, size):
    iterator = iter(iterable)
    while batch := list(islice(iterator, size)):
        yield batch


def load(driver, database, limpar):
    with driver.session(database=database) as session:
        if limpar:
            print("Limpando o banco...")
            session.run("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS").consume()
        for statement in SCHEMA:
            session.run(statement).consume()
        session.run("CALL db.awaitIndexes(300)").consume()
        for filename, query in STEPS:
            total = 0
            for batch in batches(read_rows(IMPORT_DIR / filename), BATCH_SIZE):
                session.execute_write(lambda tx, rows=batch: tx.run(query, rows=rows).consume())
                total += len(batch)
            print(f"  {filename}: {total} linhas")


def main():
    parser = argparse.ArgumentParser(description="Carrega os CSVs de import/ no Neo4j")
    parser.add_argument("--uri", default=os.getenv("NEO4J_URI", "neo4j://localhost:7687"))
    parser.add_argument("--user", default=os.getenv("NEO4J_USER", "neo4j"))
    parser.add_argument("--database", default=os.getenv("NEO4J_DATABASE", "neo4j"))
    parser.add_argument("--limpar", action="store_true", help="apaga todos os nós antes de carregar")
    args = parser.parse_args()
    password = os.getenv("NEO4J_PASSWORD") or getpass.getpass("Senha do Neo4j: ")
    with GraphDatabase.driver(args.uri, auth=(args.user, password)) as driver:
        driver.verify_connectivity()
        load(driver, args.database, args.limpar)
    print("Pronto.")


if __name__ == "__main__":
    main()
