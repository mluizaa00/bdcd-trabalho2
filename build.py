import argparse
import csv
import subprocess
import sys
from pathlib import Path

BASE_URL = "https://dadosabertos.camara.leg.br/arquivos"
ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "import"
TIPO = "PL"
MAX_TENTATIVAS = 8

csv.field_size_limit(sys.maxsize)


def download(dataset, filename):
    target = RAW_DIR / filename
    if target.exists() and target.stat().st_size > 0:
        return target
    url = f"{BASE_URL}/{dataset}/csv/{filename}"
    print(f"  baixando {url}")
    tmp = target.with_suffix(".part")
    tmp.unlink(missing_ok=True)
    for _ in range(MAX_TENTATIVAS):
        result = subprocess.run(
            ["curl", "-sSL", "--fail", "-C", "-", "--max-time", "900", "-o", str(tmp), "-w", "%{http_code}", url],
            capture_output=True, text=True,
        )
        status = result.stdout.strip()
        if result.returncode == 0:
            tmp.rename(target)
            return target
        if status == "404":
            tmp.unlink(missing_ok=True)
            print(f"  (não encontrado: {filename})")
            return None
        print(f"  conexão interrompida, retomando ({result.stderr.strip()})")
    raise RuntimeError(f"falha ao baixar {url} após {MAX_TENTATIVAS} tentativas")


def rows(path):
    if path is None:
        return
    with open(path, encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f, delimiter=";")


def clean(value):
    return " ".join((value or "").split())


def id_from_uri(uri):
    return (uri or "").rstrip("/").rsplit("/", 1)[-1]


def legislatura(ano):
    return (ano - 1795) // 4


def write(name, header, records):
    path = OUT_DIR / name
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(header)
        count = 0
        for record in records:
            writer.writerow([clean(str(v)) if v is not None else "" for v in record])
            count += 1
    print(f"  {name}: {count} linhas")


def parse_anos(spec):
    anos = set()
    for part in spec.split(","):
        start, _, end = part.partition("-")
        anos.update(range(int(start), int(end or start) + 1))
    return sorted(anos)


