import argparse
import getpass
import math
import os
import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch
from neo4j import GraphDatabase

SAIDA = Path(__file__).resolve().parent / "diagrama_modelo.png"

QUERY = """
MATCH (d:Deputado)-[a:AUTOR_DE]->(p:ProjetoDeLei)<-[:SOBRE]-(v:Votacao)<-[vt:VOTOU]-(d)
MATCH (p)-[:TEM_TEMA]->(t:Tema)
MATCH (d)-[:MEMBRO_DE]->(f:Frente)
MATCH (d)-[:FILIADO_A]->(pt:Partido)
MATCH (d)-[:REPRESENTA]->(u:UF)
WITH d, p, v, vt, pt, u, collect(DISTINCT t)[0] AS t, collect(DISTINCT f)[0] AS f
RETURN d.nome AS deputado, d.id AS deputadoId,
       p.titulo AS projeto, p.ementa AS ementa,
       v.id AS votacao, toString(v.data) AS dataVotacao, v.siglaOrgao AS orgao,
       vt.voto AS voto, pt.sigla AS partido, u.sigla AS uf,
       t.nome AS tema, f.titulo AS frente
ORDER BY vt.voto = 'Sim' DESC, v.siglaOrgao = 'PLEN' DESC
LIMIT 500
"""

CORES = {
    "Deputado": "#4C8EDA",
    "Partido": "#F79767",
    "UF": "#C990C0",
    "Frente": "#57C7E3",
    "ProjetoDeLei": "#8DCC93",
    "Votacao": "#F16667",
    "Tema": "#FFC454",
}

POSICOES = {
    "Partido": (1.6, 7.9),
    "UF": (4.6, 7.9),
    "Frente": (0.9, 5.2),
    "Deputado": (3.8, 5.2),
    "Votacao": (6.3, 3.0),
    "ProjetoDeLei": (3.8, 1.4),
    "Tema": (0.9, 1.4),
}

ARESTAS = [
    ("Deputado", "Partido", "FILIADO_A"),
    ("Deputado", "UF", "REPRESENTA"),
    ("Deputado", "Frente", "MEMBRO_DE"),
    ("Deputado", "ProjetoDeLei", "AUTOR_DE"),
    ("Deputado", "Votacao", "VOTOU"),
    ("Votacao", "ProjetoDeLei", "SOBRE"),
    ("ProjetoDeLei", "Tema", "TEM_TEMA"),
]

LARGURA = 16
RAIO = 0.74


def escolher_exemplos(registros):
    escolhidos = []
    for r in registros:
        chaves = ("deputado", "projeto", "votacao", "partido", "uf", "tema", "frente")
        if all(all(r[k] != e[k] for k in chaves) for e in escolhidos):
            escolhidos.append(r)
        if len(escolhidos) == 2:
            return escolhidos
    raise SystemExit("Não encontrei 2 exemplos completos e distintos no banco.")


def textos(r):
    return {
        "Deputado": r["deputado"],
        "Partido": r["partido"],
        "UF": r["uf"],
        "Frente": r["frente"],
        "ProjetoDeLei": r["projeto"],
        "Votacao": f'{r["votacao"]}\n{r["orgao"]} {r["dataVotacao"]}',
        "Tema": r["tema"],
    }


def posicao(tipo, lado):
    x, y = POSICOES[tipo]
    return (x if lado == 0 else LARGURA - x, y)


def borda(p1, p2):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    fator = (RAIO + 0.05) / math.hypot(dx, dy)
    return (p1[0] + dx * fator, p1[1] + dy * fator), (p2[0] - dx * fator, p2[1] - dy * fator)


def desenhar(exemplos):
    fig, ax = plt.subplots(figsize=(16, 10), dpi=150)
    ax.set_xlim(-0.4, LARGURA + 0.4)
    ax.set_ylim(-0.3, 10)
    ax.axis("off")
    ax.text(LARGURA / 2, 9.7, "Modelo do grafo: Projetos de Lei da Câmara dos Deputados", ha="center",
            fontsize=17, weight="bold")
    ax.text(LARGURA / 2, 9.25, "2 exemplos reais de cada tipo de nó e de cada tipo de relacionamento",
            ha="center", fontsize=11, color="#555")

    for lado, r in enumerate(exemplos):
        rotulos = textos(r)
        for origem, destino, tipo_rel in ARESTAS:
            p1, p2 = posicao(origem, lado), posicao(destino, lado)
            ax.add_patch(FancyArrowPatch(*borda(p1, p2), arrowstyle="-|>", mutation_scale=16, color="#777",
                                         lw=1.4, shrinkA=0, shrinkB=0))
            nome = f'{tipo_rel}\n{{voto: "{r["voto"]}"}}' if tipo_rel == "VOTOU" else tipo_rel
            mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
            ax.text(mx, my, nome, ha="center", va="center", fontsize=7.5, color="#333",
                    bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9))
        for tipo, texto in rotulos.items():
            x, y = posicao(tipo, lado)
            ax.add_patch(plt.Circle((x, y), RAIO, color=CORES[tipo], ec="#333", lw=1, zorder=3))
            ax.text(x, y + RAIO + 0.12, f":{tipo}", ha="center", va="bottom", fontsize=8.5, weight="bold",
                    zorder=4)
            ax.text(x, y, "\n".join(textwrap.wrap(texto, 15, break_long_words=False)[:5]) if "\n" not in texto else texto,
                    ha="center", va="center", fontsize=6.5, zorder=4)

    ax.plot([LARGURA / 2, LARGURA / 2], [0, 8.9], ls="--", color="#bbb", lw=1)
    ax.text(LARGURA / 2, -0.15, "Exemplo 1 (esquerda)  ·  Exemplo 2 (direita)", ha="center", fontsize=9,
            color="#555")
    fig.savefig(SAIDA, bbox_inches="tight", facecolor="white")
    print(f"Diagrama salvo em {SAIDA}")


def main():
    parser = argparse.ArgumentParser(description="Gera o diagrama do modelo com exemplos reais do Neo4j")
    parser.add_argument("--uri", default=os.getenv("NEO4J_URI", "neo4j://localhost:7687"))
    parser.add_argument("--user", default=os.getenv("NEO4J_USER", "neo4j"))
    parser.add_argument("--database", default=os.getenv("NEO4J_DATABASE", "neo4j"))
    args = parser.parse_args()
    password = os.getenv("NEO4J_PASSWORD") or getpass.getpass("Senha do Neo4j: ")
    with GraphDatabase.driver(args.uri, auth=(args.user, password)) as driver:
        registros, _, _ = driver.execute_query(QUERY, database_=args.database)
    exemplos = escolher_exemplos([r.data() for r in registros])
    for e in exemplos:
        print(e)
    desenhar(exemplos)


if __name__ == "__main__":
    main()
