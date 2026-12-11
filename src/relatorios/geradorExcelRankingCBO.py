# -*- coding: utf-8 -*-
"""Geração da planilha anual padronizada de cadastro CBO e resumo Markdown detalhado (ROP 21.5.5)."""
from decimal import Decimal
import os

from openpyxl import Workbook
from openpyxl.drawing.image import Image as ExcelImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from src.motorCalculo.rankingCBO import (
    LinhaRankingCBO,
    ResultadoAnualRankingCBO,
    chaveOrdenacaoCategoriaCBO,
)
from src.relatorios.geradorExcelPdf import sanitizarCelulaExcel


def _textoPontos(valor: Decimal) -> str:
    q = valor.quantize(Decimal("0.01"))
    if q == q.to_integral_value():
        return str(int(q))
    return f"{q:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _celulaMarkdown(texto: str) -> str:
    return " ".join(texto.replace("|", "/").splitlines()).strip()


def _formatarResultadoClassPontos(linha: LinhaRankingCBO) -> str:
    return f"{linha.colocacaoEstadualReposicionada}º / {linha.pontosClassEstadual}"


def _formatarDataBR(data: str) -> str:
    """Converte data ISO (`YYYY-MM-DD`) para `DD/MM/AAAA`, retornando `-` quando vazia."""
    limpa = data.strip()
    if not limpa:
        return "-"
    partes = limpa.split("-")
    if (
        len(partes) == 3
        and len(partes[0]) == 4
        and len(partes[1]) == 2
        and len(partes[2]) == 2
        and all(p.isdigit() for p in partes)
        and 1 <= int(partes[1]) <= 12
        and 1 <= int(partes[2]) <= 31
    ):
        return f"{partes[2]}/{partes[1]}/{partes[0]}"
    return limpa


