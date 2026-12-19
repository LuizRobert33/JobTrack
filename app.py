from datetime import datetime
from pathlib import Path
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)
BASE_DIR = Path(__file__).resolve().parent
ARQUIVO_TXT = BASE_DIR / "candidaturas.txt"
ARQUIVO_CONFIG = BASE_DIR / "config.txt"

STATUS_VALIDOS = [
    "Candidatado",
    "Em análise",
    "Entrevista",
    "Aprovado",
    "Reprovado",
    "Sem retorno",
]

# Status que representam manifestação real da empresa (usados na taxa de resposta)
STATUS_COM_RESPOSTA = {"Entrevista", "Aprovado", "Reprovado"}


def garantir_arquivos() -> None:
    if not ARQUIVO_TXT.exists():
        ARQUIVO_TXT.write_text("", encoding="utf-8")
    if not ARQUIVO_CONFIG.exists():
        ARQUIVO_CONFIG.write_text("prazo_dias: 10\n", encoding="utf-8")


def carregar_config() -> dict:
    garantir_arquivos()
    prazo = 10
    for linha in ARQUIVO_CONFIG.read_text(encoding="utf-8").splitlines():
        if linha.startswith("prazo_dias:"):
            valor = linha.split(":", 1)[1].strip()
            if valor.isdigit() and int(valor) > 0:
                prazo = int(valor)
    return {"prazo_dias": prazo}


def salvar_config(prazo_dias: int) -> None:
    garantir_arquivos()
    ARQUIVO_CONFIG.write_text(f"prazo_dias: {prazo_dias}\n", encoding="utf-8")


def _parsear_historico(linha: str) -> dict:
    partes = [p.strip() for p in linha.split("|")]
    data_hora = partes[0] if len(partes) > 0 else ""
    transicao = partes[1] if len(partes) > 1 else ""
    observacao = partes[2] if len(partes) > 2 else ""

    anterior, novo = "", ""
    if "->" in transicao:
        anterior, novo = [x.strip() for x in transicao.split("->", 1)]

    return {
        "data_hora": data_hora,
        "status_anterior": anterior,
        "novo_status": novo,
        "observacao": observacao,
    }


def carregar_candidaturas() -> list[dict]:
    garantir_arquivos()
    conteudo = ARQUIVO_TXT.read_text(encoding="utf-8").strip()
    if not conteudo:
        return []

    candidaturas = []
    blocos = conteudo.split("\n===\n")

    mapa_chaves = {
        "ID": "id",
        "Vaga": "vaga",
        "Empresa": "empresa",
        "Plataforma": "plataforma",
        "Data": "data",
        "Salario": "salario",
        "Link": "link",
        "Status": "status",
        "Obs": "obs",
    }

    for bloco in blocos:
        linhas = [
            linha.strip()
            for linha in bloco.splitlines()
            if linha.strip() and linha.strip() != "==="
        ]
        if not linhas:
            continue

        item = {
            "id": 0,
            "vaga": "",
            "empresa": "",
            "plataforma": "",
            "data": "",
            "salario": "",
            "link": "",
            "status": "Candidatado",
            "obs": "",
            "historico": [],
        }

        for linha in linhas:
            if ":" not in linha:
                continue
            chave, valor = linha.split(":", 1)
            chave = chave.strip()
            valor = valor.strip()

            if chave == "Historico":
                item["historico"].append(_parsear_historico(valor))
            elif chave in mapa_chaves:
                campo = mapa_chaves[chave]
                if campo == "id":
                    item["id"] = int(valor) if valor.isdigit() else 0
                else:
                    item[campo] = valor

        candidaturas.append(item)

    return candidaturas