def build(anos):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    legislaturas = {legislatura(a) for a in anos}

    print("Proposições (PL)...")
    projetos = {}
    for ano in anos:
        for r in rows(download("proposicoes", f"proposicoes-{ano}.csv")):
            if r["siglaTipo"] != TIPO:
                continue
            projetos[r["id"]] = {
                "id": r["id"],
                "siglaTipo": r["siglaTipo"],
                "numero": r["numero"],
                "ano": r["ano"],
                "titulo": f'{r["siglaTipo"]} {r["numero"]}/{r["ano"]}',
                "ementa": r["ementa"],
                "ementaDetalhada": r["ementaDetalhada"],
                "keywords": r["keywords"],
                "dataApresentacao": (r["dataApresentacao"] or "")[:10],
                "situacao": r["ultimoStatus_descricaoSituacao"],
                "siglaOrgaoAtual": r["ultimoStatus_siglaOrgao"],
                "urlInteiroTeor": r["urlInteiroTeor"],
            }

    print("Votações ligadas a PL...")
    votacoes_props = set()
    for ano in anos:
        for r in rows(download("votacoesProposicoes", f"votacoesProposicoes-{ano}.csv")):
            if r["proposicao_siglaTipo"] != TIPO:
                continue
            pid = r["proposicao_id"]
            votacoes_props.add((r["idVotacao"], pid))
            projetos.setdefault(pid, {
                "id": pid,
                "siglaTipo": r["proposicao_siglaTipo"],
                "numero": r["proposicao_numero"],
                "ano": r["proposicao_ano"],
                "titulo": r["proposicao_titulo"],
                "ementa": r["proposicao_ementa"],
            })
    ids_votacoes = {v for v, _ in votacoes_props}

    votacoes = {}
    for ano in anos:
        for r in rows(download("votacoes", f"votacoes-{ano}.csv")):
            if r["id"] in ids_votacoes:
                votacoes[r["id"]] = r

    print("Votos nominais...")
    votos = []
    perfil = {}
    for ano in anos:
        for r in rows(download("votacoesVotos", f"votacoesVotos-{ano}.csv")):
            if r["idVotacao"] not in ids_votacoes or not r["deputado_id"]:
                continue
            votos.append(r)
            atual = perfil.get(r["deputado_id"])
            if atual is None or r["dataHoraVoto"] > atual["data"]:
                perfil[r["deputado_id"]] = {
                    "data": r["dataHoraVoto"],
                    "partido": r["deputado_siglaPartido"],
                    "uf": r["deputado_siglaUf"],
                    "foto": r["deputado_urlFoto"],
                }

    print("Autores...")
    autores = []
    for ano in anos:
        for r in rows(download("proposicoesAutores", f"proposicoesAutores-{ano}.csv")):
            dep = r["idDeputadoAutor"]
            if r["idProposicao"] not in projetos or not dep:
                continue
            autores.append(r)
            perfil.setdefault(dep, {
                "data": "",
                "partido": r["siglaPartidoAutor"],
                "uf": r["siglaUFAutor"],
                "foto": "",
            })

    print("Temas...")
    temas = {}
    projetos_temas = set()
    for ano in anos:
        for r in rows(download("proposicoesTemas", f"proposicoesTemas-{ano}.csv")):
            pid = id_from_uri(r["uriProposicao"])
            if pid in projetos:
                temas[r["codTema"]] = r["tema"]
                projetos_temas.add((pid, r["codTema"]))

    print("Frentes parlamentares...")
    frentes = {
        r["id"]: r
        for r in rows(download("frentes", "frentes.csv"))
        if r["idLegislatura"].isdigit() and int(r["idLegislatura"]) in legislaturas
    }
    membros = []
    for r in rows(download("frentesDeputados", "frentesDeputados.csv")):
        dep = r["deputado_.id"]
        if r["id"] not in frentes or not dep:
            continue
        membros.append(r)
        perfil.setdefault(dep, {"data": "", "partido": "", "uf": r["deputado_.siglaUf"], "foto": r["deputado_.urlFoto"]})

    print("Deputados...")
    deputados = {}
    for r in rows(download("deputados", "deputados.csv")):
        did = id_from_uri(r["uri"])
        final = int(r["idLegislaturaFinal"] or 0)
        inicial = int(r["idLegislaturaInicial"] or 0)
        em_exercicio = any(inicial <= leg <= final for leg in legislaturas)
        if did in perfil or em_exercicio:
            deputados[did] = r

    print("Gerando CSVs em", OUT_DIR)
    write("deputados.csv",
          ["id", "nome", "nomeCivil", "sexo", "dataNascimento", "ufNascimento", "municipioNascimento",
           "idLegislaturaInicial", "idLegislaturaFinal", "siglaPartido", "siglaUf", "urlFoto"],
          ([did, r["nome"], r["nomeCivil"], r["siglaSexo"], r["dataNascimento"], r["ufNascimento"],
            r["municipioNascimento"], r["idLegislaturaInicial"], r["idLegislaturaFinal"],
            perfil.get(did, {}).get("partido", ""), perfil.get(did, {}).get("uf", ""),
            perfil.get(did, {}).get("foto", "")]
           for did, r in deputados.items()))

    write("projetos_lei.csv",
          ["id", "siglaTipo", "numero", "ano", "titulo", "ementa", "ementaDetalhada", "keywords",
           "dataApresentacao", "situacao", "siglaOrgaoAtual", "urlInteiroTeor"],
          ([p["id"], p["siglaTipo"], p["numero"], p["ano"], p["titulo"], p["ementa"],
            p.get("ementaDetalhada", ""), p.get("keywords", ""), p.get("dataApresentacao", ""),
            p.get("situacao", ""), p.get("siglaOrgaoAtual", ""), p.get("urlInteiroTeor", "")]
           for p in projetos.values()))

    write("autores.csv", ["idProposicao", "idDeputado", "ordemAssinatura", "proponente"],
          ([r["idProposicao"], r["idDeputadoAutor"], r["ordemAssinatura"], r["proponente"]]
           for r in autores if r["idDeputadoAutor"] in deputados))

    write("temas.csv", ["codTema", "tema"], temas.items())
    write("projetos_temas.csv", ["idProposicao", "codTema"], sorted(projetos_temas))

    write("votacoes.csv",
          ["id", "data", "dataHoraRegistro", "siglaOrgao", "aprovacao", "votosSim", "votosNao",
           "votosOutros", "descricao"],
          ([r["id"], r["data"], r["dataHoraRegistro"], r["siglaOrgao"], r["aprovacao"], r["votosSim"],
            r["votosNao"], r["votosOutros"], r["descricao"]]
           for r in votacoes.values()))
    write("votacoes_proposicoes.csv", ["idVotacao", "idProposicao"],
          sorted((v, p) for v, p in votacoes_props if v in votacoes))

    write("votos.csv", ["idVotacao", "idDeputado", "voto", "dataHoraVoto", "siglaPartido", "siglaUf"],
          ([r["idVotacao"], r["deputado_id"], r["voto"], r["dataHoraVoto"], r["deputado_siglaPartido"],
            r["deputado_siglaUf"]]
           for r in votos if r["idVotacao"] in votacoes and r["deputado_id"] in deputados))

    write("frentes.csv", ["id", "titulo", "dataCriacao", "idLegislatura", "situacao", "keywords", "urlWebsite"],
          ([r["id"], r["titulo"], r["dataCriacao"], r["idLegislatura"], r["situacao"], r["keywords"],
            r["urlWebsite"]]
           for r in frentes.values()))
    write("frentes_deputados.csv", ["idFrente", "idDeputado", "titulo", "dataInicio", "dataFim"],
          ([r["id"], r["deputado_.id"], r["deputado_.titulo"], r["dataInicio"], r["dataFim"]]
           for r in membros if r["deputado_.id"] in deputados))


def main():
    parser = argparse.ArgumentParser(description="Baixa dados da Câmara e gera CSVs de Projetos de Lei para o Neo4j")
    parser.add_argument("--anos", default="2023-2026", help="ex.: 2023-2026 ou 2019,2023-2024")
    build(parse_anos(parser.parse_args().anos))


if __name__ == "__main__":
    main()
