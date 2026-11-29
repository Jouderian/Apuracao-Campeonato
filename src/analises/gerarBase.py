#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Gera a base SQLite de análise de desempenho a partir dos JSON higienizados (ADR-009).

A base é derivada e reconstruível: fica fora do Git e nunca é editada à mão. Lê só os JSON de
Dados/<ano>/extraidos/ (nunca o .mdb), valida cada um, confere o hash no manifesto e grava participações,
percursos, parciais e ocorrências com o ritmo já calculado. Ver a spec analise-desempenho (Camada C).
"""
import argparse
import glob
import json
import os
import sqlite3
import sys
from dataclasses import dataclass, field
from typing import Any

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from src.analises.parciais import calcularRitmosPorTrecho  # noqa: E402
from src.analises.ritmo import calcularRitmos, formatarRitmo  # noqa: E402
from src.extracaoAccess.escopoAnalise import ehCategoriaNaoCompetitiva  # noqa: E402
from src.extracaoAccess.validarEntrada import (  # noqa: E402
    COMPETICOES_VALIDAS,
    EntradaInvalidaError,
    conferirHashNoManifesto,
    extrairCompeticaoDoArquivoExtraido,
    nomeArquivoEtapas,
    nomeArquivoParciais,
    nomeArquivoPercursos,
    normalizarCompeticao,
    validarDadosHelga,
    validarDadosParciais,
    validarDadosPercursos,
)

CAMINHO_PADRAO = os.path.join(RAIZ, "Dados", "analise", "analise.sqlite")

AVISO_INFORMATIVO = (
    "Análise informativa, fora da apuração do campeonato: nada aqui altera pontuação, descarte, desempate ou clubes."
)

ESQUEMA = """
CREATE TABLE metadado (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE fonte (
    ano INTEGER NOT NULL, competicao TEXT NOT NULL, arquivo TEXT NOT NULL, sha256 TEXT NOT NULL,
    PRIMARY KEY (ano, competicao, arquivo)
);
CREATE TABLE etapa (
    ano INTEGER NOT NULL, competicao TEXT NOT NULL, numeroEtapa INTEGER NOT NULL, competitionId INTEGER NOT NULL,
    data TEXT, local TEXT, clubeOrganizadorSigla TEXT,
    PRIMARY KEY (ano, competicao, numeroEtapa)
);
CREATE TABLE percurso (
    ano INTEGER NOT NULL, competicao TEXT NOT NULL, competitionId INTEGER NOT NULL, percursoId INTEGER NOT NULL,
    numero INTEGER NOT NULL, distanciaM INTEGER, subidaM INTEGER,
    PRIMARY KEY (ano, competicao, percursoId)
);
CREATE TABLE participacao (
    ano INTEGER NOT NULL, competicao TEXT NOT NULL, numeroEtapa INTEGER NOT NULL, competitionId INTEGER NOT NULL,
    runnerPk INTEGER NOT NULL, cbo INTEGER NOT NULL, nome TEXT NOT NULL, clubeSigla TEXT NOT NULL,
    categoria TEXT NOT NULL, statusCodigo INTEGER NOT NULL, statusSigla TEXT NOT NULL, tempoSegundos INTEGER,
    percursoId INTEGER, distanciaM INTEGER, ritmoSegundosPorKm INTEGER, ritmoTexto TEXT, motivoSemRitmo TEXT,
    PRIMARY KEY (ano, competicao, competitionId, runnerPk)
);
CREATE TABLE parcial (
    ano INTEGER NOT NULL, competicao TEXT NOT NULL, competitionId INTEGER NOT NULL, runnerPk INTEGER NOT NULL,
    ordem INTEGER NOT NULL, codigoPosto INTEGER NOT NULL, distanciaM INTEGER, tempoParcialSegundos INTEGER NOT NULL,
    ritmoSegundosPorKm INTEGER, ritmoTexto TEXT, postosConferem INTEGER NOT NULL,
    PRIMARY KEY (ano, competicao, competitionId, runnerPk, ordem)
);
CREATE TABLE ocorrenciaParcial (
    ano INTEGER NOT NULL, competicao TEXT NOT NULL, competitionId INTEGER NOT NULL, runnerPk INTEGER NOT NULL,
    motivo TEXT NOT NULL
);
CREATE VIEW vwRitmo AS
    SELECT p.ano, p.competicao, p.numeroEtapa, e.data, e.local, p.categoria, p.nome, p.cbo, p.clubeSigla,
           p.percursoId, p.distanciaM, p.tempoSegundos, p.ritmoSegundosPorKm, p.ritmoTexto
    FROM participacao p JOIN etapa e ON e.ano = p.ano AND e.competicao = p.competicao AND e.numeroEtapa = p.numeroEtapa
    WHERE p.ritmoSegundosPorKm IS NOT NULL;
CREATE VIEW vwRitmoTrecho AS
    SELECT t.ano, t.competicao, p.numeroEtapa, p.categoria, p.nome, p.cbo, t.ordem, t.codigoPosto, t.distanciaM,
           t.tempoParcialSegundos, t.ritmoSegundosPorKm, t.ritmoTexto
    FROM parcial t JOIN participacao p ON p.ano = t.ano AND p.competicao = t.competicao
         AND p.competitionId = t.competitionId AND p.runnerPk = t.runnerPk
    WHERE t.ritmoSegundosPorKm IS NOT NULL;
"""


@dataclass
class DadosAno:
    """Fontes já validadas de um ano/competição. `percursos` e `parciais` ficam vazios quando não existem."""

    ano: int
    etapas: dict[str, Any]
    competicao: str = "CCO"
    percursos: dict[str, Any] = field(default_factory=lambda: {"percursos": [], "participacoes": []})
    parciais: dict[str, Any] = field(default_factory=lambda: {"percursos": [], "participacoes": [], "ocorrencias": []})
    fontes: list[tuple[str, str]] = field(default_factory=list)


def _lerJson(caminho: str) -> dict[str, Any]:
    with open(caminho, encoding="utf-8") as fh:
        dados: dict[str, Any] = json.load(fh)
    return dados


def etapasApenasDoBanco(dados: dict[str, Any], numerosSubstituidos: set[int]) -> dict[str, Any]:
    """Tira as etapas apuradas por planilha do site (e seus registros): o banco as traz sem resultados reais."""
    return {
        **dados,
        "etapas": [e for e in dados["etapas"] if e["numeroEtapa"] not in numerosSubstituidos],
        "registrosEtapas": [r for r in dados["registrosEtapas"] if r["etapa"] not in numerosSubstituidos],
    }


def semCategoriasNaoCompetitivas(dados: dict[str, Any]) -> dict[str, Any]:
    """Tira os registros das categorias não competitivas (acompanhadas e abertas), que a análise ignora."""
    return {
        **dados,
        "registrosEtapas": [r for r in dados["registrosEtapas"] if not ehCategoriaNaoCompetitiva(r["categoria"])],
    }


def carregarAno(ano: int, pastaDados: str, competicao: str = "CCO") -> DadosAno:
    """Lê, valida e confere no manifesto os JSON do ano/competição; levanta `EntradaInvalidaError`/`OSError`."""
    comp = normalizarCompeticao(competicao)
    pasta = os.path.join(pastaDados, str(ano), "extraidos")
    fontes: list[tuple[str, str]] = []

    def ler(nome: str, validar: Any) -> dict[str, Any]:
        dados = _lerJson(os.path.join(pasta, nome))
        validar(dados)
        conferirHashNoManifesto(dados, ano, pastaDados)
        fontes.append((nome, dados["sha256Fonte"]))
        return dados

    etapas = ler(nomeArquivoEtapas(comp), validarDadosHelga)
    substituidas: set[int] = set()
    for caminho in sorted(glob.glob(os.path.join(pasta, f"etapasHelgaWeb{comp}*.json"))):
        if extrairCompeticaoDoArquivoExtraido(os.path.basename(caminho)) != comp:
            continue
        complemento = ler(os.path.basename(caminho), validarDadosHelga)
        substituidas |= {e["numeroEtapa"] for e in complemento["etapas"]}

    resultado = DadosAno(
        ano=ano,
        competicao=comp,
        etapas=semCategoriasNaoCompetitivas(etapasApenasDoBanco(etapas, substituidas)),
    )
    nomePercursos = nomeArquivoPercursos(comp)
    nomeParciais = nomeArquivoParciais(comp)
    if os.path.isfile(os.path.join(pasta, nomePercursos)):
        resultado.percursos = ler(nomePercursos, validarDadosPercursos)
    if os.path.isfile(os.path.join(pasta, nomeParciais)):
        resultado.parciais = ler(nomeParciais, validarDadosParciais)
    resultado.fontes = sorted(set(fontes))
    return resultado


def _textoRitmo(segundos: int | None) -> str | None:
    return formatarRitmo(segundos) if segundos is not None else None


def _gravarAno(conn: sqlite3.Connection, dados: DadosAno) -> None:
    ano = dados.ano
    comp = normalizarCompeticao(dados.competicao)
    conn.executemany(
        "INSERT INTO fonte (ano, competicao, arquivo, sha256) VALUES (?, ?, ?, ?)",
        [(ano, comp, a, h) for a, h in dados.fontes],
    )
    conn.executemany(
        "INSERT INTO etapa (ano, competicao, numeroEtapa, competitionId, data, local, clubeOrganizadorSigla) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(ano, comp, e["numeroEtapa"], e["competitionId"], e.get("data"), e.get("local"), e.get("clubeOrganizadorSigla"))
         for e in sorted(dados.etapas["etapas"], key=lambda e: e["numeroEtapa"])],
    )
    conn.executemany(
        "INSERT INTO percurso (ano, competicao, competitionId, percursoId, numero, distanciaM, subidaM) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(ano, comp, p["competitionId"], p["percursoId"], p["numero"], p["distanciaM"], p["subidaM"])
         for p in sorted(dados.percursos["percursos"], key=lambda p: p["percursoId"])],
    )

    ritmos, semRitmo = calcularRitmos(dados.etapas, dados.percursos)
    ritmoPor = {(r.etapa, r.cbo, r.categoria): r for r in ritmos}
    motivoPor = {(s.etapa, s.cbo, s.categoria): s.motivo for s in semRitmo}
    percursoPor = {
        (p["competitionId"], p["runnerPk"]): p["percursoId"] for p in dados.percursos["participacoes"]
    }
    distanciaPor = {p["percursoId"]: p["distanciaM"] for p in dados.percursos["percursos"]}
    linhas = []
    for r in sorted(dados.etapas["registrosEtapas"], key=lambda r: (r["etapa"], r["competitionId"], r["runnerPk"])):
        chave = (r["etapa"], r["cbo"], r["categoria"])
        ritmo = ritmoPor.get(chave)
        percursoId = percursoPor.get((r["competitionId"], r["runnerPk"]))
        linhas.append((
            ano, comp, r["etapa"], r["competitionId"], r["runnerPk"], r["cbo"], r["nome"], r["clubeSigla"],
            r["categoria"], r["statusCodigo"], r["statusSigla"], r["tempoSegundos"], percursoId,
            distanciaPor.get(percursoId) if percursoId is not None else None,
            ritmo.ritmoSegundosPorKm if ritmo else None, _textoRitmo(ritmo.ritmoSegundosPorKm) if ritmo else None,
            None if ritmo else motivoPor.get(chave),
        ))
    conn.executemany(
        "INSERT INTO participacao (ano, competicao, numeroEtapa, competitionId, runnerPk, cbo, nome, clubeSigla, "
        "categoria, statusCodigo, statusSigla, tempoSegundos, percursoId, distanciaM, ritmoSegundosPorKm, ritmoTexto, "
        "motivoSemRitmo) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        linhas,
    )

    trechos, _ = calcularRitmosPorTrecho(dados.parciais)
    trechoPor = {(t.competitionId, t.runnerPk, t.ordem): t for t in trechos}
    postos = {
        (p["percursoId"], posto["ordem"]): posto["distanciaM"] for p in dados.parciais["percursos"]
        for posto in p["postos"]
    }
    parciais = []
    for p in sorted(dados.parciais["participacoes"], key=lambda p: (p["competitionId"], p["runnerPk"])):
        for passagem in p["passagens"]:
            trecho = trechoPor.get((p["competitionId"], p["runnerPk"], passagem["ordem"]))
            parciais.append((
                ano, comp, p["competitionId"], p["runnerPk"], passagem["ordem"], passagem["codigoPosto"],
                postos.get((p["percursoId"], passagem["ordem"])) if p["postosConferem"] else None,
                passagem["tempoParcialSegundos"], trecho.ritmoSegundosPorKm if trecho else None,
                _textoRitmo(trecho.ritmoSegundosPorKm) if trecho else None, int(p["postosConferem"]),
            ))
    conn.executemany(
        "INSERT INTO parcial (ano, competicao, competitionId, runnerPk, ordem, codigoPosto, distanciaM, "
        "tempoParcialSegundos, ritmoSegundosPorKm, ritmoTexto, postosConferem) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        parciais,
    )
    conn.executemany(
        "INSERT INTO ocorrenciaParcial (ano, competicao, competitionId, runnerPk, motivo) VALUES (?, ?, ?, ?, ?)",
        [(ano, comp, o["competitionId"], o["runnerPk"], o["motivo"]) for o in dados.parciais["ocorrencias"]],
    )


def construirBase(caminhoSaida: str, anos: list[DadosAno]) -> None:
    """Grava a base em `caminhoSaida`, substituindo a anterior. Sem datas de geração: a saída é reproduzível."""
    os.makedirs(os.path.dirname(os.path.abspath(caminhoSaida)), exist_ok=True)
    temporario = f"{caminhoSaida}.tmp"
    if os.path.exists(temporario):
        os.remove(temporario)
    conn = sqlite3.connect(temporario)
    try:
        conn.executescript(ESQUEMA)
        conn.executemany("INSERT INTO metadado (chave, valor) VALUES (?, ?)", [
            ("aviso", AVISO_INFORMATIVO),
            ("anos", ",".join(str(a) for a in sorted({d.ano for d in anos}))),
            ("competicoes", ",".join(sorted({normalizarCompeticao(d.competicao) for d in anos}))),
            ("dicionario", ".agents/wiki/dicionario-dados-analise.md"),
        ])
        for dados in sorted(anos, key=lambda d: (d.ano, d.competicao)):
            _gravarAno(conn, dados)
        conn.commit()
    except BaseException:
        conn.close()
        os.remove(temporario)
        raise
    conn.close()
    os.replace(temporario, caminhoSaida)


def edicoesDisponiveis(pastaDados: str) -> list[tuple[int, str]]:
    """Pares `(ano, competicao)` com `etapasHelga<competicao>.json` em Dados/<ano>/extraidos/."""
    encontradas: list[tuple[int, str]] = []
    for nome in sorted(os.listdir(pastaDados)):
        if not nome.isdigit():
            continue
        pasta = os.path.join(pastaDados, nome, "extraidos")
        if not os.path.isdir(pasta):
            continue
        for comp in COMPETICOES_VALIDAS:
            if os.path.isfile(os.path.join(pasta, nomeArquivoEtapas(comp))):
                encontradas.append((int(nome), comp))
    return encontradas


def anosDisponiveis(pastaDados: str) -> list[int]:
    """Anos com ao menos uma edição extraída em Dados/<ano>/extraidos/."""
    return sorted({ano for ano, _ in edicoesDisponiveis(pastaDados)})


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera a base SQLite de análise de desempenho (ADR-009 e ADR-010).")
    parser.add_argument("--saida", default=CAMINHO_PADRAO, help="Caminho da base SQLite de saída")
    parser.add_argument("--ano", type=int, action="append", default=None, help="Só este ano (pode repetir)")
    parser.add_argument(
        "--competicao", choices=list(COMPETICOES_VALIDAS), default=None, help="Só esta competição (CCO ou CCOS)",
    )
    args = parser.parse_args()

    pastaDados = os.path.join(RAIZ, "Dados")
    pares = edicoesDisponiveis(pastaDados)
    if args.ano:
        anosFiltro = set(args.ano)
        pares = [(a, c) for a, c in pares if a in anosFiltro]
    if args.competicao:
        pares = [(a, c) for a, c in pares if c == args.competicao]
    try:
        carregados = [carregarAno(ano, pastaDados, comp) for ano, comp in pares]
    except (OSError, EntradaInvalidaError) as erro:
        print(f"Entrada recusada: {erro}", file=sys.stderr)
        return 1
    if not carregados:
        print("Nenhum extraído etapasHelga<competicao>.json encontrado em Dados/<ano>/extraidos/.", file=sys.stderr)
        return 1

    construirBase(args.saida, carregados)
    resumo = ", ".join(f"{d.competicao} {d.ano}" for d in carregados)
    print(f"Base gerada: {args.saida} ({resumo})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