def salvar_candidaturas(candidaturas: list[dict]) -> None:
    garantir_arquivos()
    blocos = []

    for c in candidaturas:
        linhas = [
            "===",
            f"ID: {c.get('id', 0)}",
            f"Vaga: {c.get('vaga', '')}",
            f"Empresa: {c.get('empresa', '')}",
            f"Plataforma: {c.get('plataforma', '')}",
            f"Data: {c.get('data', '')}",
            f"Salario: {c.get('salario', '')}",
            f"Link: {c.get('link', '')}",
            f"Status: {c.get('status', 'Candidatado')}",
            f"Obs: {c.get('obs', '')}",
        ]

        for h in c.get("historico", []):
            ant = h.get("status_anterior") or "None"
            novo = h.get("novo_status") or c.get("status", "")
            dh = h.get("data_hora", "")
            obs_h = h.get("observacao", "")
            linhas.append(f"Historico: {dh} | {ant} -> {novo} | {obs_h}")

        linhas.append("===")
        blocos.append("\n".join(linhas))

    texto_final = "\n\n".join(blocos) + ("\n" if blocos else "")
    ARQUIVO_TXT.write_text(texto_final, encoding="utf-8")


@app.route("/")
def index():
    garantir_arquivos()
    return render_template("index.html")


@app.route("/api/health")
def health():
    garantir_arquivos()
    return jsonify({"status": "ok", "arquivo": ARQUIVO_TXT.name})


@app.route("/api/config", methods=["GET", "PUT"])
def config():
    if request.method == "GET":
        return jsonify(carregar_config())

    dados = request.get_json(silent=True) or {}
    prazo = dados.get("prazo_dias")
    try:
        prazo_int = int(prazo)
        if prazo_int <= 0:
            raise ValueError()
    except (TypeError, ValueError):
        return jsonify({"erro": "Informe um número inteiro positivo de dias."}), 400

    salvar_config(prazo_int)
    return jsonify({"prazo_dias": prazo_int})


@app.route("/api/candidaturas", methods=["GET"])
def listar_candidaturas():
    return jsonify(carregar_candidaturas())


@app.route("/api/candidaturas", methods=["POST"])
def criar_candidatura():
    dados = request.get_json(silent=True) or {}

    vaga = (dados.get("vaga") or "").strip()
    if not vaga:
        return jsonify({"erro": "O nome completo da vaga é obrigatório."}), 400

    status = (dados.get("status") or "Candidatado").strip()
    if status not in STATUS_VALIDOS:
        return jsonify({"erro": "Status inválido."}), 400

    candidaturas = carregar_candidaturas()
    proximo_id = max((c.get("id", 0) for c in candidaturas), default=0) + 1
    agora = datetime.now().strftime("%Y-%m-%d %H:%M")

    nova = {
        "id": proximo_id,
        "vaga": vaga,
        "empresa": (dados.get("empresa") or "").strip(),
        "plataforma": (dados.get("plataforma") or "").strip(),
        "data": (dados.get("data") or datetime.now().strftime("%Y-%m-%d")).strip(),
        "salario": (dados.get("salario") or "").strip(),
        "link": (dados.get("link") or "").strip(),
        "status": status,
        "obs": (dados.get("obs") or "").strip(),
        "historico": [
            {
                "data_hora": agora,
                "status_anterior": "None",
                "novo_status": status,
                "observacao": "Cadastro inicial",
            }
        ],
    }

    candidaturas.append(nova)
    salvar_candidaturas(candidaturas)
    return jsonify(nova), 201


