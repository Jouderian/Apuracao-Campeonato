#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Ponto de entrada (CLI) para geração da planilha anual padronizada de envio ao Ranking Nacional da CBO."""
import argparse
import os
import sys
from typing import Any

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from src.extracaoAccess.enquadramentoCBO import (
    RegistroFiliadoPlanilha,
    extrairAnosNascimentoViaOdbc,
    gerarEnquadramentoCBOMarkdown,
    lerEnquadramentoCBOMarkdown,
    lerPlanilhaFiliadosCBO,
)
from src.extracaoAccess.leitorVoluntarios import lerVoluntariosMarkdown
from src.extracaoAccess.mesclarComplemento import carregarDadosDoAno
from src.extracaoAccess.validarEntrada import (
    COMPETICOES_VALIDAS,
    EntradaInvalidaError,
    nomeArquivoBanco,
    nomeArquivoEnquadramentoCBO,
    nomeArquivoEtapas,
    nomeArquivoPlanilhaRankingCBO,
    nomeArquivoResumoRankingCBO,
    nomeArquivoVoluntarios,
)
from src.motorCalculo.pontuacao import apurarCampeonatoCCO
from src.motorCalculo.rankingCBO import (
    ResultadoRankingCBO,
    calcularRankingCBO,
    consolidarRankingAnualCBO,
)
from src.motorCalculo.regulamentos import RegulamentoNaoMapeadoError, RegrasRegulamento, obterRegras
from src.relatorios.geradorExcelRankingCBO import (
    gerarPlanilhaRankingCBO,
    gerarResumoMarkdownRankingCBO,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Gera o reposicionamento etário (ROP 32.4.1) e a planilha anual padronizada para o Ranking Nacional CBO."
    )
    parser.add_argument(
        "--ano",
        type=int,
        required=True,
        help="Ano da edição do campeonato (ex.: 2026); define o regulamento aplicado",
    )
    parser.add_argument(
        "--competicao",
        choices=["TODAS", "CCO", "CCOS"],
        default="TODAS",
        help="Competição/modalidade estadual a incluir (padrão: TODAS as disponíveis no ano)",
    )
    parser.add_argument(
        "--oficial",
        action="store_true",
        help="Exige zero pendências abertas e mínimo de 3 percursos no somatório final (ROP 21.1.5)",
    )
    parser.add_argument(
        "--gerar-enquadramento",
        action="store_true",
        help="Gera/atualiza Dados/<ano>/entradas/enquadramentoCBO.md a partir da planilha SISCBO e/ou ODBC local",
    )
    parser.add_argument(
        "--planilha-cbo",
        default=None,
        help="Caminho opcional da planilha oficial de filiados exportada do SISCBO (.xlsx) para derivar faixas em memória",
    )
    parser.add_argument(
        "--sem-odbc",
        action="store_true",
        help="Não consulta o banco Access (.mdb) via ODBC ao usar --gerar-enquadramento",
    )
    args = parser.parse_args()

    pastaAno = os.path.join(RAIZ, "Dados", str(args.ano))
    pastaDados = os.path.join(RAIZ, "Dados")
    arqEnquadramentoMd = os.path.join(pastaAno, "entradas", nomeArquivoEnquadramentoCBO("CCO"))

    if args.competicao == "TODAS":
        competicoesSelecionadas = [
            comp
            for comp in COMPETICOES_VALIDAS
            if os.path.isfile(os.path.join(pastaAno, "extraidos", nomeArquivoEtapas(comp)))
        ]
        if not competicoesSelecionadas:
            print(
                f"Nenhum arquivo extraído encontrado para o ano {args.ano} em {os.path.join(pastaAno, 'extraidos')}",
                file=sys.stderr,
            )
            return 1
    else:
        arqEtapasComp = os.path.join(pastaAno, "extraidos", nomeArquivoEtapas(args.competicao))
        if not os.path.isfile(arqEtapasComp):
            print(f"Arquivo extraído não encontrado: {arqEtapasComp}", file=sys.stderr)
            return 1
        competicoesSelecionadas = [args.competicao]

    dadosPorComp: list[tuple[str, RegrasRegulamento, dict[str, Any], dict[str, Any]]] = []
    for comp in competicoesSelecionadas:
        try:
            regras = obterRegras(args.ano, comp)
        except RegulamentoNaoMapeadoError as erro:
            print(f"Regulamento não mapeado ({comp} {args.ano}): {erro}", file=sys.stderr)
            return 1

        arqEtapas = os.path.join(pastaAno, "extraidos", nomeArquivoEtapas(comp))
        try:
            dadosHelga, _ = carregarDadosDoAno(args.ano, pastaDados, comp)
        except (ValueError, OSError) as erro:
            print(f"Entrada recusada ({arqEtapas}): {erro}", file=sys.stderr)
            return 1

        arqVoluntariosMd = os.path.join(pastaAno, "entradas", nomeArquivoVoluntarios(comp))
        if os.path.isfile(arqVoluntariosMd):
            with open(arqVoluntariosMd, encoding="utf-8") as fh:
                dadosVoluntarios = lerVoluntariosMarkdown(fh.read())
        else:
            dadosVoluntarios = {"voluntarios": [], "penalidadesArt23": []}

        resultadoApuracao = apurarCampeonatoCCO(dadosHelga, dadosVoluntarios, regras)
        dadosPorComp.append((comp, regras, dadosHelga, resultadoApuracao))

    if args.gerar_enquadramento:
        filiadosPorCbo: dict[int, RegistroFiliadoPlanilha] | None = None
        filiadosPorNome: dict[str, list[RegistroFiliadoPlanilha]] | None = None

        if args.planilha_cbo:
            if not os.path.isfile(args.planilha_cbo):
                print(f"Planilha SISCBO não encontrada: {args.planilha_cbo}", file=sys.stderr)
                return 1
            try:
                filiadosPorCbo, filiadosPorNome = lerPlanilhaFiliadosCBO(args.planilha_cbo)
            except (ValueError, OSError) as erro:
                print(f"Falha ao ler planilha SISCBO: {erro}", file=sys.stderr)
                return 1

        for comp, regras, _dadosHelga, resultadoApuracao in dadosPorComp:
            edicao = f"{regras.edicaoRomana} {comp}"
            anosOdbc: dict[int, int] | None = None
            if not args.sem_odbc:
                arqMdb = os.path.join(pastaAno, "entradas", nomeArquivoBanco(comp))
                if os.path.isfile(arqMdb):
                    try:
                        anosOdbc = extrairAnosNascimentoViaOdbc(arqMdb)
                    except OSError as erro:
                        print(f"Aviso ({comp}): ODBC indisponível ({erro}); seguindo sem leitura do .mdb.", file=sys.stderr)
                    except Exception as erro:  # noqa: BLE001
                        print(f"Aviso ({comp}): falha ao consultar ODBC ({erro}); seguindo sem leitura do .mdb.", file=sys.stderr)

            textoExistente: str | None = None
            if os.path.isfile(arqEnquadramentoMd):
                with open(arqEnquadramentoMd, encoding="utf-8") as fh:
                    textoExistente = fh.read()

            conteudoMd = gerarEnquadramentoCBOMarkdown(
                args.ano,
                comp,
                edicao,
                resultadoApuracao,
                filiadosPorCbo=filiadosPorCbo,
                filiadosPorNome=filiadosPorNome,
                anosNascimentoOdbc=anosOdbc,
                textoExistente=textoExistente,
            )
            os.makedirs(os.path.dirname(arqEnquadramentoMd), exist_ok=True)
            with open(arqEnquadramentoMd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(conteudoMd)

        print(f"Enquadramento gerado: {os.path.relpath(arqEnquadramentoMd, RAIZ)}")

    if not os.path.isfile(arqEnquadramentoMd):
        print(
            f"Arquivo de enquadramento ausente: {arqEnquadramentoMd}. "
            "Execute primeiro com --gerar-enquadramento.",
            file=sys.stderr,
        )
        return 1

    try:
        with open(arqEnquadramentoMd, encoding="utf-8") as fh:
            enquadramento = lerEnquadramentoCBOMarkdown(fh.read())
    except (EntradaInvalidaError, OSError) as erro:
        print(f"Enquadramento inválido ({arqEnquadramentoMd}): {erro}", file=sys.stderr)
        return 1

    resultadosEstaduais: list[tuple[ResultadoRankingCBO, str]] = []
    for comp, regras, dadosHelga, resultadoApuracao in dadosPorComp:
        federacaoPorClube = {
            int(c["clubeId"]): str(c.get("federacaoSigla") or "")
            for c in dadosHelga.get("clubes", [])
            if "clubeId" in c
        }
        resultadoRanking = calcularRankingCBO(
            args.ano,
            comp,
            resultadoApuracao,
            enquadramento,
            federacaoPorClube=federacaoPorClube,
        )
        tituloComp = f"{regras.edicaoRomana} {regras.nomeCompeticao}"
        resultadosEstaduais.append((resultadoRanking, tituloComp))

    resultadoAnual = consolidarRankingAnualCBO(
        args.ano,
        resultadosEstaduais,
        enquadramento=enquadramento,
    )

    if args.oficial:
        errosOficial: list[str] = []
        if not resultadoAnual.abas:
            errosOficial.append(f"Nenhuma aba válida com atletas elegíveis encontrada para {args.ano}.")
        for res, _ in resultadosEstaduais:
            if not res.validoRop2115:
                errosOficial.append(
                    f"{res.competicao} com {res.percursosSomatorioFinal} percursos no somatório final "
                    "(mínimo de 3 exigido pela ROP 21.1.5 e 32.2)."
                )
        if resultadoAnual.pendenciasAbertas:
            errosOficial.append(
                f"Há {len(resultadoAnual.pendenciasAbertas)} pendência(s) aberta(s) em {os.path.basename(arqEnquadramentoMd)}: "
                + ", ".join(f"{p.cbo} ({p.categoriaEstadual}: {p.status})" for p in resultadoAnual.pendenciasAbertas)
            )
        if errosOficial:
            for msg in errosOficial:
                print(f"ERRO (--oficial recusado): {msg}", file=sys.stderr)
            return 1

    pastaResultados = os.path.join(pastaAno, "resultados")
    os.makedirs(pastaResultados, exist_ok=True)
    arqXlsx = os.path.join(pastaResultados, nomeArquivoPlanilhaRankingCBO())
    arqMd = os.path.join(pastaResultados, nomeArquivoResumoRankingCBO())

    caminhoLogoFecori = os.path.join(RAIZ, "Dados", "brasoes", "FECORI.png")
    caminhoLogoCbo = os.path.join(RAIZ, "Dados", "brasoes", "CBO.png")

    gerarPlanilhaRankingCBO(
        resultadoAnual,
        arqXlsx,
        oficial=args.oficial,
        caminhoLogoFecori=caminhoLogoFecori if os.path.isfile(caminhoLogoFecori) else None,
        caminhoLogoCbo=caminhoLogoCbo if os.path.isfile(caminhoLogoCbo) else None,
    )
    with open(arqMd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            gerarResumoMarkdownRankingCBO(
                resultadoAnual,
                oficial=args.oficial,
            )
        )

    if resultadoAnual.pendenciasAbertas and not args.oficial:
        print(
            f"ATENÇÃO: {len(resultadoAnual.pendenciasAbertas)} pendência(s) aberta(s) impedem o envio --oficial: "
            + ", ".join(f"{p.cbo} ({p.categoriaEstadual}: {p.status})" for p in resultadoAnual.pendenciasAbertas),
            file=sys.stderr,
        )

    abasTxt = ", ".join(a.nomeAba for a in resultadoAnual.abas) if resultadoAnual.abas else "nenhuma"
    omitidasTxt = ", ".join(resultadoAnual.abasOmitidas) if resultadoAnual.abasOmitidas else "nenhuma"
    print(f"Ranking CBO anual ({args.ano}) gerado:")
    print(f"  - Abas incluídas:   {abasTxt}")
    print(f"  - Abas omitidas:    {omitidasTxt}")
    for aba in resultadoAnual.abas:
        print(f"  - {aba.nomeAba}: {len(aba.linhas)} registro(s) ({len(aba.etapas)} etapa(s))")
    print(f"  - Auditoria:        {len(resultadoAnual.auditoria)} registro(s) ({len(resultadoAnual.pendenciasAbertas)} pendência(s))")
    print(f"  - Planilha (XLSX):  {os.path.relpath(arqXlsx, RAIZ)}")
    print(f"  - Resumo (MD):      {os.path.relpath(arqMd, RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
