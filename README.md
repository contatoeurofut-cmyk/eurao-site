# eurao-site

O site do Eurão (eurao.com.br) e os robôs que mantêm os dados atualizados.

## Site

- `site/`: o site inteiro, publicado automaticamente pelo Cloudflare a cada mudança nesta pasta.
  - `index.html`: página inicial.
  - `euraodor/`: Eurão d'Or (os votos de cada mês ficam no bloco `DATA` dentro da página).
  - `previsao/`: Previsão PL, Pedro contra a Comunidade.
  - `agenda/`: Agenda do Comentários do Eurão; `agenda/conferir/` lista linhas da planilha que o robô não entendeu.
  - `404.html`: página de endereço inválido.
  - `img/`: logo, ícones, fundo de estrelas e imagens de compartilhamento (`og-*.jpg`).
- `wrangler.jsonc`: configuração do Cloudflare (publica a pasta `site`, usa `404.html` para endereços inválidos).
- O Cloudflare só publica de novo quando algo dentro de `site/` muda; as gravações de dados dos robôs não geram publicação.

## Robôs (GitHub Actions)

- `atualizar-tabela-pl.yml` + `scripts/atualizar_tabela_pl.py`: a cada hora, busca a tabela da Premier League na football-data.org (secret `FOOTBALL_DATA_API_KEY`) e grava `data/pl-tabela.json`, que a Previsão PL lê.
- `atualizar-agenda.yml` + `scripts/atualizar_agenda.py`: a cada 15 minutos, lê a planilha "Eurão Agenda" (CSV publicado), encontra cada jogo na football-data.org e grava `data/agenda.json`, que a Agenda e a página inicial leem.

As páginas leem os arquivos de `data/` direto do GitHub, então os números mudam sem precisar publicar o site de novo.
