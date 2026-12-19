const STATUS_LIST = [
  "Candidatado",
  "Em análise",
  "Entrevista",
  "Aprovado",
  "Reprovado",
  "Sem retorno",
];

let candidaturas = [];

const $ = (id) => document.getElementById(id);

async function carregarTudo() {
  const [resCand, resMet] = await Promise.all([
    fetch("/api/candidaturas"),
    fetch("/api/metricas"),
  ]);
  candidaturas = await resCand.json();
  const metricas = await resMet.json();

  renderDashboard(metricas);
  renderTabela();
  renderKanban();
  renderPendentes(metricas.pendentes, metricas.prazo_dias);
  $("input-prazo").value = metricas.prazo_dias;
}

function renderDashboard(m) {
  $("m-total").textContent = m.total;
  $("m-entrevistas").textContent = m.entrevistas;
  $("m-aprov-reprov").textContent = `${m.aprovados} / ${m.reprovados}`;
  $("m-taxa-resposta").textContent = `${m.taxa_resposta}%`;
  $("m-com-resposta").textContent = `${m.com_resposta} retornos de empresas`;
  $("m-taxa-aprovacao").textContent = `${m.taxa_aprovacao}%`;
  $("m-salario-medio").textContent = m.salario_medio.toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });

  renderBars("grafico-status", m.por_status, m.total || 1);
  renderBars("grafico-plataforma", m.por_plataforma, m.total || 1);
}

function renderBars(elId, mapa, maxVal) {
  const el = $(elId);
  el.innerHTML = "";
  const entries = Object.entries(mapa);
  if (!entries.length) {
    el.innerHTML = `<p class="muted">Sem dados registrados.</p>`;
    return;
  }
  entries.forEach(([label, count]) => {
    const pct = Math.round((count / maxVal) * 100);
    el.innerHTML += `
      <div class="bar-row">
        <span>${label}</span>
        <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
        <strong>${count}</strong>
      </div>`;
  });
}

