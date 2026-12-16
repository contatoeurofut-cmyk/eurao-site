# eurao-site

Eurão's website: Eurarquia (live G/A ranking) and, later, Eurão d'Or.

- `scripts/besoccer_test.py`: one-off test of reading BeSoccer from GitHub's servers.
- `.github/workflows/besoccer-test.yml`: runs that test from the Actions tab ("Run workflow").
- `scripts/atualizar_tabela_pl.py` + `.github/workflows/atualizar-tabela-pl.yml`: every hour, fetches the Premier League table from football-data.org (secret `FOOTBALL_DATA_API_KEY`) and saves `data/pl-tabela.json` when it changes. The Previsão PL page (eurao.com.br/previsao) reads that file.
