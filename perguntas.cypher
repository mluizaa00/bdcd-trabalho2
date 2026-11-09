// PERGUNTA 1: Quão unido cada partido vota no Plenário?
MATCH (:Deputado)-[vt:VOTOU]->(v:Votacao {siglaOrgao: 'PLEN'})
WHERE vt.voto IN ['Sim', 'Não'] AND vt.siglaPartido IS NOT NULL
WITH v, vt.siglaPartido AS partido, vt.voto AS voto, count(*) AS n
WITH v, partido, collect(n) AS grupos, sum(n) AS total
WHERE total >= 5
WITH partido, v, toFloat(reduce(maior = 0, g IN grupos | CASE WHEN g > maior THEN g ELSE maior END)) / total AS coesao
WITH partido, count(v) AS votacoes, avg(coesao) AS coesaoMedia,
     sum(CASE WHEN coesao < 0.75 THEN 1 ELSE 0 END) AS votacoesRachadas
WHERE votacoes >= 100
RETURN partido, votacoes, round(100 * coesaoMedia, 1) AS coesaoPct, votacoesRachadas,
       round(100.0 * votacoesRachadas / votacoes, 1) AS pctRachadas
ORDER BY coesaoPct DESC;

// PERGUNTA 2: Quais partidos escrevem projetos de lei juntos?
MATCH (d1:Deputado)-[:AUTOR_DE]->(p:ProjetoDeLei)<-[:AUTOR_DE]-(d2:Deputado)
WHERE d1.id < d2.id AND d1.siglaPartido <> d2.siglaPartido
WITH CASE WHEN d1.siglaPartido < d2.siglaPartido THEN [d1.siglaPartido, d2.siglaPartido]
          ELSE [d2.siglaPartido, d1.siglaPartido] END AS par,
     count(DISTINCT p) AS projetos
RETURN par[0] AS partidoA, par[1] AS partidoB, projetos
ORDER BY projetos DESC
LIMIT 15;

// PERGUNTA 2 (complementar): quanto da produção é feita em coautoria?
MATCH (p:ProjetoDeLei)<-[:AUTOR_DE]-(d:Deputado)
WITH p, count(d) AS autores, count(DISTINCT d.siglaPartido) AS partidos
RETURN CASE WHEN autores = 1 THEN 'autor único'
            WHEN partidos = 1 THEN 'coautoria no mesmo partido'
            ELSE 'coautoria entre partidos' END AS tipo,
       count(*) AS pls;

// PERGUNTA 3: Deputados de um mesmo estado tendem a propor projetos sobre os mesmos temas?
MATCH (u:UF)<-[:REPRESENTA]-(:Deputado)-[:AUTOR_DE]->(p:ProjetoDeLei)-[:TEM_TEMA]->(t:Tema)
WITH u, t, count(DISTINCT p) AS n
WITH collect({uf: u.sigla, tema: t.nome, n: n}) AS linhas
WITH linhas, reduce(s = 0, x IN linhas | s + x.n) AS total
UNWIND linhas AS x
WITH x, total,
     reduce(s = 0, y IN linhas | s + CASE WHEN y.uf = x.uf THEN y.n ELSE 0 END) AS totalUf,
     reduce(s = 0, y IN linhas | s + CASE WHEN y.tema = x.tema THEN y.n ELSE 0 END) AS totalTema
WHERE x.n >= 15
WITH x.uf AS uf, x.tema AS tema, x.n AS pls,
     100.0 * x.n / totalUf AS pctNaUf, 100.0 * totalTema / total AS pctBrasil
WITH uf, tema, pls, pctNaUf, pctBrasil, pctNaUf / pctBrasil AS lift
ORDER BY lift DESC
WITH uf, collect({tema: tema, pls: pls, pctNaUf: pctNaUf, pctBrasil: pctBrasil, lift: lift})[0] AS top
RETURN uf, top.tema AS temaMaisCaracteristico, top.pls AS pls,
       round(top.pctNaUf, 1) AS pctNaUf, round(top.pctBrasil, 1) AS pctNoBrasil,
       round(top.lift, 2) AS vezesAcimaDaMedia
ORDER BY vezesAcimaDaMedia DESC;

