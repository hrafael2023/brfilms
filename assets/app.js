/* brfilms — catálogo: busca, filtros (ano, direção, metragem), ficha e troca de pôster. */
(() => {
  "use strict";
  window.brfilmsApp = true;   // comum.js: aqui há o Atualizar e o filtro Sem pôster
  // elemento que a página não tem (ex.: filtros, na página de uma coleção) vira um <div> solto: o código segue sem erro
  const $ = (s) => document.querySelector(s) || document.createElement("div");
  const REPO = "hrafael2023/brfilms";
  const ARQ_MANUAIS = "data/posteres-manuais.json";
  const CHAVE_TOKEN = "brfilms-gh-token";
  const CHAVE_TMDB = "brfilms-tmdb";
  const POR_PAGINA = 150;
  const CATALOGO = document.documentElement.classList.contains("pg-catalogo");
  const NUMEROS = document.documentElement.classList.contains("pg-numeros");
  const COLECAO = document.documentElement.classList.contains("pg-colecoes");   // página de uma coleção: só a ficha

  const norm = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const fmt = (n) => n.toLocaleString("pt-BR");

  // Metragem pela regra da Ancine: curta até 15 min, média até 70, longa acima disso.
  const metragem = (m) => (m == null ? "" : m <= 15 ? "curta" : m <= 70 ? "media" : "longa");
  const NOME_METRAGEM = { curta: "Curta", media: "Média", longa: "Longa" };
  const duracaoTexto = (m) => {
    if (m == null) return "";
    const t = Math.round(m);
    return t >= 60 ? `${Math.floor(t / 60)}h${String(t % 60).padStart(2, "0")}` : `${t} min`;
  };

  let filmes = [], porId = new Map(), auto = {}, manuais = {}, extras = {}, dadosPlex = {}, ultima = {}, plex = null;
  // ficha: dados do TMDB (dados.json) completados pelos do Plex (dados-plex.json, botão Atualizar pelo Plex)
  const fichaDe = (id) => { const x = { ...(extras[id] || {}) }; for (const [k, v] of Object.entries(dadosPlex[id] || {})) if (k !== "em" && v && (!x[k] || !x[k].length)) x[k] = v; return x; };

  let lista = [];

  // ---------- pôster de cada filme ----------
  function poster(f) {
    const m = manuais[f.id];
    if (m) return m.nenhum ? null : { src: m.arquivo || m.url, fonte: m.url, manual: true };
    const a = auto[f.id];
    if (!a) return null;
    if (a.fonte === "tmdb") return { src: a.u, fonte: `https://www.themoviedb.org/movie/${a.tmdb}`, nome: "TMDB" };
    if (a.fonte === "letterboxd") return { src: a.u, fonte: `https://letterboxd.com/film/${a.letterboxd}/`, nome: "Letterboxd" };
    if (a.fonte === "makingoff") return { src: a.u, fonte: a.pag, nome: "Making Off" };
    if (a.fonte === "embauba") return { src: a.u, fonte: a.pag, nome: "Embaúba Play" };
    if (a.fonte === "vertentes") return { src: a.u, fonte: a.pag, nome: "Vertentes do Cinema" };
    if (a.fonte === "ingresso") return { src: a.u, fonte: `https://www.ingresso.com/filme/${a.ingresso}`, nome: "ingresso.com" };
    if (a.fonte === "plex") return { src: a.u, fonte: a.tmdb ? `https://www.themoviedb.org/movie/${a.tmdb}` : a.imdb ? `https://www.imdb.com/title/${a.imdb}/` : a.de, nome: "Plex" };
    return { src: a.u, nome: a.imdb ? "IMDb" : "Wikipédia", fonte: a.imdb ? `https://www.imdb.com/title/${a.imdb}/` : a.wiki ? `https://${a.wiki.split(":")[0]}.wikipedia.org/wiki/${encodeURIComponent(a.wiki.slice(3).replace(/ /g, "_"))}` : a.u };
  }
  function htmlPoster(f, carregar = "lazy") {
    const p = poster(f);
    if (p) return `<div class="poster" data-t="${esc(f.t)}" data-a="${f.a || ""}"><img src="${esc(p.src)}" alt="" loading="${carregar}" decoding="async"></div>`;
    return `<div class="poster falta"><b>${esc(f.t)}</b><span>${f.a || ""}</span></div>`;
  }

  // imagem que não abre vira o cartão sem pôster
  document.addEventListener("error", (e) => {
    const img = e.target;
    if (img.tagName !== "IMG" || !img.parentNode?.classList?.contains("poster")) return;
    const p = img.parentNode;
    p.classList.add("falta");
    p.innerHTML = `<b>${esc(p.dataset.t)}</b><span>${esc(p.dataset.a)}</span>`;
  }, true);

  // ---------- carregar ----------
  async function carregar() {
    const json = (u, padrao) => fetch(u, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : padrao)).catch(() => padrao);
    // dados do TMDB (sinopse, elenco…) só são usados na ficha: carregam sem atrasar a grade
    if (brfilms.temPlex()) json("data/plex.json", null).then((d) => { plex = d; if ($("#ficha").open && atual) abrirFicha(atual); });
    const dadosProntos = Promise.all([json("data/dados.json", {}), json("data/dados-plex.json", {})]).then(([d, dp]) => { extras = d; dadosPlex = dp; if ($("#ficha").open && atual) abrirFicha(atual); });
    [filmes, auto, manuais, ultima] = await Promise.all([json("data/filmes.json", []), json("data/posteres.json", {}), json(ARQ_MANUAIS, {}), json("data/atualizacao.json", {})]);
    for (const f of filmes) {
      f.k = metragem(f.m);
      f.n = norm(`${f.t} ${f.d.join(" ")} ${f.a || ""}`);
      porId.set(f.id, f);
    }
    novosIds = new Set(ultima.novos || []);
    // busca ampla: sinopse, elenco e título original entram quando os dados chegam
    dadosProntos.then(() => {
      for (const f of filmes) {
        const x = fichaDe(f.id) || {};
        f.x = " " + norm(`${x.to || ""} ${x.sin || ""} ${(x.elenco || []).map((e) => (Array.isArray(e) ? e[0] : e)).join(" ")}`);
      }
      if (CATALOGO && estado.q) aplicar(true);
    });
    if (COLECAO) return abrirDoHash();   // a página já vem pronta (scripts/colecoes.py)
    { const pg = CATALOGO ? "catalogo" : NUMEROS ? "numeros" : "home";
      document.querySelectorAll(`.menu [data-pg="${pg}"], .menu-movel [data-pg="${pg}"]`).forEach((a) => a.setAttribute("aria-current", "page")); }
    document.title = CATALOGO ? "Catálogo · brfilms" : NUMEROS ? "Números · brfilms" : "brfilms · Filmografia Brasileira";
    if (CATALOGO) {
      montarFiltros();
      criarCombos();
      lerEndereco();
      aplicar(true);
    } else if (NUMEROS) montarNumeros();
    else montarHome();
    abrirDoHash();
  }

  function montarFiltros() {
    const anos = [...new Set(filmes.map((f) => f.a).filter(Boolean))].sort((a, b) => a - b);
    const conta = new Set(); for (const f of filmes) for (const d of f.d) conta.add(d);
    poeOpcoes(() => true);
    const comPoster = filmes.filter((f) => poster(f)).length;
    const ini = anos[0], fim = anos[anos.length - 1];
    $("#rotulo").textContent = `Catálogo · ${ini}–${fim}`;
    $("#sub").textContent = `Filmes brasileiros de ${fmt(conta.size)} diretores. ${fmt(comPoster)} com pôster.`;
  }

  // ---------- filtros contextuais (como no brstamps) ----------
  // Cada filtro só oferece o que existe com os OUTROS filtros aplicados, com a contagem certa.
  // A opção escolhida fica sempre na lista (mesmo com 0), para dar para trocar ou limpar.
  function poeOpcoes(passa) {
    const contaAno = new Map(), contaDir = new Map(), contaGen = new Map(), contaMet = new Map();
    for (const f of filmes) {
      if (f.a && passa(f, "ano")) contaAno.set(f.a, (contaAno.get(f.a) || 0) + 1);
      if (passa(f, "diretor")) for (const d of f.d) contaDir.set(d, (contaDir.get(d) || 0) + 1);
      if (passa(f, "genero")) for (const g of f.g || []) contaGen.set(g, (contaGen.get(g) || 0) + 1);
      if (f.k && passa(f, "metragem")) contaMet.set(f.k, (contaMet.get(f.k) || 0) + 1);
    }
    // Ano: agrupado por década, com "Anos 19x0 — todos"
    const selAno = $("#f-ano"), atualAno = estado.ano;
    const decadas = new Map();
    for (const a of [...contaAno.keys()].sort((x, y) => x - y)) { const d = Math.floor(a / 10) * 10; if (!decadas.has(d)) decadas.set(d, []); decadas.get(d).push(a); }
    if (/^\d{4}s$/.test(atualAno) && !decadas.has(+atualAno.slice(0, 4))) decadas.set(+atualAno.slice(0, 4), []);
    if (/^\d{4}$/.test(atualAno) && !contaAno.has(+atualAno)) {
      const d = Math.floor(atualAno / 10) * 10; if (!decadas.has(d)) decadas.set(d, []); decadas.get(d).push(+atualAno);
    }
    let h = `<option value="">Todos</option>`;
    for (const [d, lst] of [...decadas].sort((x, y) => x[0] - y[0])) {
      const n = lst.reduce((t, a) => t + (contaAno.get(a) || 0), 0);
      h += `<optgroup label="Anos ${d}"><option value="${d}s">Anos ${d} — todos (${fmt(n)})</option>${lst.sort((x, y) => x - y).map((a) => `<option value="${a}">${a} (${fmt(contaAno.get(a) || 0)})</option>`).join("")}</optgroup>`;
    }
    trocaOpcoes(selAno, h, atualAno);
    const lista_ = (mapa, atual) => {
      if (atual && !mapa.has(atual)) mapa.set(atual, 0);
      return [...mapa].sort((x, y) => x[0].localeCompare(y[0], "pt")).map(([v, n]) => `<option value="${esc(v)}">${esc(v)} (${fmt(n)})</option>`).join("");
    };
    trocaOpcoes($("#f-diretor"), `<option value="">Todos</option>` + lista_(contaDir, estado.diretor), estado.diretor);
    trocaOpcoes($("#f-genero"), `<option value="">Todos</option>` + lista_(contaGen, estado.genero), estado.genero);
    const mets = ["curta", "media", "longa"].filter((k) => contaMet.has(k) || k === estado.metragem);
    trocaOpcoes($("#f-metragem"), `<option value="">Todas</option>` + mets.map((k) => `<option value="${k}">${NOME_METRAGEM[k]} (${fmt(contaMet.get(k) || 0)})</option>`).join(""), estado.metragem);
  }
  function trocaOpcoes(sel, html, valor) {
    if (sel.dataset.html === html) return;
    sel.dataset.html = html;
    sel.innerHTML = html;
    sel.value = valor;
    sel.dispatchEvent(new Event("opcoes"));   // a caixa de opções (computador) se atualiza
  }

  // ---------- caixas de opções (como no brstamps) ----------
  // Celular: <select> nativo. Computador: caixa com rolagem interna e campo para filtrar
  // listas longas. O <select> continua por baixo (é ele que o resto do código lê).
  function criarCombos() {
    const desktop = matchMedia("(min-width: 901px) and (pointer: fine)").matches;
    const prop = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
    for (const sel of document.querySelectorAll(".filtros-campos select, .ordenar select")) {
      const embrulho = sel.closest(".campo-lista");
      const marcaValor = () => embrulho && embrulho.classList.toggle("tem-valor", !!sel.value);
      let mostra = marcaValor;
      Object.defineProperty(sel, "value", { get() { return prop.get.call(this); }, set(v) { prop.set.call(this, v); mostra(); } });
      sel.addEventListener("change", () => mostra());
      if (!desktop) { marcaValor(); continue; }
      const caixa = document.createElement("div");
      caixa.className = "combo";
      caixa.innerHTML = `<button type="button" class="combo-botao" aria-haspopup="listbox" aria-expanded="false" aria-label="${esc(sel.getAttribute("aria-label"))}"></button>
        <div class="combo-painel" hidden>
          <input type="search" class="combo-filtro" placeholder="Filtrar…" aria-label="Filtrar opções" autocomplete="off" hidden>
          <div class="combo-lista" role="listbox"></div>
        </div>`;
      sel.hidden = true;
      sel.after(caixa);
      const botao = caixa.querySelector(".combo-botao"), painel = caixa.querySelector(".combo-painel");
      const filtro = caixa.querySelector(".combo-filtro"), lista = caixa.querySelector(".combo-lista");
      let opcoes = [];
      const leOpcoes = () => { opcoes = [...sel.options].map((o) => ({ v: o.value, t: o.textContent, n: norm(o.textContent) })); };
      leOpcoes();
      sel.addEventListener("opcoes", () => { leOpcoes(); mostra(); if (!painel.hidden) desenhaLista(); });
      mostra = () => {
        marcaValor();
        const o = sel.options[sel.selectedIndex];
        botao.textContent = o ? o.textContent.replace(/ \(\d[\d.]*\)$/, "") : "";
      };
      const MAX = 300;
      function desenhaLista() {
        const q = norm(filtro.value);
        const achadas = opcoes.filter((o) => !q || !o.v || o.n.includes(q));
        lista.innerHTML = achadas.slice(0, MAX).map((o) => `<button type="button" role="option" class="combo-op" data-valor="${esc(o.v)}" aria-selected="${o.v === sel.value}">${esc(o.t)}</button>`).join("")
          + (achadas.length > MAX ? `<p class="combo-mais">e mais ${fmt(achadas.length - MAX)}… digite para filtrar</p>` : "");
      }
      const itens = () => [...lista.querySelectorAll(".combo-op")];
      function abre(sim) {
        painel.hidden = !sim; botao.setAttribute("aria-expanded", String(sim));
        if (!sim) return;
        document.querySelectorAll(".combo-painel").forEach((p) => { if (p !== painel) p.hidden = true; });
        painel.classList.remove("a-direita");
        if (painel.getBoundingClientRect().right > document.documentElement.clientWidth - 8) painel.classList.add("a-direita");
        filtro.value = ""; filtro.hidden = opcoes.length <= 15;
        desenhaLista();
        const marcado = lista.querySelector('[aria-selected="true"]');
        if (marcado) marcado.scrollIntoView({ block: "nearest" });
        (filtro.hidden ? (marcado || itens()[0]) : filtro).focus({ preventScroll: true });
      }
      botao.addEventListener("click", (e) => { e.preventDefault(); abre(painel.hidden); });
      filtro.addEventListener("input", desenhaLista);
      lista.addEventListener("click", (e) => {
        const b = e.target.closest(".combo-op"); if (!b) return;
        e.preventDefault();
        sel.value = b.dataset.valor;
        sel.dispatchEvent(new Event("change", { bubbles: true }));
        abre(false); botao.focus({ preventScroll: true });
      });
      painel.addEventListener("keydown", (e) => {
        const xs = itens(), i = xs.indexOf(document.activeElement);
        if (e.key === "Escape") { abre(false); botao.focus({ preventScroll: true }); }
        else if (e.key === "ArrowDown") { e.preventDefault(); (xs[Math.min(i + 1, xs.length - 1)] || xs[0])?.focus(); }
        else if (e.key === "ArrowUp") { e.preventDefault(); if (i <= 0 && !filtro.hidden) filtro.focus(); else xs[Math.max(i - 1, 0)]?.focus(); }
        else if (e.key === "Enter" && document.activeElement === filtro && xs[1]) { e.preventDefault(); xs[1].click(); }
      });
      document.addEventListener("click", (e) => { if (!caixa.contains(e.target)) abre(false); });
      mostra();
    }
  }

  // ---------- estado no endereço ----------
  const estado = { q: "", ano: "", diretor: "", genero: "", metragem: "", ordem: "recentes", sem: false, novos: false, pagina: 1 };
  let novosIds = new Set();
  function lerEndereco() {
    const p = new URLSearchParams(location.search);
    estado.q = p.get("q") || "";
    estado.ano = p.get("ano") || "";
    estado.diretor = p.get("diretor") || "";
    estado.metragem = p.get("metragem") || "";
    estado.genero = p.get("genero") || "";
    estado.ordem = p.get("ordem") || "recentes";
    estado.pagina = Math.max(1, parseInt(p.get("p"), 10) || 1);
    estado.sem = p.get("sem") === "1";
    estado.novos = p.get("novos") === "1";
    $("#q").value = estado.q; $("#f-ano").value = estado.ano; $("#f-diretor").value = estado.diretor;
    $("#f-metragem").value = estado.metragem; $("#f-genero").value = estado.genero; $("#ordem").value = estado.ordem; $("#f-sem").setAttribute("aria-checked", String(estado.sem));
  }
  function gravarEndereco() {
    const p = new URLSearchParams();
    if (estado.q) p.set("q", estado.q);
    if (estado.ano) p.set("ano", estado.ano);
    if (estado.diretor) p.set("diretor", estado.diretor);
    if (estado.genero) p.set("genero", estado.genero);
    if (estado.metragem) p.set("metragem", estado.metragem);
    if (estado.ordem !== "recentes") p.set("ordem", estado.ordem);
    if (estado.sem) p.set("sem", "1");
    if (estado.novos) p.set("novos", "1");
    if (estado.pagina > 1) p.set("p", estado.pagina);
    history.replaceState(null, "", location.pathname + (p.toString() ? "?" + p.toString() : "") + location.hash);
  }

  // ---------- filtrar e ordenar ----------
  function aplicar(manterPagina = false) {
    if (!manterPagina) estado.pagina = 1;
    const termos = norm(estado.q).split(" ").filter(Boolean);
    const dir = norm(estado.diretor);
    const dec = /^\d{4}s$/.test(estado.ano) ? +estado.ano.slice(0, 4) : null;
    const ano = !dec && estado.ano ? +estado.ano : null;
    // passa(f, menos): o filme passa em todos os filtros, menos o indicado (para os filtros contextuais)
    const passa = (f, menos) =>
      (menos === "ano" || ((!dec || (f.a >= dec && f.a < dec + 10)) && (!ano || f.a === ano))) &&
      (menos === "diretor" || !dir || f.d.some((d) => norm(d) === dir)) &&
      (menos === "metragem" || !estado.metragem || f.k === estado.metragem) &&
      (menos === "genero" || !estado.genero || (f.g || []).includes(estado.genero)) &&
      (!estado.sem || !poster(f)) &&
      (!estado.novos || novosIds.has(f.id)) &&
      termos.every((t) => f.n.includes(t) || (f.x && f.x.includes(" " + t)));
    lista = filmes.filter((f) => passa(f));
    poeOpcoes(passa);
    const titulo = (a, b) => norm(a.t).localeCompare(norm(b.t));
    const ord = {
      // últimos adicionados; no mesmo dia, o filme mais recente primeiro
      recentes: (a, b) => (b.e || "").localeCompare(a.e || "") || (b.a || 0) - (a.a || 0) || titulo(a, b),
      ano: (a, b) => (a.a || 9999) - (b.a || 9999) || titulo(a, b),
      "-ano": (a, b) => (b.a || 0) - (a.a || 0) || titulo(a, b),
      titulo,
      duracao: (a, b) => (a.m ?? 1e9) - (b.m ?? 1e9),
      "-duracao": (a, b) => (b.m ?? -1) - (a.m ?? -1),
    }[estado.ordem] || titulo;
    lista.sort(ord);
    // achados no título, direção ou ano vêm antes dos achados só na sinopse ou no elenco
    if (termos.length) {
      const direto = (f) => termos.every((t) => f.n.includes(t));
      lista = [...lista.filter(direto), ...lista.filter((f) => !direto(f))];
    }
    gravarEndereco();
    titular();
    diretoresDaBusca(termos);
    estado.pagina = Math.min(estado.pagina, Math.max(1, Math.ceil(lista.length / POR_PAGINA)));
    gravarEndereco();
    mostrarPagina();
  }

  function titular() {
    const filtrado = estado.q || estado.ano || estado.diretor || estado.genero || estado.metragem || estado.sem || estado.novos;
    $("#limpar").hidden = !filtrado;
    $("#titulo").classList.toggle("com-filtros", !!filtrado);
    $("#sub").hidden = !!filtrado;   // com filtro, só o título (que já diz o recorte)
    if (!filtrado) { $("#titulo").textContent = `Todos os ${fmt(filmes.length)} filmes`; return; }
    const n = lista.length;
    const partes = [];
    if (estado.metragem) partes.push(`${NOME_METRAGEM[estado.metragem].toLowerCase()}s-metragens`);
    let frase = n === 0 ? "Nenhum filme" : n === 1 ? "1 filme" : `${fmt(n)} filmes`;
    if (estado.metragem) frase = n === 0 ? `Nenhum ${partes[0].replace(/s-/, "-").replace(/s$/, "")}` : `${n === 1 ? "1" : fmt(n)} ${n === 1 ? partes[0].replace(/s-/, "-").replace(/s$/, "") : partes[0]}`;
    if (estado.diretor) frase += ` de ${estado.diretor}`;
    if (estado.ano) frase += /s$/.test(estado.ano) ? ` dos anos ${estado.ano.slice(0, 4)}` : ` de ${estado.ano}`;
    if (estado.genero) frase += ` · ${estado.genero}`;
    if (estado.sem) frase += " sem pôster";
    if (estado.novos) frase += " novos na última atualização";
    if (estado.q) frase += ` para “${estado.q}”`;
    $("#titulo").textContent = frase;
  }

  // ---------- busca: diretores encontrados, acima dos filmes (como no music-br) ----------
  const MOSTRA_DIRETORES = 15;
  let contaDiretores = null;
  function diretoresDaBusca(termos) {
    const caixa = $("#busca-diretores");
    const palavras = termos.filter((t) => !/^\d+$/.test(t)); // busca só por ano: só filmes
    if (!contaDiretores) {
      contaDiretores = new Map();
      for (const f of filmes) for (const d of f.d) contaDiretores.set(d, (contaDiretores.get(d) || 0) + 1);
    }
    const alvo = palavras.join(" ");
    const achados = !palavras.length ? [] : [...contaDiretores].filter(([d]) => d !== "Desconhecido").map(([nome, n]) => {
      const nn = norm(nome);
      if (!palavras.every((t) => nn.includes(t))) return null;
      const ps = nn.split(" ");
      const inicio = palavras.every((t) => ps.some((w) => w.startsWith(t)));
      // nome idêntico, começa com a busca, alguma palavra começa com a busca, contém no meio
      return { nome, n, peso: nn === alvo ? 0 : nn.startsWith(alvo) ? 1 : inicio ? 2 : 3 };
    }).filter(Boolean).sort((a, b) => a.peso - b.peso || b.n - a.n || a.nome.localeCompare(b.nome, "pt"));
    caixa.hidden = !achados.length;
    $("#titulo-filmes").hidden = !achados.length;
    if (!achados.length) { caixa.innerHTML = ""; return; }
    const cols = Math.min(3, achados.length);
    caixa.style.setProperty("--cols", cols);
    caixa.classList.remove("aberta");
    caixa.innerHTML = `<h2 class="secao-titulo">${fmt(achados.length)} ${achados.length === 1 ? "Diretor" : "Diretores"}</h2>
      <div class="diretores-cab" aria-hidden="true">${"<div><span>Diretor</span><span>Filmes</span></div>".repeat(cols)}</div>
      <div class="diretores">${achados.map((a, i) => `<button type="button" data-diretor="${esc(a.nome)}"${i >= MOSTRA_DIRETORES ? ' class="extra"' : ""}>${esc(a.nome)}<span title="${a.n} ${a.n === 1 ? "filme" : "filmes"}">${a.n}</span></button>`).join("")}</div>
      ${achados.length > MOSTRA_DIRETORES ? `<div class="ver-mais"><button type="button" class="passo" id="ver-diretores">Ver todos os ${fmt(achados.length)} diretores</button></div>` : ""}`;
  }
  $("#busca-diretores").addEventListener("click", (e) => {
    if (e.target.closest("#ver-diretores")) { $("#busca-diretores").classList.add("aberta"); e.target.closest(".ver-mais").remove(); return; }
    const b = e.target.closest("[data-diretor]");
    if (!b) return;
    // escolher um diretor troca a busca pelo filtro de direção
    estado.q = ""; $("#q").value = "";
    definirDiretor(b.dataset.diretor);
    $(".filtros").scrollIntoView({ behavior: "smooth", block: "start" });
  });

  const cartao = (f) => `
      <button type="button" class="filme" data-id="${esc(f.id)}">
        ${htmlPoster(f)}
        <span class="filme-t">${esc(f.t)}</span>
        <span class="filme-m">${[f.a, f.d.slice(0, 2).join(", ") + (f.d.length > 2 ? "…" : "")].filter(Boolean).map(esc).join(" · ")}</span>
      </button>`;

  // ---------- páginas de 150 filmes ----------
  function mostrarPagina() {
    const total = Math.ceil(lista.length / POR_PAGINA), pg = estado.pagina;
    const ini = (pg - 1) * POR_PAGINA;
    $("#grade").innerHTML = lista.slice(ini, ini + POR_PAGINA).map(cartao).join("");
    $("#titulo-filmes").textContent = `${fmt(lista.length)} ${lista.length === 1 ? "Filme" : "Filmes"}`;
    $("#vazio").hidden = lista.length > 0;
    const nav = $("#paginas");
    nav.hidden = total <= 1;
    if (total <= 1) { nav.innerHTML = ""; return; }
    // 1 … 4 5 [6] 7 8 … 35
    const nums = [...new Set([1, total, ...[-2, -1, 0, 1, 2].map((d) => pg + d)])].filter((n) => n >= 1 && n <= total).sort((a, b) => a - b);
    let h = `<button type="button" class="pg-seta" data-pg="${pg - 1}" ${pg === 1 ? "disabled" : ""} aria-label="Página anterior">←</button>`;
    nums.forEach((n, i) => {
      if (i && n - nums[i - 1] > 1) h += `<span class="pg-reticencias">…</span>`;
      h += `<button type="button" data-pg="${n}" ${n === pg ? 'aria-current="page"' : ""}>${n}</button>`;
    });
    h += `<button type="button" class="pg-seta" data-pg="${pg + 1}" ${pg === total ? "disabled" : ""} aria-label="Próxima página">→</button>`;
    h += `<span class="pg-info">${fmt(ini + 1)}–${fmt(Math.min(ini + POR_PAGINA, lista.length))} de ${fmt(lista.length)}</span>`;
    nav.innerHTML = h;
  }
  $("#paginas").addEventListener("click", (e) => {
    const b = e.target.closest("[data-pg]");
    if (!b || b.disabled) return;
    estado.pagina = +b.dataset.pg;
    gravarEndereco();
    mostrarPagina();
    ($("#busca-diretores").hidden ? $(".vista") : $("#busca-diretores")).scrollIntoView({ block: "start" });
  });

  // ---------- números ----------
  const dica = $("#dica");
  function mostraDica(e, html) {
    dica.innerHTML = html; dica.hidden = false;
    const w = dica.offsetWidth, x = Math.min(e.clientX + 14, innerWidth - w - 8);
    dica.style.left = x + "px"; dica.style.top = (e.clientY - dica.offsetHeight - 12) + "px";
  }
  const escondeDica = () => { dica.hidden = true; };
  const caixaGrafico = (titulo, nota, corpo, largo) => `<section class="grafico${largo ? " largo" : ""}"><h2>${titulo}</h2>${nota ? `<p class="nota">${nota}</p>` : ""}${corpo}</section>`;
  const plural = (n, um, varios) => `${fmt(n)} ${n === 1 ? um : varios}`;

  function montarNumeros() {
    const anos = filmes.map((f) => f.a).filter(Boolean);
    const a0 = Math.min(...anos), a1 = Math.max(...anos);
    const diretores = new Map();
    for (const f of filmes) for (const d of f.d) if (d !== "Desconhecido") diretores.set(d, (diretores.get(d) || 0) + 1);
    const horas = Math.round(filmes.reduce((s, f) => s + (f.m || 0), 0) / 60);
    const num = (n, rot, sub, href) => `<a class="num" href="${href}"><b>${n}</b><span>${rot}</span><small>${sub}</small><i class="seta" aria-hidden="true">→</i></a>`;
    $("#rotulo-num").textContent = `Números · ${a0}–${a1}`;
    $("#numeros-num").innerHTML =
      num(fmt(filmes.length), "Filmes", `${fmt(filmes.filter((f) => poster(f)).length)} com pôster`, "catalogo/") +
      num(fmt(diretores.size), "Diretores", `${plural(filmes.filter((f) => f.d.length > 1).length, "filme", "filmes")} com codireção`, "catalogo/") +
      num(fmt(horas), "Horas", `média de ${Math.round(filmes.reduce((s, f) => s + (f.m || 0), 0) / filmes.filter((f) => f.m).length)} min por filme`, "catalogo/?ordem=-duracao") +
      num(`${a1 - a0 + 1}`, "Anos de cinema", `${a0} a ${a1}`, "catalogo/?ordem=ano");

    // por ano
    const porAno = new Map(); for (const f of filmes) if (f.a) porAno.set(f.a, (porAno.get(f.a) || 0) + 1);
    const serie = []; for (let a = a0; a <= a1; a++) serie.push([a, porAno.get(a) || 0]);
    // década x metragem
    const decadas = new Map();
    for (const f of filmes) {
      if (!f.a) continue;
      const d = Math.floor(f.a / 10) * 10;
      if (!decadas.has(d)) decadas.set(d, { curta: 0, media: 0, longa: 0, total: 0 });
      const o = decadas.get(d); o.total++; if (f.k) o[f.k]++;
    }
    const top = [...diretores].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "pt")).slice(0, 25);
    // pôsteres
    const fontes = { tmdb: 0, imdb: 0, makingoff: 0, embauba: 0, vertentes: 0, ingresso: 0, letterboxd: 0, manual: 0, wiki: 0, plex: 0 };
    let sem = 0;
    for (const f of filmes) {
      const m = manuais[f.id];
      if (m && !m.nenhum) fontes.manual++;
      else if (!m && auto[f.id]) fontes[auto[f.id].fonte || (auto[f.id].wiki ? "wiki" : "imdb")]++;
      else sem++;
    }

    $("#graficos").innerHTML =
      caixaGrafico("Filmes por ano", `Ano de lançamento, de ${a0} a ${a1}. Clique numa coluna para ver os filmes do ano.`, graficoAnos(serie), true) +
      caixaGrafico("Filmes por década", "Por metragem: curta até 15 min, média até 70, longa acima disso.", graficoDecadas(decadas)) +
      caixaGrafico("Tabela por década", "", tabelaDecadas(decadas)) +
      caixaGrafico("Acumulado ano a ano", "Quantos filmes da coleção existiam até cada ano.", graficoAcumulado(serie), true) +
      caixaGrafico("Diretores com mais filmes", `Os 25 primeiros de ${fmt(diretores.size)}. Clique para ver os filmes.`, `<div class="ranking">${top.map(([d, n]) =>
        `<a href="catalogo/?diretor=${encodeURIComponent(d)}"><span class="rk-nome">${esc(d)}</span><span class="rk-barra" style="width:${(n / top[0][1]) * 100}%"></span><span class="rk-n">${n}</span></a>`).join("")}</div>`) +
      caixaGrafico("Pôsteres", "De onde vêm os pôsteres do catálogo.", graficoPosteres(fontes, sem));
    ligarDicas();
    document.querySelectorAll(".anos-rolagem").forEach((el) => { el.scrollLeft = el.scrollWidth; });
  }

  // colunas por ano (uma série: verde do site)
  function graficoAnos(serie) {
    const W = 1000, H = 260, pe = 34, ps = 22, pd = 8;
    const max = Math.max(...serie.map((s) => s[1]));
    const passo = Math.ceil(max / 4 / 10) * 10 || 1;
    const bw = (W - pe - pd) / serie.length;
    const y = (v) => H - ps - (v / (passo * 4)) * (H - ps - 10);
    // no celular o gráfico fica largo e rola de lado, começando nos anos recentes (como no brmusic)
    let h = `<div class="anos-rolagem"><div class="anos-in"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Filmes por ano">`;
    for (let i = 0; i <= 4; i++) h += `<line class="eixo" x1="${pe}" x2="${W - pd}" y1="${y(i * passo)}" y2="${y(i * passo)}"/><text x="${pe - 6}" y="${y(i * passo) + 4}" text-anchor="end">${i * passo}</text>`;
    serie.forEach(([a, n], i) => {
      const x = pe + i * bw;
      h += `<g data-dica="<b>${a}</b> · ${plural(n, "filme", "filmes")}" data-href="catalogo/?ano=${a}"><rect class="alvo" x="${x}" y="0" width="${bw}" height="${H - ps}"/>`;
      if (n) h += `<rect class="barra" x="${x + 0.5}" y="${y(n)}" width="${Math.max(bw - 1.5, 1)}" height="${H - ps - y(n)}" rx="1.5"/>`;
      h += "</g>";
      if (a % 10 === 0) h += `<text x="${x + bw / 2}" y="${H - 6}" text-anchor="middle">${a}</text>`;
    });
    return h + "</svg></div></div>";
  }

  // barras horizontais empilhadas por década
  function graficoDecadas(decadas) {
    const lista = [...decadas].sort((a, b) => a[0] - b[0]);
    const W = 520, lh = 26, H = lista.length * lh + 4, pe = 50, pd = 44;
    const max = Math.max(...lista.map(([, o]) => o.total));
    const esc_ = (v) => (v / max) * (W - pe - pd);
    let h = `<div class="legenda"><span><i class="m-curta"></i>Curta</span><span><i class="m-media"></i>Média</span><span><i class="m-longa"></i>Longa</span></div><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Filmes por década e metragem">`;
    lista.forEach(([d, o], i) => {
      const yy = i * lh + 4;
      h += `<text x="${pe - 8}" y="${yy + 13}" text-anchor="end">${d}s</text>`;
      let x = pe;
      for (const k of ["curta", "media", "longa"]) {
        if (!o[k]) continue;
        const w = esc_(o[k]);
        h += `<g data-dica="<b>Anos ${d}</b> · ${plural(o[k], NOME_METRAGEM[k].toLowerCase() + "-metragem", NOME_METRAGEM[k].toLowerCase() + "s-metragens")}" data-href="catalogo/?ano=${d}s&amp;metragem=${k}"><rect class="alvo" x="${x}" y="${yy - 2}" width="${w}" height="${lh - 4}"/><rect class="m-${k}" x="${x}" y="${yy}" width="${Math.max(w - 2, 1)}" height="${lh - 8}"/></g>`;
        x += w;
      }
      h += `<text x="${x + 6}" y="${yy + 13}" style="fill:var(--ink-2)">${fmt(o.total)}</text>`;
    });
    return h + "</svg>";
  }

  function tabelaDecadas(decadas) {
    const lista = [...decadas].sort((a, b) => b[0] - a[0]);
    const sem = filmes.filter((f) => !f.a).length;
    return `<table class="tabela"><thead><tr><th>Década</th><th>Curtas</th><th>Médias</th><th>Longas</th><th>Total</th></tr></thead><tbody>${lista.map(([d, o]) =>
      `<tr><td><a href="catalogo/?ano=${d}s">${d}s</a></td><td>${fmt(o.curta)}</td><td>${fmt(o.media)}</td><td>${fmt(o.longa)}</td><td><b>${fmt(o.total)}</b></td></tr>`).join("")}
      ${sem ? `<tr><td>sem ano</td><td></td><td></td><td></td><td>${fmt(sem)}</td></tr>` : ""}</tbody></table>`;
  }

  // linha acumulada com mira (crosshair)
  function graficoAcumulado(serie) {
    const W = 1000, H = 220, pe = 44, ps = 22, pd = 8;
    let soma = 0;
    const pts = serie.map(([a, n]) => [a, (soma += n)]);
    const max = soma, passo = Math.ceil(max / 4 / 100) * 100;
    const x = (i) => pe + (i / (pts.length - 1)) * (W - pe - pd);
    const y = (v) => H - ps - (v / (passo * 4)) * (H - ps - 10);
    let h = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Filmes acumulados ano a ano" class="acumulado">`;
    for (let i = 0; i <= 4; i++) h += `<line class="eixo" x1="${pe}" x2="${W - pd}" y1="${y(i * passo)}" y2="${y(i * passo)}"/><text x="${pe - 6}" y="${y(i * passo) + 4}" text-anchor="end">${fmt(i * passo)}</text>`;
    const caminho = pts.map(([, v], i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    h += `<path class="area" d="${caminho}L${x(pts.length - 1)},${y(0)}L${x(0)},${y(0)}Z"/><path class="linha" d="${caminho}"/>`;
    pts.forEach(([a], i) => { if (a % 10 === 0) h += `<text x="${x(i)}" y="${H - 6}" text-anchor="middle">${a}</text>`; });
    h += `<line class="mira" y1="10" y2="${H - ps}" visibility="hidden"/><circle class="ponto" r="5" visibility="hidden"/>`;
    h += `<rect class="alvo-linha" x="${pe}" y="0" width="${W - pe - pd}" height="${H - ps}" fill="transparent" data-pts='${JSON.stringify(pts)}' data-geo='${JSON.stringify({ W, H, pe, pd, ps, passo })}'/>`;
    return h + "</svg>";
  }

  function graficoPosteres(fontes, sem) {
    const total = filmes.length;
    const outras = fontes.embauba + fontes.vertentes + fontes.manual + fontes.wiki + fontes.plex;
    const partes = [["TMDB", fontes.tmdb, "#257de0"], ["IMDb", fontes.imdb, "#f47230"], ["Letterboxd", fontes.letterboxd, "#00b894"], ["Making Off", fontes.makingoff, "#f2a600"], ["ingresso.com", fontes.ingresso, "#ee7fac"], ["Outras fontes", outras, "#008a17", `Embaúba Play ${fmt(fontes.embauba)}, Vertentes do Cinema ${fmt(fontes.vertentes)}, à mão ${fmt(fontes.manual)}, Wikipédia ${fmt(fontes.wiki)}, Plex ${fmt(fontes.plex)}`]].filter((p) => p[1]);
    const com = partes.reduce((s, p) => s + p[1], 0);
    return `<p style="margin:0 0 6px;font-size:28px;font-weight:700;letter-spacing:-.03em">${Math.round((com / total) * 100)}% <span style="font-size:14px;font-weight:500;color:var(--muted);letter-spacing:0">com pôster</span></p>
      <div class="cobertura">${partes.map(([n, v, c, d]) => `<span style="width:${(v / total) * 100}%;background:${c}" data-dica="<b>${n}</b> · ${plural(v, "pôster", "pôsteres")}${d ? "<br>" + d : ""}"></span>`).join("")}<span style="flex:1;background:var(--tile-2)" data-dica="<b>Sem pôster</b> · ${plural(sem, "filme", "filmes")}"></span></div>
      <div class="legenda">${partes.map(([n, v, c]) => `<span><i style="background:${c}"></i>${n} · ${fmt(v)}</span>`).join("")}<span><i style="background:var(--tile-2)"></i><a href="catalogo/?sem=1">Sem pôster · ${fmt(sem)}</a></span></div>`;
  }

  function ligarDicas() {
    const g = $("#graficos");
    g.addEventListener("mousemove", (e) => {
      const alvo = e.target.closest("[data-dica]");
      if (alvo) return mostraDica(e, alvo.dataset.dica);
      const r = e.target.closest(".alvo-linha");
      if (!r) return escondeDica();
      const svg = r.ownerSVGElement, pts = JSON.parse(r.dataset.pts), G = JSON.parse(r.dataset.geo);
      const caixa = svg.getBoundingClientRect();
      const px = ((e.clientX - caixa.left) / caixa.width) * G.W;
      const i = Math.max(0, Math.min(pts.length - 1, Math.round(((px - G.pe) / (G.W - G.pe - G.pd)) * (pts.length - 1))));
      const xx = G.pe + (i / (pts.length - 1)) * (G.W - G.pe - G.pd), yy = G.H - G.ps - (pts[i][1] / (G.passo * 4)) * (G.H - G.ps - 10);
      const mira = svg.querySelector(".mira"), ponto = svg.querySelector(".ponto");
      mira.setAttribute("x1", xx); mira.setAttribute("x2", xx); mira.setAttribute("visibility", "visible");
      ponto.setAttribute("cx", xx); ponto.setAttribute("cy", yy); ponto.setAttribute("visibility", "visible");
      mostraDica(e, `<b>Até ${pts[i][0]}</b> · ${plural(pts[i][1], "filme", "filmes")}`);
    });
    g.addEventListener("mouseleave", () => { escondeDica(); g.querySelectorAll(".mira,.ponto").forEach((el) => el.setAttribute("visibility", "hidden")); });
    g.addEventListener("click", (e) => { const a = e.target.closest("[data-href]"); if (a) location.href = a.dataset.href.replace(/&amp;/g, "&"); });
  }

  // ---------- home: números e últimos adicionados ----------
  function montarHome() {
    const anos = filmes.map((f) => f.a).filter(Boolean);
    const diretores = new Set(filmes.flatMap((f) => f.d).filter((d) => d !== "Desconhecido"));
    const conta = (k) => filmes.filter((f) => f.k === k).length;
    $("#sub-home").textContent = `Um acervo de ${fmt(filmes.length)} filmes brasileiros, de ${Math.min(...anos)} a ${Math.max(...anos)}: longas, médias e curtas-metragens de ${fmt(diretores.size)} diretores.`;
    const num = (n, rot, sub, href) => `<a class="num" href="${href}"><b>${fmt(n)}</b><span>${rot}</span><small>${sub}</small><i class="seta" aria-hidden="true">→</i></a>`;
    const horas = Math.round(filmes.reduce((s, f) => s + (f.m || 0), 0) / 60);
    $("#numeros").innerHTML =
      num(filmes.length, "Filmes", `${fmt(horas)} horas de cinema`, "catalogo/") +
      num(conta("longa"), "Longas", "mais de 70 min", "catalogo/?metragem=longa") +
      num(conta("media"), "Médias", "de 15 a 70 min", "catalogo/?metragem=media") +
      num(conta("curta"), "Curtas", "até 15 min", "catalogo/?metragem=curta");
    const recentes = [...filmes].sort((a, b) => (b.e || "").localeCompare(a.e || "") || (b.a || 0) - (a.a || 0) || norm(a.t).localeCompare(norm(b.t)));
    $("#grade-home").innerHTML = recentes.slice(0, 12).map(cartao).join("");
  }

  // ---------- eventos dos filtros ----------
  let tempo;
  $("#q").addEventListener("input", (e) => { clearTimeout(tempo); tempo = setTimeout(() => { estado.q = e.target.value.trim(); aplicar(); }, 150); });
  $("#f-ano").addEventListener("change", (e) => { estado.ano = e.target.value; aplicar(); });
  $("#f-metragem").addEventListener("change", (e) => { estado.metragem = e.target.value; aplicar(); });
  $("#f-genero").addEventListener("change", (e) => { estado.genero = e.target.value; aplicar(); });
  $("#ordem").addEventListener("change", (e) => { estado.ordem = e.target.value; aplicar(); });
  // Sem pôster (Configurações): no catálogo filtra na hora; nas outras páginas abre o catálogo filtrado
  $("#f-sem").addEventListener("click", (e) => {
    estado.sem = !estado.sem;
    e.currentTarget.setAttribute("aria-checked", String(estado.sem));
    if (!document.documentElement.classList.contains("pg-catalogo")) { location.href = estado.sem ? "catalogo/?sem=1" : "catalogo/"; return; }
    aplicar();
  });
  $("#f-diretor").addEventListener("change", (e) => { estado.diretor = e.target.value; aplicar(); });
  function definirDiretor(v) { estado.diretor = v; $("#f-diretor").value = v; aplicar(); }
  // × dos campos: volta para "Todos"
  document.addEventListener("click", (e) => {
    const b = e.target.closest(".limpa-campo");
    if (!b) return;
    e.preventDefault();
    const campo = b.parentElement.querySelector("select");
    campo.value = "";
    campo.dispatchEvent(new Event("change", { bubbles: true }));
  });
  function zerarFiltros() {
    Object.assign(estado, { q: "", ano: "", diretor: "", genero: "", metragem: "", sem: false, novos: false });
    $("#q").value = ""; $("#f-ano").value = ""; $("#f-diretor").value = ""; $("#f-genero").value = ""; $("#f-metragem").value = ""; $("#f-sem").setAttribute("aria-checked", "false");
    const topo = document.getElementById("q-topo"); if (topo) topo.value = "";
  }
  $("#limpar").addEventListener("click", () => { zerarFiltros(); aplicar(); });

  // ---------- ficha ----------
  let atual = null, contexto = null;
  // ordem da navegação da ficha: a lista da grade onde o filme foi clicado
  // (no catálogo, o resultado inteiro do filtro, não só a página)
  function ordem() {
    if (contexto) return contexto;
    if (CATALOGO) return lista.map((f) => f.id);
    return [...document.querySelectorAll(".grade .filme")].map((b) => b.dataset.id);
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest(".grade .filme");
    if (!b || !porId.has(b.dataset.id)) return;
    if (b.tagName === "A") {   // coleção: o cartão é link para a página do filme; o clique simples abre a ficha
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button) return;
      e.preventDefault();
    }
    const grade = b.closest(".grade");
    contexto = grade.id === "grade" && CATALOGO ? null : [...grade.querySelectorAll(".filme")].map((x) => x.dataset.id);
    abrirFicha(porId.get(b.dataset.id));
  });
  function passo(d) {
    const o = ordem(), p = o.indexOf(atual?.id), n = p + d;
    if (p < 0 || n < 0 || n >= o.length) return;   // sem loop: para no primeiro e no último
    abrirFicha(porId.get(o[n]));
  }
  // compartilhar: o link é a página do filme (filme/<id>/), com o pôster na prévia
  brfilms.compartilha($("#ficha .compartilha"), () => atual && {
    url: `filme/${atual.id}/`, texto: `${atual.t}${atual.a ? ` (${atual.a})` : ""} · brfilms`,
  });
  $(".ficha-ant").addEventListener("click", () => passo(-1));
  $(".ficha-prox").addEventListener("click", () => passo(1));
  $("#ficha").addEventListener("keydown", (e) => {
    if (e.target.closest("input, textarea, select")) return;
    if (e.key === "ArrowLeft") passo(-1);
    if (e.key === "ArrowRight") passo(1);
  });
  // celular: deslizar o dedo para o lado troca de filme (como no brstamps)
  let toque = null;
  $("#ficha").addEventListener("touchstart", (e) => {
    const t = e.touches[0]; toque = e.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null;
  }, { passive: true });
  $("#ficha").addEventListener("touchend", (e) => {
    if (!toque) return;
    const t = e.changedTouches[0], dx = t.clientX - toque.x, dy = t.clientY - toque.y;
    toque = null;
    if (Math.abs(dx) > 60 && Math.abs(dx) > 1.5 * Math.abs(dy)) passo(dx < 0 ? 1 : -1);
  }, { passive: true });
  function abrirFicha(f) {
    if (!f) return;
    atual = f;
    $("#fi-poster").innerHTML = htmlPoster(f, "eager").replace("/t/p/w342/", "/t/p/w500/").replace("_UX380_", "_UX600_");
    $("#fi-ano").textContent = f.a || "Ano desconhecido";
    $("#fi-titulo").textContent = f.t;
    const dados = [
      [f.d.length > 1 ? "Direção" : "Direção", f.d.map((d) => `<button type="button" class="link" data-diretor="${esc(d)}">${esc(d)}</button>`).join(", ") || "—"],
      ["Ano", f.a ? `<button type="button" class="link" data-ano="${f.a}">${f.a}</button>` : "—"],
      ["Duração", f.m != null ? `${duracaoTexto(f.m)} <span style="color:var(--muted)">(${esc(f.dur)})</span>` : "—"],
      ["Metragem", f.k ? `<button type="button" class="link" data-metragem="${f.k}">${NOME_METRAGEM[f.k]}-metragem</button>` : "—"],
      ["Resolução", esc(f.r) || "—"],
    ];
    if (f.e) dados.push(["No catálogo", f.e.length > 10 ? new Date(f.e).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : new Date(f.e + "T12:00:00").toLocaleDateString("pt-BR")]);
    const x = fichaDe(f.id);
    const nomes = (l) => (l || []).map(esc).join(", ");
    if (x.to && norm(x.to) !== norm(f.t)) dados.splice(1, 0, ["Título original", `<i>${esc(x.to)}</i>`]);
    if (x.gen) dados.push(["Gêneros", x.gen.map((g) => `<button type="button" class="link" data-genero="${esc(g)}">${esc(g)}</button>`).join(", ")]);
    if (x.elenco) dados.push(["Elenco", x.elenco.map(([n, p]) => esc(n) + (p ? ` <span class="papel">(${esc(p)})</span>` : "")).join(", ")]);
    if (x.rot) dados.push(["Roteiro", nomes(x.rot)]);
    if (x.fot) dados.push(["Fotografia", nomes(x.fot)]);
    if (x.mon) dados.push(["Montagem", nomes(x.mon)]);
    if (x.mus) dados.push(["Música", nomes(x.mus)]);
    if (x.prod) dados.push(["Produção", nomes(x.prod)]);
    $("#fi-dados").innerHTML = dados.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
    $("#fi-sinopse").textContent = x.sin || "";
    const links = [];
    const a = auto[f.id] || {};
    const tmdbId = x.tmdb || a.tmdb, imdbId = x.imdb || a.imdb;
    if (tmdbId) links.push(`<a class="passo" target="_blank" rel="noopener" href="https://www.themoviedb.org/movie/${tmdbId}">TMDB ↗</a>`);
    if (imdbId) links.push(`<a class="passo" target="_blank" rel="noopener" href="https://www.imdb.com/title/${esc(imdbId)}/">IMDb ↗</a>`);
    if (x.wd) links.push(`<a class="passo" target="_blank" rel="noopener" href="https://www.wikidata.org/wiki/${esc(x.wd)}">Wikidata ↗</a>`);
    $("#fi-links").innerHTML = links.join("");
    $("#fi-assistir").innerHTML = brfilms.botaoPlex(plex, f.id);
    $("#fi-plex").hidden = !brfilms.temPlex();
    if (location.hash !== "#" + f.id) history.replaceState(null, "", location.pathname + location.search + "#" + f.id);   // caminho inteiro: o <base> do catálogo mandaria "#id" para a home
    $("#ficha .compartilha").fecha?.();
    const o = ordem(), pos = o.indexOf(f.id);
    $(".ficha-contador").textContent = pos < 0 ? "" : `${fmt(pos + 1)} de ${fmt(o.length)}`;
    $(".ficha-ant").disabled = pos <= 0;
    $(".ficha-prox").disabled = pos < 0 || pos >= o.length - 1;
    $(".ficha-corpo").scrollTop = 0;
    $(".ficha-conteudo").scrollTop = 0;
    if (!$("#ficha").open) {
      $("#ficha").showModal();
      $("#ficha").focus();   // o foco fica no box, não no primeiro botão (Compartilhar)
    }
  }
  function fecharFicha() { $("#ficha").close(); contexto = null; }
  $("#ficha").addEventListener("close", () => { contexto = null; if (location.hash) history.replaceState(null, "", location.pathname + location.search); });
  $("#ficha").addEventListener("click", (e) => {
    if (e.target === e.currentTarget || e.target.closest("[data-fecha]")) return fecharFicha();
    const b = e.target.closest("[data-diretor],[data-ano],[data-metragem],[data-genero]");
    if (!b) return;
    fecharFicha();
    if (!CATALOGO) { // na home, os links da ficha levam ao catálogo filtrado
      const q = b.dataset.diretor ? `diretor=${encodeURIComponent(b.dataset.diretor)}` : b.dataset.ano ? `ano=${b.dataset.ano}` : b.dataset.genero ? `genero=${encodeURIComponent(b.dataset.genero)}` : `metragem=${b.dataset.metragem}`;
      location.href = `catalogo/?${q}`;
      return;
    }
    // link da ficha: começa do zero e aplica só esse filtro (somar filtros é nos próprios campos)
    zerarFiltros();
    if (b.dataset.diretor) definirDiretor(b.dataset.diretor);
    else if (b.dataset.ano) { estado.ano = b.dataset.ano; $("#f-ano").value = b.dataset.ano; aplicar(); }
    else if (b.dataset.genero) { estado.genero = b.dataset.genero; $("#f-genero").value = b.dataset.genero; aplicar(); }
    else { estado.metragem = b.dataset.metragem; $("#f-metragem").value = b.dataset.metragem; aplicar(); }
    $(".filtros").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  function abrirDoHash() { const id = decodeURIComponent(location.hash.slice(1)); if (id && porId.has(id)) abrirFicha(porId.get(id)); }
  addEventListener("hashchange", abrirDoHash);
  $("#fi-trocar").addEventListener("click", () => abrirEditor(atual));
  $("#fi-plex").addEventListener("click", () => abrirPlex(atual));

  // ---------- troca de pôster (administrador) ----------
  // O navegador grava a escolha em data/posteres-manuais.json pela API do GitHub,
  // com o token do administrador (guardado só neste aparelho). A Action
  // "Pôsteres manuais" baixa a imagem para posteres/manual/ e aponta o arquivo.
  const tokenGH = () => { try { return localStorage.getItem(CHAVE_TOKEN) || ""; } catch { return ""; } };
  const b64 = (txt) => { const by = new TextEncoder().encode(txt); let s = ""; by.forEach((b) => (s += String.fromCharCode(b))); return btoa(s); };
  const deB64 = (b) => new TextDecoder().decode(Uint8Array.from(atob(b.replace(/\s/g, "")), (c) => c.charCodeAt(0)));

  async function gravarManual(id, entrada, token, mensagem) {
    const url = `https://api.github.com/repos/${REPO}/contents/${ARQ_MANUAIS}`;
    const cab = { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json" };
    for (let tentativa = 0; tentativa < 4; tentativa++) {
      const r = await fetch(`${url}?ref=main&t=${Date.now()}`, { headers: cab, cache: "no-store" });
      if (r.status === 401 || r.status === 403) throw Object.assign(new Error("token"), { token: true });
      let sha, dados = {};
      if (r.ok) { const j = await r.json(); sha = j.sha; dados = JSON.parse(deB64(j.content) || "{}"); }
      else if (r.status !== 404) throw new Error(`GitHub respondeu ${r.status}`);
      if (entrada) dados[id] = entrada; else delete dados[id];
      const ordenado = Object.fromEntries(Object.entries(dados).sort(([a], [b]) => a.localeCompare(b)));
      const p = await fetch(url, {
        method: "PUT", headers: cab,
        body: JSON.stringify({ message: mensagem, branch: "main", content: b64(JSON.stringify(ordenado, null, 1) + "\n"), ...(sha ? { sha } : {}) }),
      });
      if (p.ok) return ordenado;
      if (p.status === 401 || p.status === 403) throw Object.assign(new Error("token"), { token: true });
      if (p.status !== 409 && p.status !== 422) throw new Error(`GitHub respondeu ${p.status}`);
      // 409/422: a Action gravou no meio do caminho; lê de novo e tenta outra vez
    }
    throw new Error("o arquivo mudou várias vezes seguidas; tente de novo");
  }

  // ---- candidatas ----
  function jsonp(url, nomeCallback, ms = 9000) {
    return new Promise((ok, falha) => {
      const cb = nomeCallback || "cb" + Math.random().toString(36).slice(2);
      const s = document.createElement("script");
      const fim = () => { try { delete window[cb]; } catch { window[cb] = undefined; } s.remove(); clearTimeout(t); };
      const t = setTimeout(() => { fim(); falha(new Error("tempo esgotado")); }, ms);
      window[cb] = (d) => { fim(); ok(d); };
      s.onerror = () => { fim(); falha(new Error("falhou")); };
      s.src = nomeCallback ? url : url + (url.includes("?") ? "&" : "?") + "callback=" + cb;
      document.head.appendChild(s);
    });
  }
  async function candidatasImdb(termo) {
    // endpoint de sugestões do IMDb em JSONP: o nome da função é imdb$<termo>
    const q = norm(termo).replace(/ /g, "_").slice(0, 60);
    if (!q) return [];
    const d = await jsonp(`https://sg.media-imdb.com/suggests/${q[0]}/${encodeURIComponent(q)}.json`, `imdb$${q}`);
    return (d.d || []).filter((r) => r.i && /^tt/.test(r.id)).map((r) => ({
      mini: r.i[0].replace(/\._V1_.*\.jpg$/, "._V1_QL75_UX240_.jpg"), grande: r.i[0].replace(/\._V1_.*\.jpg$/, "._V1_QL80_UX600_.jpg"),
      titulo: r.l, ano: r.y || "", fonte: "IMDb", extra: r.s || "",
    }));
  }
  const chaveTmdb = () => { try { return localStorage.getItem(CHAVE_TMDB) || ""; } catch { return ""; } };
  async function candidatasTmdb(termo, ano) {
    const k = chaveTmdb();
    if (!k) return [];
    const auth = k.startsWith("eyJ") ? { headers: { Authorization: `Bearer ${k}` } } : {};
    const chave = k.startsWith("eyJ") ? "" : `&api_key=${encodeURIComponent(k)}`;
    const busca = async (extra) => (await (await fetch(`https://api.themoviedb.org/3/search/movie?language=pt-BR&include_adult=true&query=${encodeURIComponent(termo)}${extra}${chave}`, auth)).json()).results || [];
    const res = [...(ano ? await busca(`&year=${ano}`) : []), ...(await busca(""))];
    // os resultados não trazem o país: o original em português vem primeiro
    const lista = res.filter((r) => r.poster_path).map((r) => ({
      mini: `https://image.tmdb.org/t/p/w185${r.poster_path}`, grande: `https://image.tmdb.org/t/p/w500${r.poster_path}`,
      titulo: r.title + (r.original_title && r.original_title !== r.title ? ` (${r.original_title})` : ""), ano: (r.release_date || "").slice(0, 4),
      fonte: "TMDB", extra: r.original_language === "pt" ? "em português" : `idioma: ${r.original_language}`, pt: r.original_language === "pt",
    }));
    // o cartaz principal do TMDB costuma ser a arte de divulgação (sem créditos): traz também os outros
    // cartazes do filme do mesmo ano, onde em geral está o cartaz de cinema
    const certo = res.find((r) => r.original_language === "pt" && (!ano || Math.abs(+(r.release_date || "").slice(0, 4) - ano) <= 1));
    if (certo) {
      try {
        const im = await (await fetch(`https://api.themoviedb.org/3/movie/${certo.id}/images?include_image_language=pt,null,en${chave}`, auth)).json();
        const ordem = { pt: 0, null: 1, en: 2 };
        const outros = (im.posters || []).filter((x) => x.file_path !== certo.poster_path)
          .sort((a, b) => (ordem[a.iso_639_1] ?? 3) - (ordem[b.iso_639_1] ?? 3) || (b.vote_average || 0) - (a.vote_average || 0)).slice(0, 24)
          .map((x) => ({ ...lista.find((c) => c.grande.endsWith(certo.poster_path)),
            mini: `https://image.tmdb.org/t/p/w185${x.file_path}`, grande: `https://image.tmdb.org/t/p/w780${x.file_path}`,
            extra: `outro cartaz${x.iso_639_1 ? " · " + x.iso_639_1 : " · sem idioma"}` }));
        lista.push(...outros);
      } catch { /* fica só com o principal */ }
    }
    return lista;
  }
  // ingresso.com (catálogo varrido pelo scripts/ingresso.py): é sempre o cartaz de cinema
  let catIngresso;
  async function candidatasIngresso(termo, ano) {
    catIngresso ??= fetch("data/ingresso.json").then((r) => r.json()).catch(() => ({}));
    const cat = await catIngresso, t = norm(termo);
    if (!t) return [];
    return Object.values(cat.filmes || {}).filter((e) => e.img && cat.img_ok?.[e.img] !== false
      && [e.t, e.to].some((x) => x && norm(x) === t) && (!ano || !e.a?.length || e.a.some((y) => Math.abs(y - ano) <= 1)))
      .map((e) => ({ mini: e.img, grande: e.img, titulo: e.t, ano: e.a?.[0] || "", fonte: "ingresso.com", extra: e.d || "", cartaz: true }));
  }

  // cartaz de cinema x arte de divulgação: o cartaz tem o bloco de créditos (linhas finas de letra miúda) no pé.
  // Conta essas linhas na imagem; só funciona com imagens que liberam a leitura (TMDB, IMDb, Wikipédia).
  function linhasDeCreditos(img) {
    const W = 600, H = Math.round(img.naturalHeight * W / img.naturalWidth);
    const cv = document.createElement("canvas"); cv.width = W; cv.height = H;
    const cx = cv.getContext("2d", { willReadFrequently: true }); cx.drawImage(img, 0, 0, W, H);
    const y0 = Math.floor(H * 0.7), alt = H - 2 - y0;
    const px = cx.getImageData(8, y0, W - 16, alt).data, larg = W - 16;
    const tr = [];
    for (let y = 0; y < alt; y++) {
      let n = 0, ant = -1;
      for (let x = 0; x < larg; x++) {
        const i = (y * larg + x) * 4, g = (px[i] * 299 + px[i + 1] * 587 + px[i + 2] * 114) / 1000;
        if (ant >= 0 && Math.abs(g - ant) > 28) n++;
        ant = g;
      }
      tr.push(n / (larg - 1));
    }
    let linhas = 0;
    for (let y = 0; y < alt;) {
      if (tr[y] > 0.06) {
        const ini = y;
        while (y < alt && tr[y] >= 0.025) y++;
        if (y - ini >= 2 && y - ini <= 14 && ini > 0 && tr[ini - 1] < 0.025 && y < alt) linhas++;
      } else y++;
    }
    return linhas;
  }
  const lerImagem = (u) => new Promise((ok) => {
    const i = new Image(); i.crossOrigin = "anonymous"; i.decoding = "async";
    i.onload = () => { try { ok(linhasDeCreditos(i)); } catch { ok(0); } };
    i.onerror = () => ok(0); i.src = u;
  });
  async function candidatasWiki(termo, lingua) {
    const r = await fetch(`https://${lingua}.wikipedia.org/w/api.php?action=query&format=json&origin=*&generator=search&gsrlimit=8&gsrsearch=${encodeURIComponent(termo + (lingua === "pt" ? " filme" : " film"))}&prop=pageimages&piprop=thumbnail&pithumbsize=600`);
    const d = await r.json();
    return Object.values(d.query?.pages || {}).sort((a, b) => a.index - b.index).filter((p) => p.thumbnail && !/\.svg/i.test(p.thumbnail.source)).map((p) => ({
      mini: p.thumbnail.source, grande: p.thumbnail.source, titulo: p.title, ano: "", fonte: `Wikipédia ${lingua.toUpperCase()}`, extra: "",
    }));
  }

  let candidatas = [], buscaId = 0;
  async function mostrarCandidatas(f) {
    const id = ++buscaId;
    const caixa = $("#ed-opcoes");
    const termo = $("#ed-termo").value.trim() || f.t;
    caixa.innerHTML = `<p class="ed-carregando">Procurando pôsteres…</p>`;
    const fontes = await Promise.allSettled([candidatasIngresso(termo, f.a), candidatasTmdb(termo, f.a), candidatasImdb(termo), candidatasImdb(`${termo} ${f.a || ""}`), candidatasWiki(termo, "pt")]);
    if (id !== buscaId) return;
    const vistas = new Set();
    candidatas = [];
    for (const r of fontes) if (r.status === "fulfilled") for (const c of r.value) {
      if (vistas.has(c.grande)) continue;
      vistas.add(c.grande); candidatas.push(c);
    }
    // ano mais próximo primeiro (IMDb), Wikipédia depois
    // ano mais próximo primeiro; no TMDB, filmes em português antes
    const dist = (c) => (c.ano ? Math.abs(c.ano - f.a) : 50) + (c.fonte === "TMDB" && !c.pt ? 20 : 0);
    candidatas.sort((a, b) => dist(a) - dist(b));
    desenharCandidatas(f);
    // depois confere quais são cartaz de cinema (com créditos no pé) e passa esses para a frente
    await Promise.all(candidatas.filter((c) => !c.cartaz).map(async (c) => { c.cartaz = (await lerImagem(c.grande)) >= 2; }));
    if (id !== buscaId) return;
    candidatas.sort((a, b) => (b.cartaz ? 1 : 0) - (a.cartaz ? 1 : 0) || dist(a) - dist(b));
    desenharCandidatas(f);
  }
  function desenharCandidatas(f) {
    const caixa = $("#ed-opcoes");
    // o pôster em uso, se aparecer entre os resultados, vem marcado (mesma imagem, em qualquer tamanho)
    const chave = (u) => decodeURIComponent((u || "").split("?")[0].split("/").pop()).replace(/\._V1_.*$/, "").replace(/^\d+px-/, "").replace(/\.(jpe?g|png|webp)$/i, "").toLowerCase();
    const pa = poster(f);
    const usadas = new Set([pa?.src, pa?.fonte, manuais[f.id]?.url, auto[f.id]?.u].filter(Boolean).map(chave).filter((k) => k.length > 6));
    caixa.innerHTML = candidatas.length
      ? candidatas.map((c, i) => `<button type="button" class="ed-op${[c.mini, c.grande].some((u) => usadas.has(chave(u))) ? " em-uso" : ""}" data-i="${i}"><img src="${esc(c.mini)}" alt="" decoding="async"><span>${esc(c.titulo)}</span><small>${c.cartaz ? "<b class=\"ed-cartaz\">cartaz de cinema</b><br>" : ""}${esc([c.ano, c.fonte].filter(Boolean).join(" · "))}${c.extra ? "<br>" + esc(c.extra) : ""}</small></button>`).join("")
      : `<p class="ed-nada">Nada encontrado. Tente outro termo acima, o Google Imagens ou cole o endereço de uma imagem.</p>`;
  }

  function mensagemEd(t, tipo = "", alvo = "#ed-msg") { const m = $(alvo); m.textContent = t; m.className = "ed-msg " + tipo; }
  function abrirEditor(f) {
    if (!f) return;
    atual = f;
    $("#ed-filme").textContent = `${f.t} · ${[f.a, f.d.join(", ")].filter(Boolean).join(" · ")}`;
    $("#ed-atual").innerHTML = htmlPoster(f, "eager");
    // de onde veio o pôster atual (escolhido à mão ou da Wikipédia): link para a imagem original
    const pa = poster(f);
    $("#ed-legenda").innerHTML = pa && (pa.manual || pa.nome === "Wikipédia")
      ? `atual · <a target="_blank" rel="noopener" href="${esc(pa.fonte)}">${pa.manual ? "Imagem" : "Wikipédia"} ↗</a>` : "atual";
    $("#ed-termo").value = f.t;
    $("#ed-url").value = ""; $("#ed-nova").innerHTML = ""; $("#ed-manual").open = true; $("#ed-salvar").hidden = true;
    $("#ed-token-box").hidden = !!tokenGH();
    $("#ed-tmdb").value = chaveTmdb();
    $("#ed-restaurar").hidden = !manuais[f.id];
    $("#ed-remover").hidden = !!manuais[f.id]?.nenhum;
    const g = `${f.t} ${f.a || ""} ${f.d[0] || ""} filme cartaz poster`;
    $("#ed-google").href = `https://www.google.com/search?tbm=isch&q=${encodeURIComponent(g)}`;
    $("#ed-imdb").href = `https://www.imdb.com/find/?s=tt&q=${encodeURIComponent(f.t)}`;
    $("#ed-ingresso").href = `https://www.ingresso.com/busca?q=${encodeURIComponent(f.t)}`;
    mensagemEd("");
    if (!$("#editor").open) $("#editor").showModal();
    // o campo do endereço já vem aberto e com o cursor: é só colar (Ctrl+V)
    $("#ed-url").focus();
    mostrarCandidatas(f);
  }

  async function salvar(entrada, resumo) {
    const token = tokenGH() || $("#ed-token").value.trim();
    if (!token) {
      $("#ed-token-box").hidden = false; $("#ed-token").focus();
      return mensagemEd("Falta o token do GitHub (só na primeira vez). Cole e escolha o pôster de novo.", "erro");
    }
    const botoes = document.querySelectorAll("#editor button");
    botoes.forEach((b) => (b.disabled = true));
    mensagemEd("Gravando…");
    try {
      const f = atual;
      manuais = await gravarManual(f.id, entrada, token, `Pôster: ${f.t} (${f.a || "s/ano"}) — ${resumo}`);
      try { localStorage.setItem(CHAVE_TOKEN, token); } catch { /* pede de novo da próxima vez */ }
      $("#editor").close();
      atualizarCartao(f);
      if ($("#ficha").open) abrirFicha(f);
    } catch (e) {
      if (e.token) {
        try { localStorage.removeItem(CHAVE_TOKEN); } catch { /* idem */ }
        $("#ed-token-box").hidden = false; $("#ed-token").value = "";
        mensagemEd("O GitHub recusou o token. Confira se ele tem permissão de escrita (Contents) no repositório brfilms.", "erro");
      } else mensagemEd("Não deu para gravar: " + e.message, "erro");
    } finally { botoes.forEach((b) => (b.disabled = false)); }
  }
  function atualizarCartao(f) {
    const b = document.querySelector(`.filme[data-id="${CSS.escape(f.id)}"] .poster`);
    if (b) b.outerHTML = htmlPoster(f, "eager");
  }
  const agora = () => new Date().toISOString().slice(0, 19) + "Z";
  $("#ed-opcoes").addEventListener("click", (e) => {
    const b = e.target.closest(".ed-op");
    if (!b) return;
    const c = candidatas[+b.dataset.i];
    salvar({ url: c.grande, em: agora() }, `${c.fonte}: ${c.titulo}`);
  });
  $("#ed-buscar").addEventListener("click", () => mostrarCandidatas(atual));
  $("#ed-tmdb").addEventListener("change", (e) => { try { localStorage.setItem(CHAVE_TMDB, e.target.value.trim()); } catch { /* sem armazenamento */ } mostrarCandidatas(atual); });
  $("#ed-termo").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); mostrarCandidatas(atual); } });
  $("#ed-url").addEventListener("input", (e) => {
    const u = e.target.value.trim();
    const ok = /^https?:\/\/\S+$/.test(u);
    $("#ed-salvar").hidden = !ok;
    $("#ed-nova").innerHTML = ok ? `<img src="${esc(u)}" alt="">` : "";
  });
  $("#editor form").addEventListener("submit", (e) => {
    e.preventDefault();
    const u = $("#ed-url").value.trim();
    if (/^https?:\/\/\S+$/.test(u)) salvar({ url: u, em: agora() }, "endereço colado");
  });
  $("#ed-restaurar").addEventListener("click", () => salvar(null, "volta ao automático"));
  $("#ed-remover").addEventListener("click", () => salvar({ nenhum: true, em: agora() }, "sem pôster"));
  $("#ed-cancelar").addEventListener("click", () => $("#editor").close());

  // ---------- atualizar a partir da planilha ----------
  async function ghApi(caminho, token, opcoes = {}) {
    const r = await fetch(`https://api.github.com/repos/${REPO}/${caminho}`, {
      ...opcoes, cache: "no-store",
      headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", ...(opcoes.body ? { "Content-Type": "application/json" } : {}) },
    });
    if (r.status === 401) throw Object.assign(new Error("O GitHub recusou o token."), { token: true });
    return r;
  }
  $("#atualizar-abre").addEventListener("click", () => {
    $("#ajustes").close();
    $("#at-token-box").hidden = !!tokenGH();
    mensagemEd("", "", "#at-msg");
    $("#dlg-atualizar").showModal();
  });
  $("#at-cancelar").addEventListener("click", () => $("#dlg-atualizar").close());
  $("#dlg-atualizar form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const token = tokenGH() || $("#at-token").value.trim();
    if (!token) { $("#at-token-box").hidden = false; $("#at-token").focus(); return mensagemEd("Cole o token do GitHub para continuar.", "erro", "#at-msg"); }
    $("#at-rodar").disabled = true;
    mensagemEd("Pedindo a atualização…", "", "#at-msg");
    const inicio = new Date(Date.now() - 60000).toISOString().slice(0, 19) + "Z";
    try {
      const d = await ghApi("actions/workflows/atualizar.yml/dispatches", token, { method: "POST", body: JSON.stringify({ ref: "main" }) });
      if (d.status === 403 || d.status === 404) throw Object.assign(new Error("O token não tem permissão para rodar a atualização (Actions: Read and write)."), { token: true });
      if (!d.ok) throw new Error(`GitHub respondeu ${d.status}`);
      try { localStorage.setItem(CHAVE_TOKEN, token); } catch { /* idem */ }
      $("#at-token-box").hidden = true;
      // acompanha a execução até terminar (lendo a planilha e procurando pôsteres)
      const t0 = Date.now();
      let run = null;
      while (Date.now() - t0 < 60 * 60 * 1000) {
        await new Promise((ok) => setTimeout(ok, 8000));
        const l = await (await ghApi(`actions/workflows/atualizar.yml/runs?event=workflow_dispatch&per_page=1&created=%3E%3D${encodeURIComponent(inicio)}`, token)).json();
        run = (l.workflow_runs || [])[0];
        const min = Math.round((Date.now() - t0) / 60000);
        mensagemEd(run ? (run.status === "completed" ? "Terminando…" : `Lendo a planilha e procurando pôsteres… (${min} min)`) : "Esperando a atualização começar…", "", "#at-msg");
        if (run && run.status === "completed") break;
      }
      if (!run || run.status !== "completed") throw new Error("A atualização está demorando; confira depois na aba Actions do GitHub.");
      if (run.conclusion !== "success") throw new Error(`A atualização falhou (${run.conclusion}). Veja os detalhes na aba Actions do GitHub.`);
      // lê o resumo direto do repositório (o site publicado demora um pouco para mudar)
      const r = await ghApi(`contents/data/atualizacao.json?ref=main&t=${Date.now()}`, token);
      const res = r.ok ? JSON.parse(deB64((await r.json()).content)) : {};
      const nn = (res.novos || []).length;
      const quando = res.em && Date.now() - Date.parse(res.em) < 2 * 60 * 60 * 1000;
      if (!quando || (!nn && !res.removidos && !res.posteres_achados)) {
        mensagemEd("Nada novo na planilha.", "ok", "#at-msg");
      } else {
        const partes = [];
        if (nn) partes.push(`${fmt(nn)} ${nn === 1 ? "filme novo" : "filmes novos"}`);
        if (res.removidos) partes.push(`${fmt(res.removidos)} ${res.removidos === 1 ? "removido" : "removidos"}`);
        if (res.posteres_achados) partes.push(`${fmt(res.posteres_achados)} ${res.posteres_achados === 1 ? "pôster encontrado" : "pôsteres encontrados"}`);
        $("#at-msg").innerHTML = `${esc(partes.join(", "))}. O site publicado se atualiza em 1 ou 2 minutos. ${nn ? `<a href="catalogo/?novos=1">Ver os novos</a>` : `<a href="./">Recarregar</a>`}`;
        $("#at-msg").className = "ed-msg ok";
      }
    } catch (err) {
      if (err.token) { $("#at-token-box").hidden = false; try { localStorage.removeItem(CHAVE_TOKEN); } catch { /* idem */ } }
      mensagemEd(err.message, "erro", "#at-msg");
    } finally { $("#at-rodar").disabled = false; }
  });

  // ---------- atualizar um filme pelo Plex (administrador) ----------
  // Depois de um Match no Plex, o item ganha página no watch.plex.tv (que abre no app do Android).
  // O navegador fala direto com o servidor Plex (no próprio computador ou pelos endereços que o
  // plex.tv informa) e grava o link novo em data/plex.json pela API do GitHub.
  const CHAVE_PLEX = "brfilms-plex-token";
  const tokenPlex = () => { try { return localStorage.getItem(CHAVE_PLEX) || ""; } catch { return ""; } };
  let filmePlex = null;
  function abrirPlex(f) {
    filmePlex = f;
    $("#px-filme").textContent = `${f.t}${f.a ? ` (${f.a})` : ""}`;
    $("#px-plex-box").hidden = !!tokenPlex();
    $("#px-token-box").hidden = !!tokenGH();
    mensagemEd("", "", "#px-msg");
    $("#dlg-plex").showModal();
  }
  $("#px-cancelar").addEventListener("click", () => $("#dlg-plex").close());
  async function plexGet(base, caminho, tk) {
    const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), 6000);
    try {
      const r = await fetch(`${base}${caminho}${caminho.includes("?") ? "&" : "?"}X-Plex-Token=${encodeURIComponent(tk)}`, { headers: { Accept: "application/json" }, signal: ctl.signal, cache: "no-store" });
      if (r.status === 401) throw Object.assign(new Error("O Plex recusou o token."), { plexToken: true });
      return r;
    } finally { clearTimeout(t); }
  }
  // endereços do servidor: o próprio computador primeiro, depois os que o plex.tv conhece (rede local antes)
  async function enderecosPlex(servidor, tk) {
    const lista = ["http://127.0.0.1:32400"];
    try {
      const r = await fetch("https://plex.tv/api/v2/resources?includeHttps=1", { headers: { Accept: "application/json", "X-Plex-Token": tk, "X-Plex-Client-Identifier": "brfilms-site" } });
      if (r.status === 401) throw Object.assign(new Error("O Plex recusou o token."), { plexToken: true });
      const srv = (await r.json()).find((x) => x.clientIdentifier === servidor);
      for (const c of (srv?.connections || []).sort((a, b) => (b.local - a.local) || (a.relay - b.relay))) lista.push(c.uri);
    } catch (err) { if (err.plexToken) throw err; }
    return lista;
  }
  async function itemPlex(f, servidor, chave, tk) {
    for (const base of await enderecosPlex(servidor, tk)) {
      let r;
      try { r = await plexGet(base, `/identity`, tk); } catch (err) { if (err.plexToken) throw err; continue; }
      if (!r.ok) continue;
      if ((await r.json()).MediaContainer?.machineIdentifier !== servidor) continue;
      // a chave do item não muda com o Match; se sumiu (item refeito), procura pelo título
      if (chave) {
        const m = await plexGet(base, `/library/metadata/${chave}`, tk);
        if (m.ok) return (await m.json()).MediaContainer.Metadata[0];
      }
      // a busca do Plex falha quando a pontuação difere (planilha "A, B" × Plex "A: B"):
      // tenta o título inteiro e depois as palavras mais longas, conferindo sempre pela pasta
      // pastas de todos os arquivos do item ("2020 - Desterro, de Taciano Valério")
      const pastas = (m) => [...new Set((m.Media || []).flatMap((md) => (md.Part || []).map((p) => (p.file || "").replace(/\\/g, "/").split("/").slice(-2, -1)[0] || "")))];
      const t = norm(f.t);
      const ehDele = (p) => norm(p).includes(t) && (!f.a || p.includes(String(f.a)));
      // mesmo título e ano (Desterro, 2020): desempata pelo diretor escrito na pasta
      const doDiretor = (p) => {
        const de = " " + norm(p.split(/, de /i).slice(1).join(" ")) + " ";
        return f.d.some((d) => de.includes(" " + norm(d) + " ") || de.includes(" " + norm(d).split(" ").pop() + " "));
      };
      const palavras = [...new Set(t.split(" ").filter((p) => p.length >= 4))].sort((a, b) => b.length - a.length).slice(0, 3);
      let bons = [];
      for (const q of [f.t, ...palavras]) {
        const b = await plexGet(base, `/search?type=1&query=${encodeURIComponent(q)}`, tk);
        const achados = b.ok ? ((await b.json()).MediaContainer.Metadata || []) : [];
        bons = [...new Map(achados.filter((m) => pastas(m).some(ehDele)).map((m) => [m.ratingKey, m])).values()];
        if (bons.length) break;
      }
      if (bons.length > 1) bons = bons.filter((m) => pastas(m).some((p) => ehDele(p) && doDiretor(p)));
      if (bons.length === 1) {
        // o Plex junta num item só dois filmes que receberam o mesmo Match
        if (pastas(bons[0]).length > 1 && pastas(bons[0]).some((p) => !doDiretor(p))) throw new Error("O Plex juntou este filme com outro num item só. No Plex, use “Dividir” nesse item e tente de novo.");
        return bons[0];
      }
      throw new Error(bons.length ? "Achei mais de um item deste filme no Plex (mesmo título, ano e direção)." : "Não achei este filme no Plex.");
    }
    throw new Error("Não consegui falar com o servidor Plex (ele está ligado? se o navegador perguntar, permita o acesso à rede local).");
  }
  // mesmo formato do json.dumps(indent=0, sort_keys=True) do scripts/plex.py: uma entrada por linha
  function jsonIndent0(v) {
    if (v && typeof v === "object" && !Array.isArray(v)) {
      const ks = Object.keys(v).sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
      return ks.length ? "{\n" + ks.map((k) => JSON.stringify(k) + ": " + jsonIndent0(v[k])).join(",\n") + "\n}" : "{}";
    }
    return JSON.stringify(v);
  }
  async function gravarPlexJson(id, chave, slug, token, mensagem) {
    for (let tentativa = 0; tentativa < 4; tentativa++) {
      const r = await ghApi(`contents/data/plex.json?ref=main&t=${Date.now()}`, token);
      if (r.status === 403) throw Object.assign(new Error("O token do GitHub não tem permissão para gravar."), { token: true });
      if (!r.ok) throw new Error(`GitHub respondeu ${r.status}`);
      const j = await r.json();
      const d = JSON.parse(deB64(j.content));
      d.filmes[id] = chave;
      if (slug) d.watch[id] = slug; else delete d.watch[id];
      const ord = (o) => Object.fromEntries(Object.entries(o).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
      const novo = { filmes: ord(d.filmes), servidor: d.servidor, watch: ord(d.watch) };
      const p = await ghApi("contents/data/plex.json", token, { method: "PUT", body: JSON.stringify({ message: mensagem, branch: "main", content: b64(jsonIndent0(novo)), sha: j.sha }) });
      if (p.ok) return novo;
      if (p.status === 403) throw Object.assign(new Error("O token do GitHub não tem permissão para gravar."), { token: true });
      if (p.status !== 409 && p.status !== 422) throw new Error(`GitHub respondeu ${p.status}`);
    }
    throw new Error("o arquivo mudou várias vezes seguidas; tente de novo");
  }
  async function gravarDadosPlex(id, entrada, token, mensagem) {
    for (let tentativa = 0; tentativa < 4; tentativa++) {
      const r = await ghApi(`contents/data/dados-plex.json?ref=main&t=${Date.now()}`, token);
      if (r.status === 403) throw Object.assign(new Error("O token do GitHub não tem permissão para gravar."), { token: true });
      let sha, d = {};
      if (r.ok) { const j = await r.json(); sha = j.sha; d = JSON.parse(deB64(j.content) || "{}"); }
      else if (r.status !== 404) throw new Error(`GitHub respondeu ${r.status}`);
      d[id] = entrada;
      const ord = Object.fromEntries(Object.entries(d).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
      const p = await ghApi("contents/data/dados-plex.json", token, { method: "PUT", body: JSON.stringify({ message: mensagem, branch: "main", content: b64(JSON.stringify(ord, null, 1) + "\n"), ...(sha ? { sha } : {}) }) });
      if (p.ok) return ord;
      if (p.status === 403) throw Object.assign(new Error("O token do GitHub não tem permissão para gravar."), { token: true });
      if (p.status !== 409 && p.status !== 422) throw new Error(`GitHub respondeu ${p.status}`);
    }
    throw new Error("o arquivo mudou várias vezes seguidas; tente de novo");
  }
  // o que a ficha mostra, tirado do item do Plex (sinopse, gêneros, elenco, roteiro, produção)
  function dadosDoPlex(m) {
    const tags = (l) => (l || []).map((x) => x.tag).filter(Boolean);
    const d = {
      sin: (m.summary || "").trim() || undefined,
      gen: tags(m.Genre),
      elenco: (m.Role || []).slice(0, 8).map((r) => [r.tag, r.role || ""]),
      rot: tags(m.Writer),
      prod: m.studio ? [m.studio] : tags(m.Producer),
    };
    for (const k of Object.keys(d)) if (!d[k] || !d[k].length) delete d[k];
    return d;
  }
  $("#dlg-plex form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = filmePlex; if (!f) return;
    const tkPlex = tokenPlex() || $("#px-plex").value.trim();
    const tkGH = tokenGH() || $("#px-token").value.trim();
    if (!tkPlex) { $("#px-plex-box").hidden = false; $("#px-plex").focus(); return mensagemEd("Cole o token do Plex para continuar.", "erro", "#px-msg"); }
    if (!tkGH) { $("#px-token-box").hidden = false; $("#px-token").focus(); return mensagemEd("Cole o token do GitHub para continuar.", "erro", "#px-msg"); }
    $("#px-rodar").disabled = true;
    try {
      mensagemEd("Procurando o filme no Plex…", "", "#px-msg");
      const base = plex || await json("data/plex.json", null);
      if (!base?.servidor) throw new Error("Não consegui ler data/plex.json.");
      const m = await itemPlex(f, base.servidor, base.filmes?.[f.id], tkPlex);
      try { localStorage.setItem(CHAVE_PLEX, tkPlex); } catch { /* pede de novo da próxima vez */ }
      $("#px-plex-box").hidden = true;
      const chave = Number(m.ratingKey);
      const slug = String(m.guid || "").startsWith("plex://") ? (m.slug || null) : null;
      const rotulo = `${f.t}${f.a ? ` (${f.a})` : ""}`;
      const feito = [];
      // 1) link do botão Assistir (watch.plex.tv quando o Plex reconheceu o filme)
      if (base.filmes?.[f.id] !== chave || (base.watch?.[f.id] || null) !== slug) {
        mensagemEd("Gravando o link do Plex…", "", "#px-msg");
        plex = await gravarPlexJson(f.id, chave, slug, tkGH, `Plex: atualiza o link de ${rotulo} pelo site`);
        feito.push(slug ? "o botão agora abre direto no app do Plex" : "link atualizado (abre pelo Plex Web)");
      }
      // 2) sinopse, gêneros, elenco etc. (só de filme reconhecido: os locais não têm dados)
      const dp = dadosDoPlex(m);
      const antes = JSON.stringify({ ...(dadosPlex[f.id] || {}), em: undefined });
      if (Object.keys(dp).length && JSON.stringify({ ...dp, em: undefined }) !== antes) {
        mensagemEd("Gravando os dados do filme…", "", "#px-msg");
        dadosPlex = await gravarDadosPlex(f.id, { ...dp, em: new Date().toISOString().slice(0, 10) }, tkGH, `Plex: dados de ${rotulo} pelo site`);
        const nomesCampos = { sin: "sinopse", gen: "gêneros", elenco: "elenco", rot: "roteiro", prod: "produção" };
        feito.push(`dados trazidos do Plex: ${Object.keys(dp).map((k) => nomesCampos[k]).join(", ")}`);
      }
      // 3) pôster: só para filme sem pôster (não troca o que já existe nem o "sem pôster" escolhido no lápis)
      if (slug && !poster(f) && !manuais[f.id]?.nenhum) {
        mensagemEd("Procurando o pôster no Plex…", "", "#px-msg");
        const gid = String(m.guid).split("/").pop();
        let url = null;
        try {
          const r = await fetch(`https://metadata.provider.plex.tv/library/metadata/${gid}`, { headers: { Accept: "application/json", "X-Plex-Token": tkPlex } });
          const md = r.ok ? (await r.json()).MediaContainer?.Metadata?.[0] : null;
          url = (md?.Image || []).find((i) => i.type === "coverPoster")?.url || md?.thumb || null;
        } catch { /* sem pôster no catálogo do Plex */ }
        if (url && /^https:\/\//.test(url)) {
          manuais = await gravarManual(f.id, { url, em: agora() }, tkGH, `Pôster: ${f.t} (${f.a || "s/ano"}) — do Plex`);
          atualizarCartao(f);
          feito.push("pôster do Plex (a imagem é baixada em 1 ou 2 minutos)");
        }
      }
      try { localStorage.setItem(CHAVE_TOKEN, tkGH); } catch { /* idem */ }
      $("#px-token-box").hidden = true;
      if (atual && atual.id === f.id) abrirFicha(atual);
      if (!feito.length) {
        mensagemEd(slug ? "Já estava tudo atualizado." : "Nada mudou: o Plex ainda não reconheceu este filme (faça o Match e tente de novo).", "ok", "#px-msg");
        return;
      }
      mensagemEd(`Pronto: ${feito.join("; ")}. Os dados que o TMDB já tinha continuam valendo. O site publicado muda em 1 ou 2 minutos.`, "ok", "#px-msg");
    } catch (err) {
      if (err.plexToken) { $("#px-plex-box").hidden = false; try { localStorage.removeItem(CHAVE_PLEX); } catch { /* idem */ } }
      if (err.token) { $("#px-token-box").hidden = false; try { localStorage.removeItem(CHAVE_TOKEN); } catch { /* idem */ } }
      mensagemEd(err.message, "erro", "#px-msg");
    } finally { $("#px-rodar").disabled = false; }
  });

  // fecha diálogos clicando fora
  for (const d of document.querySelectorAll("dialog.editor")) d.addEventListener("click", (e) => { if (e.target === d) d.close(); });

  carregar();
})();
