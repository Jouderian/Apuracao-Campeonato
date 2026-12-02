#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Ponto de entrada (CLI) para execução da apuração do campeonato."""
import argparse
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from src.extracaoAccess.leitorVoluntarios import lerVoluntariosMarkdown
from src.extracaoAccess.mesclarComplemento import carregarDadosDoAno
from src.extracaoAccess.validarEntrada import (
    nomeArquivoEtapas,
    nomeArquivoPlanilhaApuracao,
    nomeArquivoVoluntarios,
)
from src.motorCalculo.pontuacao import apurarCampeonatoCCO, diagnosticarEtapas
from src.motorCalculo.regulamentos import REGRAS_POR_EDICAO, RegulamentoNaoMapeadoError, obterRegras
from src.relatorios.geradorExcelPdf import (
    gerarPdfResultadoParcialAtletas,
    gerarPlanilhaExcelApuracao,
)
from src.relatorios.geradorPdfClubesFinal import gerarPdfResultadoClubes, localizarBrasoes
from src.relatorios.geradorPdfIndividualFinal import gerarPdfResultadoIndividualFinal
from src.relatorios.geradorMarkdown import (
    gerarRelatorioClubesMarkdown,
    gerarRelatorioIndividualMarkdown,
)


def localizarLogoEdicao(ano: int, competicao: str) -> str | None:
    """Localiza a logo oficial da edição em Dados/<ano>/ ou no repositório Regulamentos-de-Orientacao."""
    candidatos = [
        os.path.join(RAIZ, "Dados", str(ano), f"logo{competicao}.jpeg"),
        os.path.join(RAIZ, "Dados", str(ano), f"logo{competicao}.png"),
        os.path.join(RAIZ, "Dados", str(ano), f"logo{competicao}.jpg"),
        os.path.join(
            os.path.dirname(RAIZ),
            "Regulamentos-de-Orientacao",
            "Documentos",
            str(ano),
            f"logo{competicao}.jpeg",
        ),
        os.path.join(
            os.path.dirname(RAIZ),
            "Regulamentos-de-Orientacao",
            "Documentos",
            str(ano),
            f"logo{competicao}.png",
        ),
    ]
    for c in candidatos:
        if os.path.isfile(c):
            return c
    return None


def localizarLogoFecori() -> str | None:
    """Localiza a logo da FECORI em Dados/brasoes/ (usada nos PDFs finais e na apresentação)."""
    caminho = os.path.join(RAIZ, "Dados", "brasoes", "FECORI.png")
    return caminho if os.path.isfile(caminho) else None


ANO_EDICAO_ZERO = 2006   # 2026 = XX edição (ano - 2006)


