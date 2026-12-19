from datetime import datetime, date
from pathlib import Path

from flask import Flask, jsonify, render_template, request

BASE_DIR = Path(__file__).resolve().parent
ARQ_CAND = BASE_DIR / "candidaturas.txt"
ARQ_CONFIG = BASE_DIR / "config.txt"

STATUS_VALIDOS = ["Candidatado", "Em análise", "Entrevista", "Aprovado", "Reprovado", "Sem retorno"]
STATUS_RESPOSTA = {"Entrevista", "Aprovado", "Reprovado"}
STATUS_PENDENTES = {"Candidatado", "Em análise"}
CAMPOS = ["ID", "Vaga", "Empresa", "Plataforma", "Data", "Salario", "Link", "Status", "Obs"]
PRAZO_PADRAO = 10

app = Flask(__name__)


# ---------- Persistência ----------
def garantir_arquivos():
    if not ARQ_CAND.exists():
        ARQ_CAND.write_text("", encoding="utf-8")
    if not ARQ_CONFIG.exists():
        ARQ_CONFIG.write_text(f"prazo_dias: {PRAZO_PADRAO}\n", encoding="utf-8")


def limpar(valor):
    return " ".join(str(valor or "").split())


def ler_candidaturas():
    garantir_arquivos()
    itens, atual = [], None
    for linha in ARQ_CAND.read_text(encoding="utf-8").splitlines():
        if linha.strip() == "===":
            if atual:
                itens.append(atual)
            atual = {"Historico": []}
            continue
        if atual is None or ":" not in linha:
            continue
        chave, valor = linha.split(":", 1)
        chave, valor = chave.strip(), valor.strip()
        if chave == "Historico":
            if valor:
                atual["Historico"].append(valor)
        else:
            atual[chave] = valor
    if atual:
        itens.append(atual)
    resultado = []
    for c in itens:
        try:
            c["ID"] = int(c.get("ID", ""))
        except ValueError:
            continue
        for campo in CAMPOS[1:]:
            c.setdefault(campo, "")
        resultado.append(c)
    return resultado


def salvar_candidaturas(itens):
    blocos = []
    for c in itens:
        linhas = ["==="]
        for campo in CAMPOS:
            linhas.append(f"{campo}: {c.get(campo, '')}".rstrip() if c.get(campo, "") != "" else f"{campo}:")
        for h in c.get("Historico", []):
            linhas.append(f"Historico: {h}")
        blocos.append("\n".join(linhas))
    ARQ_CAND.write_text(("\n".join(blocos) + "\n") if blocos else "", encoding="utf-8")


def ler_prazo():
    garantir_arquivos()
    for linha in ARQ_CONFIG.read_text(encoding="utf-8").splitlines():
        if ":" in linha:
            k, v = linha.split(":", 1)
            if k.strip() == "prazo_dias":
                try:
                    n = int(v.strip())
                    if n > 0:
                        return n
                except ValueError:
                    pass
    return PRAZO_PADRAO


def salvar_prazo(n):
    ARQ_CONFIG.write_text(f"prazo_dias: {n}\n", encoding="utf-8")


# ---------- Utilidades ----------
def agora():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def entrada_historico(anterior, novo, obs):
    return f"{agora()} | {anterior} -> {novo} | {limpar(obs)}"


def montar(dados, existente=None):
    """Valida e normaliza os dados recebidos. Retorna (registro, erro)."""
    vaga = limpar(dados.get("vaga"))
    status = limpar(dados.get("status")) or "Candidatado"
    if not vaga:
        return None, "O campo Vaga é obrigatório."
    if status not in STATUS_VALIDOS:
        return None, "Status inválido."
    data = limpar(dados.get("data")) or date.today().isoformat()
    try:
        datetime.strptime(data, "%Y-%m-%d")
    except ValueError:
        return None, "Data inválida. Use AAAA-MM-DD."
    salario = limpar(dados.get("salario")).replace(",", ".")
    if salario:
        try:
            if float(salario) < 0:
                raise ValueError
        except ValueError:
            return None, "Salário inválido."
    registro = dict(existente) if existente else {"Historico": []}
    registro.update({
        "Vaga": vaga,
        "Empresa": limpar(dados.get("empresa")),
        "Plataforma": limpar(dados.get("plataforma")),
        "Data": data,
        "Salario": salario,
        "Link": limpar(dados.get("link")),
        "Status": status,
        "Obs": limpar(dados.get("obs")),
    })
    return registro, None


def data_ref(c):
    """Data da última movimentação (último histórico) ou data da candidatura."""
    for h in reversed(c.get("Historico", [])):
        try:
            return datetime.strptime(h.split("|")[0].strip(), "%Y-%m-%d %H:%M").date()
        except ValueError:
            continue
    try:
        return datetime.strptime(c.get("Data", ""), "%Y-%m-%d").date()
    except ValueError:
        return date.today()