// PERGUNTA 4: As frentes parlamentares aproximam ou separam os polos PT e PL?
MATCH (f:Frente)<-[:MEMBRO_DE]-(d:Deputado)
WITH f, count(d) AS membros,
     sum(CASE d.siglaPartido WHEN 'PT' THEN 1 ELSE 0 END) AS pt,
     sum(CASE d.siglaPartido WHEN 'PL' THEN 1 ELSE 0 END) AS pl
WHERE pt + pl >= 30
WITH f.titulo AS frente, membros, pt, pl, round(100.0 * pt / (pt + pl), 1) AS pctPT
ORDER BY pctPT
WITH collect({frente: frente, membros: membros, pt: pt, pl: pl, pctPT: pctPT}) AS fs
WITH fs, [x IN fs WHERE abs(x.pctPT - 40) <= 2 | x] AS equilibradas
UNWIND (
  [x IN fs[0..5] | x {.*, grupo: '1. dominada pelo PL'}] +
  [x IN equilibradas[0..5] | x {.*, grupo: '2. equilibrada'}] +
  [x IN reverse(fs)[0..5] | x {.*, grupo: '3. dominada pelo PT'}]
) AS r
RETURN r.grupo AS grupo, r.frente AS frente, r.membros AS membros, r.pt AS PT, r.pl AS PL, r.pctPT AS pctPT;

// PERGUNTA 4 (complementar): quantas frentes são mistas (30% a 60% de PT entre PT+PL)?
MATCH (f:Frente)<-[:MEMBRO_DE]-(d:Deputado)
WHERE d.siglaPartido IN ['PT', 'PL']
WITH f, sum(CASE d.siglaPartido WHEN 'PT' THEN 1 ELSE 0 END) AS pt, count(*) AS total
WHERE total >= 30
RETURN count(f) AS frentes,
       sum(CASE WHEN 100.0 * pt / total >= 30 AND 100.0 * pt / total <= 60 THEN 1 ELSE 0 END) AS mistas;

// PERGUNTA 5: Quem apresenta mais projetos consegue levá-los ao Plenário?
MATCH (d:Deputado)-[:AUTOR_DE {ordemAssinatura: 1}]->(p:ProjetoDeLei)
WHERE p.dataApresentacao IS NOT NULL
WITH d, count(p) AS apresentados,
     count(CASE WHEN EXISTS { (p)<-[:SOBRE]-(:Votacao {siglaOrgao: 'PLEN'}) } THEN p END) AS noPlenario
WITH CASE WHEN apresentados >= 100 THEN 'a) 100 ou mais'
          WHEN apresentados >= 30 THEN 'b) 30 a 99'
          WHEN apresentados >= 10 THEN 'c) 10 a 29'
          ELSE 'd) 1 a 9' END AS faixa,
     apresentados, noPlenario
RETURN faixa, count(*) AS deputados, sum(apresentados) AS pls, sum(noPlenario) AS noPlenario,
       round(100.0 * sum(noPlenario) / sum(apresentados), 1) AS pctPlenario
ORDER BY faixa;

// PERGUNTA 5 (complementar): os 15 deputados que mais apresentaram PLs
MATCH (d:Deputado)-[:AUTOR_DE {ordemAssinatura: 1}]->(p:ProjetoDeLei)
WHERE p.dataApresentacao IS NOT NULL
WITH d, count(p) AS apresentados,
     count(CASE WHEN EXISTS { (p)<-[:SOBRE]-(:Votacao {siglaOrgao: 'PLEN'}) } THEN p END) AS noPlenario
ORDER BY apresentados DESC
LIMIT 15
RETURN d.nome AS deputado, d.siglaPartido AS partido, d.siglaUf AS uf, apresentados, noPlenario,
       round(100.0 * noPlenario / apresentados, 1) AS pctPlenario;

// PERGUNTA 5 (complementar): quem mais levou PLs ao Plenário
MATCH (d:Deputado)-[:AUTOR_DE {ordemAssinatura: 1}]->(p:ProjetoDeLei)
WHERE p.dataApresentacao IS NOT NULL
WITH d, count(p) AS apresentados,
     count(CASE WHEN EXISTS { (p)<-[:SOBRE]-(:Votacao {siglaOrgao: 'PLEN'}) } THEN p END) AS noPlenario
WHERE apresentados >= 10
RETURN d.nome AS deputado, d.siglaPartido AS partido, apresentados, noPlenario,
       round(100.0 * noPlenario / apresentados, 1) AS pctPlenario
ORDER BY noPlenario DESC
LIMIT 5;
