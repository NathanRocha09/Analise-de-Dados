"""Quanto a Selic rendeu acima da inflação desde 2017?

Compara a Selic (série 11 do BCB, % ao dia) com o IPCA (série 433, % ao mês).
Gera: juro_real_mensal.csv, juro_real_anual.csv e dois gráficos em PNG.
"""
from datetime import datetime

import matplotlib.pyplot as plt
import pandas as pd
import requests

ANO_INICIAL = 2017
VALOR_INICIAL = 1000
SERIE_SELIC = 11
SERIE_IPCA = 433

AZUL, LARANJA = '#257de0', '#f47230'
TEXTO, TEXTO_2, GRADE, EIXO = '#191919', '#666666', '#e7e7e7', '#c2c2c2'


# ---------- 1. Extrair ----------

def buscar_serie(codigo, ano_inicial):
    """Baixa uma série do BCB em blocos de 5 anos (a API limita a 10 por consulta)."""
    url = f'https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados'
    hoje = datetime.today()
    blocos = []

    for ano in range(ano_inicial, hoje.year + 1, 5):
        fim = min(datetime(ano + 4, 12, 31), hoje)
        params = {
            'formato': 'json',
            'dataInicial': f'01/01/{ano}',
            'dataFinal': fim.strftime('%d/%m/%Y'),
        }
        resp = requests.get(url, params=params, timeout=30)
        if resp.status_code == 404:  # sem dados nesse bloco (ex.: começo do ano)
            continue
        resp.raise_for_status()
        blocos.append(pd.DataFrame(resp.json()))

    if not blocos:
        raise RuntimeError(f'A API não devolveu dados para a série {codigo}')

    df = pd.concat(blocos, ignore_index=True)
    df['data'] = pd.to_datetime(df['data'], format='%d/%m/%Y')
    df['valor'] = pd.to_numeric(df['valor'], errors='coerce')
    return df.dropna().sort_values('data').reset_index(drop=True)


# ---------- 2. Transformar ----------

def acumular(taxas):
    """Juros compostos: multiplica os fatores (1 + taxa) e devolve o total em %."""
    return ((1 + taxas / 100).prod() - 1) * 100


def calcular_juro_real(selic, ipca):
    """Desconta a inflação dividindo os fatores (subtrair daria só uma aproximação)."""
    return ((1 + selic / 100) / (1 + ipca / 100) - 1) * 100


def montar_mensal(selic_diaria, ipca):
    """Deixa as duas séries por mês e junta numa tabela só."""
    selic_mes = (
        selic_diaria.assign(mes=selic_diaria['data'].dt.to_period('M'))
        .groupby('mes', as_index=False)
        .agg(selic=('valor', acumular))
    )
    ipca_mes = (
        ipca.assign(mes=ipca['data'].dt.to_period('M'))[['mes', 'valor']]
        .rename(columns={'valor': 'ipca'})
    )
    # inner: fica só com os meses que existem nas duas (o IPCA sai no mês seguinte)
    # validate: dá erro se algum mês aparecer repetido
    mensal = selic_mes.merge(ipca_mes, on='mes', how='inner', validate='one_to_one')

    mensal['juro_real'] = calcular_juro_real(mensal['selic'], mensal['ipca'])
    mensal['valor_selic'] = VALOR_INICIAL * (1 + mensal['selic'] / 100).cumprod()
    mensal['valor_ipca'] = VALOR_INICIAL * (1 + mensal['ipca'] / 100).cumprod()
    return mensal


def montar_anual(mensal):
    anual = (
        mensal.assign(ano=mensal['mes'].dt.year)
        .groupby('ano', as_index=False)
        .agg(meses=('mes', 'count'), selic=('selic', acumular), ipca=('ipca', acumular))
    )
    anual['juro_real'] = calcular_juro_real(anual['selic'], anual['ipca'])
    return anual


# ---------- 3. Apresentar ----------

def reais(valor):
    return f'R$ {valor:,.0f}'.replace(',', '.')


def pct(valor):
    return f'{valor:.1f}%'.replace('.', ',')


def estilizar(ax, titulo):
    ax.set_title(titulo, loc='left', color=TEXTO, fontsize=13, pad=14)
    ax.spines[['top', 'right', 'left']].set_visible(False)
    ax.spines['bottom'].set_color(EIXO)
    ax.grid(axis='y', color=GRADE, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=TEXTO_2, length=0)


