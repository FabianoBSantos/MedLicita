/* MedLicita Frontend Controller — Materiais (CATMAT) & Serviços (CATSER) no PNCP e Compras.gov.br */

const state = {
  demoMode: false,
  layout: "cards",
  tipoObjeto: "todos", // "todos" | "material" | "servico"
  catalogMode: "material", // "material" | "servico"
  priceCatalogType: "material", // "material" | "servico"
  classes: [],
  serviceClasses: [],
  metadata: null,
  lastSearch: null,
  localSort: "default",
  localFilters: {
    text: "",
    orgao: "",
    objeto: "",
    tipo: "",
    uf: "",
    modalidade: "",
    fonte: "",
    urgencia: "",
    valor: "",
  },
  selectedClassCode: null,
  pipeline: [],
  monitors: [],
  detailContext: null,
};

function normStr(s) {
  return String(s || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

const STAGE_LABELS = {
  prospeccao: "Prospecção",
  analise_tecnica: "Análise Técnica",
  apto_disputa: "Apto p/ Disputa",
  proposta_enviada: "Proposta Enviada",
  descartada: "Descartada",
};

const RADAR_PRESETS = {
  todos: [
    { key: "classe6515", label: "Material · Classe 6515 (Médico-Cirúrgicos)" },
    { key: "raiox", label: 'Texto: "Raio X"' },
    { key: "classe8715", label: "Serviço · Classe 8715 (Engenharia Clínica)" },
    { key: "classe9311", label: "Serviço · Classe 9311 (Hospitalar/Imagem)" },
    { key: "telerradiologia", label: 'Serviço · "Telerradiologia"' },
    { key: "classe6525", label: "Material · Classe 6525 (Raios-X/Imagem)" },
    { key: "classe7323", label: "Serviço · Locação Hospitalar" },
  ],
  material: [
    { key: "classe6515", label: "Classe 6515 · Médico-Cirúrgicos" },
    { key: "raiox", label: 'Texto: "Raio X"' },
    { key: "classe6525", label: "Classe 6525 · Imagem / Raios-X" },
    { key: "monitor", label: "Monitor Multiparâmetro" },
    { key: "classe6530", label: "Classe 6530 · Mobiliário / Autoclave" },
    { key: "classe6510", label: "Classe 6510 · Curativos" },
    { key: "classe6550", label: "Classe 6550 · Diagnóstico In Vitro" },
  ],
  servico: [
    { key: "classe8715", label: "Classe 8715 · Engenharia Clínica / Manutenção" },
    { key: "manutencao_raiox", label: 'Texto: "Manutenção Raio X"' },
    { key: "classe9311", label: "Classe 9311 · Serviços Hospitalares / Imagem" },
    { key: "telerradiologia", label: 'Texto: "Telerradiologia"' },
    { key: "classe7323", label: "Classe 7323 · Locação de Equipamentos" },
    { key: "classe8356", label: "Classe 8356 · Calibração & Qualificação" },
    { key: "classe9422", label: "Classe 9422 · Resíduos de Saúde (RSS)" },
  ],
};

const $ = (id) => document.getElementById(id);

function fmtBRL(val) {
  const num = Number(val || 0);
  if (!num) return "Sob consulta";
  return num.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function fmtDate(iso) {
  if (!iso) return "Não informada";
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso).slice(0, 10);
    return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric" });
  } catch {
    return String(iso).slice(0, 10);
  }
}

function cleanText(str) {
  let s = String(str ?? "");
  if (!s) return "";
  if (s.includes("<") && s.includes(">")) {
    s = s
      .replace(/<(script|style)[^>]*>[\s\S]*?<\/\1>/gi, " ")
      .replace(/<sup[^>]*>\s*2\s*<\/sup>/gi, "²")
      .replace(/<sup[^>]*>\s*3\s*<\/sup>/gi, "³")
      .replace(/<\/?(?:br|p|div|tr|td|th|li|table|tbody|thead|h[1-6])[^>]*>/gi, " ")
      .replace(/<[^>]+>/g, " ");
  }
  return s
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/\s+/g, " ")
    .replace(/\s+([,.;:!?])/g, "$1")
    .trim();
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function highlightText(text, query) {
  const safe = escapeHtml(cleanText(text || ""));
  const q = (query || "").trim();
  if (!q || q.length < 2) return safe;
  try {
    const escaped = q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return safe.replace(new RegExp(`(${escaped})`, "gi"), "<mark>$1</mark>");
  } catch {
    return safe;
  }
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 3200);
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch {}
    throw new Error(msg);
  }
  return res.json();
}

// --- Navigation ---

function switchView(viewName) {
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === viewName);
  });
  document.querySelectorAll(".view-section").forEach((s) => {
    s.classList.toggle("active", s.id === `view-${viewName}`);
  });

  const headers = {
    radar: [
      "Radar de Licitações Médico-Hospitalares",
      "Prospecção integrada de Materiais (CATMAT) e Serviços (CATSER) no PNCP e Compras.gov.br",
    ],
    catmat: [
      "Catálogo Oficial CATMAT & CATSER — Materiais e Serviços",
      "Explore Classes, PDMs e Itens de Serviço oficiais no Compras.gov.br e dispare buscas diretas",
    ],
    prices: [
      "Inteligência de Preços Públicos (CATMAT & CATSER)",
      "Consulte preços homologados de materiais e serviços médico-hospitalares no Compras.gov.br",
    ],
    pipeline: [
      "Funil de Prospecção (CRM) & Monitores Salvos",
      "Gerencie oportunidades selecionadas e execute alertas recorrentes de materiais e serviços",
    ],
    detail: [
      "Itens & Editais da Contratação",
      "Visualização em página inteira com filtro de texto nos itens, subtotais e anexos oficiais do PNCP",
    ],
  };
  const [title, sub] = headers[viewName] || headers.radar;
  $("pageTitle").textContent = title;
  $("pageSubtitle").textContent = sub;

  if (viewName === "detail") {
    document.querySelectorAll(".nav-item").forEach((b) => {
      b.classList.toggle("active", b.dataset.view === "radar");
    });
  }

  if (viewName === "pipeline") {
    loadPipeline();
    loadMonitors();
  }
}

// --- Initialization ---

async function initApp() {
  bindEvents();

  const [meta, classesRes, srvClassesRes] = await Promise.all([
    apiFetch("/api/metadata"),
    apiFetch("/api/catalog/classes?codigo_grupo=65&live=false"),
    apiFetch("/api/catalog/service-classes?live=false"),
  ]);

  state.metadata = meta;
  state.classes = classesRes.classes || [];
  state.serviceClasses = srvClassesRes.classes || [];

  populateMetadataControls();
  renderRadarPresets();
  renderCatalogClasses();
  renderPricePresets();
  await Promise.all([loadPipeline(), loadMonitors()]);

  checkApiHealth();

  // Consulta inicial: Classe 6515 (padrão rápido)
  $("selectClasse").value = "6515";
  $("inputClasseCustom").value = "6515";
  runRadarSearch();

  // Sincronização live das classes em segundo plano
  Promise.all([
    apiFetch("/api/catalog/classes?codigo_grupo=65&live=true"),
    apiFetch("/api/catalog/service-classes?live=true"),
  ])
    .then(([matRes, srvRes]) => {
      if (matRes.classes?.length) state.classes = matRes.classes;
      if (srvRes.classes?.length) state.serviceClasses = srvRes.classes;
      populateClassDropdown();
      renderCatalogClasses();
      if (matRes.live_synced || srvRes.live_synced) {
        $("catmatSyncBadge").textContent = "Sincronizado Gov.br";
      }
    })
    .catch(() => {});
}

function populateMetadataControls() {
  const ufSelects = [$("filterUf"), $("selectPriceUf")];
  ufSelects.forEach((sel) => {
    state.metadata.ufs.forEach((uf) => {
      const opt = document.createElement("option");
      opt.value = uf;
      opt.textContent = uf;
      sel.appendChild(opt);
    });
  });

  const modSel = $("filterModalidade");
  state.metadata.modalidades.forEach((m) => {
    const opt = document.createElement("option");
    opt.value = m.id;
    opt.textContent = `${m.id} — ${m.nome}`;
    modSel.appendChild(opt);
  });

  populateClassDropdown();
  populateDatalistSuggestions();
}

function populateDatalistSuggestions() {
  const dl = $("pdmSuggestions");
  dl.innerHTML = "";
  const seen = new Set();
  const addOpt = (val) => {
    if (!val || seen.has(val)) return;
    seen.add(val);
    const opt = document.createElement("option");
    opt.value = val;
    dl.appendChild(opt);
  };

  if (state.tipoObjeto !== "servico") {
    state.classes.forEach((c) => (c.pdms_destaque || []).forEach((p) => addOpt(p.nomePdm)));
  }
  if (state.tipoObjeto !== "material") {
    [
      "Engenharia Clínica",
      "Manutenção Equipamento Hospitalar",
      "Manutenção Raio X",
      "Telerradiologia",
      "Locação Equipamento Hospitalar",
      "Calibração Equipamento Médico",
      "Resíduos de Serviços de Saúde (RSS)",
      "Hemodiálise",
      "Análises Clínicas",
      "Esterilização Hospitalar",
    ].forEach(addOpt);
  }
}

function populateClassDropdown() {
  const sel = $("selectClasse");
  const current = sel.value;
  sel.innerHTML = '<option value="">Todas as classes</option>';

  if (state.tipoObjeto === "material") {
    state.classes.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.codigoClasse;
      opt.textContent = `${c.codigoClasse} — ${c.nomeClasse}`;
      sel.appendChild(opt);
    });
  } else if (state.tipoObjeto === "servico") {
    state.serviceClasses.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.codigoClasse;
      opt.textContent = `${c.codigoClasse} (Grp ${c.codigoGrupo}) — ${c.nomeClasse}`;
      sel.appendChild(opt);
    });
  } else {
    const ogMat = document.createElement("optgroup");
    ogMat.label = "Materiais Médico-Hospitalares (CATMAT)";
    state.classes.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.codigoClasse;
      opt.textContent = `${c.codigoClasse} — ${c.nomeClasse}`;
      ogMat.appendChild(opt);
    });
    const ogSrv = document.createElement("optgroup");
    ogSrv.label = "Serviços Médico-Hospitalares (CATSER)";
    state.serviceClasses.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.codigoClasse;
      opt.textContent = `${c.codigoClasse} — ${c.nomeClasse}`;
      ogSrv.appendChild(opt);
    });
    sel.appendChild(ogMat);
    sel.appendChild(ogSrv);
  }

  if (current && Array.from(sel.options).some((o) => o.value === current)) {
    sel.value = current;
  }
}

function renderRadarPresets() {
  const bar = $("radarPresetsBar");
  const list = RADAR_PRESETS[state.tipoObjeto] || RADAR_PRESETS.todos;
  bar.innerHTML =
    `<span class="preset-label">Atalhos rápidos:</span>` +
    list
      .map(
        (p) => `<button type="button" class="preset-pill" data-preset="${p.key}">${escapeHtml(p.label)}</button>`
      )
      .join("");

  bar.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => applyPreset(btn.dataset.preset));
  });
}

