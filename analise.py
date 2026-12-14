"""
Empresas abertas e fechadas em Campinas: quais atividades mais abrem,
quais mais fecham e onde o saldo é melhor.

Antes, rode o etl.py (baixa o CNPJ da Receita e guarda só Campinas em dados/campinas/).

O que este script faz:
1. Junta os Parquet de Campinas, marca MEI (tabela do Simples), divisão e seção
   da CNAE (apoio/cnae_divisoes.csv) e grava um banco SQLite (dados/campinas.sqlite).
2. Roda as consultas da pasta sql/ e salva cada resultado em resultados/.
3. Gera os gráficos em graficos/.
4. Compara MEI e não MEI de forma justa (mesmo ano de abertura e mesma atividade),
   com intervalo de confiança por bootstrap e teste de Cochran-Mantel-Haenszel.
5. Escreve resultados/numeros.json, resultados/conclusoes.md, o bloco de
   conclusões do README.md e o painel.html (a partir de painel_modelo.html).

Como rodar:  python -I analise.py
"""
import json
import math
import re
import sqlite3
import sys
from pathlib import Path
from string import Template

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

PASTA = Path(__file__).resolve().parent
CAMPINAS = PASTA / "dados" / "campinas"
BANCO = PASTA / "dados" / "campinas.sqlite"
SQL = PASTA / "sql"
GRAFICOS = PASTA / "graficos"
RESULTADOS = PASTA / "resultados"

# Período e janelas da análise
DATA_EXTRACAO = "2026-11-14"   # data no nome dos arquivos de nov/2026 (D61114)
ANO_EXTRACAO = 2026
ANO_INI, ANO_FIM = 2010, 2025  # anos completos; 2026 ainda está pela metade
REC_INI = 2021                 # "últimos 5 anos" do ranking: 2021 a 2025
SOB_INI, SOB_FIM = 2018, 2022  # coortes que já completaram 3 anos
PARAMS = {"data_extracao": DATA_EXTRACAO, "ano_extracao": ANO_EXTRACAO,
          "ano_ini": ANO_INI, "ano_fim": ANO_FIM, "rec_ini": REC_INI,
          "sob_ini": SOB_INI, "sob_fim": SOB_FIM}

# Motivo da situação cadastral (tabela Motivos da Receita) agrupado por quem pediu a baixa
MOTIVOS = {
    "Pedido da empresa": {"01", "05", "06", "10", "54"},
    "Incorporação, fusão ou cisão": {"02", "03", "04", "07", "08", "28", "31", "33"},
    "De ofício pela Receita": {"09", "11", "12", "13", "14", "15", "16", "34", "36", "60",
                               "61", "62", "63", "64", "66", "67", "70", "71", "73", "74",
                               "81", "93"},
}

# Mesmas cores do painel: verde para aberturas, terracota para baixas, papel creme
VERDE, TINTA, TERRACOTA, CINZA, PAPEL = "#0B6E4F", "#14231C", "#B5482A", "#8A8F86", "#FBF8F2"
SEMENTE = 1412   # semente do bootstrap: os números se repetem a cada execução
REPETICOES = 10_000


# ---------------------------------------------------------------- formatação
def br(valor, casas=1):
    return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def inteiro(valor):
    return br(valor, 0)


def frase(nome):
    """'COMÉRCIO VAREJISTA' -> 'Comércio varejista' (siglas curtas ficam como estão)."""
    nome = nome.strip().lower()
    return nome[:1].upper() + nome[1:]


# ---------------------------------------------------------------- banco
def grupo_motivo(codigo):
    for grupo, codigos in MOTIVOS.items():
        if codigo in codigos:
            return grupo
    return "Outros motivos"


def data_iso(serie):
    s = serie.where(serie.str.fullmatch(r"(19|20)\d{6}"), None)
    return s.str.slice(0, 4) + "-" + s.str.slice(4, 6) + "-" + s.str.slice(6, 8)


