#!/usr/bin/env python3
"""Monta o cenário de uso sobre os perfis criados por seed_perfis.py, para testar o app sem cadastrar nada à mão.

O que faz (pode rodar várias vezes; o que já existe é reaproveitado):
  1. Documentos do motorista vinculado (CNH, vistoria, licenciamento) enviados e aprovados pelo ADMIN
     (precisa de ADMIN_EMAIL e ADMIN_PASSWORD no ambiente; sem eles, só envia).
  2. Viagens da manhã (ida e volta) do motorista vinculado, com as duas escolas. Ficam a iniciar.
  3. Convites para os alunos marcados com naViagem, aceitos pelos responsáveis.
  4. Consentimento de GPS do motorista e dos responsáveis (precisa de GPS_CONSENT_VERSION no backend).
"""
import argparse
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seed_perfis import ARQUIVO_DADOS, URL_PADRAO, Api, ErroSeed  # noqa: E402

HOJE = date.today()

# RENAVAM fictício (11 dígitos) por motorista, só para o licenciamento.
RENAVAM = {"motorista-vinculado": "01234567897", "motorista-sem-vinculo": "09876543216"}


def log(msg):
    print(msg, flush=True)


def aviso(msg):
    print(f"  ! {msg}", flush=True)


def turnos(periodoAluno):
    """Turno do aluno (MANHA_IDA -> MANHA) vira as viagens de ida e de volta desse turno."""
    turno = periodoAluno.split("_")[0]
    return [f"{turno}_IDA", f"{turno}_VOLTA"]


def naViagem(motorista, dependente):
    """Aluno entra nas viagens do motorista só se estiver marcado e a escola dele for vinculada ao motorista."""
    return dependente.get("naViagem", False) and dependente["escolaRef"] in motorista["escolasRefs"]


