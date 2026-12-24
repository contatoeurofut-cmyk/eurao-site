# eurao-site

Eurão's website: Eurarquia (live G/A ranking) and, later, Eurão d'Or.

- `scripts/besoccer_test.py`: one-off test of reading BeSoccer from GitHub's servers.
- `.github/workflows/besoccer-test.yml`: runs that test from the Actions tab ("Run workflow").
- `scripts/atualizar_tabela_pl.py` + `.github/workflows/atualizar-tabela-pl.yml`: every hour, fetches the Premier League table from football-data.org (secret `FOOTBALL_DATA_API_KEY`) and saves `data/pl-tabela.json` when it changes. The Previsão PL page (eurao.com.br/previsao) reads that file.
- `scripts/atualizar_agenda.py` + `.github/workflows/atualizar-agenda.yml`: every 15 minutes, reads the "Eurão Agenda" Google Sheet (published CSV), finds each linked match in football-data.org and saves `data/agenda.json`. The Agenda page (eurao.com.br/agenda) reads that file; rows the job can't match are listed at eurao.com.br/agenda/conferir.
- `site/`: the whole website as it goes to Cloudflare (home page, euraodor, previsao, agenda). Zip the contents of this folder to publish.