def carregar_banco():
    partes = sorted(CAMPINAS.glob("Estabelecimentos*.parquet"))
    if len(partes) < 10 or not (CAMPINAS / "Simples.parquet").exists():
        sys.exit("Faltam arquivos em dados/campinas/. Rode antes: python -I etl.py")
    est = pd.concat([pd.read_parquet(p) for p in partes], ignore_index=True)
    simples = pd.read_parquet(CAMPINAS / "Simples.parquet")
    div = pd.read_csv(PASTA / "apoio" / "cnae_divisoes.csv", dtype=str)

    est["situacao"] = pd.to_numeric(est["situacao"], errors="coerce").astype("Int64")
    est["matriz_filial"] = pd.to_numeric(est["matriz_filial"], errors="coerce").astype("Int64")
    est["data_inicio"] = data_iso(est["data_inicio"])
    est["data_situacao"] = data_iso(est["data_situacao"])
    est["ano_abertura"] = pd.to_numeric(est["data_inicio"].str.slice(0, 4), errors="coerce").astype("Int64")
    est["ano_situacao"] = pd.to_numeric(est["data_situacao"].str.slice(0, 4), errors="coerce").astype("Int64")
    est["baixada"] = (est["situacao"] == 8).astype(int)
    dias = (pd.to_datetime(est["data_situacao"], errors="coerce")
            - pd.to_datetime(est["data_inicio"], errors="coerce")).dt.days
    est["anos_ate_baixa"] = (dias / 365.25).where(est["baixada"] == 1)
    est["motivo_grupo"] = est["motivo"].map(grupo_motivo).where(est["baixada"] == 1)
    est["divisao"] = est["cnae"].str.slice(0, 2)
    # MEI: o CNPJ básico tem data de opção pelo MEI no Simples (é ou já foi MEI)
    opcao = simples["data_opcao_mei"].fillna("").str.fullmatch(r"(19|20)\d{6}")
    meis = set(simples.loc[opcao, "cnpj_basico"])
    est["mei"] = est["cnpj_basico"].isin(meis).astype(int)
    est = est.merge(div[["divisao", "secao"]], on="divisao", how="left")

    BANCO.unlink(missing_ok=True)
    con = sqlite3.connect(BANCO)
    est.drop(columns=["uf", "municipio", "cnae"]).to_sql("estab", con, index=False)
    div.to_sql("divisoes", con, index=False)
    con.execute("CREATE INDEX i_ab ON estab (ano_abertura)")
    con.execute("CREATE INDEX i_si ON estab (ano_situacao)")
    print(f"Banco: {len(est):,} estabelecimentos de Campinas, {len(meis):,} CNPJs com opção pelo MEI")
    return con


def rodar_consultas(con):
    r = {}
    for arq in sorted(SQL.glob("*.sql")):
        texto = arq.read_text(encoding="utf-8")
        usados = {k: v for k, v in PARAMS.items() if f":{k}" in texto}
        df = pd.read_sql_query(texto, con, params=usados)
        nome = arq.stem
        df.to_csv(RESULTADOS / f"{nome}.csv", index=False, encoding="utf-8")
        r[nome] = df
        if nome == "03_divisao_ano":  # o ranking (04) lê esta tabela
            df.to_sql("divisao_ano", con, index=False, if_exists="replace")
        print(f"  {nome}: {len(df)} linhas")
    return r


# ---------------------------------------------------------------- gráficos
def estilo(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#CFC7B6")
    ax.tick_params(colors="#4E5A52", labelsize=9)
    ax.set_facecolor(PAPEL)


def salvar(fig, nome):
    fig.patch.set_facecolor(PAPEL)
    fig.tight_layout()
    fig.savefig(GRAFICOS / nome, dpi=150)
    plt.close(fig)


def grafico_serie(ano):
    fig, ax = plt.subplots(figsize=(9, 4.6))
    x = ano["ano"]
    ax.bar(x - 0.2, ano["aberturas"] / 1000, width=0.4, color=VERDE, label="Aberturas")
    ax.bar(x + 0.2, ano["fechamentos"] / 1000, width=0.4, color=TERRACOTA, label="Fechamentos (baixas)")
    ax.plot(x, ano["saldo"] / 1000, color=TINTA, marker="o", ms=4, lw=1.6, label="Saldo")
    ax.axhline(0, color=TINTA, lw=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels([str(a)[2:] for a in x])
    ax.set_ylabel("mil estabelecimentos", color="#4E5A52")
    ax.set_title("Campinas: estabelecimentos abertos e baixados por ano", loc="left", fontsize=12, fontweight="bold")
    ax.legend(frameon=False, fontsize=9, ncol=3, loc="upper left")
    estilo(ax)
    salvar(fig, "aberturas_fechamentos.png")


def grafico_ranking(rank):
    top = pd.concat([rank.head(8), rank.tail(5)])
    top = top.iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 5.6))
    cores = [VERDE if s >= 0 else TERRACOTA for s in top["saldo"]]
    nomes = [frase(n)[:52] for n in top["divisao_nome"]]
    ax.barh(nomes, top["saldo"] / 1000, color=cores)
    for i, s in enumerate(top["saldo"]):
        ax.text(s / 1000 + (0.15 if s >= 0 else -0.15), i, inteiro(s), va="center",
                ha="left" if s >= 0 else "right", fontsize=8, color=TINTA)
    ax.axvline(0, color=TINTA, lw=0.8)
    ax.set_xlabel("saldo (aberturas menos baixas), em mil", color="#4E5A52")
    ax.set_title(f"Saldo por atividade, {REC_INI} a {ANO_FIM}: as 8 maiores e as 5 menores",
                 loc="left", fontsize=12, fontweight="bold")
    ax.tick_params(axis="y", labelsize=8)
    estilo(ax)
    salvar(fig, "saldo_por_atividade.png")


