# -*- coding: utf-8 -*-
"""Geração da planilha padronizada de cadastro CBO, detalhe ROP 21.5.5 e resumo Markdown."""
from decimal import Decimal
import os

from openpyxl import Workbook
from openpyxl.drawing.image import Image as ExcelImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from src.motorCalculo.rankingCBO import (
    EtapaRankingCBO,
    LinhaRankingCBO,
    ResultadoRankingCBO,
    chaveOrdenacaoCategoriaCBO,
)
from src.relatorios.geradorExcelPdf import sanitizarCelulaExcel


def _valorExcelPontos(valor: Decimal) -> int | float:
    q = valor.quantize(Decimal("0.01"))
    if q == q.to_integral_value():
        return int(q)
    return float(q)


def _textoPontos(valor: Decimal) -> str:
    q = valor.quantize(Decimal("0.01"))
    if q == q.to_integral_value():
        return str(int(q))
    return f"{q:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _celulaMarkdown(texto: str) -> str:
    return texto.replace("|", "/").replace("\r", " ").replace("\n", " ").strip()


def _formatarResultadoClassPontos(linha: LinhaRankingCBO) -> str:
    return f"{linha.colocacaoEstadualReposicionada}º / {linha.pontosClassEstadual}"


def _rotuloModalidadePlanilha(competicao: str) -> str:
    return "Estadual Sprint" if competicao.strip().upper() == "CCOS" else "Estadual Floresta"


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


def _resolverEtapasDescritivas(resultado: ResultadoRankingCBO) -> tuple[EtapaRankingCBO, ...]:
    """Retorna os metadados das etapas do resultado ou um fallback pelos números das etapas."""
    if resultado.etapas:
        return resultado.etapas
    return tuple(
        EtapaRankingCBO(
            numero=n,
            codigoPlanilha=f"ES {n}ª etapa",
            descricao="",
            data="",
            local="",
            clubeOrganizador="",
        )
        for n in resultado.numerosEtapas
    )


def _possuiEventosMunicipais(resultado: ResultadoRankingCBO) -> bool:
    return any(
        item.emTotal > 0
        for linhas in resultado.linhasPorCategoria.values()
        for item in linhas
    )