function setTipoObjeto(tipo, autoSearch = false) {
  state.tipoObjeto = tipo;
  document.querySelectorAll("#tipoObjetoControl .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tipo === tipo);
  });

  if (tipo === "servico") {
    $("labelQuery").textContent = "Busca por Serviço Médico-Hospitalar ou Palavra-Chave";
    $("inputQuery").placeholder =
      'Ex: "Engenharia Clínica", "Manutenção Raio X", "Telerradiologia", "Locação UTI", "Calibração"...';
    $("labelClasse").textContent = "Classe de Serviço CATSER (Saúde / Engenharia)";
    $("inputClasseCustom").placeholder = "Classe (8715)";
    $("inputPdmCode").placeholder = "PDM (só Mat.)";
    $("inputPdmCode").disabled = true;
    $("inputPdmCode").value = "";
  } else if (tipo === "material") {
    $("labelQuery").textContent = "Busca por Texto / PDM ou Palavra-Chave";
    $("inputQuery").placeholder =
      'Ex: "Raio X", "Monitor Multiparâmetro", "Ventilador Pulmonar", "Cateter"...';
    $("labelClasse").textContent = "Classe CATMAT (Saúde / Grupo 65)";
    $("inputClasseCustom").placeholder = "Classe (6515)";
    $("inputPdmCode").placeholder = "PDM (17850)";
    $("inputPdmCode").disabled = false;
  } else {
    $("labelQuery").textContent = "Busca por Texto / PDM, Serviço ou Palavra-Chave";
    $("inputQuery").placeholder =
      'Ex: "Raio X", "Monitor Multiparâmetro", "Engenharia Clínica", "Telerradiologia"...';
    $("labelClasse").textContent = "Classe CATMAT / CATSER (Saúde)";
    $("inputClasseCustom").placeholder = "Classe (6515 / 8715)";
    $("inputPdmCode").placeholder = "PDM (17850)";
    $("inputPdmCode").disabled = false;
  }

  populateClassDropdown();
  populateDatalistSuggestions();
  renderRadarPresets();

  if (autoSearch) {
    // Limpa classe incompatível ao trocar entre material e serviço
    const currentCls = Number($("inputClasseCustom").value || 0);
    const isMatCls = state.classes.some((c) => c.codigoClasse === currentCls);
    const isSrvCls = state.serviceClasses.some((c) => c.codigoClasse === currentCls);
    if ((tipo === "servico" && isMatCls) || (tipo === "material" && isSrvCls)) {
      $("inputClasseCustom").value = "";
      $("selectClasse").value = "";
    }
    runRadarSearch();
  }
}

async function checkApiHealth() {
  $("txtPncp").textContent = "Testando...";
  $("txtCompras").textContent = "Testando...";
  try {
    const res = await apiFetch("/api/health?check_external=true");
    const p = res.external_apis?.pncp;
    const c = res.external_apis?.compras_gov;
    const db = res.database;
    $("dotPncp").className = `status-dot ${p?.online ? "online" : "offline"}`;
    $("txtPncp").textContent = p?.online ? "Online" : "Indisponível";
    $("dotCompras").className = `status-dot ${c?.online ? "online" : "offline"}`;
    $("txtCompras").textContent = c?.online ? "Online" : "Indisponível";
    if (db && $("dotDb")) {
      $("dotDb").className = `status-dot ${db.persistent ? "online" : ""}`;
      $("txtDb").textContent = db.engine === "postgresql" ? "Neon Postgres" : db.persistent ? "SQLite Local" : "SQLite Temp";
    }
  } catch {
    $("dotPncp").className = "status-dot offline";
    $("txtPncp").textContent = "Erro";
    $("dotCompras").className = "status-dot offline";
    $("txtCompras").textContent = "Erro";
  }
}

// --- Event Bindings ---

function bindEvents() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.querySelectorAll("#tipoObjetoControl .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => setTipoObjeto(btn.dataset.tipo, true));
  });

  document.querySelectorAll("#catalogModeControl .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => setCatalogMode(btn.dataset.catmode));
  });

  document.querySelectorAll("#priceTypeControl .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => setPriceCatalogType(btn.dataset.pricetype));
  });

  $("btnCheckHealth").addEventListener("click", checkApiHealth);

  $("toggleDemoMode").addEventListener("change", (e) => {
    state.demoMode = e.target.checked;
    $("modeLabel").textContent = state.demoMode
      ? "Modo Demonstração (Simulado)"
      : "Modo Ao Vivo (Gov.br)";
    showToast(
      state.demoMode
        ? "Modo Demonstração ativado (dados simulados de Materiais e Serviços)."
        : "Modo Ao Vivo ativado (APIs oficiais PNCP + Compras.gov.br)."
    );
    runRadarSearch();
  });

  $("selectClasse").addEventListener("change", (e) => {
    $("inputClasseCustom").value = e.target.value;
    const code = Number(e.target.value || 0);
    if (state.serviceClasses.some((c) => c.codigoClasse === code) && state.tipoObjeto === "material") {
      setTipoObjeto("servico", false);
      $("selectClasse").value = String(code);
      $("inputClasseCustom").value = String(code);
    }
  });

  $("inputClasseCustom").addEventListener("input", (e) => {
    const val = e.target.value.trim();
    const sel = $("selectClasse");
    const hasOpt = Array.from(sel.options).some((o) => o.value === val);
    sel.value = hasOpt ? val : "";
  });

  $("radarSearchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runRadarSearch();
  });

  $("btnClearFilters").addEventListener("click", () => {
    $("inputQuery").value = "";
    $("selectClasse").value = "";
    $("inputClasseCustom").value = "";
    $("inputPdmCode").value = "";
    $("filterFonte").value = "todas";
    $("filterStatus").value = "recebendo_proposta";
    $("filterUf").value = "";
    $("filterModalidade").value = "";
    $("filterCatmat").value = "";
    $("filterValMin").value = "";
    $("filterValMax").value = "";
  });

  $("btnSaveMonitor").addEventListener("click", saveCurrentAsMonitor);
  $("btnExportExcel").addEventListener("click", () => triggerExport("excel"));
  $("btnExportCsv").addEventListener("click", () => triggerExport("csv"));

  document.querySelectorAll(".toggle-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.layout = btn.dataset.layout;
      document.querySelectorAll(".toggle-btn").forEach((b) => b.classList.toggle("active", b === btn));
      if (state.lastSearch) applyLocalFiltersAndRender({ preserveTableHeader: false });
    });
  });

  // Local instant filters & sort (Cards + Table)
  $("localSort").addEventListener("change", (e) => {
    state.localSort = e.target.value;
    applyLocalFiltersAndRender({ preserveTableHeader: false });
  });
  $("rfText").addEventListener("input", (e) => {
    state.localFilters.text = e.target.value;
    applyLocalFiltersAndRender({ preserveTableHeader: true });
  });
  $("rfTipo").addEventListener("change", (e) => {
    state.localFilters.tipo = e.target.value;
    syncTableFiltersFromState();
    applyLocalFiltersAndRender({ preserveTableHeader: true });
  });
  $("rfUf").addEventListener("change", (e) => {
    state.localFilters.uf = e.target.value;
    syncTableFiltersFromState();
    applyLocalFiltersAndRender({ preserveTableHeader: true });
  });
  $("rfModalidade").addEventListener("change", (e) => {
    state.localFilters.modalidade = e.target.value;
    syncTableFiltersFromState();
    applyLocalFiltersAndRender({ preserveTableHeader: true });
  });
  $("rfFonte").addEventListener("change", (e) => {
    state.localFilters.fonte = e.target.value;
    syncTableFiltersFromState();
    applyLocalFiltersAndRender({ preserveTableHeader: true });
  });
  $("rfUrgencia").addEventListener("change", (e) => {
    state.localFilters.urgencia = e.target.value;
    syncTableFiltersFromState();
    applyLocalFiltersAndRender({ preserveTableHeader: true });
  });
  $("rfValor").addEventListener("change", (e) => {
    state.localFilters.valor = e.target.value;
    syncTableFiltersFromState();
    applyLocalFiltersAndRender({ preserveTableHeader: true });
  });
  $("btnResetLocalFilters").addEventListener("click", () => resetLocalFilters(true));

  // Catalog Explorer events
  $("catmatClassFilter").addEventListener("input", () => renderCatalogClasses());

  $("btnSearchPdms").addEventListener("click", () => {
    if (state.catalogMode === "servico") {
      loadCatserServices(state.selectedClassCode, $("pdmTextInput").value.trim());
    } else {
      loadPdms(state.selectedClassCode, $("pdmTextInput").value.trim());
    }
  });
  $("pdmTextInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      if (state.catalogMode === "servico") {
        loadCatserServices(state.selectedClassCode, $("pdmTextInput").value.trim());
      } else {
        loadPdms(state.selectedClassCode, $("pdmTextInput").value.trim());
      }
    }
  });
  $("btnSearchSelectedClass").addEventListener("click", () => {
    if (!state.selectedClassCode) return;
    setTipoObjeto(state.catalogMode, false);
    $("inputQuery").value = "";
    $("inputPdmCode").value = "";
    $("selectClasse").value = String(state.selectedClassCode);
    $("inputClasseCustom").value = String(state.selectedClassCode);
    switchView("radar");
    runRadarSearch();
  });
  $("btnCloseCatmatItems").addEventListener("click", () => {
    $("catmatItemsBox").classList.add("hidden");
  });

  $("priceSearchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runPriceBenchmark();
  });

  $("btnBackToRadar").addEventListener("click", () => {
    switchView("radar");
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && $("view-detail")?.classList.contains("active")) {
      switchView("radar");
    }
  });
}

function applyPreset(key) {
  $("inputPdmCode").value = "";
  $("filterCatmat").value = "";
  const map = {
    classe6515: { tipo: "material", q: "", cls: "6515" },
    raiox: { tipo: state.tipoObjeto === "servico" ? "servico" : "todos", q: "Raio X", cls: "" },
    classe6525: { tipo: "material", q: "", cls: "6525" },
    monitor: { tipo: "material", q: "Monitor Multiparâmetro", cls: "6515" },
    classe6530: { tipo: "material", q: "", cls: "6530" },
    classe6510: { tipo: "material", q: "", cls: "6510" },
    classe6550: { tipo: "material", q: "", cls: "6550" },
    classe8715: { tipo: "servico", q: "", cls: "8715" },
    manutencao_raiox: { tipo: "servico", q: "Manutenção Raio X", cls: "" },
    classe9311: { tipo: "servico", q: "", cls: "9311" },
    telerradiologia: { tipo: "servico", q: "Telerradiologia", cls: "" },
    classe7323: { tipo: "servico", q: "", cls: "7323" },
    classe8356: { tipo: "servico", q: "", cls: "8356" },
    classe9422: { tipo: "servico", q: "", cls: "9422" },
  };
  const cfg = map[key];
  if (!cfg) return;
  setTipoObjeto(cfg.tipo, false);
  $("inputQuery").value = cfg.q;
  $("selectClasse").value = cfg.cls;
  $("inputClasseCustom").value = cfg.cls;
  runRadarSearch();
}

function buildSearchParams() {
  const params = new URLSearchParams();
  const q = $("inputQuery").value.trim();
  const classe = $("inputClasseCustom").value.trim() || $("selectClasse").value;
  const pdm = $("inputPdmCode").value.trim();
  const catmat = $("filterCatmat").value.trim();
  const uf = $("filterUf").value;
  const mod = $("filterModalidade").value;
  const status = $("filterStatus").value;
  const valMin = $("filterValMin").value.trim();
  const valMax = $("filterValMax").value.trim();
  const fonte = $("filterFonte").value;

  if (q) params.set("q", q);
  if (classe) params.set("codigo_classe", classe);
  if (pdm && state.tipoObjeto !== "servico") params.set("codigo_pdm", pdm);
  if (catmat) params.set("cod_item_catalogo", catmat);
  params.set("tipo_objeto", state.tipoObjeto);
  if (uf) params.set("uf", uf);
  if (mod) params.set("modalidade", mod);
  if (status) params.set("status", status);
  if (valMin) params.set("valor_min", valMin);
  if (valMax) params.set("valor_max", valMax);
  if (fonte) params.set("fonte", fonte);
  params.set("demo", state.demoMode ? "true" : "false");
  params.set("tamanho_pagina", "30");
  return params;
}

// --- Radar Search ---

async function runRadarSearch(monitorId = null) {
  const container = $("resultsContainer");
  const scopeLabel =
    state.tipoObjeto === "servico"
      ? "serviços médico-hospitalares (CATSER)"
      : state.tipoObjeto === "material"
      ? "materiais médico-hospitalares (CATMAT)"
      : "materiais e serviços médico-hospitalares";
  container.innerHTML = `<div class="card empty-state"><span class="loading-spinner"></span><div style="margin-top:10px;">Consultando ${scopeLabel} no PNCP e Compras.gov.br...</div></div>`;
  $("noticeBanner").classList.add("hidden");

  const params = buildSearchParams();
  if (monitorId) params.set("monitor_id", String(monitorId));

  try {
    const data = await apiFetch(`/api/opportunities/search?${params.toString()}`);
    state.lastSearch = data;
    resetLocalFilters(false);
    populateLocalFilterOptions(data.opportunities || []);
    renderKpis(data);
    renderAnalytics(data);
    renderNoticeBanner(data);
    applyLocalFiltersAndRender({ preserveTableHeader: false });
  } catch (err) {
    $("resultsFilterBar").classList.add("hidden");
    container.innerHTML = `<div class="card empty-state">Erro ao executar busca: ${escapeHtml(err.message)}</div>`;
  }
}