def grafico_sobrevivencia(coorte):
    c = coorte.dropna(subset=["pct_sem_baixa_3_anos"])
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for col, cor, rot in [("pct_sem_baixa_1_ano", "#7FB8A4", "1 ano"),
                          ("pct_sem_baixa_3_anos", VERDE, "3 anos"),
                          ("pct_sem_baixa_5_anos", TINTA, "5 anos")]:
        d = coorte.dropna(subset=[col])
        ax.plot(d["coorte"], d[col], marker="o", ms=4, lw=2, color=cor, label=f"sem baixa depois de {rot}")
    ax.set_ylim(0, 100)
    ax.set_ylabel("% dos abertos no ano", color="#4E5A52")
    ax.set_xticks(c["coorte"])
    ax.set_xticklabels([str(a)[2:] for a in c["coorte"]])
    ax.set_title("Sobrevivência por ano de abertura (sem baixa registrada)", loc="left", fontsize=12, fontweight="bold")
    ax.legend(frameon=False, fontsize=9, loc="lower left")
    estilo(ax)
    salvar(fig, "sobrevivencia_coorte.png")


def grafico_mei_ajustado():
    """Diferença de sobrevivência de 3 anos (MEI menos não MEI) com intervalo de 95%."""
    bruto = pd.read_csv(RESULTADOS / "10_teste_mei.csv").iloc[0]
    aj = pd.read_csv(RESULTADOS / "11_mei_ajustado.csv", dtype={"coorte": str})
    rot = ["Sem ajuste (todos)", "Mesmo ano e atividade"] + [f"Abertos em {c}" for c in aj["coorte"].iloc[1:]]
    dif = [bruto["diferenca_pp"]] + aj["dif_pp"].tolist()
    inf = [bruto["ic95_inf_pp"]] + aj["ic95_inf_pp"].tolist()
    sup = [bruto["ic95_sup_pp"]] + aj["ic95_sup_pp"].tolist()
    y = list(range(len(rot)))[::-1]
    fig, ax = plt.subplots(figsize=(9, 4.4))
    for i, (d, a, b) in enumerate(zip(dif, inf, sup)):
        cor = CINZA if i == 0 else TERRACOTA
        ax.plot([a, b], [y[i], y[i]], color=cor, lw=3, solid_capstyle="round")
        ax.plot(d, y[i], "o", color=cor, ms=8 if i == 1 else 6, mec=PAPEL, mew=1.5)
        ax.text(1.2, y[i], f"{br(d)} ({br(a)} a {br(b)})", va="center", fontsize=8.5, color=TINTA)
    ax.axhline(y[1] - 0.5, color="#CFC7B6", lw=0.8)
    ax.axvline(0, color=TINTA, lw=0.8)
    ax.set_yticks(y)
    ax.set_yticklabels(rot)
    ax.set_xlim(5 * math.floor(min(inf) / 5), 0)
    ax.set_xlabel("pontos percentuais (intervalo de 95%)", color="#4E5A52")
    ax.set_title("Sobrevivência de 3 anos: MEI menos não MEI, abertos de 2018 a 2022",
                 loc="left", fontsize=12, fontweight="bold")
    estilo(ax)
    ax.spines["right"].set_visible(False)
    salvar(fig, "mei_ajustado.png")


# ---------------------------------------------------------------- estatística
def teste_mei(mei):
    """Teste de duas proporções: a sobrevivência de 3 anos do MEI é diferente da
    de quem nunca foi MEI? Devolve a diferença, o intervalo de 95% e o valor-p."""
    a = mei.set_index("grupo").loc["MEI (é ou já foi)"]
    b = mei.set_index("grupo").loc["Não MEI"]
    n1, n2 = a["abertos"], b["abertos"]
    p1, p2 = a["sem_baixa_3_anos"] / n1, b["sem_baixa_3_anos"] / n2
    p = (p1 * n1 + p2 * n2) / (n1 + n2)
    z = (p1 - p2) / math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    erro = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    dif = p1 - p2
    res = pd.DataFrame([{
        "grupo_a": "MEI (é ou já foi)", "n_a": int(n1), "pct_a": round(100 * p1, 1),
        "grupo_b": "Não MEI", "n_b": int(n2), "pct_b": round(100 * p2, 1),
        "diferenca_pp": round(100 * dif, 1),
        "ic95_inf_pp": round(100 * (dif - 1.96 * erro), 1),
        "ic95_sup_pp": round(100 * (dif + 1.96 * erro), 1),
        "z": round(z, 1), "valor_p": math.erfc(abs(z) / math.sqrt(2)),
    }])
    res.to_csv(RESULTADOS / "10_teste_mei.csv", index=False, encoding="utf-8")
    return res.iloc[0]