def gerarPlanilhaRankingCBO(
    edicao: str,
    resultado: ResultadoRankingCBO,
    caminhoSaidaXlsx: str,
    *,
    oficial: bool = False,
    nomeCompeticao: str | None = None,
    caminhoLogoFecori: str | None = None,
    caminhoLogoCbo: str | None = None,
) -> None:
    """Gera o Excel com abas `descritivoEtapas`, `cadastroRankingCBO` (layout padrão CBO), `detalheROP2155` e `auditoriaPendencias`."""
    wb = Workbook()

    fonteTituloGrande = Font(name="Calibri", size=13, bold=True, color="000000")
    fonteTituloEdicao = Font(name="Calibri", size=11, bold=True, color="1F4E79")
    fonteTitulo = Font(name="Calibri", size=14, bold=True, color="000000")
    fonteSubtitulo = Font(name="Calibri", size=10, italic=True, color="333333")
    fonteCabecalho = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    fonteNormal = Font(name="Calibri", size=10)
    fonteNegrito = Font(name="Calibri", size=10, bold=True)
    fonteDescarte = Font(name="Calibri", size=10, strike=True, color="808080")

    preenchimentoCabecalho = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    preenchimentoZebra = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    preenchimentoAmareloVoluntario = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
    preenchimentoTotal = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")

    bordaFina = Border(
        left=Side(style="thin", color="BFBFBF"),
        right=Side(style="thin", color="BFBFBF"),
        top=Side(style="thin", color="BFBFBF"),
        bottom=Side(style="thin", color="BFBFBF"),
    )

    categoriasOrdenadas = sorted(resultado.linhasPorCategoria.keys(), key=chaveOrdenacaoCategoriaCBO)
    sufixo = "" if (oficial and not resultado.pendenciasAbertas) else " — RASCUNHO (NÃO OFICIAL)"
    tituloEdicao = sanitizarCelulaExcel(nomeCompeticao or edicao)
    etapasDescritivas = _resolverEtapasDescritivas(resultado)

    # 1. Primeira aba: descritivoEtapas (quando e onde ocorreu cada etapa dos resultados)
    wsEtapas = wb.active
    if not isinstance(wsEtapas, Worksheet):
        raise RuntimeError("A planilha nova deveria abrir com uma aba de dados.")
    wsEtapas.title = "descritivoEtapas"
    wsEtapas.views.sheetView[0].showGridLines = False

    wsEtapas["A1"] = sanitizarCelulaExcel(f"Descritivo das Etapas — {tituloEdicao}{sufixo}")
    wsEtapas.merge_cells("A1:F1")
    wsEtapas["A1"].font = fonteTitulo
    wsEtapas["A1"].alignment = Alignment(horizontal="left", vertical="center")
    wsEtapas.row_dimensions[1].height = 26

    textoDescarte = "com 1 descarte" if resultado.descarteAplicado else "sem descarte"
    wsEtapas["A2"] = (
        f"Modalidade: {resultado.modalidade} | Ano: {resultado.ano} | "
        f"Etapas realizadas: {len(etapasDescritivas)} | "
        f"Percursos no somatório final (ROP 21.1.5): {resultado.percursosSomatorioFinal} ({textoDescarte})"
    )
    wsEtapas.merge_cells("A2:F2")
    wsEtapas["A2"].font = fonteSubtitulo
    wsEtapas["A2"].alignment = Alignment(horizontal="left", vertical="center")
    wsEtapas.row_dimensions[2].height = 18

    cabEtapas = ["Etapa", "Coluna nos Resultados", "Data", "Local", "Descrição", "Clube Organizador"]
    wsEtapas.row_dimensions[4].height = 26
    for col, tituloCol in enumerate(cabEtapas, start=1):
        celCab = wsEtapas.cell(row=4, column=col, value=tituloCol)
        celCab.font = fonteCabecalho
        celCab.fill = preenchimentoCabecalho
        celCab.border = bordaFina
        celCab.alignment = Alignment(
            horizontal="left" if col in (4, 5) else "center",
            vertical="center",
            wrap_text=True,
        )

    linhaEtapa = 5
    for etapaDesc in etapasDescritivas:
        dataTxt = _formatarDataBR(etapaDesc.data)
        valoresEtapa: list[str] = [
            f"{etapaDesc.numero}ª etapa",
            sanitizarCelulaExcel(etapaDesc.codigoPlanilha),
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
                horizontal="left" if col in (4, 5) else "center",
                vertical="center",
            )
        linhaEtapa += 1

    linhaNota = linhaEtapa + 1
    wsEtapas.cell(
        row=linhaNota,
        column=1,
        value="Referência: as colunas ES na aba detalheROP2155 correspondem às etapas descritas acima; o resultado consolidado consta na aba cadastroRankingCBO.",
    )
    wsEtapas.merge_cells(start_row=linhaNota, start_column=1, end_row=linhaNota, end_column=6)
    wsEtapas.cell(row=linhaNota, column=1).font = fonteSubtitulo

    notaEm = (
        "Eventos Municipais (EM 1ª a 4ª etapa): pontuação computada conforme ROP 21.4.1 (5 pontos por etapa, teto de 20 pontos)."
        if _possuiEventosMunicipais(resultado)
        else "Eventos Municipais (EM 1ª a 4ª etapa): não houve eventos municipais válidos computados nesta edição."
    )
    wsEtapas.cell(row=linhaNota + 1, column=1, value=notaEm)
    wsEtapas.merge_cells(start_row=linhaNota + 1, start_column=1, end_row=linhaNota + 1, end_column=6)
    wsEtapas.cell(row=linhaNota + 1, column=1).font = fonteSubtitulo

    largurasEtapas = {1: 12, 2: 22, 3: 14, 4: 34, 5: 48, 6: 20}
    for col, largura in largurasEtapas.items():
        wsEtapas.column_dimensions[get_column_letter(col)].width = largura

    # 2. Aba principal: cadastroRankingCBO (layout padronizado de cadastro da CBO)
    wsCadastro = wb.create_sheet(title="cadastroRankingCBO")
    wsCadastro.views.sheetView[0].showGridLines = False

    tituloModalidade = f"Planilha para Cadastro de Resultado Ranking\n{_rotuloModalidadePlanilha(resultado.competicao)}"

    wsCadastro["B1"] = tituloModalidade
    wsCadastro.merge_cells("B1:G1")
    wsCadastro["B1"].font = fonteTituloGrande
    wsCadastro["B1"].alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    wsCadastro.row_dimensions[1].height = 36

    wsCadastro["B2"] = tituloEdicao
    wsCadastro.merge_cells("B2:G2")
    wsCadastro["B2"].font = fonteTituloEdicao
    wsCadastro["B2"].alignment = Alignment(horizontal="center", vertical="center")
    wsCadastro.row_dimensions[2].height = 28

    cmParaPx = 360000 / 9525
    if caminhoLogoFecori and os.path.isfile(caminhoLogoFecori):
        imgFecori = ExcelImage(caminhoLogoFecori)
        imgFecori.width = round(5.35 * cmParaPx)
        imgFecori.height = round(1.2 * cmParaPx)
        wsCadastro.add_image(imgFecori, "A1")

    if caminhoLogoCbo and os.path.isfile(caminhoLogoCbo):
        imgCbo = ExcelImage(caminhoLogoCbo)
        imgCbo.width = 68
        imgCbo.height = 68
        wsCadastro.add_image(imgCbo, "H1")

    cabCadastro = [
        "Categoria\nRegional",
        "Categoria\nNacional",
        "CBO",
        "Atleta",
        "Clube",
        "Federação",
        "Class.",
        "Pontos\nRanking",
    ]
    wsCadastro.row_dimensions[3].height = 30
    for col, tituloCol in enumerate(cabCadastro, start=1):
        celCab = wsCadastro.cell(row=3, column=col, value=tituloCol)
        celCab.font = fonteCabecalho
        celCab.fill = preenchimentoCabecalho
        celCab.border = bordaFina
        celCab.alignment = Alignment(
            horizontal="left" if col in (1, 4, 5) else "center",
            vertical="center",
            wrap_text=True,
        )

    linhaCad = 4
    for catCBO in categoriasOrdenadas:
        for item in resultado.linhasPorCategoria[catCBO]:
            valoresCad: list[int | str] = [
                sanitizarCelulaExcel(item.categoriaEstadual),
                sanitizarCelulaExcel(item.categoriaCBO),
                int(item.cbo),
                sanitizarCelulaExcel(item.atleta),
                sanitizarCelulaExcel(item.clube),
                sanitizarCelulaExcel(item.federacao),
                int(item.posicaoRankingEstadual),
                int(item.pontosEnviadosCBO),
            ]
            for col, valCad in enumerate(valoresCad, start=1):
                cel = wsCadastro.cell(row=linhaCad, column=col, value=valCad)
                cel.font = fonteNegrito if col == 8 else fonteNormal
                cel.border = bordaFina
                if linhaCad % 2 == 1:
                    cel.fill = preenchimentoZebra
                if col in (1, 4, 5):
                    cel.alignment = Alignment(horizontal="left", vertical="center")
                elif col == 3:
                    cel.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    cel.alignment = Alignment(horizontal="center", vertical="center")
            linhaCad += 1

    largurasCadastro = {1: 28, 2: 12, 3: 10, 4: 40, 5: 18, 6: 12, 7: 9, 8: 13}
    for col, largura in largurasCadastro.items():
        wsCadastro.column_dimensions[get_column_letter(col)].width = largura

    # 3. Aba detalhada: detalheROP2155 (memória de cálculo completa por etapa, ROP 21.5.5)
    ws = wb.create_sheet(title="detalheROP2155")
    ws.views.sheetView[0].showGridLines = False
    ws["A1"] = f"Ranking Nacional CBO — {edicao} ({resultado.ano}) — {resultado.modalidade}{sufixo}"
    ws["A1"].font = fonteTitulo
    ws["A2"] = (
        f"Percursos no somatório final: {resultado.percursosSomatorioFinal} | "
        f"Atletas incluídos: {resultado.totalAtletasOK} | "
        f"Pendências abertas: {len(resultado.pendenciasAbertas)} | "
        "Fundo amarelo: média de voluntário/árbitro (Art. 33) | Riscado: etapa descartada"
    )
    ws["A2"].font = fonteSubtitulo

    numeros = resultado.numerosEtapas
    cabecalho = [
        "Categoria",
        "CBO",
        "Atleta",
        "Clube",
        *[f"ES {n}ª etapa" for n in numeros],
        "ES TOTAL",
        "Resultado Class./Pontos",
        "EM 1ª etapa",
        "EM 2ª etapa",
        "EM 3ª etapa",
        "EM 4ª etapa",
        "EM TOTAL",
        "Pontos Enviados a CBO",
        "Posição Ranking Estadual",
    ]
    totalCols = len(cabecalho)
    idxEsTotal = 5 + len(numeros)
    idxResultClass = idxEsTotal + 1
    idxEmTotal = idxResultClass + 5
    idxPtsEnviados = idxEmTotal + 1
    idxPosRanking = idxPtsEnviados + 1

    for col, tituloCol in enumerate(cabecalho, start=1):
        celCab = ws.cell(row=4, column=col, value=tituloCol)
        celCab.font = fonteCabecalho
        celCab.fill = preenchimentoCabecalho
        celCab.border = bordaFina
        celCab.alignment = Alignment(
            horizontal="left" if col in (3, 4) else "center",
            vertical="center",
            wrap_text=True,
        )

    linhaAtual = 5
    idxLinha = 0
    for catCBO in categoriasOrdenadas:
        for item in resultado.linhasPorCategoria[catCBO]:
            valoresEtapas: list[int | float | str] = []
            for et in numeros:
                if et not in item.etapasParticipadas:
                    valoresEtapas.append(0)
                else:
                    valoresEtapas.append(_valorExcelPontos(item.pontosEtapas[et]))

            linhaValores: list[int | float | str] = [
                sanitizarCelulaExcel(item.categoriaCBO),
                int(item.cbo),
                sanitizarCelulaExcel(item.atleta),
                sanitizarCelulaExcel(item.clube),
                *valoresEtapas,
                _valorExcelPontos(item.esTotal),
                sanitizarCelulaExcel(_formatarResultadoClassPontos(item)),
                *item.emEtapas,
                int(item.emTotal),
                int(item.pontosEnviadosCBO),
                f"{item.posicaoRankingEstadual}º",
            ]
            for col, val in enumerate(linhaValores, start=1):
                cel = ws.cell(row=linhaAtual, column=col, value=val)
                cel.font = fonteNormal
                cel.border = bordaFina
                if idxLinha % 2 == 1:
                    cel.fill = preenchimentoZebra
                if col in (3, 4):
                    cel.alignment = Alignment(horizontal="left", vertical="center")
                elif col == 2:
                    cel.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    cel.alignment = Alignment(horizontal="center", vertical="center")

                if 5 <= col < idxEsTotal:
                    et = numeros[col - 5]
                    if et in item.etapasVoluntario:
                        cel.fill = preenchimentoAmareloVoluntario
                    if et in item.etapasDescartadas:
                        cel.font = fonteDescarte
                elif col in (idxPtsEnviados, idxPosRanking):
                    cel.font = fonteNegrito
                    cel.fill = preenchimentoTotal
            linhaAtual += 1
            idxLinha += 1

    larguras = {1: 12, 2: 9, 3: 34, 4: 18}
    for col in range(1, totalCols + 1):
        if col in larguras:
            ws.column_dimensions[get_column_letter(col)].width = larguras[col]
        elif col == idxResultClass:
            ws.column_dimensions[get_column_letter(col)].width = 18
        elif col in (idxPtsEnviados, idxPosRanking):
            ws.column_dimensions[get_column_letter(col)].width = 16
        else:
            ws.column_dimensions[get_column_letter(col)].width = 12

    # 4. Aba auxiliar: auditoriaPendencias
    wsAud = wb.create_sheet(title="auditoriaPendencias")
    wsAud.views.sheetView[0].showGridLines = False
    wsAud["A1"] = f"Auditoria e Pendências — {edicao} ({resultado.ano})"
    wsAud["A1"].font = fonteTitulo
    cabAud = ["CBO", "Atleta", "Clube", "Categoria Estadual", "Categoria CBO", "Status", "Observação"]
    for col, tituloCol in enumerate(cabAud, start=1):
        celCab = wsAud.cell(row=3, column=col, value=tituloCol)
        celCab.font = fonteCabecalho
        celCab.fill = preenchimentoCabecalho
        celCab.border = bordaFina
        celCab.alignment = Alignment(horizontal="left" if col in (2, 3, 4, 7) else "center", vertical="center")

    for idxAud, aud in enumerate(resultado.auditoria, start=4):
        valsAud: list[int | str] = [
            int(aud.cbo),
            sanitizarCelulaExcel(aud.atleta),
            sanitizarCelulaExcel(aud.clube),
            sanitizarCelulaExcel(aud.categoriaEstadual),
            sanitizarCelulaExcel(aud.categoriaCBO),
            sanitizarCelulaExcel(aud.status),
            sanitizarCelulaExcel(aud.observacao),
        ]
        for col, val in enumerate(valsAud, start=1):
            cel = wsAud.cell(row=idxAud, column=col, value=val)
            cel.font = fonteNormal
            cel.border = bordaFina
            cel.alignment = Alignment(horizontal="left" if col in (2, 3, 4, 7) else "center", vertical="center")

    largurasAud = {1: 10, 2: 34, 3: 18, 4: 18, 5: 14, 6: 22, 7: 60}
    for col, largura in largurasAud.items():
        wsAud.column_dimensions[get_column_letter(col)].width = largura

    pasta = os.path.dirname(os.path.abspath(caminhoSaidaXlsx))
    if pasta:
        os.makedirs(pasta, exist_ok=True)
    wb.save(caminhoSaidaXlsx)