@app.route("/api/candidaturas/<int:cand_id>", methods=["PUT"])
def atualizar_candidatura(cand_id: int):
    dados = request.get_json(silent=True) or {}
    candidaturas = carregar_candidaturas()
    alvo = next((c for c in candidaturas if c["id"] == cand_id), None)

    if not alvo:
        return jsonify({"erro": "Candidatura não encontrada."}), 404

    vaga = (dados.get("vaga") or alvo["vaga"]).strip()
    if not vaga:
        return jsonify({"erro": "O nome completo da vaga é obrigatório."}), 400

    novo_status = (dados.get("status") or alvo["status"]).strip()
    if novo_status not in STATUS_VALIDOS:
        return jsonify({"erro": "Status inválido."}), 400

    status_anterior = alvo["status"]
    alvo["vaga"] = vaga
    alvo["empresa"] = (dados.get("empresa") if "empresa" in dados else alvo["empresa"]).strip()
    alvo["plataforma"] = (dados.get("plataforma") if "plataforma" in dados else alvo["plataforma"]).strip()
    alvo["data"] = (dados.get("data") if "data" in dados else alvo["data"]).strip()
    alvo["salario"] = (dados.get("salario") if "salario" in dados else alvo["salario"]).strip()
    alvo["link"] = (dados.get("link") if "link" in dados else alvo["link"]).strip()
    alvo["obs"] = (dados.get("obs") if "obs" in dados else alvo["obs"]).strip()

    if novo_status != status_anterior:
        alvo["status"] = novo_status
        agora = datetime.now().strftime("%Y-%m-%d %H:%M")
        obs_mudanca = (dados.get("obs_status") or "Atualização de status").strip()
        alvo["historico"].append(
            {
                "data_hora": agora,
                "status_anterior": status_anterior,
                "novo_status": novo_status,
                "observacao": obs_mudanca,
            }
        )

    salvar_candidaturas(candidaturas)
    return jsonify(alvo)


@app.route("/api/candidaturas/<int:cand_id>", methods=["DELETE"])
def excluir_candidatura(cand_id: int):
    candidaturas = carregar_candidaturas()
    novas = [c for c in candidaturas if c["id"] != cand_id]
    if len(novas) == len(candidaturas):
        return jsonify({"erro": "Candidatura não encontrada."}), 404

    salvar_candidaturas(novas)
    return jsonify({"ok": True})


@app.route("/api/metricas", methods=["GET"])
def metricas():
    candidaturas = carregar_candidaturas()
    cfg = carregar_config()
    prazo_dias = cfg["prazo_dias"]
    hoje = datetime.now().date()

    total = len(candidaturas)
    entrevistas = sum(1 for c in candidaturas if c["status"] == "Entrevista")
    aprovados = sum(1 for c in candidaturas if c["status"] == "Aprovado")
    reprovados = sum(1 for c in candidaturas if c["status"] == "Reprovado")

    # Conta cada candidatura no máximo uma vez se já houve resposta da empresa
    com_resposta = 0
    salarios = []
    por_status = {s: 0 for s in STATUS_VALIDOS}
    por_plataforma = {}
    pendentes = []

    for c in candidaturas:
        st = c["status"]
        por_status[st] = por_status.get(st, 0) + 1

        plat = c["plataforma"] or "Não informada"
        por_plataforma[plat] = por_plataforma.get(plat, 0) + 1

        teve_resposta = st in STATUS_COM_RESPOSTA or any(
            h.get("novo_status") in STATUS_COM_RESPOSTA for h in c.get("historico", [])
        )
        if teve_resposta:
            com_resposta += 1

        sal_raw = c.get("salario", "").replace("R$", "").replace(".", "").replace(",", ".").strip()
        try:
            if sal_raw:
                salarios.append(float(sal_raw))
        except ValueError:
            pass

        if st in ("Candidatado", "Em análise") and c.get("data"):
            try:
                data_cand = datetime.strptime(c["data"], "%Y-%m-%d").date()
                dias = (hoje - data_cand).days
                if dias >= prazo_dias:
                    pendentes.append({**c, "dias_sem_resposta": dias})
            except ValueError:
                pass

    taxa_resposta = round((com_resposta / total) * 100, 1) if total > 0 else 0.0
    taxa_aprovacao = round((aprovados / total) * 100, 1) if total > 0 else 0.0
    salario_medio = round(sum(salarios) / len(salarios), 2) if salarios else 0.0

    return jsonify(
        {
            "total": total,
            "entrevistas": entrevistas,
            "aprovados": aprovados,
            "reprovados": reprovados,
            "com_resposta": com_resposta,
            "taxa_resposta": taxa_resposta,
            "taxa_aprovacao": taxa_aprovacao,
            "salario_medio": salario_medio,
            "por_status": por_status,
            "por_plataforma": por_plataforma,
            "pendentes": pendentes,
            "prazo_dias": prazo_dias,
        }
    )


if __name__ == "__main__":
    garantir_arquivos()
    app.run(debug=True)