def comparacao_justa(est, con, n_bruto):
    """MEI x não MEI dentro do mesmo estrato (ano de abertura x divisão da CNAE, só matrizes),
    a partir de sql/09_mei_estratos.sql.

    Diferença ajustada = soma, nos estratos, de (sobrevivência MEI - sobrevivência não MEI),
    pesada pela parte dos MEI em cada estrato. Intervalo de 95% por bootstrap estratificado:
    em cada repetição, sorteia de novo os sobreviventes de cada grupo dentro de cada estrato
    (binomial com o tamanho e a taxa observados) e refaz a conta. Teste: Cochran-Mantel-Haenszel
    (as chances de sobreviver são iguais nos dois grupos dentro dos estratos?)."""
    n1, n0 = est["n_mei"].to_numpy(), est["n_nao_mei"].to_numpy()
    p1, p0 = est["sob_mei"].to_numpy() / n1, est["sob_nao_mei"].to_numpy() / n0
    rng = np.random.default_rng(SEMENTE)
    b1 = rng.binomial(n1, p1, size=(REPETICOES, len(est))) / n1
    b0 = rng.binomial(n0, p0, size=(REPETICOES, len(est))) / n0
    linhas = []
    grupos = [("Todas", np.ones(len(est), bool))] + [
        (str(c), (est["coorte"] == c).to_numpy()) for c in sorted(est["coorte"].unique())]
    for nome, m in grupos:
        w = n1[m] / n1[m].sum()
        boot = 100 * ((b1[:, m] - b0[:, m]) * w).sum(axis=1)
        inf, sup = np.percentile(boot, [2.5, 97.5])
        linhas.append({"coorte": nome, "estratos": int(m.sum()),
                       "n_mei": int(n1[m].sum()), "n_nao_mei": int(n0[m].sum()),
                       "pct_mei": round(100 * float((w * p1[m]).sum()), 1),
                       "pct_nao_mei_mesma_mistura": round(100 * float((w * p0[m]).sum()), 1),
                       "dif_pp": round(100 * float((w * (p1[m] - p0[m])).sum()), 1),
                       "ic95_inf_pp": round(float(inf), 1), "ic95_sup_pp": round(float(sup), 1)})
    res = pd.DataFrame(linhas)
    # Cochran-Mantel-Haenszel com correção de continuidade, 1 grau de liberdade
    a, c = est["sob_mei"].to_numpy(), est["sob_nao_mei"].to_numpy()
    b, d, n = n1 - a, n0 - c, n1 + n0
    esperado = n1 * (a + c) / n
    var = n1 * n0 * (a + c) * (b + d) / (n ** 2 * (n - 1))
    cmh = (abs((a - esperado).sum()) - 0.5) ** 2 / var.sum()
    razao_chances = (a * d / n).sum() / (b * c / n).sum()
    res["cmh"] = [round(float(cmh), 1)] + [None] * (len(res) - 1)
    res["valor_p_cmh"] = [math.erfc(math.sqrt(cmh / 2))] + [None] * (len(res) - 1)
    res["razao_chances_mh"] = [round(float(razao_chances), 2)] + [None] * (len(res) - 1)
    res.to_csv(RESULTADOS / "11_mei_ajustado.csv", index=False, encoding="utf-8")
    # cobertura: quantas matrizes abertas no período entraram em algum estrato comparável
    tot = pd.read_sql_query(
        "SELECT mei, COUNT(*) AS n FROM estab WHERE situacao <> 1 AND matriz_filial = 1 "
        "AND ano_abertura BETWEEN :sob_ini AND :sob_fim GROUP BY mei", con,
        params={"sob_ini": SOB_INI, "sob_fim": SOB_FIM}).set_index("mei")["n"]
    g = res.iloc[0]
    coortes = res.iloc[1:]
    return {
        # a diferença em módulo, para o texto ("X pontos a menos")
        "aj_gap": abs(float(g["dif_pp"])), "aj_gap_inf": abs(float(g["ic95_sup_pp"])),
        "aj_gap_sup": abs(float(g["ic95_inf_pp"])), "mei_gap": abs(float(n_bruto["mei_dif_pp"])),
        "aj_dif_pp": float(g["dif_pp"]), "aj_ic_inf": float(g["ic95_inf_pp"]), "aj_ic_sup": float(g["ic95_sup_pp"]),
        "aj_pct_mei": float(g["pct_mei"]), "aj_pct_nao_mei": float(g["pct_nao_mei_mesma_mistura"]),
        "aj_estratos": int(g["estratos"]), "aj_n_mei": int(g["n_mei"]), "aj_n_nao_mei": int(g["n_nao_mei"]),
        "aj_cobertura_mei": round(100 * g["n_mei"] / tot.loc[1], 1),
        "aj_cobertura_nao_mei": round(100 * g["n_nao_mei"] / tot.loc[0], 1),
        "aj_cmh": float(g["cmh"]), "aj_p_menor_0001": bool(g["valor_p_cmh"] < 0.001),
        "aj_razao_chances": float(g["razao_chances_mh"]),
        "aj_repeticoes": REPETICOES,
        "aj_menor_coorte": coortes.loc[coortes["dif_pp"].idxmax(), "coorte"],
        "aj_menor_dif": float(coortes["dif_pp"].max()),
        "aj_maior_coorte": coortes.loc[coortes["dif_pp"].idxmin(), "coorte"],
        "aj_maior_dif": float(coortes["dif_pp"].min()),
    }


