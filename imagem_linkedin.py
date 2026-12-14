"""
Gera linkedin-imagem.png (1080 x 1350, retrato) a partir de resultados/:
o número principal grande, o gráfico que prova e a assinatura.
Rode depois do analise.py:  python -I imagem_linkedin.py
"""
import json
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

PASTA = Path(__file__).resolve().parent
R = PASTA / "resultados"
PAPEL, TINTA, GRAFITE, COBALTO, CINZA, AMARELO = "#ECEEE9", "#18202D", "#475163", "#2B45D8", "#7D8696", "#F2C230"


def br(v, casas=0):
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def frase(nome):
    nome = nome.strip().lower()
    return nome[:1].upper() + nome[1:]


def main():
    n = json.loads((R / "numeros.json").read_text(encoding="utf-8"))
    rank = pd.read_csv(R / "04_ranking_divisoes.csv", dtype={"divisao": str})
    top = pd.concat([rank.head(6), rank.tail(3)]).iloc[::-1]

    fig = plt.figure(figsize=(10.8, 13.5), dpi=100, facecolor=PAPEL)
    fig.text(0.07, 0.94, "CAMPINAS · CNPJ DA RECEITA FEDERAL · " + n["periodo_recente"].upper(),
             fontsize=15, color=GRAFITE, fontweight="bold")
    fig.text(0.07, 0.885, "Atividade com o melhor saldo entre", fontsize=27, color=TINTA)
    fig.text(0.07, 0.85, "aberturas e baixas de empresas:", fontsize=27, color=TINTA)
    fig.text(0.07, 0.725, "+" + br(n["top_saldo"]), fontsize=118, color=TINTA, fontweight="bold")
    fig.patches.append(matplotlib.patches.Rectangle((0.065, 0.722), 0.6, 0.03, transform=fig.transFigure,
                                                    color=AMARELO, zorder=0))
    fig.text(0.07, 0.705, textwrap.fill(n["top_saldo_nome"], 52), fontsize=21, color=TINTA, fontweight="bold",
             va="top", linespacing=1.25)
    fig.text(0.07, 0.615, f"{br(n['top_saldo_aberturas'])} aberturas e {br(n['top_saldo_fechamentos'])} baixas. "
             f"5 atividades fazem {br(n['top5_saldo_pct'], 1)}% do saldo da cidade.", fontsize=17, color=GRAFITE)

    ax = fig.add_axes([0.42, 0.12, 0.47, 0.43], facecolor=PAPEL)
    cores = [CINZA if s < 0 else COBALTO for s in top["saldo"]]
    cores[-1] = AMARELO
    ax.barh(range(len(top)), top["saldo"], color=cores, edgecolor=[TINTA if c == AMARELO else c for c in cores])
    ax.set_yticks(range(len(top)))
    ax.set_yticklabels([textwrap.fill(frase(t), 34) for t in top["divisao_nome"]], fontsize=12, color=TINTA)
    for i, s in enumerate(top["saldo"]):
        ax.text(max(s, 0) + max(top["saldo"]) * 0.02, i,
                ("+" if s > 0 else "") + br(s), va="center", ha="left", fontsize=13, color=TINTA)
    ax.axvline(0, color=TINTA, lw=1)
    ax.spines[["top", "right", "bottom", "left"]].set_visible(False)
    ax.set_xticks([])
    ax.tick_params(axis="y", length=0)
    fig.text(0.07, 0.575, "Saldo por atividade (aberturas menos baixas): as 6 maiores e as 3 menores",
             fontsize=15, color=GRAFITE)
    fig.text(0.07, 0.06, "Luan Carvalho · github.com/CarvalhoO3/empresas-abertas-campinas",
             fontsize=17, color=TINTA, fontweight="bold")
    fig.text(0.07, 0.035, "Dados abertos do CNPJ (Receita Federal), só números agregados.", fontsize=13, color=GRAFITE)
    fig.savefig(PASTA / "linkedin-imagem.png", dpi=100, facecolor=PAPEL)
    print("linkedin-imagem.png gerada")


if __name__ == "__main__":
    main()
