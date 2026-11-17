(function () {
  "use strict";

  const painel = document.querySelector(".painel-deck");
  const form = document.getElementById("form-cartas");
  if (!painel || !form) return;

  const csrf = form.querySelector("input[name=csrfmiddlewaretoken]").value;
  const aviso = document.getElementById("aviso");
  const previa = document.getElementById("previa");
  const listaCartas = document.getElementById("deck-cartas");
  let noDeck = {};

  // ---------- Avisos rápidos ----------
  let tempoAviso;
  function avisar(texto, erro, desfazer) {
    aviso.textContent = texto;
    if (desfazer) {
      const botao = document.createElement("button");
      botao.type = "button";
      botao.textContent = "Desfazer";
      botao.addEventListener("click", () => { aviso.hidden = true; alterar(desfazer); });
      aviso.appendChild(botao);
    }
    aviso.classList.toggle("erro", Boolean(erro));
    aviso.hidden = false;
    clearTimeout(tempoAviso);
    tempoAviso = setTimeout(() => { aviso.hidden = true; }, desfazer ? 5000 : 2200);
  }

  // ---------- Símbolos de mana (mesma lógica do filtro do Django) ----------
  function mana(custo) {
    const fragmento = document.createDocumentFragment();
    (custo.match(/\{[^}]+\}/g) || []).forEach((bruto) => {
      const simbolo = bruto.slice(1, -1);
      const cores = "WUBRG".split("").filter((c) => simbolo.includes(c));
      const span = document.createElement("span");
      span.className = "mana mana-" + (cores.length === 1 ? cores[0] : cores.length ? "hibrido" : simbolo === "C" ? "C" : "generico");
      span.textContent = simbolo.replace("/P", "").replace("/", "");
      fragmento.appendChild(span);
    });
    return fragmento;
  }

  // ---------- Adicionar / remover ----------
  let ocupado = false;
  async function alterar(op) {
    // Um pedido por vez: evita que um toque duplo tire duas cartas
    if (ocupado) return;
    ocupado = true;
    const dados = new FormData();
    dados.append("op", op);
    const [acao, cartaId] = op.split(":");
    try {
      const resposta = await fetch(form.action, {
        method: "POST",
        body: dados,
        headers: { "X-CSRFToken": csrf, "X-Requested-With": "fetch" },
      });
      if (!resposta.ok) throw new Error(resposta.status);
      const json = await resposta.json();
      document.getElementById("deck-cabecalho").innerHTML = json.html.cabecalho;
      listaCartas.innerHTML = json.html.cartas;
      document.getElementById("deck-analise").innerHTML = json.html.analise;
      document.getElementById("texto-exportacao").value = json.exportacao;
      document.getElementById("exportar").disabled = !json.tem_cartas;
      noDeck = json.no_deck;
      atualizarResultados();
      const podeDesfazer = json.ok && (acao === "excluir" || acao === "remover");
      avisar(json.mensagem, !json.ok, podeDesfazer ? "adicionar:" + cartaId : null);
    } catch (erro) {
      avisar("Não consegui salvar. Confira a conexão e tente de novo.", true);
    } finally {
      // Pequena pausa: a lista acabou de mudar de lugar embaixo do dedo
      setTimeout(() => { ocupado = false; }, 350);
    }
  }

  form.addEventListener("submit", (evento) => {
    const botao = evento.submitter;
    if (!botao || botao.name !== "op") return;
    evento.preventDefault();
    alterar(botao.value);
  });

  // ---------- Busca de cartas ----------
  const busca = document.getElementById("busca");
  const resultados = document.getElementById("resultados");
  const soIdentidade = document.getElementById("so-identidade");
  let espera;
  let pedidoAtual = 0;

  function atualizarResultados() {
    resultados.querySelectorAll("[data-id]").forEach((item) => {
      const qtd = noDeck[item.dataset.id] || 0;
      const selo = item.querySelector(".no-deck");
      selo.textContent = qtd ? (qtd > 1 ? qtd + " no deck" : "no deck") : "";
    });
  }

  function mostrar(cartas) {
    resultados.innerHTML = "";
    if (!cartas.length) {
      const vazio = document.createElement("li");
      vazio.className = "sem-resultado";
      vazio.textContent = "Nenhuma carta encontrada.";
      resultados.appendChild(vazio);
    }
    cartas.forEach((carta) => {
      noDeck[carta.id] = carta.no_deck;
      const item = document.createElement("li");
      const botao = document.createElement("button");
      botao.type = "button";
      botao.dataset.id = carta.id;
      botao.className = "resultado";

      const imagem = document.createElement("img");
      imagem.src = carta.imagem;
      imagem.alt = "";
      imagem.loading = "lazy";

      const texto = document.createElement("span");
      texto.className = "texto";
      const nome = document.createElement("span");
      nome.className = "nome";
      nome.textContent = carta.nome;
      const tipo = document.createElement("span");
      tipo.className = "tipo";
      tipo.textContent = carta.tipo;
      texto.append(nome, tipo);

      const lado = document.createElement("span");
      lado.className = "lado";
      lado.appendChild(mana(carta.custo));
      if (carta.banida) {
        const marca = document.createElement("span");
        marca.className = "marca";
        marca.textContent = "banida";
        lado.appendChild(marca);
      }
      const selo = document.createElement("span");
      selo.className = "no-deck";
      lado.appendChild(selo);

      botao.append(imagem, texto, lado);
      botao.addEventListener("click", () => alterar("adicionar:" + carta.id));
      item.appendChild(botao);
      resultados.appendChild(item);
    });
    atualizarResultados();
    resultados.hidden = false;
  }

  async function buscar() {
    const termo = busca.value.trim();
    if (termo.length < 2) { resultados.hidden = true; return; }
    const numero = ++pedidoAtual;
    const url = busca.dataset.url + "&q=" + encodeURIComponent(termo) + (soIdentidade.checked ? "&identidade=1" : "");
    try {
      const json = await (await fetch(url, { headers: { "X-Requested-With": "fetch" } })).json();
      if (numero === pedidoAtual) mostrar(json.cartas);
    } catch (erro) {
      avisar("Não consegui buscar agora.", true);
    }
  }

  busca.addEventListener("input", () => { clearTimeout(espera); espera = setTimeout(buscar, 200); });
  soIdentidade.addEventListener("change", buscar);
  busca.addEventListener("keydown", (evento) => {
    if (evento.key === "Escape") { busca.value = ""; resultados.hidden = true; }
    if (evento.key === "Enter") {
      evento.preventDefault();
      const primeiro = resultados.querySelector("[data-id]");
      if (primeiro) primeiro.click();
    }
  });
  document.addEventListener("click", (evento) => {
    if (!evento.target.closest(".busca-cartas")) resultados.hidden = true;
  });
  busca.addEventListener("focus", () => { if (resultados.children.length && busca.value.trim().length >= 2) resultados.hidden = false; });

  // ---------- Abas (no celular) ----------
  function irPara(aba) {
    painel.dataset.aba = aba;
    document.querySelectorAll(".abas [data-aba]").forEach((botao) => {
      botao.setAttribute("aria-selected", String(botao.dataset.aba === aba));
    });
  }
  document.querySelectorAll(".abas [data-aba]").forEach((botao) => {
    botao.addEventListener("click", () => irPara(botao.dataset.aba));
  });
  document.addEventListener("click", (evento) => {
    const alvo = evento.target.closest("[data-ir-aba]");
    if (!alvo) return;
    irPara(alvo.dataset.irAba);
    document.querySelector(".abas").scrollIntoView({ behavior: "smooth" });
  });

  // ---------- Lista ou imagens ----------
  function modo(nome) {
    listaCartas.className = "modo-" + nome;
    document.querySelectorAll("[data-modo]").forEach((botao) => {
      botao.setAttribute("aria-pressed", String(botao.dataset.modo === nome));
    });
    try { localStorage.setItem("modo-deck", nome); } catch (erro) { /* sem armazenamento */ }
  }
  document.querySelectorAll("[data-modo]").forEach((botao) => {
    botao.addEventListener("click", () => modo(botao.dataset.modo));
  });
  try { modo(localStorage.getItem("modo-deck") || "lista"); } catch (erro) { modo("lista"); }

  // ---------- Ver a carta grande ----------
  document.addEventListener("click", (evento) => {
    const botao = evento.target.closest("button.imagem");
    if (!botao || !botao.dataset.imagem) return;
    const imagem = previa.querySelector("img");
    imagem.src = botao.dataset.imagem;
    imagem.alt = botao.dataset.nome;
    previa.showModal();
  });
  previa.addEventListener("click", (evento) => {
    if (evento.target === previa || evento.target.closest("[data-fechar]")) previa.close();
  });

  // ---------- Copiar lista ----------
  document.getElementById("exportar").addEventListener("click", async () => {
    const texto = document.getElementById("texto-exportacao").value;
    try {
      await navigator.clipboard.writeText(texto);
      avisar("Lista copiada. Cole no Moxfield, Arena ou onde quiser.");
    } catch (erro) {
      avisar("Não consegui copiar automaticamente.", true);
    }
  });
})();