# ---------------------------------------------------------------- números
def calcular_numeros(r, etl):
    ano = r["02_por_ano"].set_index("ano")
    rank = r["04_ranking_divisoes"]
    coorte = r["05_sobrevivencia_coorte"].set_index("coorte")
    secao = r["06_sobrevivencia_secao"]
    mei = r["07_mei"].set_index("grupo")
    visao = r["01_visao_geral"].set_index("situacao")
    mot = r["08_motivos_baixa"]
    rec = ano.loc[REC_INI:ANO_FIM]

    top_ab = rank.sort_values("aberturas", ascending=False).iloc[0]
    top_fe = rank.sort_values("fechamentos", ascending=False).iloc[0]
    top_saldo = rank.iloc[0]
    pior_saldo = rank.iloc[-1]
    # "fecha pouco para cada abertura": entre as atividades com 1.000 aberturas ou mais no período
    grandes = rank[rank["aberturas"] >= 1000]
    melhor_razao = grandes.sort_values("fechamentos_por_100_aberturas").iloc[0]
    pior_razao = grandes.sort_values("fechamentos_por_100_aberturas").iloc[-1]
    top5_saldo_pct = 100 * rank.head(5)["saldo"].sum() / rank["saldo"].sum()

    mot_rec = mot[mot["ano"].between(REC_INI, ANO_FIM)].groupby("motivo_grupo")["baixas"].sum()
    ofic_rec = 100 * mot_rec.get("De ofício pela Receita", 0) / mot_rec.sum()
    pico_fe = ano["fechamentos"].idxmax()

    sec_ok = secao.sort_values("pct_sem_baixa_3_anos")
    n = {
        "periodo": f"{ANO_INI} a {ANO_FIM}",
        "periodo_recente": f"{REC_INI} a {ANO_FIM}",
        "data_referencia": "14/11/2026",
        # ETL
        "etl_zip_gb": round(etl["zip_mb"].sum() / 1024, 2),
        "etl_csv_gb": round(etl["csv_mb"].sum() / 1024, 1),
        "etl_linhas_lidas": int(etl.loc[etl["arquivo"].str.startswith("Estab"), "linhas_lidas"].sum()),
        "etl_linhas_campinas": int(etl.loc[etl["arquivo"].str.startswith("Estab"), "linhas_campinas"].sum()),
        "etl_linhas_simples": int(etl.loc[etl["arquivo"] == "Simples.zip", "linhas_lidas"].sum()),
        "etl_minutos": round(etl["segundos_total"].sum() / 60, 1),
        "etl_pico_memoria_mb": int(etl["pico_memoria_mb"].max()),
        "parquet_mb": round(sum(p.stat().st_size for p in CAMPINAS.glob("*.parquet")) / 1024 ** 2, 1),
        # retrato
        "total_estab": int(visao["estabelecimentos"].sum()),
        "ativos": int(visao.loc["Ativa", "estabelecimentos"]),
        "pct_ativos": float(visao.loc["Ativa", "pct"]),
        "baixados": int(visao.loc["Baixada", "estabelecimentos"]),
        # série
        "aberturas_periodo": int(ano["aberturas"].sum()),
        "fechamentos_periodo": int(ano["fechamentos"].sum()),
        "saldo_periodo": int(ano["saldo"].sum()),
        "aberturas_ult": int(ano.loc[ANO_FIM, "aberturas"]),
        "fechamentos_ult": int(ano.loc[ANO_FIM, "fechamentos"]),
        "saldo_ult": int(ano.loc[ANO_FIM, "saldo"]),
        "aberturas_ini": int(ano.loc[ANO_INI, "aberturas"]),
        "aberturas_rec": int(rec["aberturas"].sum()),
        "fechamentos_rec": int(rec["fechamentos"].sum()),
        "saldo_rec": int(rec["saldo"].sum()),
        "fechamentos_por_100_rec": round(100 * rec["fechamentos"].sum() / rec["aberturas"].sum(), 1),
        "pct_mei_aberturas_rec": round(100 * rec["aberturas_mei"].sum() / rec["aberturas"].sum(), 1),
        "pct_mei_fechamentos_rec": round(100 * rec["fechamentos_mei"].sum() / rec["fechamentos"].sum(), 1),
        "ano_pico_fechamentos": str(int(pico_fe)),  # ano como texto: sem ponto de milhar
        "pico_fechamentos": int(ano.loc[pico_fe, "fechamentos"]),
        "pct_de_oficio_rec": round(ofic_rec, 1),
        "de_oficio_2015": int(ano.loc[2015, "fechamentos_de_oficio"]),
        "de_oficio_2018": int(ano.loc[2018, "fechamentos_de_oficio"]),
        "fechamentos_2018": int(ano.loc[2018, "fechamentos"]),
        "ano_saldo_negativo": [int(a) for a in ano.index[ano["saldo"] < 0]],
        # ranking
        "top_aberturas_nome": frase(top_ab["divisao_nome"]),
        "top_aberturas": int(top_ab["aberturas"]),
        "top_aberturas_pct": float(top_ab["pct_das_aberturas"]),
        "top_fechamentos_nome": frase(top_fe["divisao_nome"]),
        "top_fechamentos": int(top_fe["fechamentos"]),
        "top_saldo_nome": frase(top_saldo["divisao_nome"]),
        "top_saldo": int(top_saldo["saldo"]),
        "top_saldo_aberturas": int(top_saldo["aberturas"]),
        "top_saldo_fechamentos": int(top_saldo["fechamentos"]),
        "pior_saldo_nome": frase(pior_saldo["divisao_nome"]),
        "pior_saldo": int(pior_saldo["saldo"]),
        "top5_saldo_pct": round(top5_saldo_pct, 1),
        "melhor_razao_nome": frase(melhor_razao["divisao_nome"]),
        "melhor_razao": float(melhor_razao["fechamentos_por_100_aberturas"]),
        "pior_razao_nome": frase(pior_razao["divisao_nome"]),
        "pior_razao": float(pior_razao["fechamentos_por_100_aberturas"]),
        "n_atividades_saldo_negativo": int((rank["saldo"] < 0).sum()),
        "n_atividades": int(len(rank)),
        # sobrevivência
        "sob3_coortes": f"{SOB_INI} a {SOB_FIM}",
        "sob3_media": round(float(coorte.loc[SOB_INI:SOB_FIM, "pct_sem_baixa_3_anos"].mean()), 1),
        "sob1_ult_coorte": int(coorte["pct_sem_baixa_1_ano"].last_valid_index()),
        "sob1_ult": float(coorte["pct_sem_baixa_1_ano"].dropna().iloc[-1]),
        "sob5_ult_coorte": int(coorte["pct_sem_baixa_5_anos"].last_valid_index()),
        "sob5_ult": float(coorte["pct_sem_baixa_5_anos"].dropna().iloc[-1]),
        "sob3_secao_max_nome": frase(sec_ok.iloc[-1]["secao_nome"]),
        "sob3_secao_max": float(sec_ok.iloc[-1]["pct_sem_baixa_3_anos"]),
        "sob3_secao_min_nome": frase(sec_ok.iloc[0]["secao_nome"]),
        "sob3_secao_min": float(sec_ok.iloc[0]["pct_sem_baixa_3_anos"]),
        "mei_pct_aberturas_sob": float(mei.loc["MEI (é ou já foi)", "pct_das_aberturas"]),
        "mei_sob3": float(mei.loc["MEI (é ou já foi)", "pct_sem_baixa_3_anos"]),
        "nao_mei_sob3": float(mei.loc["Não MEI", "pct_sem_baixa_3_anos"]),
    }
    t = teste_mei(r["07_mei"])
    n.update({"mei_dif_pp": float(t["diferenca_pp"]), "mei_ic_inf": float(t["ic95_inf_pp"]),
              "mei_ic_sup": float(t["ic95_sup_pp"]), "mei_z": float(t["z"]),
              "mei_p_menor_0001": bool(t["valor_p"] < 0.001)})
    return n