function renderNoticeBanner(data) {
  const banner = $("noticeBanner");
  if (data.modo_dados === "demo") {
    banner.className = "notice-banner info";
    banner.innerHTML = `
      <div><strong>Modo Demonstração Ativo:</strong> Exibindo licitações simuladas de Materiais e Serviços hospitalares. Desative o seletor no topo para consultar PNCP e Compras.gov.br ao vivo.</div>
      <button type="button" class="btn-outline-sm" id="btnSwitchLive">Voltar ao Modo Ao Vivo</button>
    `;
    $("btnSwitchLive").addEventListener("click", () => {
      $("toggleDemoMode").checked = false;
      state.demoMode = false;
      $("modeLabel").textContent = "Modo Ao Vivo (Gov.br)";
      runRadarSearch();
    });
  } else if (data.modo_dados === "offline_error") {
    banner.className = "notice-banner warning";
    banner.innerHTML = `
      <div><strong>APIs governamentais indisponíveis ou lentas neste momento:</strong> Não foi possível obter resposta ao vivo de PNCP / Compras.gov.br. Você pode tentar novamente ou ativar o Modo Demonstração.</div>
      <button type="button" class="btn-primary-sm" id="btnSwitchDemo">Ativar Modo Demonstração</button>
    `;
    $("btnSwitchDemo").addEventListener("click", () => {
      $("toggleDemoMode").checked = true;
      state.demoMode = true;
      $("modeLabel").textContent = "Modo Demonstração (Simulado)";
      runRadarSearch();
    });
  } else {
    banner.classList.add("hidden");
  }
}

function renderKpis(data) {
  const k = data.kpis || {};
  $("kpiTotal").textContent = k.total_oportunidades ?? 0;
  $("kpiModeMeta").textContent =
    data.modo_dados === "demo" ? "Base demonstrativa local" : "Dados ao vivo PNCP / Compras.gov.br";
  $("kpiValor").textContent = k.valor_total_estimado ? fmtBRL(k.valor_total_estimado) : "R$ 0,00";
  $("kpiUrgentes").textContent = k.encerrando_breve ?? 0;
  $("kpiOrgaos").textContent = k.orgaos_unicos ?? 0;
}

function renderAnalytics(data) {
  const ufList = data.analytics?.por_uf || [];
  const maxCount = Math.max(1, ...ufList.map((u) => u.count));
  $("chartUf").innerHTML = ufList.length
    ? ufList
        .map(
          (u) => `
      <div class="bar-row clickable ${state.localFilters.uf === u.uf ? "active-uf" : ""}" data-chart-uf="${escapeHtml(u.uf)}" title="Clique para filtrar por ${escapeHtml(u.uf)}">
        <span class="bar-uf mono">${escapeHtml(u.uf)}</span>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.round((u.count / maxCount) * 100)}%"></div></div>
        <span class="bar-val mono">${u.count} · ${u.valor ? fmtBRL(u.valor).replace(",00", "") : "—"}</span>
      </div>`
        )
        .join("")
    : `<div class="muted-xs">Sem dados de UF para esta consulta.</div>`;

  $("chartUf").querySelectorAll("[data-chart-uf]").forEach((row) => {
    row.addEventListener("click", () => {
      const uf = row.dataset.chartUf;
      state.localFilters.uf = state.localFilters.uf === uf ? "" : uf;
      syncBarFiltersFromState();
      syncTableFiltersFromState();
      applyLocalFiltersAndRender({ preserveTableHeader: true });
    });
  });

  const mods = data.analytics?.por_modalidade || [];
  $("chartModalidade").innerHTML = mods.length
    ? mods
        .map((m) => `<span class="mod-chip"><strong>${m.count}</strong> ${escapeHtml(m.modalidade)}</span>`)
        .join("")
    : `<div class="muted-xs">Sem modalidades retornadas.</div>`;

  const diags = data.diagnostics || [];
  $("diagnosticsBox").innerHTML = diags
    .map(
      (d) => `
    <div class="diag-line">
      <span class="diag-badge ${d.status === "ok" ? "ok" : "erro"}">${escapeHtml(d.status)}</span>
      <span><strong>${escapeHtml(d.fonte)}</strong>${d.query ? ` (${escapeHtml(d.query)})` : ""}: ${
        d.status === "ok" ? `${d.registros} oportunidade(s)` : escapeHtml(d.detalhe || "falha")
      }</span>
    </div>`
    )
    .join("");
}

function urgencyBadge(opp) {
  const u = opp.urgencia;
  const d = opp.dias_restantes;
  if (u === "critica") return `<span class="badge badge-critica">Encerra em ${d <= 0 ? "hoje" : d + "d"}</span>`;
  if (u === "atencao") return `<span class="badge badge-atencao">Encerra em ${d}d</span>`;
  if (u === "aberta") return `<span class="badge badge-aberta">${d != null ? `Aberta (${d}d)` : "Aberta"}</span>`;
  if (u === "encerrada") return `<span class="badge badge-encerrada">Encerrada</span>`;
  return `<span class="badge badge-pdm">${escapeHtml(opp.situacao || "Divulgada")}</span>`;
}

function tipoObjetoBadge(opp) {
  const isSrv = (opp.tipo_objeto || "").toLowerCase().startsWith("servi");
  return isSrv
    ? `<span class="badge badge-servico">Serviço (CATSER)</span>`
    : `<span class="badge badge-material">Material (CATMAT)</span>`;
}

// --- Client-Side Instant Filter & Sort Engine (Cards & Tabela) ---

function resetLocalFilters(shouldRender = true) {
  state.localFilters = {
    text: "",
    orgao: "",
    objeto: "",
    tipo: "",
    uf: "",
    modalidade: "",
    fonte: "",
    urgencia: "",
    valor: "",
  };
  state.localSort = "default";
  syncBarFiltersFromState();
  syncTableFiltersFromState();
  if (shouldRender && state.lastSearch) {
    applyLocalFiltersAndRender({ preserveTableHeader: false });
  }
}

function syncBarFiltersFromState() {
  const f = state.localFilters;
  if ($("rfText")) $("rfText").value = f.text;
  if ($("rfTipo")) $("rfTipo").value = f.tipo;
  if ($("rfUf")) $("rfUf").value = f.uf;
  if ($("rfModalidade")) $("rfModalidade").value = f.modalidade;
  if ($("rfFonte")) $("rfFonte").value = f.fonte;
  if ($("rfUrgencia")) $("rfUrgencia").value = f.urgencia;
  if ($("rfValor")) $("rfValor").value = f.valor;
  if ($("localSort")) $("localSort").value = state.localSort;
}

function syncTableFiltersFromState() {
  const f = state.localFilters;
  const setVal = (id, val) => {
    const el = $(id);
    if (el && el.value !== val) el.value = val;
  };
  setVal("tblFilterTipo", f.tipo);
  setVal("tblFilterOrgao", f.orgao);
  setVal("tblFilterUf", f.uf);
  setVal("tblFilterObjeto", f.objeto);
  setVal("tblFilterModalidade", f.modalidade);
  setVal("tblFilterFonte", f.fonte);
  setVal("tblFilterValor", f.valor);
  setVal("tblFilterUrgencia", f.urgencia);
}

function getDistinctCounts(list, getter) {
  const map = new Map();
  list.forEach((item) => {
    const val = getter(item);
    if (!val) return;
    map.set(val, (map.get(val) || 0) + 1);
  });
  return Array.from(map.entries()).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

function populateLocalFilterOptions(allItems) {
  const bar = $("resultsFilterBar");
  if (!allItems.length) {
    bar.classList.add("hidden");
    return;
  }
  bar.classList.remove("hidden");

  const ufs = getDistinctCounts(allItems, (o) => o.uf || "N/I");
  const mods = getDistinctCounts(allItems, (o) => o.modalidade || "Outras");
  const fontes = getDistinctCounts(allItems, (o) => o.fonte || "PNCP");

  $("rfUf").innerHTML =
    '<option value="">Todas</option>' +
    ufs.map(([u, c]) => `<option value="${escapeHtml(u)}">${escapeHtml(u)} (${c})</option>`).join("");
  $("rfModalidade").innerHTML =
    '<option value="">Todas</option>' +
    mods.map(([m, c]) => `<option value="${escapeHtml(m)}">${escapeHtml(m)} (${c})</option>`).join("");
  $("rfFonte").innerHTML =
    '<option value="">Todas</option>' +
    fontes.map(([f, c]) => `<option value="${escapeHtml(f)}">${escapeHtml(f)} (${c})</option>`).join("");
}

function hasActiveLocalFilters() {
  const f = state.localFilters;
  return Boolean(
    f.text.trim() ||
      f.orgao.trim() ||
      f.objeto.trim() ||
      f.tipo ||
      f.uf ||
      f.modalidade ||
      f.fonte ||
      f.urgencia ||
      f.valor
  );
}

function getFilteredOpportunities() {
  const all = state.lastSearch?.opportunities || [];
  const f = state.localFilters;
  const textNorm = normStr(f.text);
  const orgaoNorm = normStr(f.orgao);
  const objetoNorm = normStr(f.objeto);

  let filtered = all.filter((o) => {
    const isSrv = (o.tipo_objeto || "").toLowerCase().startsWith("servi");
    if (f.tipo === "servico" && !isSrv) return false;
    if (f.tipo === "material" && isSrv) return false;

    const ufVal = o.uf || "N/I";
    if (f.uf && ufVal !== f.uf) return false;

    const modVal = o.modalidade || "Outras";
    if (f.modalidade && modVal !== f.modalidade) return false;

    const fonteVal = o.fonte || "PNCP";
    if (f.fonte && fonteVal !== f.fonte) return false;

    if (f.urgencia && (o.urgencia || "") !== f.urgencia) return false;

    const val = Number(o.valor_estimado || 0);
    if (f.valor === "com_valor" && val <= 0) return false;
    if (f.valor === "sob_consulta" && val > 0) return false;
    if (f.valor === "100k" && val < 100000) return false;
    if (f.valor === "500k" && val < 500000) return false;
    if (f.valor === "1m" && val < 1000000) return false;

    if (orgaoNorm) {
      const orgBlob = normStr(`${o.orgao_nome} ${o.municipio} ${o.uf} ${o.unidade_nome}`);
      if (!orgBlob.includes(orgaoNorm)) return false;
    }

    if (objetoNorm) {
      const objBlob = normStr(
        `${o.objeto} ${o.titulo} ${(o.pdms_matched || []).join(" ")} ${(o.classes_matched || []).join(" ")}`
      );
      if (!objBlob.includes(objetoNorm)) return false;
    }

    if (textNorm) {
      const fullBlob = normStr(
        `${o.orgao_nome} ${o.municipio} ${o.uf} ${o.objeto} ${o.titulo} ${o.numero_controle_pncp} ${o.modalidade} ${(o.pdms_matched || []).join(" ")} ${(o.classes_matched || []).join(" ")}`
      );
      const tokens = textNorm.split(/\s+/).filter(Boolean);
      if (!tokens.every((t) => fullBlob.includes(t))) return false;
    }
    return true;
  });

  // Ordenação local
  const sort = state.localSort;
  if (sort !== "default") {
    filtered = [...filtered];
    const dtMs = (iso) => {
      if (!iso) return Number.POSITIVE_INFINITY;
      const t = new Date(iso).getTime();
      return Number.isNaN(t) ? Number.POSITIVE_INFINITY : t;
    };
    if (sort === "score_desc") filtered.sort((a, b) => (b.score || 0) - (a.score || 0));
    else if (sort === "score_asc") filtered.sort((a, b) => (a.score || 0) - (b.score || 0));
    else if (sort === "valor_desc") filtered.sort((a, b) => (b.valor_estimado || 0) - (a.valor_estimado || 0));
    else if (sort === "valor_asc") filtered.sort((a, b) => (a.valor_estimado || 0) - (b.valor_estimado || 0));
    else if (sort === "encerramento_asc") filtered.sort((a, b) => dtMs(a.data_encerramento) - dtMs(b.data_encerramento));
    else if (sort === "encerramento_desc") filtered.sort((a, b) => dtMs(b.data_encerramento) - dtMs(a.data_encerramento));
    else if (sort === "orgao_asc") filtered.sort((a, b) => (a.orgao_nome || "").localeCompare(b.orgao_nome || ""));
    else if (sort === "orgao_desc") filtered.sort((a, b) => (b.orgao_nome || "").localeCompare(a.orgao_nome || ""));
    else if (sort === "uf_asc") filtered.sort((a, b) => (a.uf || "ZZ").localeCompare(b.uf || "ZZ"));
  }

  return filtered;
}

function renderActiveFilterChips() {
  const f = state.localFilters;
  const chips = [];
  if (f.text.trim()) chips.push({ key: "text", label: `Busca: "${f.text.trim()}"` });
  if (f.orgao.trim()) chips.push({ key: "orgao", label: `Órgão/Cidade: "${f.orgao.trim()}"` });
  if (f.objeto.trim()) chips.push({ key: "objeto", label: `Objeto: "${f.objeto.trim()}"` });
  if (f.tipo) chips.push({ key: "tipo", label: `Tipo: ${f.tipo === "servico" ? "Serviço" : "Material"}` });
  if (f.uf) chips.push({ key: "uf", label: `UF: ${f.uf}` });
  if (f.modalidade) chips.push({ key: "modalidade", label: `Modalidade: ${f.modalidade}` });
  if (f.fonte) chips.push({ key: "fonte", label: `Fonte: ${f.fonte}` });
  if (f.urgencia) chips.push({ key: "urgencia", label: `Prazo: ${f.urgencia}` });
  if (f.valor) {
    const mapV = {
      com_valor: "Com valor",
      sob_consulta: "Sob consulta",
      "100k": "≥ R$ 100 mil",
      "500k": "≥ R$ 500 mil",
      "1m": "≥ R$ 1 milhão",
    };
    chips.push({ key: "valor", label: `Valor: ${mapV[f.valor] || f.valor}` });
  }

  const wrap = $("rfActiveChips");
  const resetBtn = $("btnResetLocalFilters");
  if (!chips.length) {
    wrap.classList.add("hidden");
    resetBtn.classList.add("hidden");
    return;
  }
  resetBtn.classList.remove("hidden");
  wrap.classList.remove("hidden");
  wrap.innerHTML =
    `<span class="muted-xs" style="font-weight:600;">Filtros ativos:</span>` +
    chips
      .map(
        (c) =>
          `<span class="rf-chip">${escapeHtml(c.label)}<button type="button" data-clear-chip="${c.key}" aria-label="Remover filtro">&times;</button></span>`
      )
      .join("");

  wrap.querySelectorAll("[data-clear-chip]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.localFilters[btn.dataset.clearChip] = "";
      syncBarFiltersFromState();
      syncTableFiltersFromState();
      applyLocalFiltersAndRender({ preserveTableHeader: true });
    });
  });
}