class Cenario:
    def __init__(self, api, dados):
        self.api = api
        self.dados = dados
        self.senha = dados["senhaPadrao"]
        self.dominio = dados["dominioEmail"]
        self.tokens = {}
        self.perfis = {}

    # ------------------------------------------------------------------ sessões
    def entrar(self, email, senha=None):
        if email not in self.tokens:
            token, perfil = self.api.entrar(email, senha or self.senha)
            if not token:
                raise ErroSeed(f"Não foi possível entrar com {email}. Rode antes o seed_perfis.py.")
            self.tokens[email], self.perfis[email] = token, perfil
        return self.tokens[email], self.perfis[email]

    def emailEscola(self, ref):
        return f"{ref}@{self.dominio}"

    # ------------------------------------------------------------------ 1. documentos
    def documentos(self, motorista, tokenAdmin):
        token, perfil = self.entrar(motorista["email"])
        mid = perfil["id"]
        existentes = self.api.exigir("GET", f"/Motorista/{mid}/Documentos", token=token) or []
        efetivos = {d["tipo"]: d for d in existentes if not d.get("substituidoEm")}
        pedidos = {
            "CNH": {"tipo": "CNH", "numero": motorista["cnh"], "categoria": "D",
                    "dataValidade": str(HOJE + timedelta(days=3 * 365))},
            "VISTORIA": {"tipo": "VISTORIA", "numero": f"VIST-{motorista['veiculo']['placa']}",
                         "dataRealizacao": str(HOJE - timedelta(days=30)),
                         "dataValidade": str(HOJE + timedelta(days=335))},
            "LICENCIAMENTO": {"tipo": "LICENCIAMENTO", "numero": RENAVAM[motorista["ref"]],
                              "dataValidade": str(HOJE + timedelta(days=365))},
        }
        for tipo, corpo in pedidos.items():
            atual = efetivos.get(tipo)
            if atual and atual["status"] in ("APROVADO", "PENDENTE"):
                continue
            self.api.exigir("POST", f"/Motorista/{mid}/Documentos", corpo, token=token)
            log(f"    Documento {tipo} enviado")
        if not tokenAdmin:
            return
        pendentes = self.api.exigir("GET", "/Admin/Documentos/Pendentes", token=tokenAdmin) or []
        for doc in pendentes:
            status, resp = self.api.chamar("PUT", f"/Admin/Documentos/{doc['id']}/Revisar",
                                           {"status": "APROVADO"}, token=tokenAdmin)
            if status in (200, 204):
                log(f"    Documento {doc.get('tipo')} #{doc['id']} aprovado pelo ADMIN")
            elif status != 409:
                aviso(f"ADMIN não aprovou o documento #{doc['id']}: {status} {resp}")

    # ------------------------------------------------------------------ 2. viagens
    def viagens(self, motorista):
        token, perfil = self.entrar(motorista["email"])
        mid = perfil["id"]
        escolasIds = [self.entrar(self.emailEscola(ref))[1]["id"] for ref in motorista["escolasRefs"]]
        periodos = sorted({p for r in self.dados["responsaveis"] for d in r["dependentes"]
                           if naViagem(motorista, d) for p in turnos(d["periodo"])})
        existentes = {v["periodo"]: v for v in (self.api.exigir("GET", f"/Viagem/ListarViagens/{mid}", token=token) or [])
                      if v.get("ativo") is not False}
        resultado = {}
        for periodo in periodos:
            if periodo in existentes:
                resultado[periodo] = existentes[periodo]["id"]
                continue
            escolas = [{"id": escolaId, "nome": None} for escolaId in escolasIds]
            # A volta sai ao meio-dia no cenário; a ida mantém o padrão da manhã (07:00).
            horario = "12:00" if periodo.endswith("_VOLTA") else None
            criada = self.api.exigir("POST", f"/Viagem/CriarViagem/{mid}",
                                     {"periodo": periodo, "escolas": escolas, "horarioPartida": horario}, token=token)
            resultado[periodo] = criada["id"]
            log(f"    Viagem {periodo} criada com {len(escolas)} escola(s), saida {criada.get('horarioPartida')} (id {criada['id']})")
        return resultado

    # ------------------------------------------------------------------ 3. convites
    def convites(self, motorista, viagensIds):
        tokenMot, _ = self.entrar(motorista["email"])
        for responsavel in self.dados["responsaveis"]:
            meus = [d for d in responsavel["dependentes"] if naViagem(motorista, d)]
            if not meus:
                continue
            tokenResp, perfilResp = self.entrar(responsavel["email"])
            perfilCompleto = self.api.exigir("GET", "/Responsavel/Perfil", token=tokenResp)
            idsPorNome = {d["nome"]: d["id"] for d in perfilCompleto.get("dependentes") or []}
            for dep in meus:
                depId = idsPorNome.get(dep["nome"])
                if not depId:
                    aviso(f"Aluno {dep['nome']} não encontrado no perfil de {responsavel['email']}")
                    continue
                for periodo in turnos(dep["periodo"]):
                    self.convite(tokenMot, tokenResp, perfilResp["id"], viagensIds[periodo], depId, dep["nome"], periodo)

    def convite(self, tokenMot, tokenResp, respId, viagemId, depId, nome, periodo):
        solicitacoes = self.api.exigir("GET", f"/Responsavel/ListarSolicitacoes/{respId}", token=tokenResp) or []
        daViagem = [s for s in solicitacoes if s.get("viagemId") == viagemId and s.get("dependenteId") == depId]
        if any(s.get("aceito") and not s.get("dataFim") for s in daViagem):
            return
        aberta = next((s for s in daViagem if not s.get("respondido") and s.get("status") in (None, "PENDENTE")), None)
        if not aberta:
            status, resp = self.api.chamar("POST", f"/Viagem/SolicitarDependente/{viagemId}/{depId}", token=tokenMot)
            if status not in (200, 201):
                aviso(f"Convite de {nome} para {periodo} não enviado: {status} {resp}")
                return
            aberta = resp
            log(f"    Convite enviado: {nome} ({periodo})")
        status, resp = self.api.chamar("POST", f"/Responsavel/ResponderSolicitacao/{aberta['id']}",
                                       {"aceito": True, "compartilhamentoAutorizado": True}, token=tokenResp)
        if status in (200, 201):
            log(f"    Convite aceito: {nome} ({periodo})")
        else:
            aviso(f"Convite de {nome} ({periodo}) não aceito: {status} {resp}")

    # ------------------------------------------------------------------ 4. consentimento GPS
    def consentimentos(self):
        for motorista in self.dados["motoristas"]:
            token, _ = self.entrar(motorista["email"])
            if not self.consentir("/Viagem/Localizacao/Consentimento/Motorista", token, motorista["email"]):
                return False
        for responsavel in self.dados["responsaveis"]:
            token, _ = self.entrar(responsavel["email"])
            perfil = self.api.exigir("GET", "/Responsavel/Perfil", token=token)
            for dep in perfil.get("dependentes") or []:
                self.consentir(f"/Viagem/Localizacao/Consentimento/Dependente/{dep['id']}", token, dep["nome"])
        log("  Consentimentos de GPS registrados")
        return True

    def consentir(self, caminho, token, quem):
        status, resp = self.api.chamar("PUT", caminho, {"aceito": True}, token=token)
        if status == 503:
            aviso("GPS desativado no backend (GPS_CONSENT_VERSION não definida). "
                  "Defina a variável e reinicie o backend para testar o mapa ao vivo.")
            return False
        if status not in (200, 201):
            aviso(f"Consentimento de {quem} não registrado: {status} {resp}")
        return True