def escrever_conclusoes(n):
    neg = n["ano_saldo_negativo"]
    anos_neg = ("Nenhum ano do período teve saldo negativo." if not neg else
                "O saldo foi negativo em " + ", ".join(map(str, neg)) + ".")
    itens = [
        f"Saldo: de {n['periodo']}, Campinas registrou {inteiro(n['aberturas_periodo'])} aberturas de "
        f"estabelecimentos e {inteiro(n['fechamentos_periodo'])} baixas, saldo de {inteiro(n['saldo_periodo'])}. "
        f"Em {ANO_FIM} foram {inteiro(n['aberturas_ult'])} aberturas e {inteiro(n['fechamentos_ult'])} baixas "
        f"(saldo {inteiro(n['saldo_ult'])}), contra {inteiro(n['aberturas_ini'])} aberturas em {ANO_INI}. {anos_neg}",
        f"Nos últimos 5 anos ({n['periodo_recente']}), para cada 100 aberturas houve {br(n['fechamentos_por_100_rec'])} "
        f"baixas. {br(n['pct_mei_aberturas_rec'])}% das aberturas e {br(n['pct_mei_fechamentos_rec'])}% das baixas "
        f"foram de CNPJs que são ou já foram MEI. {br(n['pct_de_oficio_rec'])}% das baixas do período foram feitas "
        f"de ofício pela Receita (cadastro omisso, inapto ou sem atividade), sem pedido da empresa.",
        f"Quem mais abre: {n['top_aberturas_nome']}, com {inteiro(n['top_aberturas'])} aberturas em "
        f"{n['periodo_recente']} ({br(n['top_aberturas_pct'])}% do total). Quem mais fecha: "
        f"{n['top_fechamentos_nome']}, com {inteiro(n['top_fechamentos'])} baixas.",
        f"Melhor saldo: {n['top_saldo_nome']}, com {inteiro(n['top_saldo'])} ({inteiro(n['top_saldo_aberturas'])} "
        f"aberturas e {inteiro(n['top_saldo_fechamentos'])} baixas). As 5 atividades de maior saldo somam "
        f"{br(n['top5_saldo_pct'])}% do saldo da cidade. Pior saldo: {n['pior_saldo_nome']} ({inteiro(n['pior_saldo'])}); "
        f"{n['n_atividades_saldo_negativo']} de {n['n_atividades']} atividades fecharam mais do que abriram.",
        f"Entre as atividades com 1.000 aberturas ou mais, a que menos fecha para cada abertura é "
        f"{n['melhor_razao_nome']} ({br(n['melhor_razao'])} baixas por 100 aberturas) e a que mais fecha é "
        f"{n['pior_razao_nome']} ({br(n['pior_razao'])}).",
        f"Sobrevivência: dos estabelecimentos abertos de {n['sob3_coortes']}, em média {br(n['sob3_media'])}% não "
        f"tinham baixa 3 anos depois. Por setor, vai de {br(n['sob3_secao_min'])}% ({n['sob3_secao_min_nome']}) a "
        f"{br(n['sob3_secao_max'])}% ({n['sob3_secao_max_nome']}). MEI: {br(n['mei_sob3'])}%, contra "
        f"{br(n['nao_mei_sob3'])}% de quem nunca foi MEI.",
        f"Comparação justa: entre matrizes abertas no mesmo ano e na mesma atividade, o MEI teve "
        f"{br(n['aj_gap'])} pontos a menos de sobrevivência de 3 anos ({br(n['aj_pct_mei'])}% contra "
        f"{br(n['aj_pct_nao_mei'])}%), com intervalo de 95% de {br(n['aj_gap_inf'])} a {br(n['aj_gap_sup'])} pontos "
        f"({inteiro(n['aj_repeticoes'])} repetições de bootstrap). Sem o ajuste, a diferença era de "
        f"{br(n['mei_gap'])} pontos. Por ano de abertura, vai de {br(abs(n['aj_menor_dif']))} pontos "
        f"({n['aj_menor_coorte']}) a {br(abs(n['aj_maior_dif']))} ({n['aj_maior_coorte']}).",
    ]
    texto = "\n".join(f"{i}. {t}" for i, t in enumerate(itens, 1))
    (RESULTADOS / "conclusoes.md").write_text("# Conclusões\n\n" + texto + "\n", encoding="utf-8")
    readme = PASTA / "README.md"
    if readme.exists():
        atual = readme.read_text(encoding="utf-8")
        novo = re.sub(r"(<!-- CONCLUSOES:INICIO -->\n).*?(\n<!-- CONCLUSOES:FIM -->)",
                      lambda m: m.group(1) + texto + m.group(2), atual, flags=re.S)
        readme.write_text(novo, encoding="utf-8")
    return itens