function applyLocalFiltersAndRender({ preserveTableHeader = false } = {}) {
  const all = state.lastSearch?.opportunities || [];
  const filtered = getFilteredOpportunities();

  // Atualiza destaque de UF no gráfico
  $("chartUf")
    .querySelectorAll("[data-chart-uf]")
    .forEach((row) => row.classList.toggle("active-uf", row.dataset.chartUf === state.localFilters.uf));

  renderActiveFilterChips();

  const srvCount = filtered.filter((o) => (o.tipo_objeto || "").toLowerCase().startsWith("servi")).length;
  const matCount = filtered.length - srvCount;
  if (hasActiveLocalFilters()) {
    $("resultsCount").textContent = `Exibindo ${filtered.length} de ${all.length} licitação(ões) · ${matCount} Material(is) · ${srvCount} Serviço(s)`;
  } else {
    $("resultsCount").textContent = `${filtered.length} licitação(ões) encontrada(s) · ${matCount} Material(is) · ${srvCount} Serviço(s)`;
  }

  if (state.layout === "table") {
    if (preserveTableHeader && $("resultsTableBody")) {
      renderTableBodyOnly(filtered);
    } else {
      renderTableFull(all, filtered);
    }
  } else {
    renderCards(filtered, all.length);
  }
}

function getHighlightTerm() {
  return state.localFilters.objeto.trim() || state.localFilters.text.trim() || $("inputQuery").value.trim();
}

function renderItemPreviewsHtml(o, idx, query, compact = false) {
  const previews = o.item_previews || [];
  const previewQuery = o.preview_query || query || "";
  if (previews.length) {
    const extra = Math.max(0, Number(o.total_matched_items || previews.length) - previews.length);
    return `
      <div class="item-preview-box ${compact ? "compact" : ""}">
        <div class="item-preview-header">
          <span>Encontrado nos itens do edital (${o.total_matched_items || previews.length} item${(o.total_matched_items || previews.length) > 1 ? "s" : ""})</span>
          ${extra > 0 ? `<span>+ ${extra} outro(s)</span>` : `<span>Clique para filtrar na íntegra ↗</span>`}
        </div>
        ${previews
          .map(
            (p) => `
          <div class="item-preview-row" data-inspect-filter="${idx}" title="Abrir página de itens já filtrada pelo termo">
            <span class="item-preview-num mono">Item #${escapeHtml(p.numeroItem)}</span>
            <span class="item-preview-snippet">${highlightMultiTokens(p.snippet, previewQuery)}</span>
            ${p.valorTotal ? `<span class="item-preview-val mono">${fmtBRL(p.valorTotal)}</span>` : ""}
          </div>`
          )
          .join("")}
      </div>`;
  }
  // Se houve busca textual e ainda não carregou prévia (ex.: resultado além do top 15), oferece botão sob demanda
  if (previewQuery && o.cnpj && o.ano && o.sequencial && !o._previewChecked) {
    return `<button type="button" class="btn-preview-fetch" data-load-preview="${idx}">Localizar "${escapeHtml(previewQuery)}" nos itens</button>`;
  }
  return "";
}

function buildTableRowsHtml(list) {
  const q = getHighlightTerm();
  const savedIds = new Set(state.pipeline.map((p) => p.opportunity_id));
  if (!list.length) {
    return `<tr><td colspan="7" class="empty-state">Nenhuma licitação corresponde aos filtros aplicados na tabela. <button type="button" class="btn-outline-sm" id="btnInlineClearTable" style="margin-left:8px;">Limpar filtros</button></td></tr>`;
  }
  return list
    .map(
      (o, idx) => `
    <tr>
      <td>
        <span class="badge badge-score mono">${o.score}</span><br/>
        <div style="margin-top:4px;">${tipoObjetoBadge(o)}</div>
      </td>
      <td>
        <strong>${escapeHtml(o.orgao_nome)}</strong><br/>
        <span class="muted-xs">${escapeHtml(o.municipio || "")}${o.uf ? " / " + escapeHtml(o.uf) : ""}</span>
      </td>
      <td style="max-width:420px;">
        <div>${highlightText(o.objeto, q)}</div>
        ${renderItemPreviewsHtml(o, idx, q, true)}
      </td>
      <td>
        ${escapeHtml(o.modalidade)}<br/>
        <span class="badge badge-fonte" style="margin-top:4px;">${escapeHtml(o.fonte)}</span>
      </td>
      <td class="mono"><strong>${fmtBRL(o.valor_estimado)}</strong></td>
      <td class="mono">${fmtDate(o.data_encerramento)}<br/>${urgencyBadge(o)}</td>
      <td>
        <div style="display:flex;flex-direction:column;gap:5px;">
          <button class="btn-primary-sm" data-inspect="${idx}">Itens & Editais</button>
          <button class="btn-outline-sm" data-save="${idx}">${savedIds.has(o.id) ? "No Funil ✓" : "+ Funil"}</button>
        </div>
      </td>
    </tr>`
    )
    .join("");
}

function bindRowActions(rootEl, list) {
  rootEl.querySelectorAll("[data-inspect]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const opp = list[Number(btn.dataset.inspect)];
      openOpportunityDrawer(opp, opp.preview_query || $("inputQuery").value.trim());
    });
  });
  rootEl.querySelectorAll("[data-inspect-filter]").forEach((el) => {
    el.addEventListener("click", () => {
      const opp = list[Number(el.dataset.inspectFilter)];
      openOpportunityDrawer(opp, opp.preview_query || $("inputQuery").value.trim());
    });
  });
  rootEl.querySelectorAll("[data-load-preview]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const opp = list[Number(btn.dataset.loadPreview)];
      const qTerm = opp.preview_query || $("inputQuery").value.trim();
      if (!opp || !qTerm) return;
      btn.disabled = true;
      btn.textContent = "Buscando nos itens...";
      try {
        const res = await apiFetch(
          `/api/opportunities/${opp.cnpj}/${opp.ano}/${opp.sequencial}/item-preview?q=${encodeURIComponent(qTerm)}&demo=${state.demoMode}`
        );
        opp.item_previews = res.item_previews || [];
        opp.total_matched_items = res.total_matched_items || 0;
        opp._previewChecked = true;
        if (!opp.item_previews.length) {
          showToast(`Termo "${qTerm}" encontrado apenas no texto do Objeto (não nos primeiros itens).`);
        }
        applyLocalFiltersAndRender({ preserveTableHeader: true });
      } catch {
        btn.disabled = false;
        btn.textContent = "Tentar novamente";
      }
    });
  });
  rootEl.querySelectorAll("[data-save]").forEach((btn) => {
    btn.addEventListener("click", () => saveToPipeline(list[Number(btn.dataset.save)], btn));
  });
  const clearBtn = rootEl.querySelector("#btnInlineClearTable");
  if (clearBtn) clearBtn.addEventListener("click", () => resetLocalFilters(true));
}

function renderTableBodyOnly(filtered) {
  const tbody = $("resultsTableBody");
  if (!tbody) return;
  tbody.innerHTML = buildTableRowsHtml(filtered);
  bindRowActions(tbody, filtered);
}

function sortIndicator(colKey) {
  if (state.localSort === `${colKey}_asc`) return `<span class="sort-arrow">▲</span>`;
  if (state.localSort === `${colKey}_desc`) return `<span class="sort-arrow">▼</span>`;
  return `<span class="sort-arrow">↕</span>`;
}

function toggleColumnSort(colKey) {
  if (state.localSort === `${colKey}_desc`) state.localSort = `${colKey}_asc`;
  else if (state.localSort === `${colKey}_asc`) state.localSort = `${colKey}_desc`;
  else state.localSort = colKey === "encerramento" || colKey === "orgao" ? `${colKey}_asc` : `${colKey}_desc`;
  syncBarFiltersFromState();
  applyLocalFiltersAndRender({ preserveTableHeader: false });
}