def gerarResumoMarkdownRankingCBO(
    edicao: str,
    resultado: ResultadoRankingCBO,
    *,
    oficial: bool = False,
    nomeCompeticao: str | None = None,
) -> str:
    """Gera o resumo Markdown com a tabela padronizada de cadastro CBO, detalhe ROP 21.5.5 e auditoria."""
    selo = "OFICIAL" if oficial else "RASCUNHO (NÃO OFICIAL)"
    tituloEdicao = nomeCompeticao or edicao
    categoriasOrdenadas = sorted(resultado.linhasPorCategoria.keys(), key=chaveOrdenacaoCategoriaCBO)
    linhas: list[str] = [
        f"# Planilha para Cadastro de Resultado Ranking ({_rotuloModalidadePlanilha(resultado.competicao)}) — {tituloEdicao} [{selo}]",
        "",
        f"- **Modalidade:** {resultado.modalidade}",
        f"- **Percursos no somatório final (ROP 21.1.5):** {resultado.percursosSomatorioFinal} "
        + ("(válido)" if resultado.validoRop2115 else "(INVÁLIDO — mínimo de 3 percursos não atingido)"),
        f"- **Categorias CBO contempladas:** {len(resultado.linhasPorCategoria)}",
        f"- **Atletas incluídos (status OK):** {resultado.totalAtletasOK}",
        f"- **Pendências abertas (bloqueiam `--oficial`):** {len(resultado.pendenciasAbertas)}",
        "",
        "## Descritivo das Etapas",
        "",
        "| Etapa | Coluna nos Resultados | Data | Local | Descrição | Clube Organizador |",
        "| :---: | :---: | :---: | :--- | :--- | :---: |",
    ]
    for etapaDesc in _resolverEtapasDescritivas(resultado):
        locTxt = _celulaMarkdown(etapaDesc.local) if etapaDesc.local.strip() else "-"
        descTxt = _celulaMarkdown(etapaDesc.descricao) if etapaDesc.descricao.strip() else "-"
        orgTxt = _celulaMarkdown(etapaDesc.clubeOrganizador) if etapaDesc.clubeOrganizador.strip() else "-"
        linhas.append(
            f"| {etapaDesc.numero}ª etapa | {_celulaMarkdown(etapaDesc.codigoPlanilha)} | {_celulaMarkdown(_formatarDataBR(etapaDesc.data))} "
            f"| {locTxt} | {descTxt} | {orgTxt} |"
        )
    linhas.extend([
        "",
        "## Cadastro de Resultado Ranking",
        "",
        "| Categoria Regional | Categoria Nacional | CBO | Atleta | Clube | Federação | Class. | Pontos Ranking |",
        "| :--- | :---: | :---: | :--- | :--- | :---: | :---: | :---: |",
    ])

    for catCBO in categoriasOrdenadas:
        for item in resultado.linhasPorCategoria[catCBO]:
            linhas.append(
                f"| {_celulaMarkdown(item.categoriaEstadual)} | {_celulaMarkdown(item.categoriaCBO)} "
                f"| {item.cbo} | {_celulaMarkdown(item.atleta)} | {_celulaMarkdown(item.clube)} "
                f"| {_celulaMarkdown(item.federacao)} | {item.posicaoRankingEstadual} | {item.pontosEnviadosCBO} |"
            )

    linhas.extend(["", "## Detalhamento por Etapa (ROP 21.5.5)", ""])

    numeros = resultado.numerosEtapas
    cabEtapas = " | ".join(f"ES {n}ª" for n in numeros)
    alinEtapas = " | ".join("---:" for _ in numeros)

    for catCBO in categoriasOrdenadas:
        linhas.append(f"### Categoria {catCBO}")
        linhas.append("")
        linhas.append(
            f"| Pos. CBO | CBO | Atleta | Clube | {cabEtapas} | ES TOTAL | Resultado Class./Pontos | "
            "EM 1ª | EM 2ª | EM 3ª | EM 4ª | EM TOTAL | Pontos CBO |"
        )
        linhas.append(
            f"| :---: | :---: | :--- | :---: | {alinEtapas} | ---: | :---: | "
            "---: | ---: | ---: | ---: | ---: | ---: |"
        )
        for item in resultado.linhasPorCategoria[catCBO]:
            colsEtapas = []
            for et in numeros:
                if et not in item.etapasParticipadas:
                    colsEtapas.append("0")
                else:
                    txt = _textoPontos(item.pontosEtapas[et])
                    if et in item.etapasDescartadas:
                        txt = f"~~{txt}~~"
                    colsEtapas.append(txt)
            etapasStr = " | ".join(colsEtapas)
            linhas.append(
                f"| {item.posicaoRankingEstadual}º | {item.cbo} | {_celulaMarkdown(item.atleta)} "
                f"| {_celulaMarkdown(item.clube)} | {etapasStr} | {_textoPontos(item.esTotal)} "
                f"| {_formatarResultadoClassPontos(item)} | {item.emEtapas[0]} | {item.emEtapas[1]} "
                f"| {item.emEtapas[2]} | {item.emEtapas[3]} | {item.emTotal} | {item.pontosEnviadosCBO} |"
            )
        linhas.append("")

    linhas.append("## Auditoria e Pendências")
    linhas.append("")
    if not resultado.auditoria:
        linhas.append("Nenhuma pendência ou exclusão registrada.")
    else:
        linhas.append("| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |")
        linhas.append("| :---: | :--- | :---: | :--- | :---: | :---: | :--- |")
        for aud in resultado.auditoria:
            linhas.append(
                f"| {aud.cbo} | {_celulaMarkdown(aud.atleta)} | {_celulaMarkdown(aud.clube)} "
                f"| {_celulaMarkdown(aud.categoriaEstadual)} | {_celulaMarkdown(aud.categoriaCBO)} "
                f"| {_celulaMarkdown(aud.status)} | {_celulaMarkdown(aud.observacao)} |"
            )
    linhas.append("")
    return "\n".join(linhas)