# ---------------------------------------------------------------- painel
def menos(v):
    """-13.6 -> '−13,6' (sinal de menos tipográfico)."""
    return ("−" if v < 0 else "") + br(abs(v))


def floresta():
    """Linhas do gráfico de intervalos da folha 1, em HTML puro (funciona sem JavaScript)."""
    bruto = pd.read_csv(RESULTADOS / "10_teste_mei.csv").iloc[0]
    aj = pd.read_csv(RESULTADOS / "11_mei_ajustado.csv", dtype={"coorte": str})
    linhas = [("bruto", "Sem ajuste", f"todos os abertos de {SOB_INI} a {SOB_FIM}",
               bruto["diferenca_pp"], bruto["ic95_inf_pp"], bruto["ic95_sup_pp"])]
    for r in aj.itertuples():
        if r.coorte == "Todas":
            linhas.append(("principal", "Ajustado", "mesmo ano e mesma atividade",
                           r.dif_pp, r.ic95_inf_pp, r.ic95_sup_pp))
        else:
            linhas.append(("coorte", f"Abertos em {r.coorte}", f"{inteiro(r.n_mei)} MEI e {inteiro(r.n_nao_mei)} não MEI",
                           r.dif_pp, r.ic95_inf_pp, r.ic95_sup_pp))
    lo = 5 * math.floor(min(l[4] for l in linhas) / 5)
    pos = lambda v: round(100 * (v - lo) / -lo, 2)
    html = "".join(
        f'<li class="{c}"><span class="f-rot"><b>{t}</b>{sub}</span>'
        f'<span class="f-trilho" aria-hidden="true"><i class="f-ic" style="left:{pos(i)}%;width:{round(pos(u) - pos(i), 2)}%"></i>'
        f'<i class="f-ponto" style="left:{pos(d)}%"></i></span>'
        f'<span class="f-val">{menos(d)} <span class="so-leitor">pontos, intervalo de 95% de </span>'
        f'({menos(i)} a {menos(u)})</span></li>'
        for c, t, sub, d, i, u in linhas)
    eixo = "".join(f'<li style="left:{pos(v)}%">{menos(v) if v else "0"}</li>' for v in range(lo, 1, 5))
    return html, eixo


