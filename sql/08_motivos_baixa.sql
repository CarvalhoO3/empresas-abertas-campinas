-- Por que os estabelecimentos foram baixados, por ano da baixa.
-- Ajuda a separar fechamento pedido pela empresa de limpeza de cadastro feita pela Receita.
SELECT ano_situacao AS ano, motivo_grupo, COUNT(*) AS baixas
FROM estab
WHERE baixada = 1 AND ano_situacao BETWEEN :ano_ini AND :ano_fim
GROUP BY 1, 2
ORDER BY 1, 3 DESC;