function renderTableFull(allItems, filtered) {
  const container = $("resultsContainer");
  container.className = "";
  if (!allItems.length) {
    container.innerHTML = `<div class="card empty-state">Nenhuma oportunidade encontrada para os filtros atuais. Experimente ampliar a situação para "Todas" ou escolher um dos atalhos de Materiais ou Serviços acima.</div>`;
    return;
  }

  const f = state.localFilters;
  const ufs = getDistinctCounts(allItems, (o) => o.uf || "N/I");
  const mods = getDistinctCounts(allItems, (o) => o.modalidade || "Outras");
  const fontes = getDistinctCounts(allItems, (o) => o.fonte || "PNCP");

  container.innerHTML = `
    <div class="data-table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th class="sortable ${state.localSort.startsWith("score") ? "sorted" : ""}" data-sort-col="score">Score / Tipo ${sortIndicator("score")}</th>
            <th class="sortable ${state.localSort.startsWith("orgao") ? "sorted" : ""}" data-sort-col="orgao">Órgão / UF ${sortIndicator("orgao")}</th>
            <th>Objeto</th>
            <th>Modalidade / Fonte</th>
            <th class="sortable ${state.localSort.startsWith("valor") ? "sorted" : ""}" data-sort-col="valor">Valor Estimado ${sortIndicator("valor")}</th>
            <th class="sortable ${state.localSort.startsWith("encerramento") ? "sorted" : ""}" data-sort-col="encerramento">Encerramento ${sortIndicator("encerramento")}</th>
            <th>Ações</th>
          </tr>
          <tr class="table-filter-row">
            <th>
              <div class="tbl-col-filter">
                <select id="tblFilterTipo" title="Filtrar por Tipo">
                  <option value="">Todos</option>
                  <option value="material" ${f.tipo === "material" ? "selected" : ""}>Material</option>
                  <option value="servico" ${f.tipo === "servico" ? "selected" : ""}>Serviço</option>
                </select>
              </div>
            </th>
            <th>
              <div class="tbl-col-filter">
                <input type="text" id="tblFilterOrgao" value="${escapeHtml(f.orgao)}" placeholder="Filtrar órgão/cidade..." />
                <select id="tblFilterUf" title="Filtrar por UF">
                  <option value="">Todas UFs</option>
                  ${ufs.map(([u, c]) => `<option value="${escapeHtml(u)}" ${f.uf === u ? "selected" : ""}>${escapeHtml(u)} (${c})</option>`).join("")}
                </select>
              </div>
            </th>
            <th>
              <div class="tbl-col-filter">
                <input type="text" id="tblFilterObjeto" value="${escapeHtml(f.objeto)}" placeholder="Filtrar palavras no objeto..." />
              </div>
            </th>
            <th>
              <div class="tbl-col-filter">
                <select id="tblFilterModalidade" title="Filtrar por Modalidade">
                  <option value="">Todas modalidades</option>
                  ${mods.map(([m, c]) => `<option value="${escapeHtml(m)}" ${f.modalidade === m ? "selected" : ""}>${escapeHtml(m)} (${c})</option>`).join("")}
                </select>
                <select id="tblFilterFonte" title="Filtrar por Fonte">
                  <option value="">Todas fontes</option>
                  ${fontes.map(([fn, c]) => `<option value="${escapeHtml(fn)}" ${f.fonte === fn ? "selected" : ""}>${escapeHtml(fn)} (${c})</option>`).join("")}
                </select>
              </div>
            </th>
            <th>
              <div class="tbl-col-filter">
                <select id="tblFilterValor" title="Filtrar por Valor Estimado">
                  <option value="">Todos valores</option>
                  <option value="com_valor" ${f.valor === "com_valor" ? "selected" : ""}>Com valor</option>
                  <option value="sob_consulta" ${f.valor === "sob_consulta" ? "selected" : ""}>Sob consulta</option>
                  <option value="100k" ${f.valor === "100k" ? "selected" : ""}>≥ R$ 100 mil</option>
                  <option value="500k" ${f.valor === "500k" ? "selected" : ""}>≥ R$ 500 mil</option>
                  <option value="1m" ${f.valor === "1m" ? "selected" : ""}>≥ R$ 1 milhão</option>
                </select>
              </div>
            </th>
            <th>
              <div class="tbl-col-filter">
                <select id="tblFilterUrgencia" title="Filtrar por Prazo/Urgência">
                  <option value="">Todos prazos</option>
                  <option value="critica" ${f.urgencia === "critica" ? "selected" : ""}>Crítico (≤ 3d)</option>
                  <option value="atencao" ${f.urgencia === "atencao" ? "selected" : ""}>Atenção (≤ 7d)</option>
                  <option value="aberta" ${f.urgencia === "aberta" ? "selected" : ""}>Aberta</option>
                  <option value="encerrada" ${f.urgencia === "encerrada" ? "selected" : ""}>Encerrada</option>
                </select>
              </div>
            </th>
            <th>
              <button type="button" class="btn-ghost-sm" id="tblResetBtn" style="width:100%;">Limpar</button>
            </th>
          </tr>
        </thead>
        <tbody id="resultsTableBody">
          ${buildTableRowsHtml(filtered)}
        </tbody>
      </table>
    </div>`;

  // Bind sortable headers
  container.querySelectorAll("[data-sort-col]").forEach((th) => {
    th.addEventListener("click", () => toggleColumnSort(th.dataset.sortCol));
  });

  // Bind inline column filters (preserving header focus!)
  const bindTbl = (id, key, evt = "change") => {
    const el = $(id);
    if (!el) return;
    el.addEventListener(evt, (e) => {
      state.localFilters[key] = e.target.value;
      syncBarFiltersFromState();
      applyLocalFiltersAndRender({ preserveTableHeader: true });
    });
  };
  bindTbl("tblFilterTipo", "tipo", "change");
  bindTbl("tblFilterOrgao", "orgao", "input");
  bindTbl("tblFilterUf", "uf", "change");
  bindTbl("tblFilterObjeto", "objeto", "input");
  bindTbl("tblFilterModalidade", "modalidade", "change");
  bindTbl("tblFilterFonte", "fonte", "change");
  bindTbl("tblFilterValor", "valor", "change");
  bindTbl("tblFilterUrgencia", "urgencia", "change");
  $("tblResetBtn")?.addEventListener("click", () => resetLocalFilters(true));

  bindRowActions($("resultsTableBody"), filtered);
}

function renderCards(list, totalLoaded) {
  const q = getHighlightTerm();
  const container = $("resultsContainer");
  container.className = "results-cards";

  if (!list.length) {
    container.innerHTML = totalLoaded
      ? `<div class="card empty-state">Nenhuma das ${totalLoaded} licitações corresponde aos filtros locais ativos. <button type="button" class="btn-outline-sm" id="btnInlineClearTable" style="margin-left:8px;">Limpar filtros</button></div>`
      : `<div class="card empty-state">Nenhuma oportunidade encontrada para os filtros atuais. Experimente ampliar a situação para "Todas" ou escolher um dos atalhos de Materiais ou Serviços acima.</div>`;
    bindRowActions(container, []);
    return;
  }

  const savedIds = new Set(state.pipeline.map((p) => p.opportunity_id));
  container.innerHTML = list
    .map(
      (o, idx) => `
    <article class="opp-card">
      <div class="opp-top">
        <div class="opp-badges">
          <span class="badge badge-score mono">Score ${o.score}</span>
          ${tipoObjetoBadge(o)}
          ${urgencyBadge(o)}
          <span class="badge badge-fonte">${escapeHtml(o.fonte)}</span>
          ${(o.classes_matched || []).map((c) => `<span class="badge badge-classe">${escapeHtml(c)}</span>`).join("")}
          ${(o.pdms_matched || []).slice(0, 3).map((p) => `<span class="badge badge-pdm">${escapeHtml(p)}</span>`).join("")}
        </div>
        <div>
          <div class="opp-value mono">${fmtBRL(o.valor_estimado)}</div>
          <div class="opp-value-sub">Encerramento: ${fmtDate(o.data_encerramento)}</div>
        </div>
      </div>
      <div class="opp-org">${escapeHtml(o.orgao_nome)}</div>
      <div class="opp-meta-line">
        <span><strong>Local:</strong> ${escapeHtml(o.municipio || "N/I")}${o.uf ? " - " + escapeHtml(o.uf) : ""}</span>
        <span><strong>Modalidade:</strong> ${escapeHtml(o.modalidade)}</span>
        ${o.numero_controle_pncp ? `<span class="mono"><strong>PNCP:</strong> ${escapeHtml(o.numero_controle_pncp)}</span>` : ""}
      </div>
      <div class="opp-objeto">${highlightText(o.objeto, q)}</div>
      ${renderItemPreviewsHtml(o, idx, q, false)}
      <div class="opp-footer">
        <span class="muted-xs">Publicação: ${fmtDate(o.data_publicacao)}${o.itens_destaque?.length ? ` · ${o.itens_destaque.length} item(ns) pré-identificado(s)` : ""}</span>
        <div class="opp-actions">
          <button type="button" class="btn-primary-sm" data-inspect="${idx}">Ver Itens & Editais</button>
          <button type="button" class="btn-outline-sm" data-save="${idx}">${savedIds.has(o.id) ? "Salvo no Funil ✓" : "+ Salvar no Funil"}</button>
          ${
            o.url_pncp
              ? `<a class="btn-secondary-sm" href="${escapeHtml(o.url_pncp)}" target="_blank" rel="noopener" style="text-decoration:none;">Abrir no PNCP ↗</a>`
              : ""
          }
        </div>
      </div>
    </article>`
    )
    .join("");

  bindRowActions(container, list);
}

// --- Full-Page Opportunity Detail View (Itens + Editais PNCP + Filtro "Contém Texto") ---

function highlightMultiTokens(text, query) {
  let safe = escapeHtml(cleanText(text || ""));
  const tokens = (query || "")
    .trim()
    .split(/\s+/)
    .filter((t) => t.length >= 2);
  if (!tokens.length) return safe;
  try {
    const pattern = tokens
      .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
      .join("|");
    return safe.replace(new RegExp(`(${pattern})`, "gi"), "<mark>$1</mark>");
  } catch {
    return safe;
  }
}

