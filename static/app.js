/* TransSergipe · Gestão de Frota — front-end sem dependências */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const conteudo = $("#conteudo");

/* ---------------- API ---------------- */
async function api(metodo, url, corpo) {
  const r = await fetch(url, {
    method: metodo,
    headers: corpo ? { "Content-Type": "application/json" } : {},
    body: corpo ? JSON.stringify(corpo) : undefined,
  });
  const txt = await r.text();
  const dados = txt ? JSON.parse(txt) : null;
  if (!r.ok) {
    let msg = dados && (dados.erro || dados.detail);
    if (Array.isArray(msg)) msg = "Confira os campos: " + msg.map(e => e.loc.slice(-1)[0]).join(", ");
    throw new Error(msg || `Erro ${r.status}`);
  }
  return dados;
}

/* ---------------- formatação ---------------- */
const esc = v => String(v ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const num = (v, c = 0) => v == null ? "—" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: c, maximumFractionDigits: c });
const moeda = v => v == null ? "—" : Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const data = v => v ? new Date(String(v).slice(0, 10) + "T12:00").toLocaleDateString("pt-BR") : "—";
const dataHora = v => v ? new Date(v).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "—";
const selo = (txt, cor) => `<span class="selo ${cor}">${esc(txt)}</span>`;
const TIPOS = { toco: "Toco", truck: "Truck", bitruck: "Bitruck", cavalo_mecanico: "Cavalo mecânico" };
const COMB = { diesel_s10: "Diesel S10", diesel_s500: "Diesel S500", arla32: "ARLA 32" };
const GRAV = { leve: ["Leve", "cinza"], media: ["Média", "azul"], grave: ["Grave", "amarelo"], gravissima: ["Gravíssima", "vermelho"] };

function tabela(colunas, linhas, vazio = "Nenhum registro.") {
  if (!linhas.length) return `<div class="tabela-wrap"><p class="vazio">${vazio}</p></div>`;
  const th = colunas.map(c => `<th class="${c.cls || ""}" scope="col">${c.t}</th>`).join("");
  const tr = linhas.map(l => "<tr>" + colunas.map(c =>
    `<td class="${c.cls || ""}">${c.f ? c.f(l[c.k], l) : esc(l[c.k])}</td>`).join("") + "</tr>").join("");
  return `<div class="tabela-wrap"><table><thead><tr>${th}</tr></thead><tbody>${tr}</tbody></table></div>`;
}

function cabecalho(titulo, desc, acoes = "") {
  return `<div class="cabecalho"><div><h1>${titulo}</h1><p>${desc}</p></div><div class="acoes">${acoes}</div></div>`;
}

/* ---------------- avisos ---------------- */
function aviso(msg, erro = false) {
  const t = document.createElement("div");
  t.className = "toast" + (erro ? " erro" : "");
  t.textContent = msg;
  $("#aviso").appendChild(t);
  setTimeout(() => t.remove(), erro ? 7000 : 3500);
}

/* ---------------- formulário em diálogo ---------------- */
const dialogo = $("#dialogo");
dialogo.addEventListener("click", e => { if (e.target.matches("[data-fechar]")) dialogo.close(); });

