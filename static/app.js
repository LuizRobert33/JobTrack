(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const STATUS = window.STATUS;
  let candidaturas = [];
  let editandoId = null;

  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const moeda = (n) => Number(n).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
  const dataBR = (d) => (d && /^\d{4}-\d{2}-\d{2}$/.test(d) ? d.split("-").reverse().join("/") : d || "");
  const pill = (s) => `<span class="pill" data-s="${esc(s)}">${esc(s)}</span>`;

  async function api(url, opts = {}) {
    const resp = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...opts,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.erro || "Erro inesperado.");
    return data;
  }

  let toastTimer;
  function toast(msg) {
    const t = $("#toast");
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.hidden = true), 2500);
  }

  // ---------- Abas ----------
  function abrirAba(nome) {
    document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === nome));
    document.querySelectorAll(".panel").forEach((p) => (p.hidden = p.id !== "tab-" + nome));
  }
  document.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => abrirAba(b.dataset.tab)));

  // ---------- Carregamento ----------
  async function carregar() {
    try {
      const [lista, m, cfg] = await Promise.all([api("/api/candidaturas"), api("/api/metricas"), api("/api/config")]);
      candidaturas = lista;
      renderDashboard(m);
      renderTabela();
      renderKanban();
      renderPendencias(m);
      $("#prazo").value = cfg.prazo_dias;
    } catch (e) {
      toast(e.message);
    }
  }

  // ---------- Dashboard ----------
  function renderDashboard(m) {
    const itens = [
      [m.total, "Candidaturas"],
      [m.entrevistas, "Entrevistas"],
      [`${m.aprovados} / ${m.reprovados}`, "Aprovados / reprovados"],
      [`${m.taxa_resposta}%`, "Taxa de resposta"],
      [`${m.taxa_aprovacao}%`, "Taxa de aprovação"],
      [m.salario_medio == null ? "—" : moeda(m.salario_medio), "Salário médio informado"],
    ];
    $("#cards").innerHTML = itens.map(([v, l]) => `<div class="card"><div class="val">${esc(v)}</div><div class="lbl">${l}</div></div>`).join("");
    $("#bars-status").innerHTML = barras(m.por_status, m.total);
    $("#bars-plataforma").innerHTML = barras(m.por_plataforma, m.total);
  }

  function barras(obj, total) {
    const ent = Object.entries(obj);
    if (!total || !ent.length) return '<p class="empty">Nenhuma candidatura cadastrada ainda.</p>';
    return ent
      .map(([k, n]) => `<div class="bar-row"><span>${esc(k)}</span><div class="bar-track"><div class="bar-fill" style="width:${(n / total) * 100}%"></div></div><span class="n">${n}</span></div>`)
      .join("");
  }

  // ---------- Tabela ----------
  function renderTabela() {
    const q = $("#busca").value.trim().toLowerCase();
    const fs = $("#filtro-status").value;
    const filtradas = candidaturas.filter(
      (c) => (!fs || c.Status === fs) && (!q || [c.Vaga, c.Empresa, c.Plataforma].some((x) => (x || "").toLowerCase().includes(q)))
    );
    $("#tbody").innerHTML = filtradas.length
      ? filtradas
          .map(
            (c) => `<tr>
        <td>${c.Link ? `<a href="${esc(c.Link)}" target="_blank" rel="noopener noreferrer">${esc(c.Vaga)}</a>` : esc(c.Vaga)}</td>
        <td>${esc(c.Empresa) || "—"}</td><td>${esc(c.Plataforma) || "—"}</td><td>${dataBR(c.Data)}</td>
        <td>${c.Salario ? moeda(c.Salario) : "—"}</td><td>${pill(c.Status)}</td>
        <td class="acoes"><button class="btn small" data-editar="${c.ID}">Editar</button><button class="btn small danger" data-excluir="${c.ID}">Excluir</button></td></tr>`
          )
          .join("")
      : '<tr><td colspan="7" class="empty">Nenhuma candidatura encontrada.</td></tr>';
  }
  $("#busca").addEventListener("input", renderTabela);
  $("#filtro-status").addEventListener("change", renderTabela);
  $("#tbody").addEventListener("click", (e) => {
    const ed = e.target.closest("[data-editar]");
    const ex = e.target.closest("[data-excluir]");
    if (ed) abrirModal(Number(ed.dataset.editar));
    if (ex) excluir(Number(ex.dataset.excluir));
  });

  async function excluir(id) {
    const c = candidaturas.find((x) => x.ID === id);
    if (!c || !confirm(`Excluir a candidatura "${c.Vaga}"? Essa ação não pode ser desfeita.`)) return;
    try {
      await api(`/api/candidaturas/${id}`, { method: "DELETE" });
      fecharModal();
      toast("Candidatura excluída");
      carregar();
    } catch (e) {
      toast(e.message);
    }
  }

  // ---------- Kanban ----------
  function renderKanban() {
    $("#kanban").innerHTML = STATUS.map((s) => {
      const cards = candidaturas.filter((c) => c.Status === s);
      return `<div class="col" data-s="${esc(s)}"><h3>${esc(s)} <span>${cards.length}</span></h3>${cards
        .map((c) => `<button class="kcard" data-editar="${c.ID}"><strong>${esc(c.Vaga)}</strong><span>${esc(c.Empresa) || "Empresa não informada"} · ${dataBR(c.Data)}</span></button>`)
        .join("")}</div>`;
    }).join("");
  }
  $("#kanban").addEventListener("click", (e) => {
    const b = e.target.closest("[data-editar]");
    if (b) abrirModal(Number(b.dataset.editar));
  });

  // ---------- Pendências ----------
  function renderPendencias(m) {
    const n = m.pendentes.length;
    $("#badge").textContent = n;
    $("#badge").hidden = n === 0;
    $("#pend-hint").textContent = `Vagas em Candidatado ou Em análise sem movimentação há ${m.prazo_dias} dia(s) ou mais. O status só muda quando você decidir.`;
    $("#pend-lista").innerHTML = n
      ? m.pendentes
          .map(
            (c) => `<div class="pend"><div><strong>${esc(c.Vaga)}</strong> ${pill(c.Status)}<br>
        <span class="hint">${esc(c.Empresa) || "Empresa não informada"}</span> <span class="dias">${c.DiasSemResposta} dias sem resposta</span></div>
        <div class="btns"><button class="btn small" data-editar="${c.ID}">Atualizar status</button><button class="btn small" data-semretorno="${c.ID}">Marcar como Sem retorno</button></div></div>`
          )
          .join("")
      : '<p class="empty">Nenhuma pendência. Todas as candidaturas estão dentro do prazo.</p>';
  }
  $("#pend-lista").addEventListener("click", async (e) => {
    const ed = e.target.closest("[data-editar]");
    const sr = e.target.closest("[data-semretorno]");
    if (ed) abrirModal(Number(ed.dataset.editar));
    if (sr) {
      const c = candidaturas.find((x) => x.ID === Number(sr.dataset.semretorno));
      try {
        await api(`/api/candidaturas/${c.ID}`, { method: "PUT", body: payload(c, "Sem retorno", "Marcado manualmente pelas pendências") });
        toast("Marcada como Sem retorno");
        carregar();
      } catch (err) {
        toast(err.message);
      }
    }
  });

  function payload(c, status, obsTransicao) {
    return { vaga: c.Vaga, empresa: c.Empresa, plataforma: c.Plataforma, data: c.Data, salario: c.Salario, link: c.Link, status, obs: c.Obs, obs_transicao: obsTransicao };
  }

  // ---------- Modal ----------
  const form = $("#form");
  function abrirModal(id = null) {
    editandoId = id;
    form.reset();
    $("#erro").textContent = "";
    const c = id ? candidaturas.find((x) => x.ID === id) : null;
    $("#modal-titulo").textContent = c ? "Editar candidatura" : "Nova candidatura";
    $("#btn-excluir").hidden = !c;
    $("#lbl-transicao").hidden = !c;
    $("#historico-box").hidden = !c;
    if (c) {
      form.vaga.value = c.Vaga;
      form.empresa.value = c.Empresa;
      form.plataforma.value = c.Plataforma;
      form.data.value = c.Data;
      form.salario.value = c.Salario;
      form.link.value = c.Link;
      form.status.value = c.Status;
      form.obs.value = c.Obs;
      $("#historico").innerHTML = c.Historico.length
        ? [...c.Historico].reverse().map((h) => {
            const [quando, mudanca, obs] = h.split(" | ");
            return `<li><span class="quando">${esc(quando)}</span> · ${esc(mudanca)}${obs ? ` · ${esc(obs)}` : ""}</li>`;
          }).join("")
        : '<li class="quando">Sem histórico.</li>';
    } else {
      form.data.value = new Date().toLocaleDateString("sv-SE");
      form.status.value = "Candidatado";
    }
    $("#modal").hidden = false;
    form.vaga.focus();
  }
  function fecharModal() {
    $("#modal").hidden = true;
    editandoId = null;
  }
  $("#btn-nova").addEventListener("click", () => abrirModal());
  $("#btn-cancelar").addEventListener("click", fecharModal);
  $("#btn-excluir").addEventListener("click", () => excluir(editandoId));
  $("#modal").addEventListener("mousedown", (e) => { if (e.target.id === "modal") fecharModal(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#modal").hidden) fecharModal(); });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(form).entries());
    if (!body.vaga.trim()) {
      $("#erro").textContent = "Informe o nome da vaga.";
      return;
    }
    try {
      if (editandoId) await api(`/api/candidaturas/${editandoId}`, { method: "PUT", body });
      else await api("/api/candidaturas", { method: "POST", body });
      fecharModal();
      toast("Candidatura salva");
      carregar();
    } catch (err) {
      $("#erro").textContent = err.message;
    }
  });

  // ---------- Configurações ----------
  $("#btn-prazo").addEventListener("click", async () => {
    try {
      await api("/api/config", { method: "PUT", body: { prazo_dias: $("#prazo").value } });
      toast("Prazo salvo");
      carregar();
    } catch (e) {
      toast(e.message);
    }
  });

  carregar();
})();