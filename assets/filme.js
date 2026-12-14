// página de cada filme (filme/<id>/): compartilhar e, no aparelho marcado, o link do Plex
(() => {
  const art = document.querySelector(".filme-pagina");
  if (!art) return;
  const id = art.dataset.id;
  brfilms.compartilha(art.querySelector(".compartilha"), () => ({ url: `filme/${id}/`, texto: document.title }));
  // pôster que não abre vira o cartão sem pôster
  const img = art.querySelector(".poster img");
  img?.addEventListener("error", () => {
    const p = img.parentNode;
    p.classList.add("falta");
    p.innerHTML = `<b>${p.dataset.t}</b><span>${p.dataset.a}</span>`;
  });
  if (brfilms.temPlex()) fetch("data/plex.json", { cache: "no-cache" }).then((r) => r.json()).then((plex) => {
    const u = brfilms.plexUrl(plex, id);
    if (!u) return;
    const a = document.createElement("a");
    Object.assign(a, { className: "passo", target: "_blank", rel: "noopener", href: u, textContent: "Plex ↗" });
    art.querySelector(".ficha-links").prepend(a);
  }).catch(() => {});
})();