def gerarPlanilhaRankingCBO(
    resultadoAnual: ResultadoAnualRankingCBO,
    caminhoSaidaXlsx: str,
    *,
    oficial: bool = False,
    caminhoLogoFecori: str | None = None,
    caminhoLogoCbo: str | None = None,
) -> None:
    """Gera o Excel anual com a aba `descritivoEtapas` e as abas de resultado presentes no ano."""
    wb = Workbook()

    fonteTituloGrande = Font(name="Calibri", size=13, bold=True, color="000000")
    fonteTituloEdicao = Font(name="Calibri", size=11, bold=True, color="1F4E79")
    fonteTitulo = Font(name="Calibri", size=14, bold=True, color="000000")
    fonteSubtitulo = Font(name="Calibri", size=10, italic=True, color="333333")
    fonteCabecalho = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    fonteNormal = Font(name="Calibri", size=10)
    fonteNegrito = Font(name="Calibri", size=10, bold=True)

    preenchimentoCabecalho = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    preenchimentoZebra = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

    bordaFina = Border(
        left=Side(style="thin", color="BFBFBF"),
        right=Side(style="thin", color="BFBFBF"),
        top=Side(style="thin", color="BFBFBF"),
        bottom=Side(style="thin", color="BFBFBF"),
    )

    sufixo = "" if (oficial and not resultadoAnual.pendenciasAbertas) else " — RASCUNHO (NÃO OFICIAL)"

    # 1. Primeira aba: descritivoEtapas (relação das etapas que compõem as abas presentes)
    wsEtapas = wb.active
    if not isinstance(wsEtapas, Worksheet):
        raise RuntimeError("A planilha nova deveria abrir com uma aba de dados.")
    wsEtapas.title = "descritivoEtapas"
    wsEtapas.views.sheetView[0].showGridLines = False

    wsEtapas["A1"] = sanitizarCelulaExcel(f"Descritivo das Etapas — Ranking CBO {resultadoAnual.ano}{sufixo}")
    wsEtapas.merge_cells("A1:F1")
    wsEtapas["A1"].font = fonteTitulo
    wsEtapas["A1"].alignment = Alignment(horizontal="left", vertical="center")
    wsEtapas.row_dimensions[1].height = 26

    abasIncluidasTxt = ", ".join(a.nomeAba for a in resultadoAnual.abas) if resultadoAnual.abas else "nenhuma"
    partesResumo: list[str] = []
    for aba in resultadoAnual.abas:
        if aba.resultadoEstadual is not None:
            textoDescarte = "com 1 descarte" if aba.descarteAplicado else "sem descarte"
            partesResumo.append(
                f"{aba.rotuloModalidade}: {len(aba.etapas)} etapa(s), "
                f"{aba.percursosSomatorioFinal} percursos no somatório final ({textoDescarte})"
            )
        else:
            partesResumo.append(f"{aba.rotuloModalidade}: {len(aba.etapas)} etapa(s)")

    subtituloEtapas = f"Ano: {resultadoAnual.ano} | Abas incluídas: {abasIncluidasTxt}"
    if partesResumo:
        subtituloEtapas += " | " + " ; ".join(partesResumo)

    wsEtapas["A2"] = sanitizarCelulaExcel(subtituloEtapas)
    wsEtapas.merge_cells("A2:F2")
    wsEtapas["A2"].font = fonteSubtitulo
    wsEtapas["A2"].alignment = Alignment(horizontal="left", vertical="center")
    wsEtapas.row_dimensions[2].height = 18

    cabEtapas = ["Aba / Competição", "Etapa", "Data", "Local", "Descrição", "Clube Organizador"]
    wsEtapas.row_dimensions[4].height = 26
    for col, tituloCol in enumerate(cabEtapas, start=1):
        celCab = wsEtapas.cell(row=4, column=col, value=tituloCol)
        celCab.font = fonteCabecalho
        celCab.fill = preenchimentoCabecalho
        celCab.border = bordaFina
        celCab.alignment = Alignment(
            horizontal="left" if col in (1, 4, 5) else "center",
            vertical="center",
            wrap_text=True,
        )

    linhaEtapa = 5
    for aba in resultadoAnual.abas:
        rotuloAba = f"{aba.rotuloModalidade} ({aba.nomeAba})"
        for etapaDesc in aba.etapas:
            dataTxt = _formatarDataBR(etapaDesc.data)
            valoresEtapa: list[str] = [
                sanitizarCelulaExcel(rotuloAba),
                f"{etapaDesc.numero}ª etapa",
                "-" if dataTxt == "-" else sanitizarCelulaExcel(dataTxt),
                sanitizarCelulaExcel(etapaDesc.local) if etapaDesc.local.strip() else "-",
                sanitizarCelulaExcel(etapaDesc.descricao) if etapaDesc.descricao.strip() else "-",
                sanitizarCelulaExcel(etapaDesc.clubeOrganizador) if etapaDesc.clubeOrganizador.strip() else "-",
            ]
            for col, valEtapa in enumerate(valoresEtapa, start=1):
                cel = wsEtapas.cell(row=linhaEtapa, column=col, value=valEtapa)
                cel.font = fonteNormal
                cel.border = bordaFina
                if (linhaEtapa - 5) % 2 == 1:
                    cel.fill = preenchimentoZebra
                cel.alignment = Alignment(
                    horizontal="left" if col in (1, 4, 5) else "center",
                    vertical="center",
                )
            linhaEtapa += 1

    linhaNota = linhaEtapa + 1
    wsEtapas.cell(
        row=linhaNota,
        column=1,
        value=f"Referência: as etapas listadas acima compõem as abas de resultado incluídas nesta planilha ({abasIncluidasTxt}).",
    )
    wsEtapas.merge_cells(start_row=linhaNota, start_column=1, end_row=linhaNota, end_column=6)
    wsEtapas.cell(row=linhaNota, column=1).font = fonteSubtitulo

    if resultadoAnual.abasOmitidas:
        omitidasTxt = ", ".join(resultadoAnual.abasOmitidas)
        wsEtapas.cell(
            row=linhaNota + 1,
            column=1,
            value=f"Competições sem etapas válidas nesta edição (abas omitidas): {omitidasTxt}.",
        )
        wsEtapas.merge_cells(start_row=linhaNota + 1, start_column=1, end_row=linhaNota + 1, end_column=6)
        wsEtapas.cell(row=linhaNota + 1, column=1).font = fonteSubtitulo

    largurasEtapas = {1: 36, 2: 12, 3: 14, 4: 34, 5: 48, 6: 20}
    for col, largura in largurasEtapas.items():
        wsEtapas.column_dimensions[get_column_letter(col)].width = largura

    # 2. Abas de resultado presentes no ano (7 colunas na ordem solicitada)
    cmParaPx = 360000 / 9525
    cabResultado = [
        "Class.",
        "CBO",
        "Atleta",
        "Clube",
        "Categoria\nRegional",
        "Categoria\nNacional",
        "Pontos\nRanking",
    ]
    largurasResultado = {1: 10, 2: 10, 3: 40, 4: 18, 5: 22, 6: 13, 7: 14}

    for aba in resultadoAnual.abas:
        wsAba = wb.create_sheet(title=aba.nomeAba)
        wsAba.views.sheetView[0].showGridLines = False

        wsAba["B1"] = f"Planilha para Cadastro de Resultado Ranking\n{aba.rotuloModalidade}"
        wsAba.merge_cells("B1:F1")
        wsAba["B1"].font = fonteTituloGrande
        wsAba["B1"].alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        wsAba.row_dimensions[1].height = 36

        wsAba["B2"] = sanitizarCelulaExcel(aba.tituloCompeticao)
        wsAba.merge_cells("B2:F2")
        wsAba["B2"].font = fonteTituloEdicao
        wsAba["B2"].alignment = Alignment(horizontal="center", vertical="center")
        wsAba.row_dimensions[2].height = 28

        if caminhoLogoFecori and os.path.isfile(caminhoLogoFecori):
            imgFecori = ExcelImage(caminhoLogoFecori)
            imgFecori.width = round(5.35 * cmParaPx)
            imgFecori.height = round(1.2 * cmParaPx)
            wsAba.add_image(imgFecori, "A1")

        if caminhoLogoCbo and os.path.isfile(caminhoLogoCbo):
            imgCbo = ExcelImage(caminhoLogoCbo)
            imgCbo.width = 68
            imgCbo.height = 68
            wsAba.add_image(imgCbo, "G1")

        wsAba.row_dimensions[3].height = 30
        for col, tituloCol in enumerate(cabResultado, start=1):
            celCab = wsAba.cell(row=3, column=col, value=tituloCol)
            celCab.font = fonteCabecalho
            celCab.fill = preenchimentoCabecalho
            celCab.border = bordaFina
            celCab.alignment = Alignment(
                horizontal="left" if col in (3, 4, 5) else "center",
                vertical="center",
                wrap_text=True,
            )

        linhaAtual = 4
        for item in aba.linhas:
            valoresLinha: list[int | str] = [
                int(item.classificacao),
                int(item.cbo),
                sanitizarCelulaExcel(item.atleta),
                sanitizarCelulaExcel(item.clube),
                sanitizarCelulaExcel(item.categoriaRegional),
                sanitizarCelulaExcel(item.categoriaNacional),
                int(item.pontosRanking),
            ]
            for col, val in enumerate(valoresLinha, start=1):
                cel = wsAba.cell(row=linhaAtual, column=col, value=val)
                cel.font = fonteNegrito if col == 7 else fonteNormal
                cel.border = bordaFina
                if linhaAtual % 2 == 1:
                    cel.fill = preenchimentoZebra
                if col in (3, 4, 5):
                    cel.alignment = Alignment(horizontal="left", vertical="center")
                elif col == 2:
                    cel.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    cel.alignment = Alignment(horizontal="center", vertical="center")
            linhaAtual += 1

        for col, largura in largurasResultado.items():
            wsAba.column_dimensions[get_column_letter(col)].width = largura

    pasta = os.path.dirname(os.path.abspath(caminhoSaidaXlsx))
    if pasta:
        os.makedirs(pasta, exist_ok=True)
    wb.save(caminhoSaidaXlsx)