def principal():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default=None, help=f"Base da API (padrão: TIO_API_URL ou {URL_PADRAO})")
    parser.add_argument("--dados", default=str(ARQUIVO_DADOS), help="Arquivo JSON com os perfis")
    args = parser.parse_args()

    base = args.url or os.environ.get("TIO_API_URL", URL_PADRAO)
    dados = json.loads(Path(args.dados).read_text(encoding="utf-8"))
    for escola in dados["escolas"]:
        escola["email"] = f"{escola['ref']}@{dados['dominioEmail']}"
    api = Api(base)
    cenario = Cenario(api, dados)

    try:
        api.chamar("POST", "/Autenticacao/Entrar", {"email": "ping@invalido.test", "senha": "x"})
    except OSError as erro:
        print(f"API indisponível em {base}: {erro}. Suba o backend antes.", file=sys.stderr)
        return 1

    log(f"Cenário em {base} (data de hoje: {HOJE})")
    try:
        tokenAdmin = None
        adminEmail, adminSenha = os.environ.get("ADMIN_EMAIL"), os.environ.get("ADMIN_PASSWORD")
        if adminEmail and adminSenha:
            tokenAdmin, _ = api.entrar(adminEmail, adminSenha)
            if not tokenAdmin:
                aviso("ADMIN_EMAIL/ADMIN_PASSWORD não entram; documentos ficarão em análise.")
        else:
            aviso("ADMIN_EMAIL/ADMIN_PASSWORD não definidos; documentos ficarão em análise.")

        for motorista in dados["motoristas"]:
            log(f"Motorista {motorista['nome']}:")
            cenario.documentos(motorista, tokenAdmin)
            viagensIds = cenario.viagens(motorista)
            if viagensIds:
                cenario.convites(motorista, viagensIds)

        log("GPS:")
        cenario.consentimentos()
    except ErroSeed as erro:
        print(f"\nFalha: {erro}", file=sys.stderr)
        print("Corrija a causa e rode de novo: o que já foi criado é reaproveitado.", file=sys.stderr)
        return 2

    log("\nCenário pronto. Contas e senha em scripts/seed-perfis-teste/credenciais.txt.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