async function openOpportunityDrawer(opp, initialItemFilter = "") {
  switchView("detail");
  window.scrollTo({ top: 0, behavior: "smooth" });

  $("detailTopActions").innerHTML = `
    ${opp.url_pncp ? `<a href="${escapeHtml(opp.url_pncp)}" target="_blank" rel="noopener" class="btn-primary-sm" style="text-decoration:none;">Abrir Edital no PNCP ↗</a>` : ""}
    <button type="button" class="btn-outline-sm" id="detailSaveBtn">+ Salvar no Funil</button>
  `;
  $("detailSaveBtn")?.addEventListener("click", () => saveToPipeline(opp, $("detailSaveBtn")));

  $("detailPageContent").innerHTML = `
    <div class="card detail-summary-card">
      <div class="detail-eyebrow mono">${escapeHtml(opp.tipo_objeto || "Material")} · ${escapeHtml(opp.numero_controle_pncp || opp.id)}</div>
      <h2 class="detail-org-title">${escapeHtml(opp.orgao_nome)}</h2>
      <p style="font-size:13.5px;color:var(--slate-700);">${escapeHtml(opp.objeto)}</p>
    </div>
    <div class="card empty-state">
      <span class="loading-spinner"></span>
      <div style="margin-top:10px;">Carregando todos os itens e editais oficiais no PNCP...</div>
    </div>
  `;

  let details = null;
  if (opp.cnpj && opp.ano && opp.sequencial) {
    try {
      details = await apiFetch(
        `/api/opportunities/${opp.cnpj}/${opp.ano}/${opp.sequencial}/details?demo=${state.demoMode}`
      );
    } catch (e) {
      details = { itens: [], arquivos: [], errors: [e.message] };
    }
  }

  const isSrvOpp = (opp.tipo_objeto || "").toLowerCase().startsWith("servi");
  const itens = details?.itens?.length
    ? details.itens
    : (opp.itens_destaque || []).map((i) => ({
        numeroItem: i.numero,
        descricao: i.descricao,
        informacaoComplementar: "",
        quantidade: i.quantidade,
        unidadeMedida: i.unidade,
        valorUnitarioEstimado: i.valor_unitario,
        valorTotal: i.valor_total,
        codigoCatmat: i.codigo_catmat,
        situacaoCompraItemNome: "",
      }));
  const arquivos = details?.arquivos || [];

  const totalCalculado =
    Number(opp.valor_estimado || 0) ||
    itens.reduce((acc, it) => acc + Number(it.valorTotal || 0), 0);

  // Pré-preenche "Contém texto nos itens" apenas se algum item realmente contém o termo buscado
  const initialClean = (initialItemFilter || "").trim();
  const initialTokens = normStr(initialClean).split(/\s+/).filter(Boolean);
  const hasMatchInItems =
    initialTokens.length > 0 &&
    itens.some((it) => {
      const b = normStr(`${it.descricao || ""} ${it.informacaoComplementar || ""} ${it.codigoCatmat || ""}`);
      return initialTokens.every((t) => b.includes(t));
    });

  state.detailContext = {
    opp,
    itens,
    arquivos,
    isSrvOpp,
    filters: {
      contains: hasMatchInItems ? initialClean : "",
      exclude: "",
      situacao: "",
      sort: "num_asc",
    },
  };

  const situacoes = getDistinctCounts(itens, (it) => it.situacaoCompraItemNome || "");

  $("detailTopActions").innerHTML = `
    <button type="button" class="btn-outline-sm" id="detailExportItemsCsv">Exportar Itens Filtrados (CSV)</button>
    <button type="button" class="btn-outline-sm" id="detailSaveBtn">+ Salvar no Funil</button>
    ${opp.url_pncp ? `<a href="${escapeHtml(opp.url_pncp)}" target="_blank" rel="noopener" class="btn-primary-sm" style="text-decoration:none;">Abrir Edital no PNCP ↗</a>` : ""}
  `;
  $("detailSaveBtn")?.addEventListener("click", () => saveToPipeline(opp, $("detailSaveBtn")));
  $("detailExportItemsCsv")?.addEventListener("click", exportFilteredDetailItemsCsv);

  $("detailPageContent").innerHTML = `
    <div class="card detail-summary-card">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;">
        <div>
          <div class="detail-eyebrow mono">${escapeHtml(opp.numero_controle_pncp || opp.id)}</div>
          <h2 class="detail-org-title">${escapeHtml(opp.orgao_nome)}</h2>
        </div>
        <div class="opp-badges">
          ${tipoObjetoBadge(opp)}
          ${urgencyBadge(opp)}
          <span class="badge badge-fonte">${escapeHtml(opp.fonte)}</span>
        </div>
      </div>

      <div class="detail-meta-grid">
        <div class="detail-meta-item">
          <span class="detail-meta-label">Local</span>
          <span class="detail-meta-val">${escapeHtml(opp.municipio || "N/I")}${opp.uf ? " / " + escapeHtml(opp.uf) : ""}</span>
        </div>
        <div class="detail-meta-item">
          <span class="detail-meta-label">Modalidade</span>
          <span class="detail-meta-val">${escapeHtml(opp.modalidade)}</span>
        </div>
        <div class="detail-meta-item">
          <span class="detail-meta-label">Encerramento</span>
          <span class="detail-meta-val mono">${fmtDate(opp.data_encerramento)}</span>
        </div>
        <div class="detail-meta-item">
          <span class="detail-meta-label">Valor Estimado</span>
          <span class="detail-meta-val mono accent-teal">${fmtBRL(totalCalculado)}</span>
        </div>
      </div>

      <p style="font-size:13.5px;color:var(--slate-700);line-height:1.55;"><strong>Objeto:</strong> ${escapeHtml(opp.objeto)}</p>
    </div>

    <div class="card" style="margin-bottom:14px;">
      <div class="card-header-sm">
        <h3>Editais & Documentos Anexos (${arquivos.length})</h3>
        <span class="muted-xs">Download direto do PNCP</span>
      </div>
      ${
        arquivos.length
          ? `<div class="detail-files-grid">${arquivos
              .map(
                (a) => `
          <a class="file-link-card" href="${escapeHtml(a.url)}" target="_blank" rel="noopener">
            <div>
              <div style="font-size:12.5px;font-weight:600;">${escapeHtml(a.titulo)}</div>
              <div class="muted-xs">${escapeHtml(a.tipoDocumentoNome)} · ${fmtDate(a.dataPublicacaoPncp)}</div>
            </div>
            <span class="pill-soft">Baixar ↗</span>
          </a>`
              )
              .join("")}</div>`
          : `<div class="muted-xs">Nenhum anexo retornado diretamente pela API. Use o botão "Abrir Edital no PNCP" acima.</div>`
      }
    </div>

    <div class="card">
      <div class="card-header-sm">
        <div>
          <h3>Itens da Contratação (${itens.length} carregados)</h3>
          <p class="muted-xs">Use o filtro "Contém texto" abaixo para localizar rapidamente equipamentos, insumos ou serviços específicos dentro desta licitação</p>
        </div>
      </div>

      <div class="detail-items-toolbar">
        <div class="rf-field">
          <label for="itemFilterContains">Contém texto nos itens</label>
          <input
            type="text"
            id="itemFilterContains"
            value="${escapeHtml(state.detailContext.filters.contains)}"
            placeholder='Ex: "raio x", "cateter", "seringa 10ml", "monitor", código CATMAT/CATSER...'
            autocomplete="off"
          />
        </div>
        <div class="rf-field">
          <label for="itemFilterExclude">Não contém (excluir)</label>
          <input
            type="text"
            id="itemFilterExclude"
            placeholder='Ex: "descartavel", "veterinario"...'
            autocomplete="off"
          />
        </div>
        <div class="rf-field">
          <label for="itemFilterSituacao">Situação</label>
          <select id="itemFilterSituacao">
            <option value="">Todas</option>
            ${situacoes.map(([s, c]) => `<option value="${escapeHtml(s)}">${escapeHtml(s)} (${c})</option>`).join("")}
          </select>
        </div>
        <div class="rf-field">
          <label for="itemFilterSort">Ordenar itens</label>
          <select id="itemFilterSort">
            <option value="num_asc">Nº do Item (1 → N)</option>
            <option value="total_desc">Maior Valor Total</option>
            <option value="unit_desc">Maior Valor Unitário</option>
            <option value="qtd_desc">Maior Quantidade</option>
            <option value="desc_asc">Descrição (A → Z)</option>
          </select>
        </div>
        <div class="rf-actions">
          <button type="button" class="btn-outline-sm" id="btnResetItemFilters">Limpar</button>
        </div>
      </div>

      <div class="detail-items-stats">
        <span id="detailItemsCount" style="font-weight:600;color:var(--slate-700);"></span>
        <span id="detailItemsSubtotal" class="detail-items-subtotal mono"></span>
      </div>

      <div class="data-table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th style="width:68px;">Item</th>
              <th style="width:125px;">${isSrvOpp ? "CATSER" : "CATMAT"}</th>
              <th>Descrição & Especificação</th>
              <th style="width:120px;">Qtd / Unid.</th>
              <th style="width:130px;">Valor Unit.</th>
              <th style="width:140px;">Valor Total</th>
              <th style="width:125px;">Ação</th>
            </tr>
          </thead>
          <tbody id="detailItemsTbody"></tbody>
        </table>
      </div>
    </div>
  `;

  $("itemFilterContains").addEventListener("input", (e) => {
    state.detailContext.filters.contains = e.target.value;
    renderDetailItemsBody();
  });
  $("itemFilterExclude").addEventListener("input", (e) => {
    state.detailContext.filters.exclude = e.target.value;
    renderDetailItemsBody();
  });
  $("itemFilterSituacao").addEventListener("change", (e) => {
    state.detailContext.filters.situacao = e.target.value;
    renderDetailItemsBody();
  });
  $("itemFilterSort").addEventListener("change", (e) => {
    state.detailContext.filters.sort = e.target.value;
    renderDetailItemsBody();
  });
  $("btnResetItemFilters").addEventListener("click", () => {
    state.detailContext.filters = { contains: "", exclude: "", situacao: "", sort: "num_asc" };
    $("itemFilterContains").value = "";
    $("itemFilterExclude").value = "";
    $("itemFilterSituacao").value = "";
    $("itemFilterSort").value = "num_asc";
    renderDetailItemsBody();
  });

  renderDetailItemsBody();
}

function getFilteredDetailItems() {
  const ctx = state.detailContext;
  if (!ctx) return [];
  const { contains, exclude, situacao, sort } = ctx.filters;
  const incTokens = normStr(contains).split(/\s+/).filter(Boolean);
  const excTokens = normStr(exclude).split(/\s+/).filter(Boolean);

  let rows = ctx.itens.filter((it) => {
    if (situacao && (it.situacaoCompraItemNome || "") !== situacao) return false;
    const blob = normStr(
      `${it.numeroItem} ${it.codigoCatmat || ""} ${it.descricao || ""} ${it.informacaoComplementar || ""} ${it.unidadeMedida || ""} ${it.situacaoCompraItemNome || ""}`
    );
    if (incTokens.length && !incTokens.every((t) => blob.includes(t))) return false;
    if (excTokens.length && excTokens.some((t) => blob.includes(t))) return false;
    return true;
  });

  rows = [...rows];
  if (sort === "total_desc") rows.sort((a, b) => Number(b.valorTotal || 0) - Number(a.valorTotal || 0));
  else if (sort === "unit_desc") rows.sort((a, b) => Number(b.valorUnitarioEstimado || 0) - Number(a.valorUnitarioEstimado || 0));
  else if (sort === "qtd_desc") rows.sort((a, b) => Number(b.quantidade || 0) - Number(a.quantidade || 0));
  else if (sort === "desc_asc") rows.sort((a, b) => (a.descricao || "").localeCompare(b.descricao || ""));
  else rows.sort((a, b) => Number(a.numeroItem || 0) - Number(b.numeroItem || 0));

  return rows;
}

function renderDetailItemsBody() {
  const ctx = state.detailContext;
  if (!ctx) return;
  const filtered = getFilteredDetailItems();
  const totalCount = ctx.itens.length;
  const subtotal = filtered.reduce((acc, it) => acc + Number(it.valorTotal || 0), 0);
  const query = ctx.filters.contains;

  $("detailItemsCount").textContent =
    filtered.length === totalCount
      ? `Exibindo todos os ${totalCount} item(ns) da contratação`
      : `Exibindo ${filtered.length} de ${totalCount} item(ns) (filtrados)`;
  $("detailItemsSubtotal").textContent = `Subtotal dos itens exibidos: ${fmtBRL(subtotal)}`;

  const tbody = $("detailItemsTbody");
  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-state">${
      totalCount
        ? "Nenhum item contém o texto informado. Ajuste ou limpe o filtro acima."
        : "Itens detalhados indisponíveis para esta contratação no momento."
    }</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered
    .map(
      (it) => `
    <tr>
      <td class="mono"><strong>#${escapeHtml(it.numeroItem)}</strong></td>
      <td class="mono">
        ${
          it.codigoCatmat
            ? `<span class="pill-soft">${ctx.isSrvOpp ? "CATSER" : "CATMAT"} ${escapeHtml(it.codigoCatmat)}</span>`
            : `<span class="muted-xs">—</span>`
        }
        ${it.situacaoCompraItemNome ? `<div class="muted-xs" style="margin-top:4px;">${escapeHtml(it.situacaoCompraItemNome)}</div>` : ""}
      </td>
      <td class="item-desc-cell">
        <div>${highlightMultiTokens(it.descricao || "Sem descrição", query)}</div>
        ${
          it.informacaoComplementar
            ? `<div class="item-comp-text">${highlightMultiTokens(it.informacaoComplementar, query)}</div>`
            : ""
        }
      </td>
      <td class="mono">${escapeHtml(it.quantidade)} ${escapeHtml(it.unidadeMedida || "UN")}</td>
      <td class="mono">${fmtBRL(it.valorUnitarioEstimado)}</td>
      <td class="mono"><strong style="color:var(--teal-700);">${fmtBRL(it.valorTotal)}</strong></td>
      <td>
        ${
          it.codigoCatmat
            ? `<button type="button" class="btn-outline-sm" data-price-code="${escapeHtml(it.codigoCatmat)}" data-price-type="${ctx.isSrvOpp ? "servico" : "material"}">Ver Preços</button>`
            : `<span class="muted-xs">—</span>`
        }
      </td>
    </tr>`
    )
    .join("");

  tbody.querySelectorAll("[data-price-code]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const code = btn.dataset.priceCode;
      const pType = btn.dataset.priceType || "material";
      switchView("prices");
      setPriceCatalogType(pType);
      $("inputPriceCatmat").value = code;
      runPriceBenchmark();
    });
  });
}

function exportFilteredDetailItemsCsv() {
  const ctx = state.detailContext;
  if (!ctx) return;
  const rows = getFilteredDetailItems();
  const sep = ";";
  const esc = (v) => `"${String(v ?? "").replaceAll('"', '""').replace(/\r?\n/g, " ")}"`;
  const header = ["Item", "Codigo_Catalogo", "Descricao", "Info_Complementar", "Quantidade", "Unidade", "Valor_Unitario", "Valor_Total", "Situacao"].join(sep);
  const body = rows.map((it) =>
    [
      it.numeroItem,
      it.codigoCatmat || "",
      esc(it.descricao),
      esc(it.informacaoComplementar),
      it.quantidade,
      esc(it.unidadeMedida),
      Number(it.valorUnitarioEstimado || 0).toFixed(2),
      Number(it.valorTotal || 0).toFixed(2),
      esc(it.situacaoCompraItemNome),
    ].join(sep)
  );
  const csv = "\uFEFF" + [header, ...body].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `itens_${(ctx.opp.numero_controle_pncp || "licitacao").replace(/[^a-zA-Z0-9_-]/g, "_")}.csv`;
  a.click();
  URL.revokeObjectURL(url);
  showToast(`${rows.length} item(ns) exportado(s) para CSV!`);
}

