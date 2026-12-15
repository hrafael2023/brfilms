// brfilms — peças usadas na ficha (app.js) e na página de cada filme (filme.js)
window.brfilms = (() => {
  // ---------- topo: menu do celular e busca ----------
  document.addEventListener("DOMContentLoaded", () => {
    // menu do celular (<details>, como no brstamps): fecha ao tocar fora ou com Esc
    const movel = document.querySelector(".menu-movel");
    if (movel) {
      document.addEventListener("click", (e) => { if (movel.open && !movel.contains(e.target)) movel.open = false; });
      document.addEventListener("keydown", (e) => { if (e.key === "Escape") movel.open = false; });
    }
    // no catálogo, a busca do topo filtra na hora (espelha o campo da página); nas outras páginas, leva ao catálogo
    const form = document.getElementById("busca-topo"), campo = document.getElementById("q-topo"), q = document.getElementById("q");
    if (form && campo && q && document.documentElement.classList.contains("pg-catalogo")) {
      campo.value = new URLSearchParams(location.search).get("q") || "";
      campo.addEventListener("input", () => { q.value = campo.value; q.dispatchEvent(new Event("input")); });
      q.addEventListener("input", (e) => { if (e.isTrusted) campo.value = q.value; });
      form.addEventListener("submit", (e) => { e.preventDefault(); campo.blur(); });
    }
  });

  // ---------- Configurações (ícone no alto à direita, painel lateral), como no brstamps ----------
  document.addEventListener("DOMContentLoaded", () => {
    const painel = document.getElementById("ajustes"), abre = document.getElementById("ajustes-abre");
    if (!painel || !abre) return;
    abre.addEventListener("click", () => { painel.showModal(); abre.setAttribute("aria-expanded", "true"); });
    painel.addEventListener("close", () => abre.setAttribute("aria-expanded", "false"));
    document.getElementById("ajustes-x").addEventListener("click", () => painel.close());
    // clique no fundo escuro (fora do painel) fecha; a área vazia do próprio painel, não
    painel.addEventListener("click", (e) => {
      if (e.target !== painel) return;
      const r = painel.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) painel.close();
    });
    // modo escuro: o padrão é sempre o claro (mesmo com o sistema no escuro); só liga pela chave, e a escolha fica salva
    const chave = document.getElementById("aj-tema"), raiz = document.documentElement;
    const mostra = () => chave.setAttribute("aria-checked", String(raiz.dataset.tema === "escuro"));
    chave.addEventListener("click", () => {
      const escuro = raiz.dataset.tema !== "escuro";
      if (escuro) raiz.dataset.tema = "escuro"; else delete raiz.dataset.tema;
      try { localStorage.setItem("brfilms-tema", escuro ? "escuro" : "claro"); } catch (e) {}
      mostra();
    });
    mostra();
    // página de filme (sem app.js): Sem pôster abre o catálogo filtrado; Atualizar só no app
    if (!window.brfilmsApp) {
      document.getElementById("f-sem")?.addEventListener("click", () => { location.href = "catalogo/?sem=1"; });
      document.getElementById("atualizar-abre")?.remove();
    }
  });

  // ---------- app instalável (PWA, como no Music BR) ----------
  if ("serviceWorker" in navigator) addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
  // o navegador avisa quando dá para instalar: mostra o botão "Instalar" no topo
  let pedidoInstalar = null;
  const btnInstalar = () => document.getElementById("instalar");
  addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    pedidoInstalar = e;
    if (btnInstalar()) btnInstalar().hidden = false;
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest("#instalar") || !pedidoInstalar) return;
    pedidoInstalar.prompt();
    pedidoInstalar.userChoice.then(() => { pedidoInstalar = null; btnInstalar().hidden = true; });
  });
  addEventListener("appinstalled", () => { if (btnInstalar()) btnInstalar().hidden = true; });

  // botão Compartilhar (como no brstamps): painel do sistema quando existe (celular, Safari);
  // senão, a lista com Copiar link e as redes. dados() -> {url, texto, img}
  function compartilha(comp, dados) {
    if (!comp) return;
    const botao = comp.querySelector(".ficha-compartilhar"), painel = comp.querySelector(".compartilha-painel");
    const copiar = comp.querySelector(".compartilha-copiar"), rotulo = copiar.textContent;
    const abre = (sim) => { painel.hidden = !sim; botao.setAttribute("aria-expanded", String(sim)); };
    comp.fecha = () => abre(false);
    const atual = () => { const d = dados(); return d && { ...d, url: new URL(d.url, document.baseURI).href }; };
    botao.addEventListener("click", async () => {
      const d = atual();
      if (!d) return;
      if (navigator.share && matchMedia("(pointer: coarse)").matches) {
        try { await navigator.share({ title: d.texto, url: d.url }); } catch (e) {}
        return;
      }
      const u = encodeURIComponent(d.url), t = encodeURIComponent(d.texto);
      const links = {
        whatsapp: `https://wa.me/?text=${t}%20${u}`,
        facebook: `https://www.facebook.com/sharer/sharer.php?u=${u}`,
        x: `https://x.com/intent/post?text=${t}&url=${u}`,
        bluesky: `https://bsky.app/intent/compose?text=${t}%20${u}`,
        email: `mailto:?subject=${t}&body=${u}`,
      };
      painel.querySelectorAll("a[data-rede]").forEach((a) => { a.href = links[a.dataset.rede]; });
      abre(painel.hidden);
    });
    copiar.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(atual().url); copiar.textContent = "Link copiado"; } catch (e) {}
      setTimeout(() => { copiar.textContent = rotulo; abre(false); }, 1200);
    });
    painel.addEventListener("click", (e) => { if (e.target.closest("a")) abre(false); });
    document.addEventListener("click", (e) => { if (!painel.hidden && !comp.contains(e.target)) abre(false); });
    comp.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !painel.hidden) { e.preventDefault(); e.stopPropagation(); abre(false); botao.focus(); }
    });
  }

  // link do Plex só aparece no aparelho marcado com ?plex=1 (e some com ?plex=0)
  const p = new URLSearchParams(location.search).get("plex");
  if (p === "1") localStorage.setItem("plex", "1");
  if (p === "0") localStorage.removeItem("plex");
  const temPlex = () => !!localStorage.getItem("plex");
  // celular: o watch.plex.tv abre o app do Plex (ou plex://, se o filme não tem página lá); computador: o app.plex.tv
  function plexUrl(plex, id) {
    const k = plex?.filmes?.[id];
    if (!k) return null;
    const slug = plex.watch?.[id];
    if (matchMedia("(pointer: coarse)").matches) {
      if (slug) return `https://watch.plex.tv/movie/${slug}`;
      // TESTE: só o Vampiro Carioca usa o link do app.plex.tv no celular
      if (id === "vampiro-carioca-2010") return `https://app.plex.tv/desktop/#!/server/${plex.servidor}/details?key=${encodeURIComponent("/library/metadata/" + k)}`;
      // sem página no watch.plex.tv: link direto do app (plex://, não documentado pelo Plex)
      return `plex://preplay/?metadataKey=${encodeURIComponent("/library/metadata/" + k)}&metadataType=1&server=${plex.servidor}`;
    }
    return `https://app.plex.tv/desktop/#!/server/${plex.servidor}/details?key=${encodeURIComponent("/library/metadata/" + k)}`;
  }
  // botão preto "▶ Assistir no Plex" (antes da sinopse), como o Buscar da home
  function botaoPlex(plex, id) {
    const u = plexUrl(plex, id);
    return u ? `<a class="assistir"${u.startsWith("plex:") ? "" : ' target="_blank" rel="noopener"'} href="${u.replace(/"/g, "&quot;")}"><span aria-hidden="true">▶</span> Assistir no Plex</a>` : "";
  }
  return { compartilha, temPlex, plexUrl, botaoPlex };
})();