def gerar_painel(r, n, etl):
    da = r["03_divisao_ano"]
    divs = (da[["divisao", "divisao_nome", "secao"]].drop_duplicates("divisao")
            .assign(divisao_nome=lambda d: d["divisao_nome"].map(frase)))
    secoes = (r["03_divisao_ano"][["secao", "secao_nome"]].drop_duplicates("secao")
              .sort_values("secao").assign(secao_nome=lambda d: d["secao_nome"].map(frase)))
    ano = r["02_por_ano"]
    mot = r["08_motivos_baixa"].pivot_table(index="ano", columns="motivo_grupo", values="baixas",
                                            fill_value=0).astype(int)
    dados = {
        "anos": [ANO_INI, ANO_FIM], "recente": REC_INI,
        "divisoes": {d.divisao: [d.divisao_nome, d.secao] for d in divs.itertuples()},
        "secoes": {s.secao: s.secao_nome for s in secoes.itertuples()},
        # [divisão, ano, aberturas, fechamentos]
        "da": da[["divisao", "ano", "aberturas", "fechamentos"]].values.tolist(),
        "ano": ano[["ano", "aberturas", "fechamentos", "saldo", "aberturas_mei", "fechamentos_mei"]].values.tolist(),
        "motivos": {"grupos": list(mot.columns), "linhas": [[int(a)] + list(map(int, v)) for a, v in mot.iterrows()]},
        "coorte": r["05_sobrevivencia_coorte"].astype(object).where(r["05_sobrevivencia_coorte"].notna(), None).values.tolist(),
        "secao_sob": r["06_sobrevivencia_secao"].assign(secao_nome=lambda d: d["secao_nome"].map(frase)).values.tolist(),
        "mei": r["07_mei"].values.tolist(),
        "etl": etl[["arquivo", "zip_mb", "linhas_lidas", "linhas_campinas", "segundos_total"]].values.tolist(),
    }
    valores = {k: (inteiro(v) if isinstance(v, int) else br(v) if isinstance(v, float) else v)
               for k, v in n.items() if not isinstance(v, list)}
    valores["etl_linhas_html"] = "".join(
        f'<tr><td>{e.arquivo}</td><td class="num">{br(e.zip_mb)}</td><td class="num">{inteiro(e.linhas_lidas)}</td>'
        f'<td class="num">{inteiro(e.linhas_campinas)}</td><td class="num">{inteiro(e.segundos_total)}</td></tr>'
        for e in etl.itertuples())
    valores["floresta_html"], valores["floresta_eixo"] = floresta()
    valores["dados_json"] = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    modelo = Template((PASTA / "painel_modelo.html").read_text(encoding="utf-8"))
    (PASTA / "painel.html").write_text(modelo.substitute(valores), encoding="utf-8")


def main():
    for p in (GRAFICOS, RESULTADOS):
        p.mkdir(exist_ok=True)
    etl = pd.read_csv(RESULTADOS / "etl_log.csv")
    con = carregar_banco()
    print("Consultas:")
    r = rodar_consultas(con)
    print("\nConferência (00_qualidade):")
    print(r["00_qualidade"].to_string(index=False))
    grafico_serie(r["02_por_ano"])
    grafico_ranking(r["04_ranking_divisoes"])
    grafico_sobrevivencia(r["05_sobrevivencia_coorte"])
    n = calcular_numeros(r, etl)
    # Quanto as baixas de ofício (lotes de 2015 e 2018) pesam na sobrevivência de 3 anos das coortes
    ofi = pd.read_sql_query(
        "SELECT ano_abertura, SUM(baixada = 1 AND anos_ate_baixa < 3 "
        "AND motivo_grupo = 'De ofício pela Receita') AS de_oficio_3_anos "
        "FROM estab WHERE situacao <> 1 AND ano_abertura BETWEEN :sob_ini AND :sob_fim GROUP BY 1",
        con, params={"sob_ini": SOB_INI, "sob_fim": SOB_FIM})
    n["sob3_de_oficio_max_por_coorte"] = int(ofi["de_oficio_3_anos"].max())
    n["sob3_de_oficio_total"] = int(ofi["de_oficio_3_anos"].sum())
    n.update(comparacao_justa(r["09_mei_estratos"], con, n))
    grafico_mei_ajustado()
    n["n_consultas"] = len(r)
    (RESULTADOS / "numeros.json").write_text(json.dumps(n, ensure_ascii=False, indent=2), encoding="utf-8")
    for linha in escrever_conclusoes(n):
        print("-", linha)
    gerar_painel(r, n, etl)
    con.close()
    print("\nPronto: resultados/, graficos/ e painel.html")


if __name__ == "__main__":
    main()