// --- CATMAT & CATSER Explorer ---

function setCatalogMode(mode) {
  state.catalogMode = mode;
  state.selectedClassCode = null;
  document.querySelectorAll("#catalogModeControl .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.catmode === mode);
  });
  $("catmatItemsBox").classList.add("hidden");
  $("btnSearchSelectedClass").classList.add("hidden");
  $("catmatClassFilter").value = "";
  $("pdmTextInput").value = "";

  if (mode === "servico") {
    $("catalogLeftTitle").textContent = "Classes CATSER (Serviços Hospitalares)";
    $("pdmPanelTitle").textContent = "Serviços Oficiais CATSER";
    $("pdmPanelSub").textContent =
      'Selecione uma classe CATSER à esquerda ou pesquise por texto (ex: "Tomografia", "Manutenção", "Locação", "Hemodiálise")';
    $("pdmTextInput").placeholder = 'Buscar serviço CATSER (ex: "Tomografia", "Manutenção", "Hemodiálise")...';
    $("pdmList").innerHTML = "";
  } else {
    $("catalogLeftTitle").textContent = "Classes CATMAT (Saúde / Grupo 65)";
    $("pdmPanelTitle").textContent = "PDMs (Padrão Descritivo de Material)";
    $("pdmPanelSub").textContent =
      'Selecione uma classe à esquerda ou pesquise por texto PDM (ex: "Raio X", "Monitor", "Seringa")';
    $("pdmTextInput").placeholder = 'Buscar PDM por texto (ex: "Raio X", "Ultrassom", "Cateter")...';
    $("pdmList").innerHTML = "";
  }
  renderCatalogClasses();
}

function renderCatalogClasses() {
  const source = state.catalogMode === "servico" ? state.serviceClasses : state.classes;
  const term = ($("catmatClassFilter").value || "").toLowerCase().trim();
  const filtered = term
    ? source.filter(
        (c) =>
          String(c.codigoClasse).includes(term) ||
          String(c.codigoGrupo || "").includes(term) ||
          (c.nomeClasse || "").toLowerCase().includes(term) ||
          (c.resumo || "").toLowerCase().includes(term)
      )
    : source;

  const el = $("catmatClassList");
  el.innerHTML = filtered
    .map(
      (c) => `
    <div class="class-item ${state.selectedClassCode === c.codigoClasse ? "active" : ""}" data-cls="${c.codigoClasse}">
      <div class="class-code mono">Classe ${c.codigoClasse}${state.catalogMode === "servico" ? ` · Grupo ${c.codigoGrupo}` : ""}</div>
      <div class="class-name">${escapeHtml(c.nomeClasse)}</div>
      <div class="class-desc">${escapeHtml(c.resumo || "")}</div>
    </div>`
    )
    .join("");

  el.querySelectorAll(".class-item").forEach((card) => {
    card.addEventListener("click", () => {
      const code = Number(card.dataset.cls);
      state.selectedClassCode = code;
      const cls = source.find((x) => x.codigoClasse === code);
      $("pdmPanelTitle").textContent =
        state.catalogMode === "servico"
          ? `Serviços CATSER — Classe ${code} (${cls?.nomeClasse || ""})`
          : `PDMs da Classe ${code} — ${cls?.nomeClasse || ""}`;
      $("btnSearchSelectedClass").classList.remove("hidden");
      renderCatalogClasses();
      if (state.catalogMode === "servico") {
        loadCatserServices(code, $("pdmTextInput").value.trim());
      } else {
        loadPdms(code, $("pdmTextInput").value.trim());
      }
    });
  });
}

async function loadPdms(codigoClasse = null, q = "") {
  const el = $("pdmList");
  el.innerHTML = `<div class="empty-state"><span class="loading-spinner"></span> Consultando PDMs no Compras.gov.br...</div>`;
  const params = new URLSearchParams();
  if (codigoClasse) params.set("codigo_classe", String(codigoClasse));
  if (q) params.set("q", q);
  params.set("tamanho_pagina", "80");

  try {
    const res = await apiFetch(`/api/catalog/pdms?${params.toString()}`);
    const pdms = res.pdms || [];
    $("pdmPanelSub").textContent = `${pdms.length} PDM(s) listado(s) ${res.live_synced ? "· Sincronizado com Compras.gov.br" : "· Curadoria médica local"}`;

    if (!pdms.length) {
      el.innerHTML = `<div class="empty-state">Nenhum PDM encontrado para o filtro informado.</div>`;
      return;
    }

    el.innerHTML = pdms
      .map(
        (p) => `
      <div class="pdm-card">
        <div class="mono" style="font-size:11px;color:var(--teal-700);font-weight:700;">PDM ${p.codigoPdm} · Classe ${p.codigoClasse || "-"}</div>
        <div class="pdm-card-title">${escapeHtml(p.nomePdm)}</div>
        <div class="pdm-card-actions">
          <button type="button" class="btn-primary-sm" data-find-pdm="${p.codigoPdm}" data-find-name="${escapeHtml(p.nomePdm)}" data-find-cls="${p.codigoClasse || ""}">Buscar Licitações</button>
          <button type="button" class="btn-outline-sm" data-items-pdm="${p.codigoPdm}" data-items-name="${escapeHtml(p.nomePdm)}">Ver CATMATs</button>
        </div>
      </div>`
      )
      .join("");

    el.querySelectorAll("[data-find-pdm]").forEach((btn) => {
      btn.addEventListener("click", () => {
        setTipoObjeto("material", false);
        $("inputQuery").value = btn.dataset.findName;
        $("inputPdmCode").value = btn.dataset.findPdm;
        if (btn.dataset.findCls) {
          $("inputClasseCustom").value = btn.dataset.findCls;
          $("selectClasse").value = btn.dataset.findCls;
        }
        switchView("radar");
        runRadarSearch();
      });
    });

    el.querySelectorAll("[data-items-pdm]").forEach((btn) => {
      btn.addEventListener("click", () => loadCatmatItems(Number(btn.dataset.itemsPdm), btn.dataset.itemsName));
    });
  } catch (err) {
    el.innerHTML = `<div class="empty-state">Erro ao consultar PDMs: ${escapeHtml(err.message)}</div>`;
  }
}

async function loadCatserServices(codigoClasse = null, q = "") {
  const el = $("pdmList");
  el.innerHTML = `<div class="empty-state"><span class="loading-spinner"></span> Consultando Serviços CATSER no Compras.gov.br...</div>`;
  const params = new URLSearchParams();
  if (codigoClasse) params.set("codigo_classe", String(codigoClasse));
  if (q) params.set("q", q);
  params.set("tamanho_pagina", "80");

  try {
    const res = await apiFetch(`/api/catalog/services?${params.toString()}`);
    const services = res.services || [];
    $("pdmPanelSub").textContent = `${services.length} serviço(s) CATSER listado(s) ${res.live_synced ? "· Sincronizado com Compras.gov.br" : "· Curadoria médica local"}`;

    if (!services.length) {
      el.innerHTML = `<div class="empty-state">Nenhum serviço CATSER encontrado para o filtro informado.</div>`;
      return;
    }

    el.innerHTML = services
      .map(
        (s) => `
      <div class="pdm-card">
        <div class="mono" style="font-size:11px;color:#4338ca;font-weight:700;">CATSER ${s.codigoServico} · Grupo ${s.codigoGrupo || "-"}</div>
        <div class="pdm-card-title">${escapeHtml(s.nomeServico)}</div>
        <div class="pdm-card-actions">
          <button type="button" class="btn-primary-sm" data-find-srv="${s.codigoServico}" data-find-srv-name="${escapeHtml(s.nomeServico)}" data-find-srv-cls="${s.codigoClasse || ""}">Buscar Licitações</button>
          <button type="button" class="btn-outline-sm" data-price-srv="${s.codigoServico}">Ver Preços</button>
        </div>
      </div>`
      )
      .join("");

    el.querySelectorAll("[data-find-srv]").forEach((btn) => {
      btn.addEventListener("click", () => {
        setTipoObjeto("servico", false);
        $("inputQuery").value = btn.dataset.findSrvName;
        $("filterCatmat").value = btn.dataset.findSrv;
        if (btn.dataset.findSrvCls) {
          $("inputClasseCustom").value = btn.dataset.findSrvCls;
          $("selectClasse").value = btn.dataset.findSrvCls;
        }
        switchView("radar");
        runRadarSearch();
      });
    });

    el.querySelectorAll("[data-price-srv]").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchView("prices");
        setPriceCatalogType("servico");
        $("inputPriceCatmat").value = btn.dataset.priceSrv;
        runPriceBenchmark();
      });
    });
  } catch (err) {
    el.innerHTML = `<div class="empty-state">Erro ao consultar serviços CATSER: ${escapeHtml(err.message)}</div>`;
  }
}

async function loadCatmatItems(codigoPdm, nomePdm) {
  $("catmatItemsBox").classList.remove("hidden");
  $("catmatItemsTitle").textContent = `Itens CATMAT — PDM ${codigoPdm} (${nomePdm})`;
  $("catmatItemsList").innerHTML = `<div class="empty-state"><span class="loading-spinner"></span> Carregando especificações CATMAT...</div>`;

  try {
    const res = await apiFetch(`/api/catalog/items?codigo_pdm=${codigoPdm}&tamanho_pagina=40`);
    const items = res.items || [];
    if (!items.length) {
      $("catmatItemsList").innerHTML = `<div class="muted-xs">Nenhum item CATMAT retornado pela API para este PDM.</div>`;
      return;
    }
    $("catmatItemsList").innerHTML = items
      .map(
        (it) => `
      <div class="item-mini-row">
        <div>
          <strong class="mono">CATMAT ${it.codigoItem}</strong>
          <div style="color:var(--slate-700);margin-top:2px;">${escapeHtml(it.descricaoItem)}</div>
        </div>
        <div style="display:flex;gap:6px;flex-shrink:0;">
          <button type="button" class="btn-outline-sm" data-bench="${it.codigoItem}">Preços</button>
          <button type="button" class="btn-primary-sm" data-search-item="${it.codigoItem}">Licitações</button>
        </div>
      </div>`
      )
      .join("");

    $("catmatItemsList").querySelectorAll("[data-bench]").forEach((b) => {
      b.addEventListener("click", () => {
        switchView("prices");
        setPriceCatalogType("material");
        $("inputPriceCatmat").value = b.dataset.bench;
        runPriceBenchmark();
      });
    });
    $("catmatItemsList").querySelectorAll("[data-search-item]").forEach((b) => {
      b.addEventListener("click", () => {
        setTipoObjeto("material", false);
        $("inputQuery").value = "";
        $("filterCatmat").value = b.dataset.searchItem;
        switchView("radar");
        runRadarSearch();
      });
    });
  } catch (err) {
    $("catmatItemsList").innerHTML = `<div class="muted-xs">Erro: ${escapeHtml(err.message)}</div>`;
  }
}

// --- Price Benchmark (CATMAT & CATSER) ---

function setPriceCatalogType(type) {
  state.priceCatalogType = type;
  document.querySelectorAll("#priceTypeControl .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.pricetype === type);
  });
  if (type === "servico") {
    $("labelPriceCode").textContent = "Código do Serviço CATSER (Compras.gov.br — Pesquisa de Preços de Serviços)";
    $("inputPriceCatmat").placeholder = "Ex: 8818 (Perícia Médica), 5703 (Tomografia), 5487 (Análises Clínicas), 12742 (Manutenção)";
  } else {
    $("labelPriceCode").textContent = "Código do Item CATMAT (Compras.gov.br — Pesquisa de Preços de Materiais)";
    $("inputPriceCatmat").placeholder = "Ex: 279863 (Diálise), 456468 (Raio X Digital), 443435 (Monitor Multiparâmetro)";
  }
  renderPricePresets();
}

