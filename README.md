# eurao-site

O site do Eurão (eurao.com.br) e os robôs que mantêm os dados atualizados.

## Site

- `site/`: o site inteiro, publicado automaticamente pelo Cloudflare a cada mudança nesta pasta.
  - `index.html`: página inicial.
  - `euraodor/`: Eurão d'Or (os votos de cada mês ficam no bloco `DATA` dentro da página).
  - `previsao/`: Previsão PL, Pedro contra a Comunidade.
  - `agenda/`: Agenda do Comentários do Eurão; `agenda/conferir/` lista linhas da planilha que o robô não entendeu.
  - `eurarquia/`: Eurarquia, o top 10 de gols + assistências da temporada (ainda fora da página inicial; marcada como noindex até o lançamento). Rostos opcionais em `eurarquia/rostos/<id>.png` (800×800, fundo transparente; `id` da football-data.org).
  - `404.html`: página de endereço inválido.
  - `img/`: logo, ícones, fundo de estrelas e imagens de compartilhamento (`og-*.jpg`).
- `wrangler.jsonc`: configuração do Cloudflare (publica a pasta `site`, usa `404.html` para endereços inválidos).
- O Cloudflare só publica de novo quando algo dentro de `site/` muda; as gravações de dados dos robôs não geram publicação.

## Robôs (GitHub Actions)

- `atualizar-tabela-pl.yml` + `scripts/atualizar_tabela_pl.py`: a cada hora, busca a tabela da Premier League na football-data.org (secret `FOOTBALL_DATA_API_KEY`) e grava `data/pl-tabela.json`, que a Previsão PL lê.
- `atualizar-eurarquia.yml` + `scripts/atualizar_eurarquia.py`: todo dia às 00:05 de Brasília, busca gols e assistências das 7 ligas e da Champions na football-data.org (mesmo secret), soma as competições extras de `data/eurarquia-extras.json` (atualizado uma vez por mês) e grava `data/eurarquia.json`, com os números do dia anterior para a animação. A lista de jogadores fica em `data/eurarquia-jogadores.json`.
- `atualizar-agenda.yml` + `scripts/atualizar_agenda.py`: a cada 15 minutos, lê a planilha "Eurão Agenda" (CSV publicado), encontra cada jogo na football-data.org e grava `data/agenda.json`, que a Agenda e a página inicial leem.

As páginas leem os arquivos de `data/` direto do GitHub, então os números mudam sem precisar publicar o site de novo.
