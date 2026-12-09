import pandas as pd 
import requests 
from datetime import datetime, timedelta


data_final = datetime.today() 
data_inicial = data_final - timedelta(days=90)


url = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.11/dados"
params = {
    'formato': 'json',
    'dataInicial': data_inicial.strftime("%d/%m/%Y"),
    'dataFinal': data_final.strftime("%d/%m/%Y"),
}

resp = requests.get(url, params=params, timeout = 10)
resp.raise_for_status()

df = pd.DataFrame(resp.json())

df['data_dt'] = pd.to_datetime(df['data'], format ='%d/%m/%Y')
df['taxa_selic'] = pd.to_numeric(df['valor'], errors = 'coerce')

df = (
    df.dropna(subset = ['data_dt', 'taxa_selic'])
    .sort_values('data_dt')
    .reset_index(drop = True)
)

df['ano_mes'] = df['data_dt'].dt.to_period('M').astype(str)

print(f'Primeiras linhas')
print(df[['data_dt', 'taxa_selic', 'ano_mes']].head())

print('\nResumo por mês')
resumo_mensal = (
    df.groupby('ano_mes', as_index = False)
    .agg(
    qtd_dias = ('taxa_selic', 'count'),
    media_selic = ('taxa_selic', 'mean'),
    max_selic = ('taxa_selic', 'max'),
    min_selic = ('taxa_selic', 'min')
    )
    .round(4)
)

print(resumo_mensal)


df_final = df[['data_dt', 'ano_mes', 'taxa_selic']]
df_final.to_csv('selic_tratada.cv', index=False, encoding='utf-8-sig')