function renderTabela() {
  const busca = $("filtro-busca").value.toLowerCase().trim();
  const stFiltro = $("filtro-status").value;
  const tbody = $("tbody-candidaturas");
  tbody.innerHTML = "";

  const filtradas = candidaturas.filter((c) => {
    const matchTexto =
      !busca ||
      c.vaga.toLowerCase().includes(busca) ||
      (c.empresa || "").toLowerCase().includes(busca) ||
      (c.plataforma || "").toLowerCase().includes(busca);
    const matchStatus = !stFiltro || c.status === stFiltro;
    return matchTexto && matchStatus;
  });

  filtradas.forEach((c) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${c.id}</td>
      <td>${c.link ? `<a href="${c.link}" target="_blank">${c.vaga}</a>` : c.vaga}</td>
      <td>${c.empresa || "-"}</td>
      <td>${c.plataforma || "-"}</td>
      <td>${c.data || "-"}</td>
      <td>${c.salario || "-"}</td>
      <td><span class="status-pill">${c.status}</span></td>
      <td>
        <button class="btn sm" onclick="abrirEdicao(${c.id})">Editar</button>
        <button class="btn sm danger" onclick="excluir(${c.id})">Excluir</button>
      </td>`;
    tbody.appendChild(tr);
  });
}

function renderKanban() {
  const board = $("kanban-board");
  board.innerHTML = "";
  STATUS_LIST.forEach((st) => {
    const itens = candidaturas.filter((c) => c.status === st);
    const col = document.createElement("div");
    col.className = "kanban-col";
    col.innerHTML = `<h4><span>${st}</span><span>${itens.length}</span></h4>`;
    itens.forEach((c) => {
      const card = document.createElement("div");
      card.className = "kanban-card";
      card.onclick = () => abrirEdicao(c.id);
      card.innerHTML = `
        <strong>${c.vaga}</strong>
        <small>${c.empresa || "Empresa não informada"} • ${c.plataforma || "-"}</small>`;
      col.appendChild(card);
    });
    board.appendChild(col);
  });
}

function renderPendentes(pendentes, prazo) {
  $("lbl-prazo").textContent = prazo;
  $("badge-pendentes").textContent = pendentes.length;
  const wrap = $("lista-pendentes");
  wrap.innerHTML = "";

  if (!pendentes.length) {
    wrap.innerHTML = `<p class="muted">Nenhuma candidatura acima do prazo de ${prazo} dias.</p>`;
    return;
  }

  pendentes.forEach((c) => {
    const div = document.createElement("div");
    div.className = "pendente-card";
    div.innerHTML = `
      <strong>${c.vaga}</strong>
      <div class="muted">${c.empresa || "Empresa não informada"} • ${c.dias_sem_resposta} dias sem resposta</div>
      <div class="pendente-actions">
        <button class="btn sm" onclick="abrirEdicao(${c.id})">Atualizar</button>
        <button class="btn sm danger" onclick="marcarSemRetorno(${c.id})">Marcar "Sem retorno"</button>
      </div>`;
    wrap.appendChild(div);
  });
}

function abrirNova() {
  $("modal-titulo").textContent = "Nova Candidatura";
  $("form-candidatura").reset();
  $("campo-id").value = "";
  $("campo-data").value = new Date().toISOString().slice(0, 10);
  $("campo-status").value = "Candidatado";
  $("wrap-obs-status").classList.add("hidden");
  $("bloco-historico").classList.add("hidden");
  $("modal").classList.remove("hidden");
}

function abrirEdicao(id) {
  const c = candidaturas.find((x) => x.id === id);
  if (!c) return;
  $("modal-titulo").textContent = `Editar Candidatura #${c.id}`;
  $("campo-id").value = c.id;
  $("campo-vaga").value = c.vaga;
  $("campo-empresa").value = c.empresa || "";
  $("campo-plataforma").value = c.plataforma || "";
  $("campo-data").value = c.data || "";
  $("campo-salario").value = c.salario || "";
  $("campo-status").value = c.status;
  $("campo-link").value = c.link || "";
  $("campo-obs").value = c.obs || "";
  $("campo-obs-status").value = "";
  $("wrap-obs-status").classList.remove("hidden");

  const ul = $("lista-historico");
  ul.innerHTML = "";
  (c.historico || []).forEach((h) => {
    const li = document.createElement("li");
    li.textContent = `${h.data_hora} — ${h.status_anterior} → ${h.novo_status} (${h.observacao})`;
    ul.appendChild(li);
  });
  $("bloco-historico").classList.remove("hidden");
  $("modal").classList.remove("hidden");
}

async function marcarSemRetorno(id) {
  const c = candidaturas.find((x) => x.id === id);
  if (!c) return;
  await fetch(`/api/candidaturas/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...c, status: "Sem retorno", obs_status: "Encerrado manualmente por falta de resposta" }),
  });
  carregarTudo();
}

async function excluir(id) {
  if (!confirm("Excluir esta candidatura?")) return;
  await fetch(`/api/candidaturas/${id}`, { method: "DELETE" });
  carregarTudo();
}

$("form-candidatura").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = $("campo-id").value;
  const payload = {
    vaga: $("campo-vaga").value.trim(),
    empresa: $("campo-empresa").value.trim(),
    plataforma: $("campo-plataforma").value.trim(),
    data: $("campo-data").value,
    salario: $("campo-salario").value.trim(),
    status: $("campo-status").value,
    link: $("campo-link").value.trim(),
    obs: $("campo-obs").value.trim(),
    obs_status: $("campo-obs-status").value.trim(),
  };

  const url = id ? `/api/candidaturas/${id}` : "/api/candidaturas";
  const method = id ? "PUT" : "POST";

  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const err = await res.json();
    alert(err.erro || "Erro ao salvar.");
    return;
  }

  $("modal").classList.add("hidden");
  carregarTudo();
});

$("btn-salvar-config").addEventListener("click", async () => {
  const prazo = Number($("input-prazo").value);
  const res = await fetch("/api/config", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prazo_dias: prazo }),
  });
  if (res.ok) {
    $("msg-config").textContent = "Prazo salvo com sucesso!";
    carregarTudo();
  } else {
    $("msg-config").textContent = "Informe um número válido de dias.";
  }
});

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

$("btn-nova").addEventListener("click", abrirNova);
$("btn-fechar-modal").addEventListener("click", () => $("modal").classList.add("hidden"));
$("btn-cancelar").addEventListener("click", () => $("modal").classList.add("hidden"));
$("filtro-busca").addEventListener("input", renderTabela);
$("filtro-status").addEventListener("change", renderTabela);

carregarTudo();