def gerarResumoMarkdownRankingCBO(
    resultadoAnual: ResultadoAnualRankingCBO,
    *,
    oficial: bool = False,
) -> str:
    """Gera o resumo Markdown anual com descritivo, tabelas de 7 colunas, detalhe ROP 21.5.5 e auditoria."""
    selo = "OFICIAL" if (oficial and not resultadoAnual.pendenciasAbertas) else "RASCUNHO (NÃO OFICIAL)"
    abasIncluidas = ", ".join(f"`{a.nomeAba}`" for a in resultadoAnual.abas) if resultadoAnual.abas else "nenhuma"
    abasOmitidas = ", ".join(f"`{a}`" for a in resultadoAnual.abasOmitidas) if resultadoAnual.abasOmitidas else "nenhuma"

    linhas: list[str] = [
        f"# Ranking Nacional CBO — {resultadoAnual.ano} [{selo}]",
        "",
        f"- **Abas incluídas na planilha:** {abasIncluidas}",
        f"- **Abas omitidas (sem eventos válidos no ano):** {abasOmitidas}",
        f"- **Pendências abertas (bloqueiam `--oficial`):** {len(resultadoAnual.pendenciasAbertas)}",
        "",
        "## Descritivo das Etapas",
        "",
        "| Aba / Competição | Etapa | Data | Local | Descrição | Clube Organizador |",
        "| :--- | :---: | :---: | :--- | :--- | :---: |",
    ]
    for aba in resultadoAnual.abas:
        rotuloAba = _celulaMarkdown(f"{aba.rotuloModalidade} ({aba.nomeAba})")
        for etapaDesc in aba.etapas:
            locTxt = _celulaMarkdown(etapaDesc.local) if etapaDesc.local.strip() else "-"
            descTxt = _celulaMarkdown(etapaDesc.descricao) if etapaDesc.descricao.strip() else "-"
            orgTxt = _celulaMarkdown(etapaDesc.clubeOrganizador) if etapaDesc.clubeOrganizador.strip() else "-"
            linhas.append(
                f"| {rotuloAba} | {etapaDesc.numero}ª etapa | {_celulaMarkdown(_formatarDataBR(etapaDesc.data))} "
                f"| {locTxt} | {descTxt} | {orgTxt} |"
            )

    for aba in resultadoAnual.abas:
        linhas.extend([
            "",
            f"## {aba.rotuloModalidade} (`{aba.nomeAba}`) — {_celulaMarkdown(aba.tituloCompeticao)}",
            "",
            "| Class. | CBO | Atleta | Clube | Categoria Regional | Categoria Nacional | Pontos Ranking |",
            "| :---: | :---: | :--- | :---: | :--- | :---: | :---: |",
        ])
        for item in aba.linhas:
            linhas.append(
                f"| {item.classificacao} | {item.cbo} | {_celulaMarkdown(item.atleta)} "
                f"| {_celulaMarkdown(item.clube)} | {_celulaMarkdown(item.categoriaRegional)} "
                f"| {_celulaMarkdown(item.categoriaNacional)} | {item.pontosRanking} |"
            )

        resEst = aba.resultadoEstadual
        if resEst is not None:
            linhas.extend([
                "",
                f"### Detalhamento por Etapa (ROP 21.5.5) — {aba.rotuloModalidade}",
                "",
            ])
            numeros = resEst.numerosEtapas
            cabEtapas = " | ".join(f"ES {n}ª" for n in numeros)
            alinEtapas = " | ".join("---:" for _ in numeros)
            categoriasOrdenadas = sorted(resEst.linhasPorCategoria.keys(), key=chaveOrdenacaoCategoriaCBO)
            for catCBO in categoriasOrdenadas:
                linhas.append(f"#### Categoria {catCBO}")
                linhas.append("")
                linhas.append(
                    f"| Pos. CBO | CBO | Atleta | Clube | {cabEtapas} | ES TOTAL | Resultado Class./Pontos | "
                    "EM 1ª | EM 2ª | EM 3ª | EM 4ª | EM TOTAL | Pontos CBO |"
                )
                linhas.append(
                    f"| :---: | :---: | :--- | :---: | {alinEtapas} | ---: | :---: | "
                    "---: | ---: | ---: | ---: | ---: | ---: |"
                )
                for linhaDet in resEst.linhasPorCategoria[catCBO]:
                    colsEtapas: list[str] = []
                    for et in numeros:
                        if et not in linhaDet.etapasParticipadas:
                            colsEtapas.append("0")
                        else:
                            txt = _textoPontos(linhaDet.pontosEtapas[et])
                            if et in linhaDet.etapasDescartadas:
                                txt = f"~~{txt}~~"
                            colsEtapas.append(txt)
                    etapasStr = " | ".join(colsEtapas)
                    linhas.append(
                        f"| {linhaDet.posicaoRankingEstadual}º | {linhaDet.cbo} | {_celulaMarkdown(linhaDet.atleta)} "
                        f"| {_celulaMarkdown(linhaDet.clube)} | {etapasStr} | {_textoPontos(linhaDet.esTotal)} "
                        f"| {_formatarResultadoClassPontos(linhaDet)} | {linhaDet.emEtapas[0]} | {linhaDet.emEtapas[1]} "
                        f"| {linhaDet.emEtapas[2]} | {linhaDet.emEtapas[3]} | {linhaDet.emTotal} | {linhaDet.pontosEnviadosCBO} |"
                    )
                linhas.append("")

    linhas.extend(["", "## Auditoria e Pendências", ""])
    if not resultadoAnual.auditoria:
        linhas.append("Nenhuma pendência ou exclusão registrada.")
    else:
        linhas.append("| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |")
        linhas.append("| :---: | :--- | :---: | :--- | :---: | :---: | :--- |")
        for aud in resultadoAnual.auditoria:
            linhas.append(
                f"| {aud.cbo} | {_celulaMarkdown(aud.atleta)} | {_celulaMarkdown(aud.clube)} "
                f"| {_celulaMarkdown(aud.categoriaEstadual)} | {_celulaMarkdown(aud.categoriaCBO)} "
                f"| {_celulaMarkdown(aud.status)} | {_celulaMarkdown(aud.observacao)} |"
            )
    linhas.append("")
    return "\n".join(linhas)
