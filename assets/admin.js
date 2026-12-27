// brfilms — /admin/: cria coleções com IA via GitHub Actions (adaptado do admin do brstamps). Sem dependências.
// Login: admin-cofre.js (token do GitHub criptografado com a senha, neste navegador).
(() => {
  const $ = (id) => document.getElementById(id);
  const REPO = document.body.dataset.repo;
  const WORKFLOW = "colecao-ia.yml";
  const RAMO_RESULTADOS = "admin-resultados";
  const PASTA = "conteudo/colecoes";
  const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const norm = (t) => String(t ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const slugify = (t) => norm(t).replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60);
  const hoje = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
  const espera = (ms) => new Promise((r) => setTimeout(r, ms));

  let token = "";   // vem do login (admin-cofre.js)

  // ---------- GitHub
  async function gh(caminho, { metodo = "GET", corpo, bruto = false } = {}) {
    const r = await fetch("https://api.github.com" + caminho, {
      method: metodo,
      headers: {
        Authorization: "Bearer " + token,
        Accept: bruto ? "application/vnd.github.raw+json" : "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        ...(corpo ? { "Content-Type": "application/json" } : {}),
      },
      body: corpo ? JSON.stringify(corpo) : undefined,
      cache: "no-store",
    });
    if (r.status === 204) return null;
    if (r.status === 404) return { naoExiste: true };
    if (r.status === 401) throw new Error("Token inválido ou expirado. ");
    if (r.status === 403) {
      const qual = caminho.includes("/actions/") ? "Actions" : "Contents";
      throw new Error(`O token não tem a permissão <b>${qual}: Read and write</b>. No GitHub, edite o token (Settings → Developer settings → Fine-grained tokens) e adicione essa permissão; o token continua o mesmo.`);
    }
    if (!r.ok) throw new Error(`GitHub respondeu ${r.status}.`);
    return bruto ? r.text() : r.json();
  }
  const b64 = (texto) => { const b = new TextEncoder().encode(texto); let s = ""; b.forEach((x) => (s += String.fromCharCode(x))); return btoa(s); };
  const mostraConfig = () => window.brfilmsCofre.novoToken("O token do GitHub não funciona mais. Cole um token novo e crie a senha de novo.");

  // ---------- catálogo (os mesmos arquivos do site)
  const FILMES = new Map();   // id -> filme
  let resultados = [], selecionados = new Set(), capas = [], aba = "res", slugManual = false;
  const MAX_CAPAS = 3;   // 1ª no centro do thumbnail, 2ª à esquerda, 3ª à direita
  let criada = null;   // hora em que a coleção foi publicada pela primeira vez: desempata a ordem das do mesmo dia

  function poster(f, auto, manuais) {   // mesma regra do poster() do app.js
    const m = manuais[f.id];
    if (m) return m.nenhum ? "" : m.arquivo || m.url;
    return (auto[f.id] || {}).u || "";
  }
  async function carregaCatalogo() {
    const json = (u, padrao) => fetch(u, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : padrao)).catch(() => padrao);
    const [filmes, auto, manuais, dados] = await Promise.all([json("data/filmes.json", []), json("data/posteres.json", {}),
      json("data/posteres-manuais.json", {}), json("data/dados.json", {})]);
    for (const f of filmes) {
      const x = dados[f.id] || {};
      const pessoas = (x.elenco || []).map((e) => (Array.isArray(e) ? e[0] : e)).concat(x.prod || [], x.rot || [], x.fot || []);
      FILMES.set(f.id, { id: f.id, t: f.t, a: f.a || 0, d: f.d || [], img: poster(f, auto, manuais),
        texto: norm([f.t, f.a, (f.d || []).join(" "), x.to, x.sin, pessoas.join(" ")].join(" ")) });
    }
  }

  async function carregaColecoes() {
    const lista = await gh(`/repos/${REPO}/contents/${PASTA}?ref=main`);
    const sel = $("escolha");
    sel.length = 1;
    if (Array.isArray(lista)) lista.filter((f) => f.name.endsWith(".md")).forEach((f) => {
      const nome = f.name.replace(/\.md$/, "");
      sel.insertAdjacentHTML("beforeend", `<option value="${esc(nome)}">${esc(nome)}</option>`);
    });
  }

  async function inicia() {
    $("config").hidden = true; $("app").hidden = false;
    $("c-data").value = hoje();
    try {
      await Promise.all([FILMES.size ? null : carregaCatalogo(), carregaColecoes()]);
      desenha();
    } catch (e) { status($("st-ia"), e.message, "erro"); if (/Token/.test(e.message)) mostraConfig(); }
  }

  // ---------- grade
  const ordenar = (ids) => [...ids].filter((i) => FILMES.has(i)).sort((a, b) => {
    const x = FILMES.get(a), y = FILMES.get(b);
    return (x.a || 9999) - (y.a || 9999) || x.t.localeCompare(y.t, "pt");
  });
  function status(el, txt, tipo) { el.innerHTML = txt || ""; el.className = "status" + (tipo ? " " + tipo : ""); }
  function desenha() {
    const lista = aba === "res" ? resultados.filter((i) => FILMES.has(i)) : ordenar(selecionados);
    $("n-res").textContent = resultados.length;
    $("n-sel").textContent = selecionados.size;
    $("aba-res").setAttribute("aria-selected", aba === "res");
    $("aba-sel").setAttribute("aria-selected", aba === "sel");
    $("vazio").hidden = lista.length > 0;
    $("vazio").innerHTML = aba === "sel" ? "Nenhum filme selecionado ainda."
      : "Descreva a coleção e clique em <b>Gerar com IA</b>, ou procure filmes em <b>Buscar no catálogo</b>. Clique num filme para marcar ou desmarcar; a ★ escolhe até 3 cartazes para a capa (1º no centro, 2º à esquerda, 3º à direita).";
    $("grade").innerHTML = lista.slice(0, 600).map((id) => {
      const f = FILMES.get(id), sel = selecionados.has(id);
      return `<li class="${sel ? "sel" : ""}" data-id="${esc(id)}">
        <button class="cartao" data-acao="marcar">
          <span class="img">${f.img ? `<img src="${esc(f.img)}" alt="" loading="lazy">` : `<span class="sem"><span>${esc(f.t)}</span><span>${f.a || ""}</span></span>`}</span>
          <span class="info"><span class="meta"><span>${f.a || "—"}</span><span>${esc(f.d.slice(0, 1).join(""))}</span></span>
          <span class="tit">${esc(f.t)}</span></span>
        </button>
        <span class="marca">${sel ? "✓" : ""}</span>
        <button class="estrela ${capas.includes(id) ? "ativa" : ""}" data-acao="capa" ${capas.includes(id) ? `data-n="${capas.indexOf(id) + 1}"` : ""} title="${capas.includes(id) ? `Capa ${capas.indexOf(id) + 1} (${["centro", "esquerda", "direita"][capas.indexOf(id)]}): clique para tirar` : "Usar como capa"}">★</button>
      </li>`;
    }).join("");
  }
  function mostraCapa() { $("c-capa").value = capas.map((i, n) => { const f = FILMES.get(i); return `${n + 1}. ${f.t} (${f.a || "s/ano"})`; }).join("  ·  "); }
  const limpaCapas = () => { capas = capas.filter((i) => selecionados.has(i)); };
  $("grade").addEventListener("click", (e) => {
    const li = e.target.closest("li"); if (!li) return;
    const id = li.dataset.id, acao = e.target.closest("[data-acao]")?.dataset.acao;
    if (acao === "capa") {
      if (capas.includes(id)) capas = capas.filter((i) => i !== id);
      else if (capas.length >= MAX_CAPAS) { status($("st-salvar"), `A capa já tem ${MAX_CAPAS} cartazes. Clique na ★ de um deles para tirar antes de escolher outro.`, "erro"); return; }
      else { capas.push(id); selecionados.add(id); }
      status($("st-salvar"), "");
    }
    else if (acao === "marcar") { selecionados.has(id) ? selecionados.delete(id) : selecionados.add(id); limpaCapas(); }
    mostraCapa(); desenha();
  });
  $("aba-res").onclick = () => { aba = "res"; desenha(); };
  $("aba-sel").onclick = () => { aba = "sel"; desenha(); };
  $("b-todos").onclick = () => { (aba === "res" ? resultados : [...selecionados]).forEach((i) => selecionados.add(i)); desenha(); };
  $("b-nenhum").onclick = () => { (aba === "res" ? resultados : [...selecionados]).forEach((i) => selecionados.delete(i)); limpaCapas(); mostraCapa(); desenha(); };

  // ---------- gerar com IA (GitHub Action)
  function chipsFiltros(f) {
    const c = [];
    if (f.ano_de || f.ano_ate) c.push(`${f.ano_de || "…"}–${f.ano_ate || "…"}`);
    (f.metragem || []).forEach((m) => c.push({ longa: "Longas", media: "Médias", curta: "Curtas" }[m] || m));
    (f.diretores || []).forEach((p) => c.push("direção: " + p));
    (f.pessoas || []).forEach((p) => c.push("pessoa: " + p));
    (f.generos || []).forEach((g) => c.push("gênero: " + g));
    (f.palavras || []).forEach((p) => c.push("“" + p + "”"));
    if (f.quantidade) c.push("até " + f.quantidade);
    return c.map((x) => `<span class="chip">${esc(x)}</span>`).join("");
  }

  async function acompanha(ref, inicio, rotulo) {
    let tentativa = 0;
    while (Date.now() - inicio < 6 * 60 * 1000) {
      await espera(tentativa < 5 ? 5000 : 4000);
      tentativa++;
      const r = await gh(`/repos/${REPO}/contents/resultados/${ref}.json?ref=${RAMO_RESULTADOS}`, { bruto: true });
      if (r && !r.naoExiste) return JSON.parse(r);
      // a cada ~20 s, confere se o Action falhou antes de gravar o resultado
      if (tentativa % 5 === 0) {
        const runs = await gh(`/repos/${REPO}/actions/workflows/${WORKFLOW}/runs?event=workflow_dispatch&per_page=15`);
        const run = runs.workflow_runs?.find((x) => (x.display_title || x.name || "").includes(ref));
        if (run) {
          rotulo.textContent = run.status === "queued" ? "Na fila…" : "Gerando…";
          if (run.status === "completed" && run.conclusion !== "success") {
            throw new Error(`O Action falhou (${run.conclusion}). <a href="${run.html_url}" target="_blank" rel="noopener">Ver detalhes</a>`);
          }
        }
      }
    }
    throw new Error("Demorou demais. Confira a aba Actions do repositório.");
  }
  const novoRef = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
  async function disparaIA(inputs, rotulo) {
    const r0 = await gh(`/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, { metodo: "POST", corpo: { ref: "main", inputs } });
    if (r0 && r0.naoExiste) throw new Error("O Action “Coleção com IA” ainda não está no GitHub (publique o site primeiro).");
    rotulo.textContent = "Gerando…";
    const r = await acompanha(inputs.ref, Date.now(), rotulo);
    if (r.status !== "ok") throw new Error(esc(r.motivo || "Falhou."));
    return r;
  }
  function trava(botao, rotulo, sim, txt) { botao.disabled = sim; botao.classList.toggle("girando", sim); rotulo.textContent = txt; }

  $("b-ia").onclick = async () => {
    const pedido = $("pedido").value.trim();
    if (!pedido) return status($("st-ia"), "Descreva a coleção primeiro.", "erro");
    trava($("b-ia"), $("b-ia-txt"), true, "Enviando…");
    status($("st-ia"), ""); $("criterios").innerHTML = "";
    try {
      const r = await disparaIA({ pedido, ref: novoRef(), modo: "filtros" }, $("b-ia-txt"));
      $("criterios").innerHTML = chipsFiltros(r.filtros);
      resultados = r.ids.filter((i) => FILMES.has(i));
      selecionados = new Set(resultados); capas = []; mostraCapa();
      if (!$("c-titulo").value || confirm("Substituir título e descrição pelos sugeridos pela IA?")) {
        $("c-titulo").value = r.titulo; $("c-descricao").value = r.descricao;
        if (!slugManual) $("c-slug").value = slugify(r.titulo);
      }
      status($("st-ia"), `${r.total} filmes encontrados.${r.aviso ? "\n" + esc(r.aviso) : ""}`, r.total ? "ok" : "erro");
      aba = "res"; desenha();
    } catch (e) { status($("st-ia"), e.message, "erro"); }
    trava($("b-ia"), $("b-ia-txt"), false, "Gerar com IA");
  };

  // ---------- refazer a busca de uma coleção existente a partir do pedido (mantém seleção e textos)
  $("b-refazer").onclick = async () => {
    const pedido = $("pedido").value.trim();
    if (!pedido) return status($("st-ia"), "Esta coleção não tem o pedido original salvo. Escreva o pedido acima e clique em <b>Refazer busca</b>.", "erro");
    trava($("b-refazer"), $("b-refazer-txt"), true, "Enviando…");
    status($("st-ia"), ""); $("criterios").innerHTML = "";
    try {
      const r = await disparaIA({ pedido, ref: novoRef(), modo: "filtros" }, $("b-refazer-txt"));
      $("criterios").innerHTML = chipsFiltros(r.filtros);
      resultados = ordenar(r.ids.filter((i) => FILMES.has(i)));
      const novos = resultados.filter((i) => !selecionados.has(i));
      resultados = [...novos, ...resultados.filter((i) => selecionados.has(i))];
      status($("st-ia"), `${resultados.length} filmes encontrados: ${resultados.length - novos.length} já estão na coleção e ${novos.length} ${novos.length === 1 ? "é novo" : "são novos"} (aparecem primeiro, desmarcados). Marque os que quiser incluir e publique.${r.aviso ? "\n" + esc(r.aviso) : ""}`, "ok");
      aba = "res"; desenha();
    } catch (e) { status($("st-ia"), e.message, "erro"); }
    trava($("b-refazer"), $("b-refazer-txt"), false, "Refazer busca");
  };

  // ---------- sugerir textos com IA (título, descrição e texto de abertura)
  $("b-textos").onclick = async () => {
    const ids = ordenar(selecionados).slice(0, 200);
    if (!ids.length) return status($("st-textos"), "Selecione alguns filmes antes de pedir os textos.", "erro");
    trava($("b-textos"), $("b-textos-txt"), true, "Enviando…");
    status($("st-textos"), "");
    try {
      const r = await disparaIA({ pedido: $("pedido").value.trim().slice(0, 500), ref: novoRef(), modo: "textos", filmes: ids.join(",") }, $("b-textos-txt"));
      const campos = ["c-titulo", "c-descricao", "c-texto", "c-slug"];
      const antes = campos.map((i) => $(i).value);
      $("c-titulo").value = r.titulo || ""; $("c-descricao").value = r.descricao || ""; $("c-texto").value = r.texto || "";
      if (!slugManual) $("c-slug").value = slugify(r.titulo || "");
      const aviso = selecionados.size > 200 ? "Textos sugeridos a partir dos 200 primeiros filmes." : "Título, descrição e texto preenchidos. Revise antes de publicar.";
      status($("st-textos"), aviso + (antes.some(Boolean) ? ' <a href="#" id="desfazer-textos">Desfazer</a>' : ""), "ok");
      const d = $("desfazer-textos");
      if (d) d.onclick = (e) => { e.preventDefault(); campos.forEach((i, k) => ($(i).value = antes[k])); status($("st-textos"), "Textos anteriores restaurados."); };
    } catch (e) { status($("st-textos"), e.message, "erro"); }
    trava($("b-textos"), $("b-textos-txt"), false, "Sugerir textos com IA");
  };

  // ---------- busca manual no catálogo (sem IA)
  $("b-buscar").onclick = () => {
    const termos = norm($("busca").value).split(/\s+/).filter(Boolean);
    const de = +$("f-de").value || 0, ate = +$("f-ate").value || 0;
    if (!termos.length && !de && !ate) return;
    resultados = ordenar([...FILMES.values()].filter((f) =>
      (!de || f.a >= de) && (!ate || (f.a && f.a <= ate)) && termos.every((t) => f.texto.includes(t))).map((f) => f.id));
    status($("st-ia"), `${resultados.length} filmes na busca${resultados.length > 600 ? " (mostrando os 600 primeiros)" : ""}. Clique para marcar.`);
    aba = "res"; desenha();
  };
  $("busca").addEventListener("keydown", (e) => { if (e.key === "Enter") $("b-buscar").click(); });

  // ---------- coleção existente
  function leMd(texto) {
    const m = texto.match(/^---\s*\n([\s\S]*?)\n---\s*\n?([\s\S]*)$/);
    const meta = {}; let chave = null;
    for (const linha of (m ? m[1] : "").split("\n")) {
      const item = linha.match(/^\s*-\s+(.*)$/);
      if (item && chave) { if (!Array.isArray(meta[chave])) meta[chave] = meta[chave] ? [meta[chave]] : []; meta[chave].push(item[1].trim()); }
      else if (linha.includes(":")) { const i = linha.indexOf(":"); chave = linha.slice(0, i).trim().toLowerCase(); meta[chave] = linha.slice(i + 1).trim(); }
    }
    let ids = meta.filmes || [];
    if (typeof ids === "string") ids = ids.split(/[,\s]+/).filter(Boolean);
    return { meta, ids, corpo: m ? m[2].trim() : texto };
  }
  $("escolha").onchange = async () => {
    const nome = $("escolha").value;
    selecionados = new Set(); resultados = []; capas = []; slugManual = false; criada = null;
    ["c-titulo", "c-slug", "c-descricao", "c-texto", "c-capa", "pedido"].forEach((i) => ($(i).value = ""));
    $("c-data").value = hoje(); $("criterios").innerHTML = ""; status($("st-ia"), ""); status($("st-textos"), "");
    if (nome) {
      try {
        const md = await gh(`/repos/${REPO}/contents/${PASTA}/${encodeURIComponent(nome)}.md?ref=main`, { bruto: true });
        const { meta, ids, corpo } = leMd(md);
        const fora = ids.filter((i) => !FILMES.has(i));
        selecionados = new Set(ids.filter((i) => FILMES.has(i))); resultados = ordenar(selecionados);
        $("c-titulo").value = meta.titulo || ""; $("c-slug").value = nome; slugManual = true;
        $("c-descricao").value = meta.descricao || ""; $("c-texto").value = corpo; $("c-data").value = meta.data || hoje();
        $("pedido").value = meta.pedido || ""; criada = meta.criada || null;
        capas = [].concat(meta.capa || []).filter((i) => FILMES.has(i) && selecionados.has(i)).slice(0, MAX_CAPAS); mostraCapa();
        if (fora.length) status($("st-ia"), `${fora.length} filme(s) desta coleção não estão mais no catálogo e vão sair ao publicar: ${esc(fora.join(", "))}.`, "erro");
      } catch (e) { status($("st-ia"), e.message, "erro"); }
    }
    $("b-deletar").hidden = !nome; $("b-refazer").hidden = !nome;
    aba = nome ? "sel" : "res"; desenha();
  };
  $("c-titulo").addEventListener("input", () => { if (!slugManual) $("c-slug").value = slugify($("c-titulo").value); });
  $("c-slug").addEventListener("input", () => { slugManual = !!$("c-slug").value; });

  // ---------- publicar (grava o .md na main pela API; a Action "Páginas das coleções" gera as páginas)
  $("b-publicar").onclick = async () => {
    const titulo = $("c-titulo").value.trim(), nome = slugify($("c-slug").value || titulo);
    const ids = ordenar(selecionados);
    if (!titulo) return status($("st-salvar"), "Dê um título à coleção.", "erro");
    if (!ids.length) return status($("st-salvar"), "Selecione pelo menos um filme.", "erro");
    const limpa = (t) => String(t || "").replace(/\s+/g, " ").trim();
    const linhas = ["---", `titulo: ${limpa(titulo)}`, `data: ${$("c-data").value || hoje()}`,
      `criada: ${($("escolha").value && criada) || new Date().toISOString().slice(0, 19) + "Z"}`];
    if (limpa($("c-descricao").value)) linhas.push(`descricao: ${limpa($("c-descricao").value)}`);
    const cs = capas.filter((i) => FILMES.has(i) && selecionados.has(i));
    if (cs.length === 1) linhas.push(`capa: ${cs[0]}`);
    else if (cs.length > 1) linhas.push("capa:", ...cs.map((i) => `  - ${i}`));
    if (limpa($("pedido").value)) linhas.push(`pedido: ${limpa($("pedido").value)}`);
    linhas.push("filmes:", ...ids.map((i) => `  - ${i}`), "---");
    const texto = $("c-texto").value.trim();
    const conteudo = linhas.join("\n") + "\n" + (texto ? texto + "\n" : "");
    const caminho = `/repos/${REPO}/contents/${PASTA}/${nome}.md`;
    // endereço trocado numa coleção que já existe: renomeia (grava a nova e apaga a antiga), em vez de criar uma cópia
    const antigo = $("escolha").value, renomeia = !!antigo && antigo !== nome;
    if (renomeia && !confirm(`O endereço muda de "${antigo}" para "${nome}". A coleção é renomeada (o endereço antigo deixa de existir). Continuar?`)) return;
    const botao = $("b-publicar");
    botao.disabled = true; botao.classList.add("girando");
    try {
      const atual = await gh(caminho + "?ref=main");
      if (!atual.naoExiste && $("escolha").value !== nome && !confirm(`Já existe a coleção "${nome}". Substituir?`)) throw new Error("Nada foi publicado.");
      status($("st-salvar"), "Publicando…");
      await gh(caminho, { metodo: "PUT", corpo: {
        message: `Coleção: ${nome}`, content: b64(conteudo), branch: "main", ...(atual.sha ? { sha: atual.sha } : {}),
      } });
      if (renomeia) {
        const velho = await gh(`/repos/${REPO}/contents/${PASTA}/${antigo}.md?ref=main`);
        if (!velho.naoExiste) await gh(`/repos/${REPO}/contents/${PASTA}/${antigo}.md`, { metodo: "DELETE", corpo: { message: `Coleção renomeada: ${antigo} → ${nome}`, sha: velho.sha, branch: "main" } });
        [...$("escolha").options].find((o) => o.value === antigo)?.remove();
      }
      if (![...$("escolha").options].some((o) => o.value === nome)) $("escolha").insertAdjacentHTML("beforeend", `<option value="${esc(nome)}">${esc(nome)}</option>`);
      $("escolha").value = nome; $("c-slug").value = nome; slugManual = true;
      $("b-deletar").hidden = false; $("b-refazer").hidden = false;
      status($("st-salvar"), `Publicada (${ids.length} filmes). Em cerca de 2 minutos estará em <a href="colecoes/${nome}/" target="_blank" rel="noopener">/colecoes/${nome}/</a>.`, "ok");
    } catch (e) { status($("st-salvar"), e.message, "erro"); }
    botao.disabled = false; botao.classList.remove("girando");
  };

  // ---------- deletar (apaga o .md da main pela API; fica no histórico do git)
  $("b-deletar").onclick = async () => {
    const nome = $("escolha").value;
    if (!nome) return;
    if (!confirm(`Deletar a coleção "${nome}"? Ela sai do site em cerca de 2 minutos.`)) return;
    const caminho = `/repos/${REPO}/contents/${PASTA}/${nome}.md`;
    const botao = $("b-deletar");
    botao.disabled = true; botao.classList.add("girando");
    try {
      const atual = await gh(caminho + "?ref=main");
      if (atual.naoExiste) throw new Error(`A coleção "${nome}" não existe mais.`);
      await gh(caminho, { metodo: "DELETE", corpo: { message: `Coleção removida: ${nome}`, sha: atual.sha, branch: "main" } });
      [...$("escolha").options].find((o) => o.value === nome)?.remove();
      $("escolha").value = ""; await $("escolha").onchange();
      status($("st-salvar"), `Coleção "${esc(nome)}" deletada. Em cerca de 2 minutos sai do site.`, "ok");
    } catch (e) { status($("st-salvar"), e.message, "erro"); }
    botao.disabled = false; botao.classList.remove("girando");
  };

  window.brfilmsCofre.pronto((t) => { token = t; inicia(); });
})();
