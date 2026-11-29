#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Gera a apresentação anual do CCO em PDF (spec apresentacao-anual).

    python src/gerarApresentacao.py --ano 2026

Lê os mesmos JSON da apuração (banco mais complementos, com validação e hash conferido), os percursos, as parciais
e o voluntariosCCO.md do ano, mais os dois anos anteriores para o comparativo, e grava
`Dados/<ano>/apresentacao.pdf`.
"""
import argparse
import json
import os
import sys
from collections.abc import Callable
from typing import Any

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from src.analises.estatisticasEdicao import EstatisticasEdicao, calcularEstatisticas
from src.apurarCampeonato import localizarLogoEdicao, localizarLogoFecori, obterEdicaoRomana
from src.extracaoAccess.leitorVoluntarios import lerVoluntariosMarkdown
from src.extracaoAccess.mesclarComplemento import carregarDadosDoAno
from src.extracaoAccess.validarEntrada import (
    conferirHashNoManifesto,
    extrairCompeticaoDoArquivoExtraido,
    nomeArquivoEtapas,
    nomeArquivoParciais,
    nomeArquivoPercursos,
    nomeArquivoVoluntarios,
    validarDadosParciais,
    validarDadosPercursos,
)
from src.relatorios.geradorApresentacao import BlocoCompeticao, gerarApresentacaoAnual

PASTA_DADOS = os.path.join(RAIZ, "Dados")
ANOS_NO_COMPARATIVO = 3
COMPETICAO = "CCO"


def _lerOpcional(caminho: str, validar: Callable[[Any], None], ano: int) -> dict[str, Any] | None:
    """Lê um JSON complementar do ano, validado e com hash conferido; None se o arquivo não existir."""
    if not os.path.isfile(caminho):
        return None
    with open(caminho, encoding="utf-8") as fh:
        dados: dict[str, Any] = json.load(fh)
    validar(dados)
    conferirHashNoManifesto(dados, ano, PASTA_DADOS)
    return dados


def carregarEdicao(ano: int, competicao: str = COMPETICAO) -> tuple[EstatisticasEdicao, list[str]]:
    """Estatísticas de um ano/competição e os arquivos usados; levanta ValueError/OSError se recusar."""
    dadosHelga, usados = carregarDadosDoAno(ano, PASTA_DADOS, competicao)
    pastaAno = os.path.join(PASTA_DADOS, str(ano))
    caminhoVoluntarios = os.path.join(pastaAno, "entradas", nomeArquivoVoluntarios(competicao))
    voluntarios = None
    if os.path.isfile(caminhoVoluntarios):
        with open(caminhoVoluntarios, encoding="utf-8") as fh:
            voluntarios = lerVoluntariosMarkdown(fh.read())
        usados.append(os.path.basename(caminhoVoluntarios))
    extraidos = os.path.join(pastaAno, "extraidos")
    nomePerc = nomeArquivoPercursos(competicao)
    nomeParc = nomeArquivoParciais(competicao)
    percursos = _lerOpcional(os.path.join(extraidos, nomePerc), validarDadosPercursos, ano)
    parciais = _lerOpcional(os.path.join(extraidos, nomeParc), validarDadosParciais, ano)
    usados += [nome for nome, d in ((nomePerc, percursos), (nomeParc, parciais)) if d]
    return calcularEstatisticas(ano, dadosHelga, voluntarios, percursos, parciais), usados


def _carregarHistoricoCompeticao(anoAlvo: int, competicao: str) -> tuple[list[EstatisticasEdicao], list[str]] | None:
    if not os.path.isfile(os.path.join(PASTA_DADOS, str(anoAlvo), "extraidos", nomeArquivoEtapas(competicao))):
        return None
    edicoes: list[EstatisticasEdicao] = []
    notas: list[str] = []
    for ano in range(anoAlvo - ANOS_NO_COMPARATIVO + 1, anoAlvo + 1):
        if not os.path.isfile(os.path.join(PASTA_DADOS, str(ano), "extraidos", nomeArquivoEtapas(competicao))):
            continue
        try:
            estatisticas, usados = carregarEdicao(ano, competicao)
        except (ValueError, OSError) as erro:
            if ano == anoAlvo:
                raise
            print(f"ATENÇÃO: {competicao} {ano} fica fora do comparativo (entrada recusada: {erro}).", file=sys.stderr)
            continue
        edicoes.append(estatisticas)
        if any(
            nome.startswith("etapasHelgaWeb") and extrairCompeticaoDoArquivoExtraido(nome) == competicao
            for nome in usados
        ):
            notas.append(f"Em {ano}, parte das etapas vem da planilha do site do Helga (fonte complementar, ADR-006).")
        print(f"  - {competicao} {ano}: {', '.join(usados)}")
    return edicoes, notas


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera a apresentação anual única (CCO e CCOS).")
    parser.add_argument("--ano", type=int, required=True, help="Ano da edição (ex.: 2026)")
    args = parser.parse_args()

    try:
        historicoCco = _carregarHistoricoCompeticao(args.ano, "CCO")
    except (ValueError, OSError) as erro:
        print(f"Entrada de CCO {args.ano} recusada: {erro}", file=sys.stderr)
        return 1
    if historicoCco is None:
        print(f"Dados extraídos de {args.ano} não encontrados em Dados/{args.ano}/extraidos/.", file=sys.stderr)
        return 1
    edicoes, notas = historicoCco

    blocosExtras: list[BlocoCompeticao] = []
    try:
        historicoCcos = _carregarHistoricoCompeticao(args.ano, "CCOS")
    except (ValueError, OSError) as erro:
        print(f"Entrada de CCOS {args.ano} recusada: {erro}", file=sys.stderr)
        return 1
    if historicoCcos is not None:
        edicoesCcos, notasCcos = historicoCcos
        blocosExtras.append(BlocoCompeticao(
            competicao="CCOS",
            edicaoRomanos=obterEdicaoRomana(args.ano, "CCOS"),
            edicoes=edicoesCcos,
            caminhoLogo=localizarLogoEdicao(args.ano, "CCOS"),
            notasComparativo=notasCcos,
        ))

    edicao = obterEdicaoRomana(args.ano, "CCO")
    saida = os.path.join(PASTA_DADOS, str(args.ano), "apresentacao.pdf")
    try:
        slides = gerarApresentacaoAnual(
            edicoes, edicao, saida,
            caminhoLogo=localizarLogoEdicao(args.ano, COMPETICAO),
            caminhoLogoFecori=localizarLogoFecori(),
            notasComparativo=notas,
            blocosExtras=blocosExtras,
        )
    except ValueError as erro:
        print(f"Apresentação não gerada: {erro}", file=sys.stderr)
        return 1
    anos = ", ".join(str(e.ano) for e in edicoes)
    extrasDesc = f"; extras: {', '.join(b.competicao for b in blocosExtras)}" if blocosExtras else ""
    print(f"Apresentação {args.ano}: {os.path.relpath(saida, RAIZ)} "
          f"({slides} slides; comparativo CCO: {anos}{extrasDesc})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