def houve_resposta(c):
    if c["Status"] in STATUS_RESPOSTA:
        return True
    for h in c.get("Historico", []):
        partes = h.split("|")
        if len(partes) >= 2 and "->" in partes[1]:
            if partes[1].split("->", 1)[1].strip() in STATUS_RESPOSTA:
                return True
    return False


def houve_entrevista(c):
    if c["Status"] == "Entrevista":
        return True
    for h in c.get("Historico", []):
        partes = h.split("|")
        if len(partes) >= 2 and "->" in partes[1] and partes[1].split("->", 1)[1].strip() == "Entrevista":
            return True
    return False


def pendentes(itens, prazo):
    hoje, lista = date.today(), []
    for c in itens:
        if c["Status"] in STATUS_PENDENTES:
            dias = (hoje - data_ref(c)).days
            if dias >= prazo:
                lista.append({**c, "DiasSemResposta": dias})
    return sorted(lista, key=lambda x: -x["DiasSemResposta"])


# ---------- Rotas ----------
@app.route("/")
def index():
    garantir_arquivos()
    return render_template("index.html", status_validos=STATUS_VALIDOS)


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "arquivo": "candidaturas.txt"})


@app.route("/api/candidaturas", methods=["GET"])
def listar():
    return jsonify(ler_candidaturas())


@app.route("/api/candidaturas", methods=["POST"])
def criar():
    itens = ler_candidaturas()
    registro, erro = montar(request.get_json(silent=True) or {})
    if erro:
        return jsonify({"erro": erro}), 400
    registro["ID"] = max([c["ID"] for c in itens], default=0) + 1
    registro["Historico"] = [entrada_historico("None", registro["Status"], "Cadastro inicial")]
    itens.append(registro)
    salvar_candidaturas(itens)
    return jsonify(registro), 201


@app.route("/api/candidaturas/<int:cid>", methods=["PUT"])
def atualizar(cid):
    itens = ler_candidaturas()
    alvo = next((c for c in itens if c["ID"] == cid), None)
    if not alvo:
        return jsonify({"erro": "Candidatura não encontrada."}), 404
    dados = request.get_json(silent=True) or {}
    registro, erro = montar(dados, alvo)
    if erro:
        return jsonify({"erro": erro}), 400
    if registro["Status"] != alvo["Status"]:
        registro["Historico"] = list(alvo["Historico"]) + [
            entrada_historico(alvo["Status"], registro["Status"], dados.get("obs_transicao"))
        ]
    alvo.update(registro)
    salvar_candidaturas(itens)
    return jsonify(alvo)


@app.route("/api/candidaturas/<int:cid>", methods=["DELETE"])
def excluir(cid):
    itens = ler_candidaturas()
    novos = [c for c in itens if c["ID"] != cid]
    if len(novos) == len(itens):
        return jsonify({"erro": "Candidatura não encontrada."}), 404
    salvar_candidaturas(novos)
    return jsonify({"ok": True})


@app.route("/api/config", methods=["GET", "PUT"])
def config():
    if request.method == "GET":
        return jsonify({"prazo_dias": ler_prazo()})
    valor = (request.get_json(silent=True) or {}).get("prazo_dias")
    try:
        n = int(valor)
        if n <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"erro": "O prazo deve ser um inteiro positivo."}), 400
    salvar_prazo(n)
    return jsonify({"prazo_dias": n})


@app.route("/api/metricas")
def metricas():
    itens = ler_candidaturas()
    prazo = ler_prazo()
    total = len(itens)
    respondidas = sum(1 for c in itens if houve_resposta(c))
    aprovados = sum(1 for c in itens if c["Status"] == "Aprovado")
    reprovados = sum(1 for c in itens if c["Status"] == "Reprovado")
    salarios = []
    for c in itens:
        try:
            if c["Salario"]:
                salarios.append(float(c["Salario"]))
        except ValueError:
            pass
    por_status = {s: 0 for s in STATUS_VALIDOS}
    por_plataforma = {}
    for c in itens:
        por_status[c["Status"]] = por_status.get(c["Status"], 0) + 1
        p = c["Plataforma"] or "Não informada"
        por_plataforma[p] = por_plataforma.get(p, 0) + 1
    pend = pendentes(itens, prazo)
    return jsonify({
        "total": total,
        "entrevistas": sum(1 for c in itens if houve_entrevista(c)),
        "aprovados": aprovados,
        "reprovados": reprovados,
        "taxa_resposta": round(respondidas / total * 100, 1) if total else 0,
        "taxa_aprovacao": round(aprovados / total * 100, 1) if total else 0,
        "salario_medio": round(sum(salarios) / len(salarios), 2) if salarios else None,
        "por_status": por_status,
        "por_plataforma": dict(sorted(por_plataforma.items(), key=lambda x: -x[1])),
        "pendentes": pend,
        "prazo_dias": prazo,
    })


if __name__ == "__main__":
    garantir_arquivos()
    app.run(host="127.0.0.1", port=5000, debug=True)