function formulario(titulo, campos, aoSalvar, rotuloOk = "Salvar", perigo = false) {
  $("#dialogo-titulo").textContent = titulo;
  $("#dialogo-ok").textContent = rotuloOk;
  $("#dialogo-ok").classList.toggle("perigo", perigo);
  $("#dialogo-erro").hidden = true;
  $("#dialogo-corpo").innerHTML = campos.map(c => {
    const req = c.obrig ? "required" : "";
    let ctrl;
    if (c.tipo === "select") {
      ctrl = `<select name="${c.k}" ${req}>${c.vazio ? `<option value="">${c.vazio}</option>` : ""}${
        c.opcoes.map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(c.valor ?? "") ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
    } else {
      ctrl = `<input name="${c.k}" type="${c.tipo || "text"}" ${req} ${c.passo ? `step="${c.passo}"` : ""}
               ${c.max ? `maxlength="${c.max}"` : ""} value="${esc(c.valor ?? "")}" ${c.ph ? `placeholder="${esc(c.ph)}"` : ""}>`;
    }
    return `<label>${c.t}${c.obrig ? " *" : ""}${ctrl}${c.dica ? `<span class="dica">${c.dica}</span>` : ""}</label>`;
  }).join("");
  const form = $("#form-dialogo");
  form.onsubmit = async ev => {
    ev.preventDefault();
    const fd = new FormData(form);
    const dados = {};
    for (const c of campos) {
      let v = fd.get(c.k);
      if (v === "" || v == null) { if (c.obrig) { mostraErro(`Preencha: ${c.t}`); return; } continue; }
      if (c.tipo === "number") v = Number(v);
      if (c.bool) v = v === "1";
      dados[c.k] = v;
    }
    const ok = $("#dialogo-ok");
    ok.disabled = true;
    try { await aoSalvar(dados); dialogo.close(); }
    catch (e) { mostraErro(e.message); }
    finally { ok.disabled = false; }
  };
  dialogo.showModal();
  $("#dialogo-corpo input, #dialogo-corpo select")?.focus();
}
function confirmar(titulo, mensagem, aoConfirmar) {
  formulario(titulo, [], aoConfirmar, "Excluir", true);
  $("#dialogo-corpo").innerHTML = `<p style="margin:0;grid-column:1/-1">${mensagem}</p>`;
}
function mostraErro(msg) { const p = $("#dialogo-erro"); p.textContent = "O banco recusou: " + msg; p.hidden = false; }

/* ---------------- listas para selects ---------------- */
async function opcoesCaminhoes(soAtivos = false) {
  const cs = await api("GET", "/api/caminhoes");
  return cs.filter(c => !soAtivos || c.status === "ativo")
    .map(c => [c.caminhao_id, `${c.placa} · ${c.modelo} (CNH ${c.categoria_cnh_exigida}${c.status !== "ativo" ? ", " + c.status : ""})`]);
}
async function opcoesMotoristas(atual) {
  const ms = await api("GET", "/api/motoristas");
  return ms.filter(m => m.ativo || m.motorista_id === atual)
    .map(m => [m.motorista_id, `${m.nome} (CNH ${m.cnh_categoria})${m.ativo ? "" : " · desligado"}`]);
}
const agoraLocal = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16); };
const hoje = () => agoraLocal().slice(0, 10);

/* ================= PÁGINAS ================= */
const paginas = {};

paginas.painel = async () => {
  const [k, multas, consumo, revisoes] = await Promise.all([
    api("GET", "/api/painel"), api("GET", "/api/relatorios/multas-abertas"),
    api("GET", "/api/relatorios/consumo"), api("GET", "/api/relatorios/revisoes")]);
  const im = k.identificacao_multas;
  const pct = im.total ? Math.round(100 * im.identificadas / im.total) : 0;
  const card = (rot, val, sub, cls = "") => `<div class="cartao kpi ${cls}"><span class="rotulo">${rot}</span><span class="valor${String(val).length > 9 ? " longo" : ""}">${val}</span><span class="sub">${sub}</span></div>`;
  conteudo.innerHTML = cabecalho("Painel da frota", "Situação de hoje: viagens, multas, consumo e manutenção.") + `
    <section class="grade" aria-label="Indicadores">
      ${card("Caminhões ativos", num(k.caminhoes_ativos), `${num(k.caminhoes_em_manutencao)} na oficina`, "ok")}
      ${card("Viagens em andamento", num(k.viagens_em_andamento), `${num(k.km_30d)} km nos últimos 30 dias`)}
      ${card("Multas abertas", num(k.multas_abertas), `${num(k.multas_prazo_7_dias)} vencem em até 7 dias`, k.multas_prazo_7_dias ? "atencao" : "ok")}
      ${card("Multas sem condutor", num(k.multas_sem_condutor), "abertas, fora de viagem registrada", k.multas_sem_condutor ? "alerta" : "ok")}
      ${card("Revisões vencidas", num(k.revisoes_vencidas), "por quilometragem", k.revisoes_vencidas ? "alerta" : "ok")}
      ${card("Alertas de consumo", num(k.alertas_consumo), "km/L 10% abaixo do histórico", k.alertas_consumo ? "alerta" : "ok")}
      ${card("CNH vencendo", num(k.cnh_vencendo), "nos próximos 60 dias", k.cnh_vencendo ? "atencao" : "ok")}
      ${card("Diesel nos últimos 30 dias", moeda(k.gasto_combustivel_30d), `${num(k.motoristas_ativos)} motoristas ativos`)}
    </section>
    <section class="cartao" style="margin-top:16px">
      <h2>Identificação automática do condutor das multas</h2>
      <p style="margin:0 0 10px;color:var(--texto-2)">${num(im.identificadas)} de ${num(im.total)} multas (${pct}%) tiveram o condutor encontrado pelo banco a partir da viagem; ${num(im.sem_condutor)} aconteceram fora de qualquer viagem registrada.</p>
      <div class="barra" role="img" aria-label="${pct}% identificadas"><span style="width:${pct}%"></span></div>
    </section>
    <div class="grade-2">
      <section class="cartao"><h2>Multas abertas por prazo de indicação</h2>${tabela([
        { t: "Placa", k: "placa", cls: "mono" }, { t: "Infração", k: "data_hora_infracao", f: data },
        { t: "Condutor", k: "condutor", f: v => v ? esc(v) : selo("não identificado", "vermelho") },
        { t: "Prazo", k: "prazo_indicacao", f: data },
        { t: "Dias", k: "dias_restantes", cls: "num", f: v => selo(v, v < 0 ? "vermelho" : v <= 7 ? "amarelo" : "verde") }],
        multas.slice(0, 8), "Nenhuma multa aberta.")}</section>
      <section class="cartao"><h2>Alertas de consumo e revisão</h2>${tabela([
        { t: "Placa", k: "placa", cls: "mono" }, { t: "Modelo", k: "modelo" },
        { t: "km/L antes", k: "kml_historico", cls: "num", f: v => num(v, 2) }, { t: "km/L 180 dias", k: "kml_recente", cls: "num", f: v => num(v, 2) },
        { t: "Variação", k: "variacao_pct", cls: "num", f: v => selo(num(v, 1) + "%", "vermelho") }],
        consumo.filter(c => c.alerta === "INVESTIGAR"), "Nenhum caminhão com consumo fora do padrão.")}
        <div style="height:12px"></div>${tabela([
        { t: "Placa", k: "placa", cls: "mono" }, { t: "km desde a revisão", k: "km_desde_preventiva", cls: "num", f: v => num(v) },
        { t: "Intervalo", k: "intervalo_revisao_km", cls: "num", f: v => num(v) },
        { t: "Atraso", k: "km_em_atraso", cls: "num", f: v => selo(num(v) + " km", "vermelho") }], revisoes, "Nenhuma revisão vencida.")}</section>
    </div>`;
};

/* ---------- campos de cada cadastro (os mesmos para criar e editar) ---------- */
const dt = v => v ? String(v).slice(0, 16) : "";      // valor para <input type=datetime-local>
const dd = v => v ? String(v).slice(0, 10) : "";      // valor para <input type=date>
const CRUD = {
  caminhoes: { url: "/api/caminhoes", chave: "caminhao_id", nome: r => `o caminhão ${r.placa}`,
    campos: async (r = {}) => [
      { k: "placa", t: "Placa", obrig: true, max: 7, ph: "ABC1D23", dica: "Padrão antigo ou Mercosul, maiúsculas", valor: r.placa },
      { k: "renavam", t: "RENAVAM", obrig: true, max: 11, dica: "11 dígitos", valor: r.renavam },
      { k: "marca", t: "Marca", obrig: true, valor: r.marca }, { k: "modelo", t: "Modelo", obrig: true, valor: r.modelo },
      { k: "ano", t: "Ano", tipo: "number", obrig: true, valor: r.ano ?? 2024 },
      { k: "tipo", t: "Tipo", tipo: "select", obrig: true, opcoes: Object.entries(TIPOS), valor: r.tipo },
      { k: "capacidade_tanque_l", t: "Tanque (L)", tipo: "number", obrig: true, passo: "0.1", valor: r.capacidade_tanque_l },
      { k: "carga_max_kg", t: "Carga máxima (kg)", tipo: "number", obrig: true, valor: r.carga_max_kg },
      { k: "categoria_cnh_exigida", t: "CNH exigida", tipo: "select", obrig: true, opcoes: [["C", "C"], ["D", "D"], ["E", "E"]], valor: r.categoria_cnh_exigida },
      { k: "intervalo_revisao_km", t: "Revisão a cada (km)", tipo: "number", valor: r.intervalo_revisao_km ?? 20000 },
      { k: "data_aquisicao", t: "Data de aquisição", tipo: "date", obrig: true, valor: dd(r.data_aquisicao) || hoje() },
      ...(r.caminhao_id ? [{ k: "status", t: "Situação", tipo: "select", obrig: true, valor: r.status,
          opcoes: [["ativo", "Ativo"], ["baixado", "Baixado (fora da frota)"], ["em_manutencao", "Em manutenção"]],
          dica: "\"Em manutenção\" é definido pelas manutenções abertas" }] : [])] },
  motoristas: { url: "/api/motoristas", chave: "motorista_id", nome: r => r.nome,
    campos: async (r = {}) => [
      { k: "nome", t: "Nome completo", obrig: true, valor: r.nome },
      { k: "cpf", t: "CPF", obrig: true, max: 11, dica: "Só números; os dígitos verificadores são conferidos pelo banco", valor: r.cpf },
      { k: "cnh_numero", t: "Número da CNH", obrig: true, max: 11, valor: r.cnh_numero },
      { k: "cnh_categoria", t: "Categoria", tipo: "select", obrig: true, opcoes: [["C", "C"], ["D", "D"], ["E", "E"]], valor: r.cnh_categoria },
      { k: "cnh_validade", t: "Validade da CNH", tipo: "date", obrig: true, valor: dd(r.cnh_validade) },
      { k: "data_admissao", t: "Admissão", tipo: "date", obrig: true, valor: dd(r.data_admissao) || hoje() },
      ...(r.motorista_id ? [{ k: "ativo", t: "Situação", tipo: "select", obrig: true, bool: true, valor: r.ativo ? "1" : "0",
          opcoes: [["1", "Ativo"], ["0", "Desligado"]] }] : [])] },
  viagens: { url: "/api/viagens", chave: "viagem_id", nome: r => `a viagem ${r.placa} de ${dataHora(r.saida)}`,
    campos: async (r = {}) => [
      { k: "caminhao_id", t: "Caminhão", tipo: "select", obrig: true, opcoes: await opcoesCaminhoes(), vazio: "Escolha…", valor: r.caminhao_id },
      { k: "motorista_id", t: "Motorista", tipo: "select", obrig: true, opcoes: await opcoesMotoristas(r.motorista_id), vazio: "Escolha…", valor: r.motorista_id },
      { k: "saida", t: "Saída", tipo: "datetime-local", obrig: true, valor: dt(r.saida) || agoraLocal() },
      { k: "chegada", t: "Chegada", tipo: "datetime-local", dica: "Vazio = viagem em andamento", valor: dt(r.chegada) },
      { k: "km_saida", t: "Odômetro na saída (km)", tipo: "number", obrig: true, valor: r.km_saida },
      { k: "km_chegada", t: "Odômetro na chegada (km)", tipo: "number", valor: r.km_chegada },
      { k: "origem", t: "Origem", obrig: true, valor: r.origem ?? "Aracaju" }, { k: "destino", t: "Destino", obrig: true, valor: r.destino },
      { k: "carga_kg", t: "Carga (kg)", tipo: "number", valor: r.carga_kg ?? 0 },
      { k: "descricao_carga", t: "Descrição da carga", valor: r.descricao_carga }] },
  abastecimentos: { url: "/api/abastecimentos", chave: "abastecimento_id", nome: r => `o abastecimento de ${num(r.litros, 2)} L do ${r.placa}`,
    campos: async (r = {}) => [
      { k: "caminhao_id", t: "Caminhão", tipo: "select", obrig: true, opcoes: await opcoesCaminhoes(), vazio: "Escolha…", valor: r.caminhao_id },
      { k: "motorista_id", t: "Motorista", tipo: "select", obrig: true, opcoes: await opcoesMotoristas(r.motorista_id), vazio: "Escolha…", valor: r.motorista_id },
      { k: "data_hora", t: "Data e hora", tipo: "datetime-local", obrig: true, valor: dt(r.data_hora) || agoraLocal() },
      { k: "combustivel", t: "Combustível", tipo: "select", obrig: true, opcoes: Object.entries(COMB), valor: r.combustivel },
      { k: "litros", t: "Litros", tipo: "number", obrig: true, passo: "0.01", valor: r.litros },
      { k: "preco_litro", t: "Preço por litro (R$)", tipo: "number", obrig: true, passo: "0.001", valor: r.preco_litro },
      { k: "km_odometro", t: "Odômetro (km)", tipo: "number", obrig: true, valor: r.km_odometro },
      { k: "posto", t: "Posto", obrig: true, valor: r.posto }] },
  multas: { url: "/api/multas", chave: "multa_id", nome: r => `a multa ${r.auto_infracao}`,
    campos: async (r = {}) => [
      { k: "auto_infracao", t: "Auto de infração", obrig: true, valor: r.auto_infracao },
      { k: "caminhao_id", t: "Caminhão", tipo: "select", obrig: true, opcoes: await opcoesCaminhoes(), vazio: "Escolha…", valor: r.caminhao_id },
      { k: "data_hora_infracao", t: "Data e hora da infração", tipo: "datetime-local", obrig: true, valor: dt(r.data_hora_infracao) },
      { k: "motorista_id", t: "Motorista", tipo: "select", opcoes: await opcoesMotoristas(r.motorista_id), vazio: "Deixar o banco identificar",
        dica: "Em branco: o banco procura a viagem do horário", valor: r.motorista_id },
      { k: "enquadramento", t: "Enquadramento", obrig: true, valor: r.enquadramento ?? "CTB art. 218, I" },
      { k: "descricao", t: "Descrição", obrig: true, valor: r.descricao },
      { k: "gravidade", t: "Gravidade", tipo: "select", obrig: true, opcoes: Object.entries(GRAV).map(([k, v]) => [k, v[0]]), valor: r.gravidade },
      { k: "fator", t: "Fator (só gravíssima)", tipo: "number", valor: r.fator ?? 1 },
      { k: "data_notificacao", t: "Data da notificação", tipo: "date", obrig: true, valor: dd(r.data_notificacao) || hoje() },
      ...(r.multa_id ? [{ k: "situacao", t: "Situação", tipo: "select", obrig: true, valor: r.situacao,
          opcoes: [["aberta", "Aberta"], ["indicada", "Condutor indicado"], ["paga", "Paga"], ["recorrida", "Recorrida"]] }] : [])] },
  manutencoes: { url: "/api/manutencoes", chave: "manutencao_id", nome: r => `a manutenção do ${r.placa} de ${data(r.data_entrada)}`,
    campos: async (r = {}) => [
      { k: "caminhao_id", t: "Caminhão", tipo: "select", obrig: true, opcoes: await opcoesCaminhoes(), vazio: "Escolha…", valor: r.caminhao_id },
      { k: "tipo", t: "Tipo", tipo: "select", obrig: true, opcoes: [["preventiva", "Preventiva"], ["corretiva", "Corretiva"]], valor: r.tipo },
      { k: "data_entrada", t: "Entrada", tipo: "date", obrig: true, valor: dd(r.data_entrada) || hoje() },
      { k: "data_saida", t: "Saída", tipo: "date", dica: "Em branco: o caminhão continua na oficina", valor: dd(r.data_saida) },
      { k: "km_caminhao", t: "Odômetro (km)", tipo: "number", obrig: true, valor: r.km_caminhao },
      { k: "descricao", t: "Descrição", obrig: true, valor: r.descricao }, { k: "oficina", t: "Oficina", obrig: true, valor: r.oficina },
      { k: "custo", t: "Custo (R$)", tipo: "number", passo: "0.01", valor: r.custo ?? 0 }] },
};
const TITULO = { caminhoes: "caminhão", motoristas: "motorista", viagens: "viagem", abastecimentos: "abastecimento", multas: "multa", manutencoes: "manutenção" };

/* coluna de ações e ligação dos botões Novo / Editar / Excluir */
const colAcoes = chave => ({ t: "Ações", k: chave, f: v =>
  `<button class="btn pequeno secundario" data-editar="${v}">Editar</button> <button class="btn pequeno perigo" data-excluir="${v}">Excluir</button>` });

function ligaCrud(ent, linhas, recarregar, aoCriar) {
  const cfg = CRUD[ent], porId = Object.fromEntries(linhas.map(l => [l[cfg.chave], l]));
  $("#novo").onclick = async () => formulario(`Novo(a) ${TITULO[ent]}`, await cfg.campos(), async d => {
    const r = await api("POST", cfg.url, d); aviso(aoCriar ? aoCriar(r) : "Cadastrado com sucesso", aoCriar && !r.condutor && ent === "multas"); recarregar();
  });
  conteudo.querySelectorAll("[data-editar]").forEach(b => b.onclick = async () => {
    const reg = porId[b.dataset.editar];
    formulario(`Editar ${TITULO[ent]}`, await cfg.campos(reg), async d => {
      await api("PUT", `${cfg.url}/${b.dataset.editar}`, d); aviso("Alterações gravadas no banco"); recarregar();
    }, "Salvar alterações");
  });
  conteudo.querySelectorAll("[data-excluir]").forEach(b => b.onclick = () => {
    const reg = porId[b.dataset.excluir];
    confirmar(`Excluir ${TITULO[ent]}`, `Excluir ${esc(cfg.nome(reg))}? Esta ação apaga o registro do banco de dados.`, async () => {
      await api("DELETE", `${cfg.url}/${b.dataset.excluir}`); aviso("Registro excluído do banco"); recarregar();
    });
  });
}

/* ---------- páginas de cadastro ---------- */
paginas.caminhoes = async () => {
  const cs = await api("GET", "/api/caminhoes");
  const st = { ativo: "verde", em_manutencao: "amarelo", baixado: "cinza" };
  conteudo.innerHTML = cabecalho("Caminhões", `${cs.length} caminhões cadastrados. Caminhão com histórico não pode ser excluído: edite e marque como "baixado".`, `<button class="btn" id="novo">+ Novo caminhão</button>`) +
    tabela([{ t: "Placa", k: "placa", cls: "mono" }, { t: "Marca / modelo", k: "modelo", f: (v, l) => `${esc(l.marca)} ${esc(v)}` },
      { t: "Tipo", k: "tipo", f: v => TIPOS[v] }, { t: "Ano", k: "ano" }, { t: "CNH", k: "categoria_cnh_exigida" },
      { t: "Tanque", k: "capacidade_tanque_l", cls: "num", f: v => num(v) + " L" }, { t: "Carga máx.", k: "carga_max_kg", cls: "num", f: v => num(v) + " kg" },
      { t: "Odômetro", k: "km_atual", cls: "num", f: v => num(v) + " km" }, { t: "Situação", k: "status", f: v => selo(v.replace("_", " "), st[v]) },
      colAcoes("caminhao_id")], cs);
  ligaCrud("caminhoes", cs, paginas.caminhoes, r => `Caminhão ${r.placa} cadastrado`);
};

paginas.motoristas = async () => {
  const ms = await api("GET", "/api/motoristas");
  conteudo.innerHTML = cabecalho("Motoristas", `${ms.filter(m => m.ativo).length} ativos de ${ms.length} cadastrados. Motorista com histórico não pode ser excluído: edite e marque como "desligado".`, `<button class="btn" id="novo">+ Novo motorista</button>`) +
    tabela([{ t: "Nome", k: "nome" }, { t: "CPF", k: "cpf", cls: "mono", f: v => v.replace(/(\d{3})(\d{3})(\d{3})(\d{2})/, "$1.$2.$3-$4") },
      { t: "CNH", k: "cnh_numero", cls: "mono" }, { t: "Cat.", k: "cnh_categoria" },
      { t: "Validade da CNH", k: "cnh_validade", f: (v, l) => `${data(v)} ${l.dias_para_vencer_cnh < 0 ? selo("vencida", "vermelho") : l.dias_para_vencer_cnh <= 60 ? selo("vence em " + l.dias_para_vencer_cnh + " dias", "amarelo") : ""}` },
      { t: "Admissão", k: "data_admissao", f: data }, { t: "Situação", k: "ativo", f: v => v ? selo("ativo", "verde") : selo("desligado", "cinza") },
      colAcoes("motorista_id")], ms);
  ligaCrud("motoristas", ms, paginas.motoristas, r => `${r.nome} cadastrado`);
};

paginas.viagens = async (filtro = false) => {
  const vs = await api("GET", "/api/viagens?limite=200" + (filtro ? "&em_andamento=true" : ""));
  const recarregar = () => paginas.viagens(filtro);
  conteudo.innerHTML = cabecalho("Viagens", "Cada viagem registra quem usou qual caminhão e quando. O banco não deixa o mesmo caminhão ou motorista em duas viagens ao mesmo tempo.",
    `<label style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" id="filtro" ${filtro ? "checked" : ""}> só em andamento</label><button class="btn" id="novo">+ Nova viagem</button>`) +
    tabela([{ t: "Placa", k: "placa", cls: "mono" }, { t: "Motorista", k: "motorista" }, { t: "Saída", k: "saida", f: dataHora },
      { t: "Chegada", k: "chegada", f: (v, l) => v ? dataHora(v) : `${selo("em andamento", "azul")} <button class="btn pequeno secundario" data-encerrar="${l.viagem_id}" data-km="${l.km_saida}">Encerrar</button>` },
      { t: "Rota", k: "origem", f: (v, l) => `${esc(v)} → ${esc(l.destino)}` },
      { t: "km", k: "km_saida", cls: "num", f: (v, l) => l.km_chegada ? num(l.km_chegada - v) : "—" },
      { t: "Carga", k: "carga_kg", cls: "num", f: (v, l) => v ? `${num(v)} kg${l.descricao_carga ? " · " + esc(l.descricao_carga) : ""}` : "vazio" },
      colAcoes("viagem_id")], vs);
  $("#filtro").onchange = e => paginas.viagens(e.target.checked);
  conteudo.querySelectorAll("[data-encerrar]").forEach(b => b.onclick = () => formulario("Encerrar viagem", [
    { k: "chegada", t: "Chegada", tipo: "datetime-local", obrig: true, valor: agoraLocal() },
    { k: "km_chegada", t: "Odômetro na chegada (km)", tipo: "number", obrig: true, dica: `Saiu com ${num(b.dataset.km)} km` }],
    async d => { await api("PATCH", `/api/viagens/${b.dataset.encerrar}/encerrar`, d); aviso("Viagem encerrada"); recarregar(); }, "Encerrar"));
  ligaCrud("viagens", vs, recarregar, () => "Viagem registrada");
};

paginas.abastecimentos = async () => {
  const as = await api("GET", "/api/abastecimentos?limite=200");
  conteudo.innerHTML = cabecalho("Abastecimentos", "Diesel e ARLA 32. O banco recusa volume maior que o tanque e odômetro fora de ordem.", `<button class="btn" id="novo">+ Novo abastecimento</button>`) +
    tabela([{ t: "Data", k: "data_hora", f: dataHora }, { t: "Placa", k: "placa", cls: "mono" }, { t: "Motorista", k: "motorista" },
      { t: "Combustível", k: "combustivel", f: v => COMB[v] }, { t: "Litros", k: "litros", cls: "num", f: v => num(v, 2) },
      { t: "R$/L", k: "preco_litro", cls: "num", f: v => num(v, 3) }, { t: "Total", k: "valor_total", cls: "num", f: moeda },
      { t: "Odômetro", k: "km_odometro", cls: "num", f: v => num(v) + " km" }, { t: "Posto", k: "posto" },
      colAcoes("abastecimento_id")], as);
  ligaCrud("abastecimentos", as, paginas.abastecimentos, () => "Abastecimento registrado");
};

paginas.multas = async () => {
  const ms = await api("GET", "/api/multas?limite=300");
  const sit = { aberta: "amarelo", indicada: "azul", paga: "verde", recorrida: "cinza" };
  conteudo.innerHTML = cabecalho("Multas", "Ao lançar uma multa, deixe o motorista em branco: o banco descobre quem dirigia pela viagem que estava acontecendo.", `<button class="btn" id="novo">+ Lançar multa</button>`) +
    tabela([{ t: "Auto", k: "auto_infracao", cls: "mono" }, { t: "Placa", k: "placa", cls: "mono" }, { t: "Infração", k: "data_hora_infracao", f: dataHora },
      { t: "Descrição", k: "descricao" }, { t: "Gravidade", k: "gravidade", f: v => selo(GRAV[v][0], GRAV[v][1]) },
      { t: "Valor", k: "valor", cls: "num", f: moeda }, { t: "Pts", k: "pontos", cls: "num" },
      { t: "Condutor", k: "condutor", f: (v, l) => v ? `${esc(v)}${l.condutor_auto ? ' <span class="dica">(automático)</span>' : ""}` : selo("não identificado", "vermelho") },
      { t: "Prazo", k: "prazo_indicacao", f: data }, { t: "Situação", k: "situacao", f: v => selo(v, sit[v]) },
      colAcoes("multa_id")], ms);
  ligaCrud("multas", ms, paginas.multas, r => r.condutor ? `Multa lançada. Condutor: ${r.condutor}` : "Multa lançada SEM condutor: não havia viagem registrada nesse horário");
};

paginas.manutencoes = async () => {
  const ms = await api("GET", "/api/manutencoes?limite=200");
  conteudo.innerHTML = cabecalho("Manutenções", "Enquanto a manutenção está aberta o caminhão fica indisponível para viagens.", `<button class="btn" id="novo">+ Nova manutenção</button>`) +
    tabela([{ t: "Placa", k: "placa", cls: "mono" }, { t: "Tipo", k: "tipo", f: v => selo(v, v === "preventiva" ? "azul" : "amarelo") },
      { t: "Entrada", k: "data_entrada", f: data },
      { t: "Saída", k: "data_saida", f: (v, l) => v ? data(v) : `${selo("na oficina", "vermelho")} <button class="btn pequeno secundario" data-fim="${l.manutencao_id}">Liberar</button>` },
      { t: "Odômetro", k: "km_caminhao", cls: "num", f: v => num(v) + " km" }, { t: "Descrição", k: "descricao" },
      { t: "Oficina", k: "oficina" }, { t: "Custo", k: "custo", cls: "num", f: moeda },
      colAcoes("manutencao_id")], ms);
  conteudo.querySelectorAll("[data-fim]").forEach(b => b.onclick = () => formulario("Liberar caminhão da oficina", [
    { k: "data_saida", t: "Data de saída", tipo: "date", obrig: true, valor: hoje() },
    { k: "custo", t: "Custo final (R$)", tipo: "number", obrig: true, passo: "0.01" }],
    async d => { await api("PATCH", `/api/manutencoes/${b.dataset.fim}/encerrar`, d); aviso("Caminhão liberado"); paginas.manutencoes(); }, "Liberar"));
  ligaCrud("manutencoes", ms, paginas.manutencoes, () => "Manutenção registrada");
};

paginas.relatorios = async (aba = "consumo") => {
  const defs = {
    consumo: ["Consumo (km/L)", [{ t: "Placa", k: "placa", cls: "mono" }, { t: "Modelo", k: "modelo" },
      { t: "km/L histórico", k: "kml_historico", cls: "num", f: v => num(v, 2) }, { t: "km/L 180 dias", k: "kml_recente", cls: "num", f: v => num(v, 2) },
      { t: "Variação", k: "variacao_pct", cls: "num", f: v => num(v, 1) + "%" }, { t: "Alerta", k: "alerta", f: v => selo(v, v === "normal" ? "verde" : "vermelho") }]],
    revisoes: ["Revisões vencidas", [{ t: "Placa", k: "placa", cls: "mono" }, { t: "Modelo", k: "modelo" }, { t: "Odômetro", k: "km_atual", cls: "num", f: v => num(v) },
      { t: "Última preventiva", k: "km_ultima_preventiva", cls: "num", f: v => num(v) }, { t: "Atraso (km)", k: "km_em_atraso", cls: "num", f: v => num(v) }]],
    "custo-km": ["Custo por km (12 meses)", [{ t: "Placa", k: "placa", cls: "mono" }, { t: "Modelo", k: "modelo" }, { t: "km", k: "km_rodados", cls: "num", f: v => num(v) },
      { t: "Combustível", k: "combustivel", cls: "num", f: moeda }, { t: "Manutenção", k: "manutencao", cls: "num", f: moeda },
      { t: "Multas", k: "multas", cls: "num", f: moeda }, { t: "R$/km", k: "custo_por_km", cls: "num", f: v => num(v, 3) }]],
    "ranking-pontos": ["Pontuação dos motoristas (12 meses)", [{ t: "Motorista", k: "nome" }, { t: "Cat.", k: "cnh_categoria" },
      { t: "Multas", k: "multas", cls: "num" }, { t: "Pontos", k: "pontos", cls: "num" }, { t: "Valor", k: "valor", cls: "num", f: moeda }]],
  };
  const linhas = await api("GET", `/api/relatorios/${aba}`);
  conteudo.innerHTML = cabecalho("Relatórios", "Consultas gerenciais calculadas pelo banco (visões SQL).") +
    `<div class="abas" role="tablist">${Object.entries(defs).map(([k, [t]]) => `<button role="tab" aria-selected="${k === aba}" data-aba="${k}">${t}</button>`).join("")}</div>` +
    tabela(defs[aba][1], linhas);
  conteudo.querySelectorAll("[data-aba]").forEach(b => b.onclick = () => paginas.relatorios(b.dataset.aba));
};

/* ================= ROBÔ DE TESTES ================= */
let pollRobo = null;
paginas.robo = async () => {
  const historico = await api("GET", "/api/robo/historico");
  conteudo.innerHTML = cabecalho("Robô de testes", "Testa o banco de dados de verdade e diz como ele está se saindo. Roda num banco separado (frota_teste): seus dados não são alterados.") + `
    <div class="robo-topo">
      <section class="cartao">
        <h2>Executar teste</h2>
        <div class="intensidades" role="radiogroup" aria-label="Intensidade">
          <label><input type="radio" name="int" value="leve" checked><strong>Leve</strong><span class="dica">~15 s · 10 usuários disputando · 8 em carga</span></label>
          <label><input type="radio" name="int" value="medio"><strong>Médio</strong><span class="dica">~40 s · 25 disputando · 20 em carga</span></label>
          <label><input type="radio" name="int" value="pesado"><strong>Pesado</strong><span class="dica">~1,5 min · 50 disputando · 40 em carga</span></label>
        </div>
        <button class="btn grande" id="rodar">▶ Executar teste</button>
        <div class="progresso" id="progresso" hidden><div class="barra"><span id="barra" style="width:0%"></span></div><p id="etapa-txt"></p></div>
      </section>
      <section class="cartao">
        <h2>O que o robô verifica</h2>
        <ol style="margin:0;padding-left:20px;color:var(--texto-2)">
          <li><b>Integridade</b>: 45 casos com dados válidos e inválidos (placa, CPF, CNH, tanque, odômetro, multas…).</li>
          <li><b>Concorrência</b>: vários usuários tentam reservar o mesmo caminhão no mesmo segundo; só um pode conseguir.</li>
          <li><b>Carga</b>: usuários virtuais operando ao mesmo tempo; mede velocidade e confere se alguma regra foi quebrada.</li>
          <li><b>Consultas e índices</b>: confere se as consultas críticas usam os índices e quanto tempo levam.</li>
        </ol>
      </section>
    </div>
    <div id="resultado"></div>
    <section class="cartao" style="margin-top:16px"><h2>Execuções anteriores</h2>${tabela([
      { t: "#", k: "execucao_id", cls: "num" }, { t: "Data", k: "iniciado_em", f: dataHora }, { t: "Intensidade", k: "intensidade" },
      { t: "Nota", k: "nota", cls: "num", f: v => selo(v, v >= 90 ? "verde" : v >= 70 ? "amarelo" : "vermelho") },
      { t: "Duração", k: "duracao_s", cls: "num", f: v => num(v, 1) + " s" },
      { t: "", k: "execucao_id", f: v => `<button class="btn pequeno secundario" data-ver="${v}">Ver relatório</button>` }], historico, "O robô ainda não foi executado.")}</section>`;
  $("#rodar").onclick = async () => {
    const intensidade = conteudo.querySelector("input[name=int]:checked").value;
    try { await api("POST", `/api/robo/executar?intensidade=${intensidade}`); acompanhaRobo(); }
    catch (e) { aviso(e.message, true); }
  };
  conteudo.querySelectorAll("[data-ver]").forEach(b => b.onclick = async () => {
    const r = await api("GET", `/api/robo/historico/${b.dataset.ver}`);
    mostraRelatorio(r.relatorio);
    $("#resultado").scrollIntoView({ behavior: "smooth" });
  });
  const st = await api("GET", "/api/robo/status");
  if (st.rodando) acompanhaRobo();
};

function acompanhaRobo() {
  const btn = $("#rodar");
  if (btn) btn.disabled = true;
  $("#progresso").hidden = false;
  $("#resultado").innerHTML = "";
  clearInterval(pollRobo);
  pollRobo = setInterval(async () => {
    if (location.hash !== "#robo") { clearInterval(pollRobo); return; }
    const st = await api("GET", "/api/robo/status");
    $("#barra").style.width = st.pct + "%";
    $("#etapa-txt").textContent = `${st.etapa} · ${num(st.decorrido_s, 0)} s`;
    if (!st.rodando) {
      clearInterval(pollRobo);
      if (st.erro) { aviso("O robô falhou: " + st.erro, true); btn.disabled = false; return; }
      await paginas.robo();
      mostraRelatorio(st.relatorio);
      $("#resultado").scrollIntoView({ behavior: "smooth" });
    }
  }, 700);
}

const COR_STATUS = { verde: "var(--verde)", amarelo: "var(--amarelo)", vermelho: "var(--vermelho)" };
const okx = b => `<span class="ok-x ${b ? "s" : "n"}">${b ? "✓" : "✗"}</span>`;

function mostraRelatorio(r) {
  const [integ, conc, carga, idx] = r.etapas;
  const frase = { verde: "O banco está saudável: as regras resistiram a todos os testes.",
                  amarelo: "O banco funciona, mas há pontos de atenção.", vermelho: "O robô encontrou problemas que precisam de correção." }[r.status];
  const resumoEtapa = {
    Integridade: e => `${e.resumo.aprovados} de ${e.resumo.casos} casos aprovados`,
    "Concorrência": e => `${e.resumo.aprovados} de ${e.resumo.cenarios} cenários com ${e.resumo.usuarios_simultaneos} usuários`,
    Carga: e => `${num(e.resumo.vazao_ops, 0)} op/s · ${e.resumo.violacoes_de_regra} violações de regra`,
    "Consultas e índices": e => `${e.resumo.aprovadas} de ${e.resumo.consultas} consultas aprovadas`,
  };
  $("#resultado").innerHTML = `
    <section class="cartao" style="margin-top:16px">
      <div class="nota-geral">
        <div class="anel" style="--p:${r.nota};--cor:${COR_STATUS[r.status]}" role="img" aria-label="Nota ${r.nota} de 100"><div><strong>${r.nota}</strong><small>de 100</small></div></div>
        <div><h2>${frase}</h2>
          <p style="margin:6px 0 0;color:var(--texto-2)">Teste <b>${esc(r.intensidade)}</b> em ${num(r.duracao_s, 1)} s, no banco <code>${esc(r.banco_testado)}</code> com
          ${num(r.banco_de_teste.caminhoes)} caminhões, ${num(r.banco_de_teste.viagens)} viagens e ${num(r.banco_de_teste.multas)} multas.
          Pesos: integridade ${r.pesos.Integridade}, concorrência ${r.pesos["Concorrência"]}, carga ${r.pesos.Carga}, índices ${r.pesos["Consultas e índices"]}.</p></div>
      </div>
      <div class="etapas">${r.etapas.map(e => `<div class="etapa ${e.status}"><h3>${e.nome}</h3><div class="n">${e.nota}</div><p>${resumoEtapa[e.nome](e)}</p></div>`).join("")}</div>

      <details class="bloco"><summary>1. Integridade — ${integ.resumo.aprovados}/${integ.resumo.casos} casos <span>${selo(integ.status, integ.status)}</span></summary><div>
        ${tabela([{ t: "", k: "passou", f: okx }, { t: "Grupo", k: "categoria" }, { t: "Caso", k: "descricao" },
          { t: "Esperado", k: "esperado", cls: "mono" }, { t: "Obtido", k: "obtido", cls: "mono" },
          { t: "Mensagem do banco", k: "mensagem", f: v => `<span class="dica">${esc(v)}</span>` }], integ.detalhes)}</div></details>

      <details class="bloco"><summary>2. Concorrência — ${conc.resumo.aprovados}/${conc.resumo.cenarios} cenários <span>${selo(conc.status, conc.status)}</span></summary><div>
        ${conc.detalhes.map(d => `<div class="cenario ${d.passou ? "s" : "n"}"><b>${okx(d.passou)} ${esc(d.cenario)}</b>
          <p>Esperado: ${esc(d.esperado)}</p>
          <p>Obtido: ${d.tentativas ? `${d.sucessos} sucesso(s), ${d.recusas_pela_regra} recusas pela regra, ${d.erros_inesperados} erros inesperados (maior espera ${num(d.tempo_max_ms, 1)} ms)`
            : `segunda sessão ${d.b_bloqueada ? "ficou bloqueada" : "não bloqueou"}, esperou ${num(d.espera_ms, 0)} ms e ${d.b === "ok" ? "foi ACEITA" : "foi recusada (" + d.b + ")"}${d.msg ? ": " + esc(d.msg) : ""}`}</p></div>`).join("")}</div></details>

      <details class="bloco"><summary>3. Carga — ${carga.resumo.usuarios_virtuais} usuários por ${num(carga.resumo.duracao_s, 0)} s <span>${selo(carga.status, carga.status)}</span></summary><div>
        <div class="metricas">
          <div><b>${num(carga.resumo.operacoes)}</b><span>operações</span></div>
          <div><b>${num(carga.resumo.vazao_ops, 0)}</b><span>operações por segundo</span></div>
          <div><b>${num(carga.resumo.latencia.p50_ms, 1)} ms</b><span>latência mediana</span></div>
          <div><b>${num(carga.resumo.latencia.p95_ms, 1)} ms</b><span>latência p95</span></div>
          <div><b>${num(carga.resumo.recusas_esperadas)}</b><span>recusas pela regra (esperadas)</span></div>
          <div><b>${num(carga.resumo.erros_inesperados)}</b><span>erros inesperados</span></div>
          <div><b>${num(carga.resumo.violacoes_de_regra)}</b><span>regras violadas nos dados</span></div>
        </div>
        ${tabela([{ t: "Operação", k: "operacao" }, { t: "Qtd", k: "n", cls: "num", f: v => num(v) }, { t: "Média", k: "media_ms", cls: "num", f: v => num(v, 1) + " ms" },
          { t: "p95", k: "p95_ms", cls: "num", f: v => num(v, 1) + " ms" }, { t: "p99", k: "p99_ms", cls: "num", f: v => num(v, 1) + " ms" },
          { t: "Resultados", k: "resultados", f: v => Object.entries(v).map(([c, n]) => `${c === "ok" ? "ok" : c === "1644" ? "recusa" : "erro " + c}: ${num(n)}`).join(" · ") }],
          carga.detalhes.filter(d => d.operacao))}
        <div style="height:12px"></div>
        ${tabela([{ t: "", k: "passou", f: okx }, { t: "Conferência final nos dados gravados", k: "invariante" }, { t: "Violações", k: "violacoes", cls: "num" }],
          carga.detalhes.filter(d => d.invariante))}</div></details>

      <details class="bloco"><summary>4. Consultas e índices — ${idx.resumo.aprovadas}/${idx.resumo.consultas} <span>${selo(idx.status, idx.status)}</span></summary><div>
        ${tabela([{ t: "", k: "passou", f: okx }, { t: "Consulta", k: "consulta" }, { t: "Índice esperado", k: "indice_esperado", cls: "mono" },
          { t: "Usou", k: "indices_usados", cls: "mono", f: (v, l) => v.length ? esc(v.join(", ")) : `<span class="dica">${esc(l.observacao)}</span>` },
          { t: "Com índice", k: "ms_com_indice", cls: "num", f: v => num(v, 3) + " ms" }, { t: "Sem índice", k: "ms_sem_indice", cls: "num", f: v => num(v, 3) + " ms" },
          { t: "Ganho", k: "ganho_x", cls: "num", f: v => num(v, 1) + "×" }], idx.detalhes)}</div></details>
    </section>`;
}

/* ---------------- roteamento ---------------- */
async function navegar() {
  const nome = (location.hash || "#painel").slice(1);
  const pag = paginas[nome] ? nome : "painel";
  document.querySelectorAll(".lateral nav a").forEach(a => a.toggleAttribute("aria-current", a.dataset.pagina === pag));
  document.querySelectorAll(".lateral nav a[aria-current]").forEach(a => a.setAttribute("aria-current", "page"));
  conteudo.innerHTML = `<p class="vazio">Carregando…</p>`;
  try { await paginas[pag](); }
  catch (e) { conteudo.innerHTML = `<div class="cartao"><h2>Não foi possível carregar</h2><p>${esc(e.message)}</p><p class="dica">Confira se o MySQL está ligado e se o arquivo .env tem a senha certa.</p></div>`; }
  conteudo.focus({ preventScroll: true });
}
window.addEventListener("hashchange", navegar);
navegar();