def converterParaRomano(numero: int) -> str:
    """Converte um inteiro positivo (1 a 3999) em numeral romano."""
    if not 0 < numero < 4000:
        raise ValueError(f"Número fora do intervalo romano (1 a 3999): {numero}")
    simbolos = (
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
        (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    )
    partes = []
    for valor, simbolo in simbolos:
        quantidade, numero = divmod(numero, valor)
        partes.append(simbolo * quantidade)
    return "".join(partes)


def obterEdicaoRomana(ano: int, competicao: str = "CCO") -> str:
    """Retorna o numeral romano da edição a partir das regras mapeadas, ou fallback linear para CCO."""
    regras = REGRAS_POR_EDICAO.get((ano, competicao.upper()))
    if regras is not None:
        return regras.edicaoRomana
    return converterParaRomano(ano - ANO_EDICAO_ZERO)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Calcula o resultado individual e por clubes do Campeonato Cearense de Orientação (CCO/CCOS)."
    )
    parser.add_argument(
        '--ano',
        type=int,
        required=True,
        help="Ano da edição do campeonato (ex.: 2026); define o regulamento aplicado, sem valor padrão",
    )
    parser.add_argument(
        '--competicao',
        choices=['CCO', 'CCOS'],
        default='CCO',
        help="Competição a apurar (CCO ou CCOS)",
    )
    parser.add_argument(
        '--oficial',
        action='store_true',
        help="Gera os PDFs finais (resultadoIndividual e resultadoClubes) após conclusão da revisão pela FECORI",
    )
    args = parser.parse_args()

    # A apuração segue o regulamento do próprio ano; ano sem regras registradas é recusado (ADR-005).
    try:
        regras = obterRegras(args.ano, args.competicao)
    except RegulamentoNaoMapeadoError as erro:
        print(f"Regulamento não mapeado: {erro}", file=sys.stderr)
        return 1

    pastaAno = os.path.join(RAIZ, 'Dados', str(args.ano))
    arqEtapas = os.path.join(pastaAno, 'extraidos', nomeArquivoEtapas(args.competicao))
    arqVoluntariosMd = os.path.join(pastaAno, 'entradas', nomeArquivoVoluntarios(args.competicao))

    if not os.path.isfile(arqEtapas):
        print(f"Arquivo extraído não encontrado: {arqEtapas}", file=sys.stderr)
        return 1

    try:
        # JSON do banco + complementos (ex.: planilha do site do Helga), cada um validado e com hash conferido
        dadosHelga, arquivosUsados = carregarDadosDoAno(args.ano, os.path.join(RAIZ, 'Dados'), args.competicao)
    except (ValueError, OSError) as erro:
        print(f"Entrada recusada ({arqEtapas}): {erro}", file=sys.stderr)
        return 1

    if os.path.isfile(arqVoluntariosMd):
        with open(arqVoluntariosMd, encoding='utf-8') as fh:
            dadosVoluntarios = lerVoluntariosMarkdown(fh.read())
    else:
        dadosVoluntarios = {"voluntarios": [], "penalidadesArt23": []}

    for aviso in diagnosticarEtapas(dadosHelga):
        print(f"ATENÇÃO: {aviso}.", file=sys.stderr)

    resultado = apurarCampeonatoCCO(dadosHelga, dadosVoluntarios, regras)

    edicaoRomanos = regras.edicaoRomana
    edicao = f"{edicaoRomanos} {args.competicao}"
    pastaResultados = os.path.join(pastaAno, 'resultados')
    os.makedirs(pastaResultados, exist_ok=True)

    caminhoLogo = localizarLogoEdicao(args.ano, args.competicao)
    caminhoLogoFecori = localizarLogoFecori()

    arqClubesMd = os.path.join(pastaResultados, f'resultadoClubes{args.competicao}.md')
    arqIndivMd = os.path.join(pastaResultados, f'resultadoIndividual{args.competicao}.md')
    nomePlanilha = nomeArquivoPlanilhaApuracao(args.competicao)
    arqXlsx = os.path.join(pastaResultados, nomePlanilha)
    arqParcialPdf = os.path.join(pastaResultados, f'resultadoParcial{args.competicao}.pdf')
    arqIndivPdf = os.path.join(pastaResultados, f'resultadoIndividual{args.competicao}.pdf')
    arqClubesPdf = os.path.join(pastaResultados, f'resultadoClubes{args.competicao}.pdf')

    if args.oficial:
        with open(arqClubesMd, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(gerarRelatorioClubesMarkdown(args.ano, edicao, resultado))

    with open(arqIndivMd, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(gerarRelatorioIndividualMarkdown(args.ano, edicao, resultado))

    gerarPlanilhaExcelApuracao(args.ano, edicao, edicaoRomanos, resultado, arqXlsx)
    # O resultado parcial não é oficial e por isso nunca leva a logo da edição.
    gerarPdfResultadoParcialAtletas(
        args.ano,
        edicaoRomanos,
        resultado,
        [arqParcialPdf],
        caminhoLogo=None,
    )
    if args.oficial:
        gerarPdfResultadoIndividualFinal(
            args.ano,
            edicaoRomanos,
            resultado,
            arqIndivPdf,
            caminhoLogo=caminhoLogo,
            caminhoLogoFecori=caminhoLogoFecori,
        )
        gerarPdfResultadoClubes(
            args.ano,
            edicaoRomanos,
            resultado,
            arqClubesPdf,
            nomePlanilha,
            caminhoLogo=caminhoLogo,
            caminhoLogoFecori=caminhoLogoFecori,
            brasoes=localizarBrasoes(
                [c["sigla"] for c in resultado["classificacaoClubes"]], os.path.join(RAIZ, "Dados", "brasoes")
            ),
        )

    empatados = sorted(
        {(f.categoria, f.cbo) for lista in resultado["fichasPorCategoria"].values() for f in lista if f.empateNaoResolvido}
    )
    if empatados:
        print(
            f"ATENÇÃO: empate não resolvido ({regras.artigos.desempateIndividual}; critério de idade não aplicado, ADR-003) em: "
            + ", ".join(f"{cat} CBO {cbo}" for cat, cbo in empatados),
            file=sys.stderr,
        )
    print(f"Apuração do {edicao} ({args.ano}) concluída:")
    print(f"  - Regulamento:      {regras.nomeRegulamento} ({regras.arquivoFonte})")
    print(f"  - Dados extraídos:  {', '.join(arquivosUsados)}")
    print(
        "  - Etapas apuradas:  "
        + ", ".join(f"{e['numeroEtapa']}ª" for e in resultado["etapas"])
        + (" (com descarte)" if resultado["descarteAplicado"] else " (sem descarte)")
    )
    print(f"  - Voluntários lidos ({len(dadosVoluntarios['voluntarios'])}): {os.path.relpath(arqVoluntariosMd, RAIZ)}")
    if caminhoLogo:
        print(f"  - Logo da edição:   {os.path.relpath(caminhoLogo, RAIZ)}")
    print(f"  - Parcial (PDF):    {os.path.relpath(arqParcialPdf, RAIZ)}")
    if args.oficial:
        print(f"  - Individual (PDF): {os.path.relpath(arqIndivPdf, RAIZ)}")
        print(f"  - Clubes (PDF):     {os.path.relpath(arqClubesPdf, RAIZ)}")
    print(f"  - Planilha (XLSX):  {os.path.relpath(arqXlsx, RAIZ)}")
    print(f"  - Individual (MD):  {os.path.relpath(arqIndivMd, RAIZ)}")
    if args.oficial:
        print(f"  - Clubes (MD):      {os.path.relpath(arqClubesMd, RAIZ)}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
