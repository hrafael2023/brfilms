# brfilms

Catálogo da coleção de filmes brasileiros guardada em 3 HDs externos: busca
(título, diretor e ano), filtros de **ano** (ou década), **direção** e
**metragem**, e o pôster de cada filme.

## Como funciona

- **Fonte dos dados:** a planilha (aba `Full List`: ANO, TITLE, DURATION,
  RESOLUTION, DIRECTOR 1…8), que precisa continuar com acesso
  "Qualquer pessoa com o link: Leitor".
- **Páginas:** Números (`/numeros/`) tem gráficos do acervo (por ano, por década e metragem, acumulado, diretores com mais filmes, origem dos pôsteres); a home (`/`) tem a busca, números e os 12 últimos adicionados; o
  catálogo (`/catalogo/`) tem filtros, busca (Diretores acima dos Filmes) e páginas de
  150 filmes. As duas usam o mesmo `index.html`: `catalogo/index.html` e `numeros/index.html` são gerados por
  `scripts/paginas.py` (rode depois de mudar o `index.html`; o `atualizar.py` também roda).
- **Site:** HTML/CSS/JS puro (`index.html`, `assets/`), sem build. Busca e
  filtros rodam no navegador; tudo fica no endereço
  (ex.: `?diretor=Humberto Mauro&metragem=curta`, e `#id` abre a ficha).
- **Metragem** (regra da Ancine): curta até 15 min, média de 15 a 70 min,
  longa acima de 70 min.

## Pôsteres

`scripts/atualizar.py` procura cada filme novo no IMDb (sugestões de título,
sem chave) e, se não achar, na Wikipédia (pt, depois en). Só aceita resultado
com título parecido e ano a no máximo 2 de distância. Guarda em
`data/posteres.json`; os não encontrados ficam em `data/posteres-falhas.json` e
são tentados de novo depois de 30 dias.

**Trocar à mão:** na ficha do filme, *Trocar pôster*. O editor busca no IMDb e
na Wikipédia (dá para mudar o termo), tem atalhos para o Google Imagens e o
IMDb, e aceita colar o endereço de uma imagem. Também dá para *Deixar sem
pôster* (quando o automático está errado) ou *Voltar ao automático*. O filtro
**Sem pôster** mostra o que falta.

O navegador grava a escolha em `data/posteres-manuais.json` pela API do GitHub,
com um token do administrador (guardado só no aparelho). Crie em
GitHub → Settings → Fine-grained tokens, só para o repositório `brfilms`, com
**Contents: Read and write** e **Actions: Read and write**. A Action
*Pôsteres manuais* baixa a imagem para `posteres/manual/<id>.webp`.

## Atualizar

O ícone de atualizar no topo do site roda a Action *Atualizar catálogo* (lê a
planilha, procura pôsteres novos e faz commit). Localmente:

```bash
python3 scripts/atualizar.py          # planilha + pôsteres novos
python3 -m http.server 8000           # abre http://localhost:8000
```
