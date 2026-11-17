(function () {
  "use strict";

  // ---------- Erros de formulário: abre as seções com erro e mostra o resumo ----------
  const resumoErros = document.getElementById("resumo-erros");
  if (resumoErros) {
    document.querySelectorAll(".com-erro").forEach((campo) => {
      const secao = campo.closest("details");
      if (secao) secao.open = true;
    });
    resumoErros.scrollIntoView({ block: "center" });
    resumoErros.focus({ preventScroll: true });
  }

  // ---------- Games: resumo no título e play/draw sugerido ----------
  const games = Array.from(document.querySelectorAll("details.game"))
    .filter((el) => el.querySelector("input[name$='-resultado']"));
  const ROTULOS = { V: "Vitória", D: "Derrota", E: "Empate" };

  function resultadoDe(game) {
    const marcado = game.querySelector("input[name$='-resultado']:checked");
    return marcado ? marcado.value : null;
  }

  function partidaDecidida(ate) {
    let v = 0, d = 0;
    for (let i = 0; i <= ate; i++) {
      const r = resultadoDe(games[i]);
      if (r === "V") v++;
      if (r === "D") d++;
    }
    return v >= 2 || d >= 2;
  }

  games.forEach((game, i) => {
    // Se o play/draw já veio preenchido (edição), não mexe nele
    if (game.querySelector("input[name$='-comecei_jogando']:checked")) game.dataset.manual = "1";
    game.querySelectorAll("input[name$='-comecei_jogando']").forEach((radio) => {
      radio.addEventListener("change", () => { game.dataset.manual = "1"; });
    });

    game.querySelectorAll("input[name$='-resultado']").forEach((radio) => {
      radio.addEventListener("change", () => {
        const etiqueta = game.querySelector("[data-resumo]");
        if (etiqueta) {
          etiqueta.textContent = ROTULOS[radio.value] || "";
          etiqueta.className = "etiqueta " + radio.value;
        }

        const proximo = games[i + 1];
        if (!proximo) return;
        // Em Duel Commander quem perdeu escolhe, e quase sempre escolhe começar jogando
        if (!proximo.dataset.manual && radio.value !== "E") {
          const valor = radio.value === "D" ? "True" : "False";
          const alvo = proximo.querySelector(`input[name$='-comecei_jogando'][value='${valor}']`);
          if (alvo) alvo.checked = true;
        }
        if (!partidaDecidida(i)) proximo.open = true;
      });
    });
  });

  // ---------- Partida de torneio usa o deck do torneio: esconde o campo ----------
  const torneio = document.querySelector("select[name='torneio']");
  const campoDeck = document.querySelector("[data-campo='deck']");
  if (torneio && campoDeck) {
    const alternar = () => { campoDeck.hidden = Boolean(torneio.value); };
    torneio.addEventListener("change", alternar);
    alternar();
  }

  // ---------- Sugestões de comandantes vindas da Scryfall ----------
  const lista = document.getElementById("lista-comandantes");
  if (!lista) return;
  const conhecidos = new Set(Array.from(lista.options).map((o) => o.value.toLowerCase()));
  let espera;
  let ultimaBusca = "";

  document.querySelectorAll("input[data-scryfall]").forEach((campo) => {
    campo.addEventListener("input", () => {
      clearTimeout(espera);
      const termo = campo.value.trim();
      if (termo.length < 3 || termo === ultimaBusca) return;
      espera = setTimeout(async () => {
        ultimaBusca = termo;
        try {
          const url = "https://api.scryfall.com/cards/search?order=edhrec&q=" +
            encodeURIComponent("is:commander " + termo);
          const resposta = await fetch(url, { headers: { Accept: "application/json" } });
          if (!resposta.ok) return;
          const dados = await resposta.json();
          dados.data.slice(0, 15).forEach((carta) => {
            const chave = carta.name.toLowerCase();
            if (conhecidos.has(chave)) return;
            conhecidos.add(chave);
            const opcao = document.createElement("option");
            opcao.value = carta.name;
            lista.appendChild(opcao);
          });
        } catch (erro) {
          // Sem internet: continua valendo só a lista de comandantes já cadastrados
        }
      }, 300);
    });
  });
})();
