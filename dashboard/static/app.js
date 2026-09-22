/* Painel Eleitores Jovens x Abstenção — lógica do cliente.
   DATA é injetado pelo gerador Python como uma constante global antes deste script.
   Seções: Territórios de oportunidade, Eleitorado por locais de votação (mapa de
   círculos), Eleitorado 2026 por faixa etária, Abstenção. */
(function () {
  "use strict";

  const fmtN = new Intl.NumberFormat("pt-BR");
  const fmtP = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
  const fmtP2 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2, minimumFractionDigits: 2 });

  const LISA_COR = { HH: "#B2182B", LL: "#2166AC", LH: "#67A9CF", HL: "#EF8A62", NS: "#cccccc" };
  const LISA_TXT = { HH: "Alto-Alto", LL: "Baixo-Baixo", LH: "Baixo-Alto", HL: "Alto-Baixo", NS: "Não signif." };
  const NIVEL_TXT = { 4: "Prioritária", 3: "Alta", 2: "Média", 1: "Baixa" };
  const NIVEL_COR = { 4: "#c1121f", 3: "#f4a9a0", 2: "#b2abd2", 1: "#5e3c99" };
  const MUN_COR = ["--s1", "--s2", "--s3", "--s4", "--s5", "--s6"];

  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();

  const state = {
    mun: "ALL",
    turno: 1,
    varAbst: "taxa",
    varJovem: "taxa",
    faixasJovem: new Set(DATA.presets["16_29"]),
    presetJovemAtivo: "16_29",
    basemapAbst: "claro",
    basemapJovem: "claro",
    basemapNivel: "claro",
    basemapLocais: "claro",
    selecionadoId: null,
    tabelaOrdem: { col: "score", dir: "desc" },
    tabelaBusca: "",
  };

  DATA.municipios.forEach((m, i) => { m.corVar = MUN_COR[i % MUN_COR.length]; });

  // ---------------------------------------------------------------- helpers
  function normSemAcento(s) {
    return (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase();
  }
  function faixasSelecionadasIdx() { return Array.from(state.faixasJovem); }
  // "Todas" agrega toda faixa etária válida — união de todos os presets calculados
  // no backend, sem exigir um preset próprio (não há escore/nível/LISA para ela).
  function idxTodasFaixas() { return [...new Set(Object.values(DATA.presets).flat())]; }
  function somaFaixas(fDict, idxs) {
    if (!fDict) return 0;
    let s = 0;
    for (const i of idxs) s += fDict[i] || 0;
    return s;
  }
  function totalFaixas(fDict) {
    if (!fDict) return 0;
    let s = 0;
    for (const k in fDict) s += fDict[k];
    return s;
  }
  function corMunicipio(cdTse) {
    // Canvas (Chart.js) não entende "var(--x)" como cor — precisa do valor computado.
    const m = DATA.municipios.find((x) => x.cd_tse === Number(cdTse));
    return m ? css(m.corVar) || "#888" : "#888";
  }
  function nomeMunicipio(cdTse) {
    const m = DATA.municipios.find((x) => x.cd_tse === Number(cdTse));
    return m ? m.nm : cdTse;
  }
  function pearson(xs, ys) {
    const n = xs.length;
    if (n < 3) return null;
    const mx = xs.reduce((a, b) => a + b, 0) / n, my = ys.reduce((a, b) => a + b, 0) / n;
    let sxy = 0, sxx = 0, syy = 0;
    for (let i = 0; i < n; i++) { const dx = xs[i] - mx, dy = ys[i] - my; sxy += dx * dy; sxx += dx * dx; syy += dy * dy; }
    if (sxx === 0 || syy === 0) return null;
    return sxy / Math.sqrt(sxx * syy);
  }

  // ------------------------------------------------------------- derivação
  function featuresFiltradas() {
    return DATA.bairros.features.filter((f) => {
      const p = f.properties;
      if (state.mun !== "ALL" && String(p.cd_mun_tse ?? p.CD_MUNICIPIO) !== String(state.mun)) return false;
      if (p.sem_local) return false;
      return true;
    });
  }

  function derivarFeature(f) {
    const p = f.properties;
    const idxs = faixasSelecionadasIdx();
    const jovens = somaFaixas(p.f, idxs);
    const total = totalFaixas(p.f);
    const aptos = state.turno === 2 ? p.aptos_2024_t2 : p.aptos_2024;
    const abst = state.turno === 2 ? p.abstencao_2024_t2 : p.abstencao_2024;
    // "Todas" não tem coluna própria de escore/nível/LISA no backend (soma constante,
    // sem variação a comparar entre bairros) — só as faixas específicas têm.
    const preset = state.presetJovemAtivo;
    const temNivel = !!preset && preset !== "todas";
    return {
      f,
      id: p.id_bairro,
      nome: p.nm_bairro,
      cdMun: Number(p.cd_mun_tse ?? p.CD_MUNICIPIO),
      aptos: aptos ?? null,
      abst: abst ?? null,
      txAbst: aptos ? abst / aptos : null,
      eleitores26: total,
      jovens26: jovens,
      pctJovem: total ? jovens / total : null,
      f: p.f || {},
      lisaAbst: p.lisa_abst || null,
      lisaJovem: temNivel ? p["lisa_jovem_" + preset] || null : null,
      lisaBv: temNivel ? p["lisa_bv_" + preset] || null : null,
      score: temNivel ? (p["score_" + preset] ?? null) : null,
      nivel: temNivel ? (p["nivel_" + preset] ?? null) : null,
    };
  }

  // --------------------------------------------------------- mapas (bases)
  function criarMapa(elId) {
    const mapa = L.map(elId, { preferCanvas: true }).setView([-7.15, -35.3], 9);
    return mapa;
  }
  // Camada "Tema": acompanha o modo claro/escuro do painel — cinza claro no modo
  // claro, cinza escuro (equivalente ao "Dark Matter" do CARTO, que hoje exige
  // chave de API e por isso foi descartado, como o resto da paleta clara) no escuro.
  function construirTilesTema() {
    const escuro = document.documentElement.getAttribute("data-theme") === "dark";
    const base = escuro ? "World_Dark_Gray_Base" : "World_Light_Gray_Base";
    const ref = escuro ? "World_Dark_Gray_Reference" : "World_Light_Gray_Reference";
    return L.layerGroup([
      L.tileLayer(`https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/${base}/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 16, attribution: "Esri" }),
      L.tileLayer(`https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/${ref}/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 16 }),
    ]);
  }
  function criarTiles(mapa) {
    // Esri (sem chave de API): CARTO passou a exigir chave e a OpenStreetMap bloqueia
    // acesso de arquivos abertos localmente (sem Referer) por política de uso dos tiles.
    const claro = construirTilesTema();
    const satelite = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", { maxZoom: 19, attribution: "Esri" });
    claro.addTo(mapa);
    return { claro, satelite, atual: claro };
  }
  // Reconstrói a camada "Tema" de cada mapa quando o tema muda — se ela estiver
  // ativa no momento, troca em tempo real; senão só atualiza para a próxima vez.
  function atualizarTilesTema() {
    [[mapaAbst, tilesAbst], [mapaJovem, tilesJovem], [mapaNivel, tilesNivel], [mapaLocais, tilesLocais]].forEach(([mapa, tiles]) => {
      if (!tiles) return;
      const ativa = tiles.atual === tiles.claro;
      if (ativa) mapa.removeLayer(tiles.claro);
      tiles.claro = construirTilesTema();
      if (ativa) { tiles.atual = tiles.claro; tiles.claro.addTo(mapa); }
    });
  }
  function ligarBotoesBasemap(containerId, mapa, tiles, stateKey) {
    document.getElementById(containerId).querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (tiles.atual) mapa.removeLayer(tiles.atual);
        document.getElementById(containerId).querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false"));
        btn.setAttribute("aria-pressed", "true");
        const qual = btn.dataset.b;
        state[stateKey] = qual;
        if (qual === "claro") { tiles.atual = tiles.claro; tiles.claro.addTo(mapa); }
        else if (qual === "satelite") { tiles.atual = tiles.satelite; tiles.satelite.addTo(mapa); }
        else { tiles.atual = null; }
      });
    });
  }

  // corrige o "ruído" de limites municipais sempre visíveis: o contorno só é
  // desenhado quando UM município específico está em foco (nada de limite
  // nenhum com "Todos" selecionado, para não poluir o mapa com fronteiras de
  // municípios que não estão sendo analisados).
  function renderContornos(mapa, contornoRef) {
    if (contornoRef.layer) { mapa.removeLayer(contornoRef.layer); contornoRef.layer = null; }
    if (state.mun === "ALL") return;
    const feats = DATA.municipios_geo.features.filter(
      (f) => String(f.properties.cd_mun_tse) === String(state.mun)
    );
    if (!feats.length) return;
    contornoRef.layer = L.geoJSON({ type: "FeatureCollection", features: feats }, {
      style: { color: "#14130f", weight: 1.8, fillOpacity: 0, opacity: 0.6, dashArray: "4 3" },
      interactive: false,
    }).addTo(mapa);
  }

  // ----------------------------------------------------- escalas de cor
  function corSequencial(v, cortes, escala) {
    if (v === null || v === undefined || isNaN(v)) return "#e4e2db";
    let i = 0;
    while (i < cortes.length && v > cortes[i]) i++;
    return escala[i];
  }
  const ESCALA_ABST = { cortes: [0.10, 0.15, 0.20, 0.25], cores: ["#fee5d9", "#fcae91", "#fb6a4a", "#de2d26", "#a50f15"] };
  const ESCALA_JOVEM = { cortes: [0.15, 0.20, 0.25, 0.30], cores: ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"] };

  function popupHTML(d, campos) {
    const linha = (l, v) => `<tr><td>${l}</td><td class="v">${v}</td></tr>`;
    let html = `<div style="font-weight:600;margin-bottom:4px">${d.nome}</div><div style="color:var(--muted);font-size:11px;margin-bottom:6px">${nomeMunicipio(d.cdMun)}</div><table class="popup-tbl">`;
    campos.forEach(([l, v]) => { html += linha(l, v); });
    html += "</table>";
    return html;
  }

  // ============================================================ SEÇÃO 1
  let mapaAbst, tilesAbst, contornoAbst = {}, camadaAbst = null;

  function initMapaAbst() {
    mapaAbst = criarMapa("mapa-abst");
    tilesAbst = criarTiles(mapaAbst);
    ligarBotoesBasemap("botoes-mapa-abst", mapaAbst, tilesAbst, "basemapAbst");
    document.getElementById("toggle-var-abst").querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("toggle-var-abst").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false"));
        btn.setAttribute("aria-pressed", "true");
        state.varAbst = btn.dataset.v;
        renderMapaAbst();
      });
    });
  }

  function renderMapaAbst() {
    if (camadaAbst) mapaAbst.removeLayer(camadaAbst);
    renderContornos(mapaAbst, contornoAbst);
    const feats = featuresFiltradas();
    const dados = feats.map(derivarFeature);
    const porId = new Map(dados.map((d) => [d.id, d]));

    const corDe = (d) => {
      if (state.varAbst === "lisa") return d.lisaAbst ? LISA_COR[d.lisaAbst] : "#e4e2db";
      return corSequencial(d.txAbst, ESCALA_ABST.cortes, ESCALA_ABST.cores);
    };
    const camposPopup = (d) => [
      ["Aptos 2024", d.aptos != null ? fmtN.format(d.aptos) : "—"],
      ["Abstenção", d.txAbst != null ? fmtP.format(d.txAbst * 100) + "%" : "—"],
      ["Eleitores na faixa", fmtN.format(d.jovens26)],
      ["Cluster (LISA)", d.lisaAbst ? LISA_TXT[d.lisaAbst] : "—"],
    ];

    camadaAbst = L.geoJSON({ type: "FeatureCollection", features: feats }, {
      style: (f) => { const d = porId.get(f.properties.id_bairro); return { color: "#5a6b7a", weight: 0.6, fillOpacity: 0.78, fillColor: d ? corDe(d) : "#e4e2db" }; },
      onEachFeature: (f, layer) => {
        const d = porId.get(f.properties.id_bairro); if (!d) return;
        layer.on("mouseover", () => layer.setStyle({ weight: 2, color: "#14130f" }));
        layer.on("mouseout", () => layer.setStyle({ weight: 0.6, color: "#5a6b7a" }));
        layer.bindPopup(popupHTML(d, camposPopup(d)));
      },
    }).addTo(mapaAbst);
    if (feats.length) { try { mapaAbst.fitBounds(camadaAbst.getBounds(), { padding: [14, 14], maxZoom: 15 }); } catch (e) {} }

    const nLisa = dados.filter((d) => d.lisaAbst).length;
    document.getElementById("aviso-lisa-abst").hidden = !(state.varAbst === "lisa" && nLisa === 0);
    renderLegendaAbst();
  }

  function renderLegendaAbst() {
    const el = document.getElementById("legenda-abst");
    if (state.varAbst === "lisa") {
      el.innerHTML = '<div class="titulo">Clusters LISA (α=0,05)</div>' +
        ["HH", "LH", "LL", "HL", "NS"].map((k) => `<div class="item"><span class="sw" style="background:${LISA_COR[k]}"></span>${LISA_TXT[k]}</div>`).join("");
    } else {
      el.innerHTML = '<div class="titulo">Taxa de abstenção</div><div style="display:flex;gap:2px">' +
        ESCALA_ABST.cores.map((c) => `<div style="width:20px;height:11px;background:${c}"></div>`).join("") +
        '</div><div style="display:flex;justify-content:space-between;font-size:9.5px"><span>baixa</span><span>alta</span></div>';
    }
  }

  function renderBarrasAbstIdade() {
    const alvo = state.mun === "ALL"
      ? DATA.municipios.map((m) => String(m.cd_tse))
      : [String(state.mun)];
    const acc = {};
    alvo.forEach((cd) => {
      const porFaixa = DATA.abstZonaPorMun[cd];
      if (!porFaixa) return;
      for (const idx in porFaixa) {
        acc[idx] = acc[idx] || { aptos: 0, abstencao: 0 };
        acc[idx].aptos += porFaixa[idx].aptos;
        acc[idx].abstencao += porFaixa[idx].abstencao;
      }
    });
    const linhas = DATA.faixas.map((fx, i) => {
      const a = acc[i];
      const tx = a && a.aptos ? a.abstencao / a.aptos : null;
      return { faixa: fx.faixa, tx, aptos: a ? a.aptos : 0 };
    }).filter((l) => l.aptos > 0);

    const max = Math.max(...linhas.map((l) => l.tx || 0), 0.01);
    document.getElementById("rank-abst-idade").innerHTML = linhas.map((l) => `
      <div class="rk">
        <div class="n">${l.faixa}</div>
        <div class="bar"><span style="width:${l.tx != null ? (100 * l.tx / max).toFixed(1) : 0}%;background:var(--acento-abst)"></span></div>
        <div class="val">${l.tx != null ? fmtP.format(l.tx * 100) + "%" : "—"}</div>
      </div>`).join("");
  }

  // ============================================================ SEÇÃO 2
  let mapaJovem, tilesJovem, contornoJovem = {}, camadaJovem = null;

  function initMapaJovem() {
    mapaJovem = criarMapa("mapa-jovem");
    tilesJovem = criarTiles(mapaJovem);
    ligarBotoesBasemap("botoes-mapa-jovem", mapaJovem, tilesJovem, "basemapJovem");
    document.getElementById("toggle-var-jovem").querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("toggle-var-jovem").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false"));
        btn.setAttribute("aria-pressed", "true");
        state.varJovem = btn.dataset.v;
        renderMapaJovem();
      });
    });

    // Filtro único de faixa etária (seção 1): vale para as demais seções também.
    document.querySelectorAll(".grupo-presets-jovem button").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.presetJovemAtivo = btn.dataset.preset;
        state.faixasJovem = new Set(state.presetJovemAtivo === "todas" ? idxTodasFaixas() : DATA.presets[state.presetJovemAtivo]);
        document.querySelectorAll(".grupo-presets-jovem button").forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
        renderKPIs();
        renderMapaLocais();
        atualizarSecao2();
        atualizarSecao3();
      });
    });
  }

  function renderMapaJovem() {
    if (camadaJovem) mapaJovem.removeLayer(camadaJovem);
    renderContornos(mapaJovem, contornoJovem);
    const feats = featuresFiltradas();
    const dados = feats.map(derivarFeature);
    const porId = new Map(dados.map((d) => [d.id, d]));
    const corDe = (d) => {
      if (state.varJovem === "lisa") return d.lisaJovem ? LISA_COR[d.lisaJovem] : "#e4e2db";
      return corSequencial(d.pctJovem, ESCALA_JOVEM.cortes, ESCALA_JOVEM.cores);
    };
    const camposPopup = (d) => [
      ["Eleitores 2026", fmtN.format(d.eleitores26)],
      ["Eleitores na faixa", fmtN.format(d.jovens26)],
      ["% na faixa", d.pctJovem != null ? fmtP.format(d.pctJovem * 100) + "%" : "—"],
      ["Cluster (LISA)", d.lisaJovem ? LISA_TXT[d.lisaJovem] : "—"],
    ];

    camadaJovem = L.geoJSON({ type: "FeatureCollection", features: feats }, {
      style: (f) => { const d = porId.get(f.properties.id_bairro); return { color: "#5a6b7a", weight: 0.6, fillOpacity: 0.78, fillColor: d ? corDe(d) : "#e4e2db" }; },
      onEachFeature: (f, layer) => {
        const d = porId.get(f.properties.id_bairro); if (!d) return;
        layer.on("mouseover", () => layer.setStyle({ weight: 2, color: "#14130f" }));
        layer.on("mouseout", () => layer.setStyle({ weight: 0.6, color: "#5a6b7a" }));
        layer.bindPopup(popupHTML(d, camposPopup(d)));
      },
    }).addTo(mapaJovem);
    if (feats.length) { try { mapaJovem.fitBounds(camadaJovem.getBounds(), { padding: [14, 14], maxZoom: 15 }); } catch (e) {} }

    const nLisa = dados.filter((d) => d.lisaJovem).length;
    const avisoJovem = document.getElementById("aviso-lisa-jovem");
    avisoJovem.hidden = !(state.varJovem === "lisa" && nLisa === 0);
    avisoJovem.textContent = state.presetJovemAtivo === "todas"
      ? 'Clusters (LISA) não são calculados para "Todas" — escolha uma faixa etária específica.'
      : "Sem unidades suficientes neste filtro para calcular clusters (LISA).";
    renderLegendaJovem();
  }

  function renderLegendaJovem() {
    const el = document.getElementById("legenda-jovem");
    if (state.varJovem === "lisa") {
      el.innerHTML = '<div class="titulo">Clusters LISA (α=0,05)</div>' +
        ["HH", "LH", "LL", "HL", "NS"].map((k) => `<div class="item"><span class="sw" style="background:${LISA_COR[k]}"></span>${LISA_TXT[k]}</div>`).join("");
    } else {
      el.innerHTML = '<div class="titulo">% nas faixas selecionadas</div><div style="display:flex;gap:2px">' +
        ESCALA_JOVEM.cores.map((c) => `<div style="width:20px;height:11px;background:${c}"></div>`).join("") +
        '</div><div style="display:flex;justify-content:space-between;font-size:9.5px"><span>baixa</span><span>alta</span></div>';
    }
  }

  function renderBarrasEleitorado() {
    const feats = featuresFiltradas();
    const totais = DATA.faixas.map(() => 0);
    feats.forEach((f) => { const fd = f.properties.f || {}; for (const idx in fd) totais[idx] += fd[idx]; });
    const max = Math.max(...totais, 1);
    document.getElementById("rank-eleitorado").innerHTML = DATA.faixas.map((fx, i) => `
      <div class="rk">
        <div class="n">${fx.faixa}</div>
        <div class="bar"><span style="width:${(100 * totais[i] / max).toFixed(1)}%;background:var(--s1)"></span></div>
        <div class="val">${fmtN.format(totais[i])}</div>
      </div>`).join("");
  }

  // ============================================================ MAPA DE LOCAIS
  // Mapa de círculos por local de votação (granularidade de ponto, não de bairro):
  // diâmetro proporcional ao número absoluto de eleitores no filtro de faixa ativo.
  let mapaLocais, tilesLocais, contornoLocais = {}, camadaLocais = null;

  function initMapaLocais() {
    mapaLocais = criarMapa("mapa-locais");
    tilesLocais = criarTiles(mapaLocais);
    ligarBotoesBasemap("botoes-mapa-locais", mapaLocais, tilesLocais, "basemapLocais");
  }

  function valorLocal(p) {
    const idxs = state.presetJovemAtivo === "todas" ? null : faixasSelecionadasIdx();
    return idxs ? somaFaixas(p.f, idxs) : totalFaixas(p.f);
  }

  const RAIO_MIN_LOCAIS = 2, RAIO_MAX_LOCAIS = 26;

  function renderMapaLocais() {
    if (camadaLocais) mapaLocais.removeLayer(camadaLocais);
    renderContornos(mapaLocais, contornoLocais);
    const feats = DATA.locais.features.filter((f) => {
      const p = f.properties;
      return state.mun === "ALL" || String(p.cd_mun_tse) === String(state.mun);
    });
    const valores = feats.map((f) => valorLocal(f.properties));
    const max = Math.max(...valores, 1);
    const raioDe = (v) => RAIO_MIN_LOCAIS + (v / max) * (RAIO_MAX_LOCAIS - RAIO_MIN_LOCAIS);
    const rotuloFaixa = state.presetJovemAtivo === "todas" ? "todas as faixas" : PRESET_LABEL_RELATORIO[state.presetJovemAtivo];

    const grupo = L.layerGroup();
    feats.forEach((f, i) => {
      const p = f.properties;
      const v = valores[i];
      const [lon, lat] = f.geometry.coordinates;
      const marker = L.circleMarker([lat, lon], {
        radius: raioDe(v), color: "#14130f", weight: 0.6, opacity: 0.45,
        fillColor: corMunicipio(p.cd_mun_tse), fillOpacity: 0.72,
      });
      marker.bindPopup(
        `<div style="font-weight:600;margin-bottom:4px">${p.nm}</div>` +
        `<div style="color:var(--muted);font-size:11px;margin-bottom:2px">${p.bairro ? p.bairro + " · " : ""}${nomeMunicipio(p.cd_mun_tse)}</div>` +
        (p.end ? `<div style="color:var(--muted);font-size:11px;margin-bottom:6px">${p.end}</div>` : `<div style="margin-bottom:6px"></div>`) +
        `<table class="popup-tbl"><tr><td>Eleitores (${rotuloFaixa})</td><td class="v">${fmtN.format(v)}</td></tr></table>`
      );
      marker.addTo(grupo);
    });
    camadaLocais = grupo.addTo(mapaLocais);
    if (feats.length) {
      try {
        const bounds = L.latLngBounds(feats.map((f) => [f.geometry.coordinates[1], f.geometry.coordinates[0]]));
        mapaLocais.fitBounds(bounds, { padding: [14, 14], maxZoom: 15 });
      } catch (e) {}
    }

    document.getElementById("legenda-locais").innerHTML = '<div class="titulo">Município</div>' +
      DATA.municipios.map((m) => `<div class="item"><span class="sw" style="background:${corMunicipio(m.cd_tse)}"></span>${m.nm}</div>`).join("");
    document.getElementById("locais-info").textContent =
      `${feats.length} locais de votação · círculo proporcional ao número de eleitores (${rotuloFaixa}).`;
  }

  // ------------------------------------------------------ mapa de bairros recomendados
  let mapaNivel, tilesNivel, contornoNivel = {}, camadaNivel = null;

  function initMapaNivel() {
    mapaNivel = criarMapa("mapa-nivel");
    tilesNivel = criarTiles(mapaNivel);
    ligarBotoesBasemap("botoes-mapa-nivel", mapaNivel, tilesNivel, "basemapNivel");
  }

  function renderMapaNivel() {
    if (camadaNivel) mapaNivel.removeLayer(camadaNivel);
    renderContornos(mapaNivel, contornoNivel);
    const feats = featuresFiltradas();
    const dados = feats.map(derivarFeature);
    const porId = new Map(dados.map((d) => [d.id, d]));
    const corDe = (d) => d.nivel ? (NIVEL_COR[d.nivel] || "#e4e2db") : "#e4e2db";
    const camposPopup = (d) => [
      ["Abstenção", d.txAbst != null ? fmtP.format(d.txAbst * 100) + "%" : "—"],
      ["% na faixa", d.pctJovem != null ? fmtP.format(d.pctJovem * 100) + "%" : "—"],
      ["Eleitores na faixa", fmtN.format(d.jovens26)],
      ["Escore", d.score != null ? fmtP2.format(d.score) : "—"],
      ["Nível", d.nivel ? NIVEL_TXT[d.nivel] : "—"],
    ];

    camadaNivel = L.geoJSON({ type: "FeatureCollection", features: feats }, {
      style: (f) => { const d = porId.get(f.properties.id_bairro); return { color: "#5a6b7a", weight: 0.6, fillOpacity: 0.78, fillColor: d ? corDe(d) : "#e4e2db" }; },
      onEachFeature: (f, layer) => {
        const d = porId.get(f.properties.id_bairro); if (!d) return;
        layer.on("mouseover", () => layer.setStyle({ weight: 2, color: "#14130f" }));
        layer.on("mouseout", () => layer.setStyle({ weight: 0.6, color: "#5a6b7a" }));
        layer.bindPopup(popupHTML(d, camposPopup(d)));
      },
    }).addTo(mapaNivel);
    if (feats.length) { try { mapaNivel.fitBounds(camadaNivel.getBounds(), { padding: [14, 14], maxZoom: 15 }); } catch (e) {} }

    const nNivel = dados.filter((d) => d.nivel).length;
    const avisoNivel = document.getElementById("aviso-nivel-mapa");
    avisoNivel.hidden = !(nNivel === 0);
    avisoNivel.textContent = state.presetJovemAtivo === "todas"
      ? 'Nível não é calculado para "Todas" — escolha uma faixa etária específica.'
      : "Sem unidades suficientes neste filtro para classificar o nível.";
    document.getElementById("legenda-nivel-mapa").innerHTML = '<div class="titulo">Nível de prioridade</div>' +
      [4, 3, 2, 1].map((k) => `<div class="item"><span class="sw" style="background:${NIVEL_COR[k]}"></span>${NIVEL_TXT[k]}</div>`).join("");
  }

  // ============================================================ SEÇÃO 3
  let chartScatter = null;
  let dadosOportunidade = [];

  function renderScatter() {
    const feats = featuresFiltradas();
    const dados = feats.map(derivarFeature).filter((d) => d.txAbst != null && d.pctJovem != null);
    dadosOportunidade = feats.map(derivarFeature);

    const porMun = {};
    dados.forEach((d) => { (porMun[d.cdMun] = porMun[d.cdMun] || []).push(d); });
    const datasets = Object.keys(porMun).map((cd) => ({
      label: nomeMunicipio(cd),
      data: porMun[cd].map((d) => ({ x: d.txAbst * 100, y: d.pctJovem * 100, id: d.id, nome: d.nome })),
      backgroundColor: corMunicipio(cd), pointRadius: 4, pointHoverRadius: 6,
    }));
    const r = pearson(dados.map((d) => d.txAbst * 100), dados.map((d) => d.pctJovem * 100));
    document.getElementById("scatter-info").textContent = dados.length
      ? `n = ${dados.length} · r de Pearson = ${r != null ? fmtP2.format(r) : "—"}`
      : "Sem dados suficientes neste filtro.";

    const ink2 = css("--ink-2"), grid = css("--grid"), surface = css("--surface"), ink = css("--ink");
    const ctx = document.getElementById("scatter").getContext("2d");
    if (chartScatter) chartScatter.destroy();
    chartScatter = new Chart(ctx, {
      type: "scatter",
      data: { datasets },
      options: {
        maintainAspectRatio: false,
        scales: {
          x: { title: { display: true, text: "Taxa de abstenção 2024 (%)", color: ink2, font: { family: "Instrument Sans", size: 11 } }, grid: { color: grid }, ticks: { color: ink2, font: { size: 10 } } },
          y: { title: { display: true, text: "% na faixa etária selecionada (2026)", color: ink2, font: { family: "Instrument Sans", size: 11 } }, grid: { color: grid }, ticks: { color: ink2, font: { size: 10 } } },
        },
        plugins: {
          legend: { display: datasets.length > 1, labels: { boxWidth: 9, color: ink2, font: { family: "Instrument Sans", size: 10.5 } } },
          tooltip: { backgroundColor: ink, titleColor: surface, bodyColor: surface, callbacks: { label: (c) => `${c.raw.nome}: abst ${fmtP.format(c.raw.x)}% · faixa ${fmtP.format(c.raw.y)}%` } },
        },
      },
    });
  }

  const LIMITE_RANK_OPORTUNIDADE = 20;

  function renderRankOportunidade() {
    const nota = document.getElementById("rank-oportunidade-nota");
    if (state.presetJovemAtivo === "todas") {
      document.getElementById("rank-oportunidade").innerHTML = "";
      if (nota) nota.textContent = 'Escore e nível não são calculados para "Todas" — escolha uma faixa etária específica (16–29, 30–39, 40–49, 50–59 ou 60+) para ver os bairros recomendados.';
      return;
    }
    // Lista = nível "Alta" ou "Prioritária" (nivel >= 3) — o MESMO critério que colore o
    // Mapa — Bairros recomendados, para o ranking e o mapa nunca discordarem entre si.
    const qualifica = dadosOportunidade.filter((d) => d.nivel >= 3)
      // Ordena por nível primeiro (Prioritária > Alta) e usa o escore só como desempate
      // dentro do mesmo nível.
      .sort((a, b) => (b.nivel - a.nivel) || (b.score - a.score));

    if (!qualifica.length) {
      document.getElementById("rank-oportunidade").innerHTML = "";
      if (nota) nota.textContent = "Nenhum bairro do filtro atual está classificado como Alta ou Prioritária.";
      return;
    }
    const mostrar = qualifica.slice(0, LIMITE_RANK_OPORTUNIDADE);
    const max = Math.max(...mostrar.map((d) => Math.abs(d.score)), 0.1);
    document.getElementById("rank-oportunidade").innerHTML = mostrar.map((d) => `
      <div class="rk">
        <div class="n"><div class="nome">${d.nome}</div><div class="mun">${nomeMunicipio(d.cdMun)}</div></div>
        <div class="bar"><span style="width:${(100 * Math.abs(d.score) / max).toFixed(1)}%;background:${NIVEL_COR[d.nivel] || "var(--s4)"}"></span></div>
        <div class="val">${fmtP2.format(d.score)}</div>
      </div>`).join("");
    if (nota) {
      nota.textContent = qualifica.length > LIMITE_RANK_OPORTUNIDADE
        ? `${qualifica.length} bairros Alta ou Prioritária — mostrando os ${LIMITE_RANK_OPORTUNIDADE} com maior escore. Veja todos na tabela completa abaixo.`
        : `${qualifica.length} bairro${qualifica.length === 1 ? "" : "s"} Alta ou Prioritária, no filtro atual.`;
    }
  }

  function renderTabela() {
    let linhas = dadosOportunidade.slice();
    if (state.tabelaBusca) { const q = normSemAcento(state.tabelaBusca); linhas = linhas.filter((d) => normSemAcento(d.nome).includes(q)); }
    const { col, dir } = state.tabelaOrdem;
    linhas.sort((a, b) => { const va = a[col], vb = b[col]; if (va == null) return 1; if (vb == null) return -1; return dir === "asc" ? va - vb : vb - va; });
    const top = linhas.slice(0, 50);
    document.getElementById("tabela-corpo").innerHTML = top.map((d) => `
      <tr data-id="${d.id}" class="${d.id === state.selecionadoId ? "selecionada" : ""}">
        <td>${d.nome}</td>
        <td>${d.txAbst != null ? fmtP.format(d.txAbst * 100) + "%" : "—"}</td>
        <td>${d.pctJovem != null ? fmtP.format(d.pctJovem * 100) + "%" : "—"}</td>
        <td>${fmtN.format(d.jovens26)}</td>
        <td>${d.score != null ? fmtP2.format(d.score) : "—"}</td>
      </tr>`).join("");
    document.getElementById("tabela-contagem").textContent = `${linhas.length} de ${dadosOportunidade.length}`;
    window._linhasTabela = linhas;
  }

  function baixarCSV() {
    const linhas = window._linhasTabela || dadosOportunidade;
    const header = ["nome", "municipio", "taxa_abstencao_pct", "pct_faixa_pct", "eleitores_faixa", "score"];
    const corpo = linhas.map((d) => [d.nome, nomeMunicipio(d.cdMun),
      d.txAbst != null ? (d.txAbst * 100).toFixed(2).replace(".", ",") : "",
      d.pctJovem != null ? (d.pctJovem * 100).toFixed(2).replace(".", ",") : "",
      d.jovens26,
      d.score != null ? d.score.toFixed(3).replace(".", ",") : ""]);
    const csv = [header, ...corpo].map((l) => l.map((v) => `"${v}"`).join(";")).join("\r\n");
    const blob = new Blob(["﻿" + csv], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = `ranking_bairros_${state.mun}.csv`;
    document.body.appendChild(a); a.click(); a.remove();
  }

  // ------------------------------------------------------------- relatório
  // Cor de texto de cada badge de nível, ajustada para contraste (os tons claros
  // de "Alta"/"Média" não passam no contraste com texto branco).
  const NIVEL_BADGE_TXT = { 4: "#fff", 3: "#6e1116", 2: "#2e2350", 1: "#fff" };
  const PRESET_LABEL_RELATORIO = { "16_29": "16 a 29 anos", "30_39": "30 a 39 anos", "40_49": "40 a 49 anos", "50_59": "50 a 59 anos", "60_mais": "60 anos ou mais" };

  function gerarRelatorio() {
    const preset = state.presetJovemAtivo;
    if (preset === "todas") {
      alert('Escolha uma faixa etária específica (16–29, 30–39, 40–49, 50–59 ou 60+) antes de gerar o relatório — escore e nível não são calculados para "Todas".');
      return;
    }
    const alvo = state.mun === "ALL" ? DATA.municipios.map((m) => m.cd_tse) : [Number(state.mun)];

    // Mesmo critério do ranking e do mapa em tela (nivel >= 3, Alta ou Prioritária),
    // mas sem o corte de 20 itens — o relatório lista todos.
    const qualifica = dadosOportunidade.filter((d) => d.nivel >= 3 && alvo.includes(d.cdMun))
      .sort((a, b) => (b.nivel - a.nivel) || (b.score - a.score));

    const porMun = new Map();
    DATA.municipios.forEach((m) => { if (alvo.includes(m.cd_tse)) porMun.set(m.cd_tse, []); });
    qualifica.forEach((d) => { if (porMun.has(d.cdMun)) porMun.get(d.cdMun).push(d); });

    const linhasPanorama = Array.from(porMun.entries()).map(([cd, lista]) => `
      <tr>
        <td>${nomeMunicipio(cd)}</td>
        <td>${lista.length}</td>
        <td>${lista.filter((d) => d.nivel === 4).length}</td>
        <td>${lista.filter((d) => d.nivel === 3).length}</td>
      </tr>`).join("");

    const secoesMun = Array.from(porMun.entries()).map(([cd, lista]) => {
      if (!lista.length) {
        return `<section class="mun"><h2>${nomeMunicipio(cd)}</h2><p class="vazio">Nenhum bairro classificado como Alta ou Prioritária neste filtro.</p></section>`;
      }
      const linhas = lista.map((d, i) => `
        <tr>
          <td>${i + 1}</td>
          <td>${d.nome}</td>
          <td><span class="badge" style="background:${NIVEL_COR[d.nivel]};color:${NIVEL_BADGE_TXT[d.nivel]}">${NIVEL_TXT[d.nivel]}</span></td>
          <td>${fmtP.format(d.txAbst * 100)}%</td>
          <td>${fmtP.format(d.pctJovem * 100)}%</td>
          <td>${fmtN.format(d.jovens26)}</td>
          <td>${fmtP2.format(d.score)}</td>
        </tr>`).join("");
      return `
        <section class="mun">
          <h2>${nomeMunicipio(cd)} <span class="contagem">${lista.length} bairro${lista.length === 1 ? "" : "s"} prioritário${lista.length === 1 ? "" : "s"}</span></h2>
          <table>
            <thead><tr><th>#</th><th>Bairro</th><th>Nível</th><th>Abst. %</th><th>Faixa %</th><th>Eleitores (nº)</th><th>Escore</th></tr></thead>
            <tbody>${linhas}</tbody>
          </table>
        </section>`;
    }).join("");

    const agora = new Date().toLocaleDateString("pt-BR", { day: "2-digit", month: "long", year: "numeric" });
    const escopoTxt = state.mun === "ALL" ? "todos os municípios do painel" : nomeMunicipio(Number(state.mun));
    const faixaTxt = PRESET_LABEL_RELATORIO[preset];

    const html = `<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Relatório síntese — Territórios de oportunidade</title>
<style>
:root{--page:#f5f4f0;--surface:#fcfcfb;--ink:#14130f;--ink-2:#55534d;--muted:#8a8882;--grid:#e4e2db;--ring:rgba(20,19,15,.12)}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font-family:system-ui,-apple-system,"Segoe UI",Arial,sans-serif;font-size:13px;line-height:1.5}
.toolbar{position:sticky;top:0;background:var(--surface);border-bottom:1px solid var(--ring);padding:10px 20px;
  display:flex;gap:14px;align-items:center;justify-content:space-between;z-index:10}
.toolbar .dica{color:var(--ink-2);font-size:11.5px}
.toolbar .btns{display:flex;gap:8px;flex:none}
.toolbar button{border:1px solid var(--ring);font:inherit;font-size:12.5px;font-weight:600;padding:8px 16px;border-radius:999px;cursor:pointer}
#btn-pdf{background:var(--ink);color:var(--page);border-color:var(--ink)}
#btn-fechar{background:transparent;color:var(--ink-2)}
.folha{max-width:880px;margin:0 auto;padding:32px 28px 60px}
header{margin-bottom:22px;padding-bottom:16px;border-bottom:1px solid var(--grid)}
.eyebrow{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:600;margin:0 0 6px}
h1{font-size:22px;font-weight:700;letter-spacing:-.02em;margin:0}
.sub{color:var(--ink-2);font-size:12.5px;margin:8px 0 0}
section{margin-bottom:26px}
h2{font-size:15px;font-weight:700;margin:0 0 8px;display:flex;align-items:baseline;gap:8px}
.contagem{font-size:11px;font-weight:500;color:var(--muted)}
.metodologia{background:var(--surface);border:1px solid var(--ring);border-radius:10px;padding:16px 18px}
.metodologia p{margin:0 0 8px;color:var(--ink-2);font-size:12.5px}
.metodologia p:last-child{margin-bottom:0}
.legenda-nivel{display:flex;flex-wrap:wrap;gap:14px;margin-top:10px;font-size:11.5px;color:var(--ink-2)}
.legenda-nivel .sw{width:10px;height:10px;border-radius:3px;display:inline-block;margin-right:5px;vertical-align:middle}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th,td{padding:7px 9px;text-align:right;border-bottom:1px solid var(--grid)}
th:first-child,td:first-child{text-align:left}
.mun table th:nth-child(2),.mun table td:nth-child(2){text-align:left}
th{font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:600}
.badge{display:inline-block;font-size:10.5px;font-weight:700;padding:2px 9px;border-radius:999px}
.vazio{color:var(--muted);font-size:12px;font-style:italic}
.mun{break-inside:avoid-page}
footer{color:var(--muted);font-size:11px;border-top:1px solid var(--grid);padding-top:14px;margin-top:30px}
@page{margin:16mm 14mm}
@media print{
  .toolbar{display:none}
  body{background:#fff}
}
</style>
</head>
<body>
<div class="toolbar">
  <span class="dica">Clique em "Baixar PDF" e escolha "Salvar como PDF" na caixa de impressão do navegador.</span>
  <span class="btns"><button id="btn-fechar">Fechar aba</button><button id="btn-pdf">Baixar PDF</button></span>
</div>
<div class="folha">
<header>
  <p class="eyebrow">Campanha Flávio Brasileiro Dep. Estadual - Luiz Felipe B. Lopes</p>
  <h1>Relatório síntese — Territórios de oportunidade</h1>
  <p class="sub">Escopo: ${escopoTxt} · Faixa etária: ${faixaTxt} · Gerado em ${agora}</p>
</header>

<section class="metodologia">
  <h2>Como ler este relatório</h2>
  <p>O escore de oportunidade combina, para cada bairro, o quanto a abstenção de 2024 e a proporção de eleitores
  da faixa etária escolhida (${faixaTxt}) se destacam em relação ao seu bloco de referência — Região Metropolitana de João Pessoa ou
  Campina Grande, calculados separadamente. Só entram nesta lista os bairros classificados como "Alta" ou
  "Prioritária".</p>
  <p>O nível é definido por posição nos quartis das duas variáveis dentro do bloco; "Prioritária" também entra
  quem forma, com seus vizinhos, um agrupamento espacial estatisticamente significativo de abstenção e juventude
  altas (análise LISA). É um indicador de triagem para orientar o trabalho de campo, não uma métrica eleitoral
  oficial.</p>
  <div class="legenda-nivel">
    <span><span class="sw" style="background:${NIVEL_COR[4]}"></span>Prioritária</span>
    <span><span class="sw" style="background:${NIVEL_COR[3]}"></span>Alta</span>
    <span><span class="sw" style="background:${NIVEL_COR[2]}"></span>Média</span>
    <span><span class="sw" style="background:${NIVEL_COR[1]}"></span>Baixa</span>
  </div>
</section>

<section class="panorama">
  <h2>Panorama por município</h2>
  <table>
    <thead><tr><th>Município</th><th>Bairros Alta ou Prioritária</th><th>Prioritária</th><th>Alta</th></tr></thead>
    <tbody>${linhasPanorama}</tbody>
  </table>
</section>

${secoesMun}

<footer>
  <p>Fonte: TSE (abstenção 2024 e eleitorado 2026) e IBGE (malha de bairros 2022). Elaboração própria.</p>
</footer>
</div>
<script>
document.getElementById("btn-pdf").addEventListener("click", function () { window.print(); });
document.getElementById("btn-fechar").addEventListener("click", function () { window.close(); });
<\/script>
</body>
</html>`;

    const blob = new Blob([html], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank");
  }

  // ------------------------------------------------------------------ kpis
  function renderKPIs() {
    const feats = featuresFiltradas();
    const dados = feats.map(derivarFeature);
    const aptos = dados.reduce((s, d) => s + (d.aptos || 0), 0);
    const abst = dados.reduce((s, d) => s + (d.abst || 0), 0);
    const elei = dados.reduce((s, d) => s + d.eleitores26, 0);
    const jov = dados.reduce((s, d) => s + d.jovens26, 0);
    const kpis = [
      ["Eleitores aptos 2024", fmtN.format(aptos)],
      ["Abstenção 2024", aptos ? fmtP.format((100 * abst) / aptos) + "%" : "—"],
      ["Eleitores 2026", fmtN.format(elei)],
      ["% na faixa etária", elei ? fmtP.format((100 * jov) / elei) + "%" : "—"],
      ["Bairros", fmtN.format(dados.length)],
      ["Município", state.mun === "ALL" ? "Todos" : nomeMunicipio(state.mun)],
    ];
    document.getElementById("kpis").innerHTML = kpis.map(([l, v]) => `<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div></div>`).join("");
  }

  // ------------------------------------------------------------- controles
  function montarFiltrosGlobais() {
    const chipsMun = document.getElementById("chips-municipio");
    const opcoesMun = [{ cd_tse: "ALL", nm: "Todos" }, ...DATA.municipios];
    chipsMun.innerHTML = opcoesMun.map((m) => `<button class="chip" data-mun="${m.cd_tse}" aria-pressed="${m.cd_tse === "ALL"}">${m.nm}</button>`).join("");
    chipsMun.querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", () => {
        chipsMun.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false"));
        btn.setAttribute("aria-pressed", "true");
        state.mun = btn.dataset.mun;
        atualizarTudo();
      });
    });

    const chipsTurno = document.getElementById("chips-turno");
    chipsTurno.innerHTML = `<button class="chip" data-t="1" aria-pressed="true">1º turno</button><button class="chip" data-t="2" aria-pressed="false">2º turno (JP/CG)</button>`;
    chipsTurno.querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", () => {
        chipsTurno.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false"));
        btn.setAttribute("aria-pressed", "true");
        state.turno = Number(btn.dataset.t);
        atualizarTudo();
      });
    });

    document.getElementById("busca-tabela").addEventListener("input", (e) => { state.tabelaBusca = e.target.value; renderTabela(); });
    document.querySelectorAll("#tabela-cab th").forEach((th) => {
      th.addEventListener("click", () => {
        const col = th.dataset.col;
        state.tabelaOrdem = { col, dir: state.tabelaOrdem.col === col && state.tabelaOrdem.dir === "desc" ? "asc" : "desc" };
        renderTabela();
      });
    });
    document.getElementById("tabela-corpo").addEventListener("click", (e) => {
      const tr = e.target.closest("tr"); if (!tr) return;
      state.selecionadoId = tr.dataset.id; renderTabela();
    });
    document.getElementById("btn-csv").addEventListener("click", baixarCSV);
    document.getElementById("btn-relatorio").addEventListener("click", gerarRelatorio);
  }

  // -------------------------------------------------------------- tema
  function initTema() {
    const btn = document.getElementById("btn-tema");
    let salvo = null;
    try { salvo = localStorage.getItem("painel-jovens-abst-tema"); } catch (e) {}
    const sistemaEscuro = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    aplicarTema(salvo || (sistemaEscuro ? "dark" : "light"), false);
    btn.addEventListener("click", () => {
      const atual = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
      aplicarTema(atual === "dark" ? "light" : "dark", true);
    });
  }
  function aplicarTema(tema, redesenhar) {
    document.documentElement.setAttribute("data-theme", tema);
    const btn = document.getElementById("btn-tema");
    btn.textContent = tema === "dark" ? "Modo claro" : "Modo escuro";
    btn.setAttribute("aria-pressed", String(tema === "dark"));
    try { localStorage.setItem("painel-jovens-abst-tema", tema); } catch (e) {}
    atualizarTilesTema();
    // cores resolvidas via CSS var() precisam ser recalculadas para o canvas do Chart.js
    // e para as cores (fixas, mas via var()) dos círculos do mapa de locais.
    if (redesenhar && typeof dadosOportunidade !== "undefined" && dadosOportunidade.length) renderScatter();
    if (redesenhar) renderMapaLocais();
  }

  function atualizarSecao1() { renderMapaAbst(); renderBarrasAbstIdade(); }
  function atualizarSecao2() { renderMapaJovem(); renderBarrasEleitorado(); }
  function atualizarSecao3() { renderMapaNivel(); renderScatter(); renderRankOportunidade(); renderTabela(); }
  function atualizarTudo() { renderKPIs(); atualizarSecao1(); atualizarSecao2(); atualizarSecao3(); renderMapaLocais(); }

  document.addEventListener("DOMContentLoaded", () => {
    initTema();
    montarFiltrosGlobais();
    initMapaAbst();
    initMapaJovem();
    initMapaNivel();
    initMapaLocais();
    atualizarTudo();
  });
})();
