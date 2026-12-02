#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Ponto de entrada (CLI) para geração da planilha ROP 21.5.5 de envio ao Ranking Nacional da CBO."""
import argparse
import os
import sys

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
    EntradaInvalidaError,
    nomeArquivoBanco,
    nomeArquivoEnquadramentoCBO,
    nomeArquivoEtapas,
    nomeArquivoPlanilhaRankingCBO,
    nomeArquivoResumoRankingCBO,
    nomeArquivoVoluntarios,
)
from src.motorCalculo.pontuacao import apurarCampeonatoCCO
from src.motorCalculo.rankingCBO import calcularRankingCBO
from src.motorCalculo.regulamentos import RegulamentoNaoMapeadoError, obterRegras
from src.relatorios.geradorExcelRankingCBO import (
    gerarPlanilhaRankingCBO,
    gerarResumoMarkdownRankingCBO,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Gera o reposicionamento etário (ROP 32.4.1) e a planilha ROP 21.5.5 para o Ranking Nacional CBO."
    )
    parser.add_argument(
        "--ano",
        type=int,
        required=True,
        help="Ano da edição do campeonato (ex.: 2026); define o regulamento aplicado",
    )
    parser.add_argument(
        "--competicao",
        choices=["CCO", "CCOS"],
        default="CCO",
        help="Competição/modalidade a exportar (CCO = Floresta/RNO, CCOS = Sprint/RNS)",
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

    try:
        regras = obterRegras(args.ano, args.competicao)
    except RegulamentoNaoMapeadoError as erro:
        print(f"Regulamento não mapeado: {erro}", file=sys.stderr)
        return 1

    pastaAno = os.path.join(RAIZ, "Dados", str(args.ano))
    arqEtapas = os.path.join(pastaAno, "extraidos", nomeArquivoEtapas(args.competicao))
    arqVoluntariosMd = os.path.join(pastaAno, "entradas", nomeArquivoVoluntarios(args.competicao))
    arqEnquadramentoMd = os.path.join(pastaAno, "entradas", nomeArquivoEnquadramentoCBO(args.competicao))

    if not os.path.isfile(arqEtapas):
        print(f"Arquivo extraído não encontrado: {arqEtapas}", file=sys.stderr)
        return 1

    try:
        dadosHelga, _ = carregarDadosDoAno(args.ano, os.path.join(RAIZ, "Dados"), args.competicao)
    except (ValueError, OSError) as erro:
        print(f"Entrada recusada ({arqEtapas}): {erro}", file=sys.stderr)
        return 1

    if os.path.isfile(arqVoluntariosMd):
        with open(arqVoluntariosMd, encoding="utf-8") as fh:
            dadosVoluntarios = lerVoluntariosMarkdown(fh.read())
    else:
        dadosVoluntarios = {"voluntarios": [], "penalidadesArt23": []}

    resultadoApuracao = apurarCampeonatoCCO(dadosHelga, dadosVoluntarios, regras)
    edicao = f"{regras.edicaoRomana} {args.competicao}"

    if args.gerar_enquadramento:
        filiadosPorCbo: dict[int, RegistroFiliadoPlanilha] | None = None
        filiadosPorNome: dict[str, list[RegistroFiliadoPlanilha]] | None = None
        anosOdbc: dict[int, int] | None = None

        if args.planilha_cbo:
            if not os.path.isfile(args.planilha_cbo):
                print(f"Planilha SISCBO não encontrada: {args.planilha_cbo}", file=sys.stderr)
                return 1
            try:
                filiadosPorCbo, filiadosPorNome = lerPlanilhaFiliadosCBO(args.planilha_cbo)
            except (ValueError, OSError) as erro:
                print(f"Falha ao ler planilha SISCBO: {erro}", file=sys.stderr)
                return 1

        if not args.sem_odbc:
            arqMdb = os.path.join(pastaAno, "entradas", nomeArquivoBanco(args.competicao))
            if os.path.isfile(arqMdb):
                try:
                    anosOdbc = extrairAnosNascimentoViaOdbc(arqMdb)
                except OSError as erro:
                    print(f"Aviso: ODBC indisponível ({erro}); seguindo sem leitura do .mdb.", file=sys.stderr)
                except Exception as erro:  # noqa: BLE001
                    print(f"Aviso: falha ao consultar ODBC ({erro}); seguindo sem leitura do .mdb.", file=sys.stderr)

        textoExistente: str | None = None
        if os.path.isfile(arqEnquadramentoMd):
            with open(arqEnquadramentoMd, encoding="utf-8") as fh:
                textoExistente = fh.read()

        conteudoMd = gerarEnquadramentoCBOMarkdown(
            args.ano,
            args.competicao,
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

    federacaoPorClube = {
        int(c["clubeId"]): str(c.get("federacaoSigla") or "")
        for c in dadosHelga.get("clubes", [])
        if "clubeId" in c
    }
    resultadoRanking = calcularRankingCBO(
        args.ano,
        args.competicao,
        resultadoApuracao,
        enquadramento,
        federacaoPorClube=federacaoPorClube,
    )

    if args.oficial:
        errosOficial: list[str] = []
        if not resultadoRanking.validoRop2115:
            errosOficial.append(
                f"Campeonato com {resultadoRanking.percursosSomatorioFinal} percursos no somatório final "
                "(mínimo de 3 exigido pela ROP 21.1.5 e 32.2)."
            )
        if resultadoRanking.pendenciasAbertas:
            errosOficial.append(
                f"Há {len(resultadoRanking.pendenciasAbertas)} pendência(s) aberta(s) em {os.path.basename(arqEnquadramentoMd)}: "
                + ", ".join(f"{p.cbo} ({p.categoriaEstadual}: {p.status})" for p in resultadoRanking.pendenciasAbertas)
            )
        if errosOficial:
            for msg in errosOficial:
                print(f"ERRO (--oficial recusado): {msg}", file=sys.stderr)
            return 1

    pastaResultados = os.path.join(pastaAno, "resultados")
    os.makedirs(pastaResultados, exist_ok=True)
    arqXlsx = os.path.join(pastaResultados, nomeArquivoPlanilhaRankingCBO(args.competicao))
    arqMd = os.path.join(pastaResultados, nomeArquivoResumoRankingCBO(args.competicao))

    caminhoLogoFecori = os.path.join(RAIZ, "Dados", "brasoes", "FECORI.png")
    caminhoLogoCbo = os.path.join(RAIZ, "Dados", "brasoes", "CBO.png")

    nomeCompeticao = f"{regras.edicaoRomana} {regras.nomeCompeticao}"
    gerarPlanilhaRankingCBO(
        edicao,
        resultadoRanking,
        arqXlsx,
        oficial=args.oficial,
        nomeCompeticao=nomeCompeticao,
        caminhoLogoFecori=caminhoLogoFecori if os.path.isfile(caminhoLogoFecori) else None,
        caminhoLogoCbo=caminhoLogoCbo if os.path.isfile(caminhoLogoCbo) else None,
    )
    with open(arqMd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            gerarResumoMarkdownRankingCBO(
                edicao,
                resultadoRanking,
                oficial=args.oficial,
                nomeCompeticao=nomeCompeticao,
            )
        )

    if resultadoRanking.pendenciasAbertas and not args.oficial:
        print(
            f"ATENÇÃO: {len(resultadoRanking.pendenciasAbertas)} pendência(s) aberta(s) impedem o envio --oficial: "
            + ", ".join(f"{p.cbo} ({p.categoriaEstadual}: {p.status})" for p in resultadoRanking.pendenciasAbertas),
            file=sys.stderr,
        )

    print(f"Ranking CBO do {edicao} ({args.ano}) gerado:")
    print(f"  - Modalidade:       {resultadoRanking.modalidade}")
    print(f"  - Percursos finais: {resultadoRanking.percursosSomatorioFinal} (ROP 21.1.5: {'OK' if resultadoRanking.validoRop2115 else 'INVÁLIDO'})")
    print(f"  - Atletas OK:       {resultadoRanking.totalAtletasOK} em {len(resultadoRanking.linhasPorCategoria)} categoria(s)")
    print(f"  - Auditoria:        {len(resultadoRanking.auditoria)} registro(s) ({len(resultadoRanking.pendenciasAbertas)} pendência(s))")
    print(f"  - Planilha (XLSX):  {os.path.relpath(arqXlsx, RAIZ)}")
    print(f"  - Resumo (MD):      {os.path.relpath(arqMd, RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