function renderPricePresets() {
  const row = $("pricePresetsRow");
  const presets =
    state.priceCatalogType === "servico"
      ? state.metadata?.service_price_presets || []
      : state.metadata?.price_presets || [];
  row.innerHTML = `<span class="preset-label">${
    state.priceCatalogType === "servico" ? "Serviços CATSER frequentes:" : "Materiais CATMAT frequentes:"
  }</span>`;

  presets.forEach((p) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "preset-pill";
    btn.textContent = `${p.codigo} · ${p.nome}`;
    btn.addEventListener("click", () => {
      $("inputPriceCatmat").value = p.codigo;
      runPriceBenchmark();
    });
    row.appendChild(btn);
  });
}

async function runPriceBenchmark() {
  const code = $("inputPriceCatmat").value.trim();
  if (!code) return;
  const uf = $("selectPriceUf").value;
  const catLabel = state.priceCatalogType === "servico" ? "CATSER" : "CATMAT";
  $("priceResultsCard").innerHTML = `<div class="empty-state"><span class="loading-spinner"></span> Consultando Pesquisa de Preços ${catLabel} no Compras.gov.br...</div>`;

  try {
    const params = new URLSearchParams({
      codigo_item_catalogo: code,
      tipo_catalogo: state.priceCatalogType,
      demo: state.demoMode ? "true" : "false",
    });
    if (uf) params.set("estado", uf);
    const data = await apiFetch(`/api/prices/benchmark?${params.toString()}`);

    $("priceKpiGrid").classList.remove("hidden");
    $("priceMin").textContent = fmtBRL(data.stats.minimo);
    $("priceMedian").textContent = fmtBRL(data.stats.mediana);
    $("priceMean").textContent = fmtBRL(data.stats.media);
    $("priceMax").textContent = fmtBRL(data.stats.maximo);
    $("priceSamples").textContent = `${data.stats.amostras} contratação(ões) pública(s) analisada(s)`;

    if (!data.records?.length) {
      $("priceResultsCard").innerHTML = `<div class="empty-state">${
        data.error
          ? `Não foi possível consultar a API de Preços agora (${escapeHtml(data.error)}). Ative o Modo Demonstração no topo para visualizar o benchmark.`
          : `Nenhum registro de preço encontrado para este código ${catLabel}.`
      }</div>`;
      return;
    }

    $("priceResultsCard").innerHTML = `
      <div class="card-header-sm">
        <div>
          <h3>Histórico de Preços Homologados — ${catLabel} ${data.codigo_item_catalogo}</h3>
          <p class="muted-xs">${escapeHtml(data.descricao_referencia)}</p>
        </div>
        <span class="pill-soft">${data.modo_dados === "demo" ? "Demonstração" : "Compras.gov.br Ao Vivo"}</span>
      </div>
      <div class="data-table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Data</th>
              <th>UASG / Órgão Comprador</th>
              <th>UF</th>
              <th>Qtd</th>
              <th>Preço Unitário</th>
              <th>Fornecedor Vencedor</th>
            </tr>
          </thead>
          <tbody>
            ${data.records
              .map(
                (r) => `
              <tr>
                <td class="mono">${fmtDate(r.dataCompra)}</td>
                <td><strong>${escapeHtml(r.nomeUasg)}</strong> <span class="muted-xs mono">(${escapeHtml(r.codigoUasg)})</span></td>
                <td class="mono">${escapeHtml(r.estado || "—")}</td>
                <td class="mono">${escapeHtml(r.quantidade)}</td>
                <td class="mono"><strong style="color:var(--teal-700);">${fmtBRL(r.precoUnitario)}</strong></td>
                <td>${escapeHtml(r.nomeFornecedor || "Não divulgado")}</td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>`;
  } catch (err) {
    $("priceResultsCard").innerHTML = `<div class="empty-state">Erro: ${escapeHtml(err.message)}</div>`;
  }
}

// --- Pipeline CRM & Monitors ---

async function loadPipeline() {
  try {
    const res = await apiFetch("/api/pipeline");
    state.pipeline = res.items || [];
    $("pipelineBadge").textContent = state.pipeline.length;
    renderPipelineBoard();
  } catch {}
}

async function saveToPipeline(opp, btnEl = null) {
  try {
    await apiFetch("/api/pipeline", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        opportunity_id: opp.id,
        numero_controle_pncp: opp.numero_controle_pncp || "",
        orgao_nome: opp.orgao_nome,
        uf: opp.uf || "",
        municipio: opp.municipio || "",
        modalidade: opp.modalidade || "",
        objeto: opp.objeto,
        valor_estimado: opp.valor_estimado || 0,
        data_encerramento: opp.data_encerramento || "",
        url_pncp: opp.url_pncp || "",
        fonte: opp.fonte || "PNCP",
        stage: "prospeccao",
        priority: opp.urgencia === "critica" ? "alta" : "media",
        tags: [opp.tipo_objeto || "Material", ...(opp.classes_matched || []), ...(opp.pdms_matched || []).slice(0, 2)],
        raw: opp,
      }),
    });
    if (btnEl) btnEl.textContent = "Salvo no Funil ✓";
    showToast("Oportunidade adicionada ao seu Funil CRM!");
    loadPipeline();
  } catch (err) {
    showToast(`Erro ao salvar: ${err.message}`);
  }
}

function renderPipelineBoard() {
  const board = $("pipelineBoard");
  board.innerHTML = Object.entries(STAGE_LABELS)
    .map(([stageKey, stageLabel]) => {
      const items = state.pipeline.filter((i) => i.stage === stageKey);
      return `
      <div class="pipeline-col">
        <div class="pipeline-col-header">
          <span>${stageLabel}</span>
          <span class="pill-soft">${items.length}</span>
        </div>
        ${
          items.length
            ? items
                .map(
                  (it) => `
            <div class="pipeline-card">
              <div class="pipeline-card-title">${escapeHtml(it.orgao_nome)}</div>
              <div class="muted-xs mono">${escapeHtml(it.uf || "—")} · ${fmtBRL(it.valor_estimado)}</div>
              <div class="pipeline-card-obj">${escapeHtml(it.objeto)}</div>
              <select class="stage-select" data-id="${escapeHtml(it.opportunity_id)}" style="height:28px;font-size:11.5px;">
                ${Object.entries(STAGE_LABELS)
                  .map(([k, l]) => `<option value="${k}" ${k === it.stage ? "selected" : ""}>${l}</option>`)
                  .join("")}
              </select>
              <textarea rows="2" placeholder="Notas técnicas / habilitação..." data-note-id="${escapeHtml(it.opportunity_id)}" style="font-size:11.5px;">${escapeHtml(it.notes || "")}</textarea>
              <div style="display:flex;justify-content:space-between;align-items:center;">
                ${it.url_pncp ? `<a href="${escapeHtml(it.url_pncp)}" target="_blank" rel="noopener" style="font-size:11px;color:var(--blue-600);">PNCP ↗</a>` : "<span></span>"}
                <button type="button" class="btn-ghost-sm" data-del-pipe="${escapeHtml(it.opportunity_id)}" style="color:var(--red-600);">Remover</button>
              </div>
            </div>`
                )
                .join("")
            : `<div class="muted-xs" style="text-align:center;padding:18px 6px;">Vazio</div>`
        }
      </div>`;
    })
    .join("");

  board.querySelectorAll(".stage-select").forEach((sel) => {
    sel.addEventListener("change", async () => {
      await apiFetch(`/api/pipeline/${encodeURIComponent(sel.dataset.id)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stage: sel.value }),
      });
      showToast("Estágio atualizado!");
      loadPipeline();
    });
  });

  board.querySelectorAll("[data-note-id]").forEach((ta) => {
    ta.addEventListener("blur", async () => {
      await apiFetch(`/api/pipeline/${encodeURIComponent(ta.dataset.noteId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notes: ta.value }),
      });
      showToast("Nota salva!");
    });
  });

  board.querySelectorAll("[data-del-pipe]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await apiFetch(`/api/pipeline/${encodeURIComponent(btn.dataset.delPipe)}`, { method: "DELETE" });
      showToast("Oportunidade removida do funil.");
      loadPipeline();
    });
  });
}

async function loadMonitors() {
  try {
    const res = await apiFetch("/api/monitors");
    state.monitors = res.monitors || [];
    renderMonitors();
  } catch {}
}

function renderMonitors() {
  const el = $("monitorsGrid");
  if (!state.monitors.length) {
    el.innerHTML = `<div class="muted-xs">Nenhum monitor salvo ainda. Crie um no Radar de Licitações.</div>`;
    return;
  }
  el.innerHTML = state.monitors
    .map(
      (m) => `
    <div class="monitor-card">
      <div class="monitor-title">${escapeHtml(m.nome)}</div>
      <div class="monitor-tags">
        <span class="badge ${m.tipo_objeto === "servico" ? "badge-servico" : "badge-material"}">${
          m.tipo_objeto === "servico" ? "Serviços" : m.tipo_objeto === "material" ? "Materiais" : "Mat. + Serv."
        }</span>
        ${m.query_text ? `<span class="badge badge-pdm">Texto: "${escapeHtml(m.query_text)}"</span>` : ""}
        ${m.codigo_classe ? `<span class="badge badge-classe">Classe ${m.codigo_classe}</span>` : ""}
        ${m.codigo_pdm ? `<span class="badge badge-fonte">PDM ${m.codigo_pdm}</span>` : ""}
        ${m.uf ? `<span class="badge badge-aberta">UF: ${escapeHtml(m.uf)}</span>` : ""}
      </div>
      <div class="muted-xs">${m.last_run_at ? `Última execução: ${fmtDate(m.last_run_at)} (${m.last_count} encontradas)` : "Ainda não executado"}</div>
      <div class="monitor-actions">
        <button type="button" class="btn-primary-sm" data-run-mon="${m.id}">Executar Radar</button>
        <button type="button" class="btn-ghost-sm" data-del-mon="${m.id}" style="color:var(--red-600);">Excluir</button>
      </div>
    </div>`
    )
    .join("");

  el.querySelectorAll("[data-run-mon]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const m = state.monitors.find((x) => x.id === Number(btn.dataset.runMon));
      if (!m) return;
      setTipoObjeto(m.tipo_objeto || "todos", false);
      $("inputQuery").value = m.query_text || "";
      $("inputClasseCustom").value = m.codigo_classe || "";
      $("selectClasse").value = m.codigo_classe ? String(m.codigo_classe) : "";
      $("inputPdmCode").value = m.codigo_pdm || "";
      $("filterUf").value = m.uf || "";
      $("filterModalidade").value = m.modalidade || "";
      $("filterStatus").value = m.status_filtro || "recebendo_proposta";
      $("filterFonte").value = m.fonte || "todas";
      switchView("radar");
      runRadarSearch(m.id);
    });
  });

  el.querySelectorAll("[data-del-mon]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await apiFetch(`/api/monitors/${btn.dataset.delMon}`, { method: "DELETE" });
      showToast("Monitor removido.");
      loadMonitors();
    });
  });
}

async function saveCurrentAsMonitor() {
  const q = $("inputQuery").value.trim();
  const classe = $("inputClasseCustom").value.trim() || $("selectClasse").value;
  const pdm = $("inputPdmCode").value.trim();
  const uf = $("filterUf").value;
  const tipoLabel = state.tipoObjeto === "servico" ? "Serviços" : state.tipoObjeto === "material" ? "Materiais" : null;

  const defaultName = [
    tipoLabel,
    q ? `"${q}"` : null,
    classe ? `Classe ${classe}` : null,
    pdm ? `PDM ${pdm}` : null,
    uf ? uf : "Brasil",
  ]
    .filter(Boolean)
    .join(" · ");

  const nome = window.prompt("Nome do monitor de prospecção:", defaultName || "Monitor Médico-Hospitalar");
  if (!nome || !nome.trim()) return;

  await apiFetch("/api/monitors", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      nome: nome.trim(),
      query_text: q,
      codigo_classe: classe ? Number(classe) : null,
      codigo_pdm: pdm ? Number(pdm) : null,
      uf,
      modalidade: $("filterModalidade").value,
      status_filtro: $("filterStatus").value,
      fonte: $("filterFonte").value,
      tipo_objeto: state.tipoObjeto,
    }),
  });
  showToast("Monitor salvo com sucesso!");
  loadMonitors();
}

function triggerExport(kind) {
  const params = buildSearchParams();
  window.open(`/api/export/${kind}?${params.toString()}`, "_blank");
}

document.addEventListener("DOMContentLoaded", initApp);
