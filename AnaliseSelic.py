import pandas as pd
import requests
from datetime import datetime, timedelta


data_final = datetime.today()
# Volta 90 dias e recua até o dia 1º, para o primeiro mês não vir cortado
data_inicial = (data_final - timedelta(days=90)).replace(day=1)


# Série 11 do BCB: taxa Selic em % ao DIA
url = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.11/dados"
params = {
    'formato': 'json',
    'dataInicial': data_inicial.strftime("%d/%m/%Y"),
    'dataFinal': data_final.strftime("%d/%m/%Y"),
}

resp = requests.get(url, params=params, timeout=10)
resp.raise_for_status()

df = pd.DataFrame(resp.json())

df['data_dt'] = pd.to_datetime(df['data'], format='%d/%m/%Y')
df['selic_dia'] = pd.to_numeric(df['valor'], errors='coerce')

df = (
    df.dropna(subset=['data_dt', 'selic_dia'])
    .sort_values('data_dt')
    .reset_index(drop=True)
)

df['ano_mes'] = df['data_dt'].dt.to_period('M').astype(str)

# Converte % ao dia em % ao ano (convenção de 252 dias úteis)
df['selic_anual'] = (((1 + df['selic_dia'] / 100) ** 252 - 1) * 100).round(2)


def acumular(taxas):
    """Juros compostos: multiplica os fatores diários e devolve o total em %."""
    return ((1 + taxas / 100).prod() - 1) * 100


print('Primeiras linhas')
print(df[['data_dt', 'selic_dia', 'selic_anual', 'ano_mes']].head())

print('\nResumo por mês')
resumo_mensal = (
    df.groupby('ano_mes', as_index=False)
    .agg(
        qtd_dias=('selic_dia', 'count'),
        media_anual=('selic_anual', 'mean'),
        max_anual=('selic_anual', 'max'),
        min_anual=('selic_anual', 'min'),
        acumulado_mes=('selic_dia', acumular),
    )
    .round({'media_anual': 2, 'acumulado_mes': 4})
)

# O mês atual ainda não terminou: o acumulado dele é parcial
resumo_mensal['mes_atual'] = resumo_mensal['ano_mes'] == data_final.strftime('%Y-%m')

print(resumo_mensal.to_string(index=False))

df_final = df[['data_dt', 'ano_mes', 'selic_dia', 'selic_anual']]
df_final.to_csv('selic_tratada.csv', index=False, encoding='utf-8-sig')