def grafico_evolucao(mensal, arquivo):
    fig, ax = plt.subplots(figsize=(10, 5.5))
    # Ponto de partida: o valor inicial, antes do primeiro mês render
    datas = [mensal['mes'].iloc[0].start_time, *mensal['mes'].dt.end_time]
    for coluna, nome, cor in [('valor_selic', 'Selic', AZUL), ('valor_ipca', 'IPCA', LARANJA)]:
        valores = [VALOR_INICIAL, *mensal[coluna]]
        ax.plot(datas, valores, color=cor, linewidth=2, label=nome)
        ax.annotate(f'{nome}: {reais(valores[-1])}', (datas[-1], valores[-1]),
                    xytext=(8, 0), textcoords='offset points', va='center', color=TEXTO)
    estilizar(ax, f'{reais(VALOR_INICIAL)} rendendo a Selic x corrigidos só pela inflação')
    ax.yaxis.set_major_formatter(lambda v, _: reais(v))
    ax.legend(frameon=False, loc='upper left', labelcolor=TEXTO_2)
    fig.savefig(arquivo, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def grafico_anual(anual, arquivo):
    fig, ax = plt.subplots(figsize=(10, 5.5))
    rotulos = [str(a) if m == 12 else f'{a}\n({m} meses)'
               for a, m in zip(anual['ano'], anual['meses'])]
    cores = [AZUL if v >= 0 else LARANJA for v in anual['juro_real']]
    barras = ax.bar(rotulos, anual['juro_real'], color=cores, width=0.6)
    ax.bar_label(barras, labels=[pct(v) for v in anual['juro_real']], padding=4, color=TEXTO)
    ax.axhline(0, color=EIXO, linewidth=1)
    estilizar(ax, 'Juro real por ano: quanto a Selic rendeu acima do IPCA')
    ax.yaxis.get_major_locator().set_params(integer=True)  # marcas sem casas decimais
    ax.yaxis.set_major_formatter(lambda v, _: f'{v:.0f}%')
    ax.margins(y=0.12)
    fig.savefig(arquivo, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def imprimir_conclusoes(mensal, anual):
    total_selic = acumular(mensal['selic'])
    total_ipca = acumular(mensal['ipca'])
    total_real = calcular_juro_real(total_selic, total_ipca)
    completos = anual[anual['meses'] == 12]  # só compara anos inteiros
    melhor = completos.loc[completos['juro_real'].idxmax()]
    pior = completos.loc[completos['juro_real'].idxmin()]
    negativos = completos.loc[completos['juro_real'] < 0, 'ano'].astype(str).tolist()

    print(f"\nPeríodo: {mensal['mes'].iloc[0]} a {mensal['mes'].iloc[-1]}")
    print(f'Selic acumulada: {pct(total_selic)} | IPCA acumulado: {pct(total_ipca)}')
    print(f'Ganho real, já descontada a inflação: {pct(total_real)}')
    print(f"{reais(VALOR_INICIAL)} viraram {reais(mensal['valor_selic'].iloc[-1])}; "
          f"só para repor a inflação seriam {reais(mensal['valor_ipca'].iloc[-1])}")
    print(f"Melhor ano: {melhor['ano']:.0f} ({pct(melhor['juro_real'])}) | "
          f"Pior ano: {pior['ano']:.0f} ({pct(pior['juro_real'])})")
    print(f"Anos com juro real negativo: {', '.join(negativos) or 'nenhum'}")


def main():
    selic = buscar_serie(SERIE_SELIC, ANO_INICIAL)
    ipca = buscar_serie(SERIE_IPCA, ANO_INICIAL)

    mensal = montar_mensal(selic, ipca)
    anual = montar_anual(mensal)

    print('Resumo por ano (%)')
    print(anual.round(2).to_string(index=False))
    imprimir_conclusoes(mensal, anual)

    mensal.to_csv('juro_real_mensal.csv', index=False, encoding='utf-8-sig')
    anual.to_csv('juro_real_anual.csv', index=False, encoding='utf-8-sig')
    grafico_evolucao(mensal, 'grafico_evolucao.png')
    grafico_anual(anual, 'grafico_juro_real.png')
    print('\nArquivos salvos: 2 CSVs e 2 gráficos PNG.')


if __name__ == '__main__':
    main()
