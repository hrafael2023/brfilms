// brfilms — login do admin (igual ao do brstamps). O token do GitHub fica guardado CRIPTOGRAFADO neste navegador
// (localStorage): a chave sai da senha por PBKDF2-SHA256 (600 mil iterações, sal aleatório) e cifra
// o token com AES-GCM. A senha nunca é guardada; sem ela, o token salvo não serve para nada.
// Depois do login, o token fica só nesta aba (sessionStorage) até fechar a aba ou clicar em "Sair".
// Uso nas páginas: brfilmsCofre.pronto((token) => …); brfilmsCofre.novoToken(msg) quando o token falha.
(() => {
  const COFRE = "brfilms-admin-cofre";      // {v, iter, sal, iv, dado} em base64
  const SESSAO = "brfilms-admin-sessao";    // token aberto, só nesta aba
  const ANTIGO = "brfilms-gh-token";   // token que o site já usa (Trocar pôster, Atualizar): oferece usá-lo
  const ITER = 600000;
  const $ = (id) => document.getElementById(id);
  const ls = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) { return null; } };
  const ss = (k, v) => { try { if (v === undefined) return sessionStorage.getItem(k); v === null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, v); } catch (e) { return null; } };
  const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)));
  const deB64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

  async function chave(senha, sal, iter) {
    const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(senha), "PBKDF2", false, ["deriveKey"]);
    return crypto.subtle.deriveKey({ name: "PBKDF2", salt: sal, iterations: iter, hash: "SHA-256" },
      base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  }
  async function tranca(token, senha) {
    const sal = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
    const dado = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await chave(senha, sal, ITER), new TextEncoder().encode(token));
    ls(COFRE, JSON.stringify({ v: 1, iter: ITER, sal: b64(sal), iv: b64(iv), dado: b64(dado) }));
  }
  async function destranca(senha) {
    const c = JSON.parse(ls(COFRE));
    const k = await chave(senha, deB64(c.sal), c.iter);
    const aberto = await crypto.subtle.decrypt({ name: "AES-GCM", iv: deB64(c.iv) }, k, deB64(c.dado));   // senha errada: erro
    return new TextDecoder().decode(aberto);
  }

  let aoEntrar = null;
  const repo = () => document.body.dataset.repo;
  async function confereToken(token) {
    const r = await fetch(`https://api.github.com/repos/${repo()}`, { headers: { Authorization: "Bearer " + token, Accept: "application/vnd.github+json" }, cache: "no-store" });
    if (r.status === 401) throw new Error("Token inválido ou expirado.");
    if (!r.ok) throw new Error("O token não enxerga o repositório " + repo() + ".");
  }
  function entra(token) {
    ss(SESSAO, token);
    $("config").hidden = true; $("app").hidden = false;
    aoEntrar && aoEntrar(token);
  }
  function tela(modo, msg) {   // "login" | "novo" (token + senha) | "migra" (só criar a senha)
    $("app").hidden = true; $("config").hidden = false;
    $("cfg-login").hidden = modo !== "login";
    $("cfg-novo").hidden = modo === "login";
    $("cfg-token-bloco").hidden = modo !== "novo";
    $("cfg-titulo-novo").textContent = modo === "migra" ? "Crie uma senha para o admin" : "Configurar o admin";
    $("cfg-status").innerHTML = msg || "";
    $("cfg-status").className = "status" + (msg ? " erro" : "");
    setTimeout(() => (modo === "login" ? $("cfg-senha") : modo === "novo" ? $("cfg-token") : $("cfg-nova")).focus(), 0);
  }
  const ocupado = (b, sim, txt) => { b.disabled = sim; if (txt) b.textContent = txt; };

  function liga() {
    $("cfg-entrar").onclick = async () => {
      const senha = $("cfg-senha").value;
      if (!senha) return;
      ocupado($("cfg-entrar"), true, "Abrindo…");
      try { const token = await destranca(senha); $("cfg-senha").value = ""; entra(token); }
      catch (e) { tela("login", "Senha incorreta."); }
      ocupado($("cfg-entrar"), false, "Entrar");
    };
    $("cfg-senha").addEventListener("keydown", (e) => { if (e.key === "Enter") $("cfg-entrar").click(); });
    $("cfg-salvar").onclick = async () => {
      const migra = $("cfg-token-bloco").hidden;
      const token = migra ? ls(ANTIGO) : $("cfg-token").value.trim();
      const senha = $("cfg-nova").value, conf = $("cfg-conf").value;
      if (!token) return tela("novo", "Cole o token do GitHub.");
      if (senha.length < 8) return tela(migra ? "migra" : "novo", "A senha precisa ter pelo menos 8 caracteres.");
      if (senha !== conf) return tela(migra ? "migra" : "novo", "As duas senhas não são iguais.");
      ocupado($("cfg-salvar"), true, "Verificando…");
      try {
        await confereToken(token);
        await tranca(token, senha);
        // o token simples continua lá: o "Trocar pôster" do site usa
        ["cfg-token", "cfg-nova", "cfg-conf"].forEach((i) => ($(i).value = ""));
        entra(token);
      } catch (e) { tela(migra ? "migra" : "novo", e.message); }
      ocupado($("cfg-salvar"), false, "Salvar e entrar");
    };
    $("cfg-esqueci").onclick = (e) => {
      e.preventDefault();
      if (!confirm("Apagar o token salvo neste navegador? Você vai precisar colar o token do GitHub e criar uma senha nova.")) return;
      ls(COFRE, null); ss(SESSAO, null); tela("novo");
    };
    // botões do topo das páginas: "Sair" (fecha a sessão) e "Trocar token" (apaga tudo)
    const trocar = $("trocar-token");
    if (trocar) {
      trocar.onclick = () => {
        if (!confirm("Apagar o token salvo neste navegador e configurar de novo?")) return;
        ls(COFRE, null); ls(ANTIGO, null); ss(SESSAO, null); tela("novo");
      };
      const sair = document.createElement("button");
      sair.id = "sair"; sair.type = "button"; sair.textContent = "Sair";
      sair.onclick = () => { ss(SESSAO, null); tela("login"); };
      trocar.after(sair);   // canto direito: Trocar token, Sair
    }
  }

  window.brfilmsCofre = {
    pronto(fn) {
      aoEntrar = fn;
      liga();
      const sessao = ss(SESSAO);
      if (sessao) return entra(sessao);
      if (ls(COFRE)) return tela("login");
      if (ls(ANTIGO)) return tela("migra");
      tela("novo");
    },
    novoToken(msg) { ls(COFRE, null); ss(SESSAO, null); tela("novo", msg); },
  };
})();
