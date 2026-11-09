// 1. Modelo do grafo importado (todos os tipos de nó e relacionamento)
CALL db.schema.visualization();

// 2. Quantidade de nós por tipo
MATCH (n)
RETURN labels(n)[0] AS tipo, count(*) AS total
ORDER BY total DESC;

// 3. Quantidade de relacionamentos por tipo
MATCH ()-[r]->()
RETURN type(r) AS relacionamento, count(*) AS total
ORDER BY total DESC;

// 4. Visão geral com todos os tipos de nó e relacionamento juntos
MATCH (d:Deputado)-[a:AUTOR_DE]->(p:ProjetoDeLei)<-[s:SOBRE]-(v:Votacao)<-[vt:VOTOU]-(d)
WITH d, collect({a: a, p: p, s: s, v: v, vt: vt})[0] AS x
LIMIT 12
WITH d, x.a AS a, x.p AS p, x.s AS s, x.v AS v, x.vt AS vt
MATCH (p)-[tt:TEM_TEMA]->(t:Tema)
MATCH (d)-[fa:FILIADO_A]->(pt:Partido)
MATCH (d)-[re:REPRESENTA]->(u:UF)
CALL (d) {
  MATCH (d)-[m:MEMBRO_DE]->(f:Frente)
  RETURN m, f LIMIT 2
}
RETURN d, a, p, s, v, vt, tt, t, fa, pt, re, u, m, f;

// 5. Um projeto de lei votado no Plenário: autores, temas e como cada deputado votou
MATCH (v:Votacao {siglaOrgao: 'PLEN'})-[:SOBRE]->(p:ProjetoDeLei)
WHERE v.votosSim + v.votosNao > 300
  AND EXISTS { (:Deputado)-[:AUTOR_DE]->(p) }
WITH p, v ORDER BY v.data DESC LIMIT 1
MATCH (d:Deputado)-[vt:VOTOU]->(v)
OPTIONAL MATCH (p)-[tt:TEM_TEMA]->(t:Tema)
OPTIONAL MATCH (autor:Deputado)-[a:AUTOR_DE]->(p)
RETURN p, v, d, vt, tt, t, autor, a;

// 6. Deputados que mais apresentaram projetos de lei
MATCH (d:Deputado)-[:AUTOR_DE]->(p:ProjetoDeLei)
RETURN d.nome AS deputado, d.siglaPartido AS partido, d.siglaUf AS uf, count(p) AS projetos
ORDER BY projetos DESC
LIMIT 10;

// 7. Temas mais frequentes entre os projetos de lei
MATCH (p:ProjetoDeLei)-[:TEM_TEMA]->(t:Tema)
RETURN t.nome AS tema, count(p) AS projetos
ORDER BY projetos DESC
LIMIT 10;

// 8. Percentual de votos "Sim" por partido em votações de PL no Plenário
MATCH (d:Deputado)-[vt:VOTOU]->(v:Votacao {siglaOrgao: 'PLEN'})
RETURN vt.siglaPartido AS partido,
       count(*) AS votos,
       round(100.0 * sum(CASE vt.voto WHEN 'Sim' THEN 1 ELSE 0 END) / count(*), 1) AS pctSim
ORDER BY votos DESC;

// 9. Busca textual nas ementas
CALL db.index.fulltext.queryNodes('projeto_texto', 'inteligência artificial') YIELD node, score
RETURN node.titulo AS projeto, node.ementa AS ementa, score
LIMIT 10;

// 10. Amostra visual de TODOS os tipos de relacionamento (15 de cada)
CALL () {
  MATCH p = (:Deputado)-[:FILIADO_A]->(:Partido) RETURN p LIMIT 15
  UNION ALL
  MATCH p = (:Deputado)-[:REPRESENTA]->(:UF) RETURN p LIMIT 15
  UNION ALL
  MATCH p = (:Deputado)-[:MEMBRO_DE]->(:Frente) RETURN p LIMIT 15
  UNION ALL
  MATCH p = (:Deputado)-[:AUTOR_DE]->(:ProjetoDeLei) RETURN p LIMIT 15
  UNION ALL
  MATCH p = (:Deputado)-[:VOTOU]->(:Votacao) RETURN p LIMIT 15
  UNION ALL
  MATCH p = (:Votacao)-[:SOBRE]->(:ProjetoDeLei) RETURN p LIMIT 15
  UNION ALL
  MATCH p = (:ProjetoDeLei)-[:TEM_TEMA]->(:Tema) RETURN p LIMIT 15
}
RETURN p;

// 11. Deputados que votaram contra um PL no Plenário, com partido, autor e temas
MATCH (v:Votacao {siglaOrgao: 'PLEN'})-[:SOBRE]->(p:ProjetoDeLei)
WHERE v.votosSim + v.votosNao > 300
  AND EXISTS { (:Deputado)-[:AUTOR_DE]->(p) }
WITH p, v ORDER BY v.data DESC LIMIT 1
MATCH (d:Deputado)-[vt:VOTOU]->(v)
WHERE vt.voto <> 'Sim'
MATCH (d)-[fa:FILIADO_A]->(pt:Partido)
OPTIONAL MATCH (p)-[tt:TEM_TEMA]->(t:Tema)
OPTIONAL MATCH (autor:Deputado)-[a:AUTOR_DE]->(p)
RETURN p, v, d, vt, fa, pt, tt, t, autor, a;

// 12. PLs de 2025 sobre Meio Ambiente, seus autores e partidos
MATCH (t:Tema {nome: 'Meio Ambiente e Desenvolvimento Sustentável'})<-[tt:TEM_TEMA]-(p:ProjetoDeLei)<-[a:AUTOR_DE]-(d:Deputado)-[fa:FILIADO_A]->(pt:Partido)
WHERE p.ano = 2025
WITH t, tt, p, a, d, fa, pt
LIMIT 80
RETURN t, tt, p, a, d, fa, pt;
