# -*- coding: utf-8 -*-
"""PDF da apresentação anual (spec apresentacao-anual): slides 16:9 com as estatísticas de participação.

Desenha com o PyMuPDF, como os demais PDFs do projeto. Os números chegam prontos de
`src/analises/estatisticasEdicao.py`; aqui só se formata e se desenha.
"""
import math
import os
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from src.analises.estatisticasEdicao import (
    ORDEM_NIVEIS,
    SEM_CLUBE,
    EstatisticasEdicao,
    GrupoSexo,
    atletasNasDuasCompeticoes,
    clubesComparados,
    compararCompeticoes,
    compararEdicoes,
    variacaoPercentual,
)
from src.relatorios.geradorExcelPdf import _inserirTextoAlinhado, _obterMapaFontesPdf, carregarBytesLogoSemFundo

Cor = tuple[float, float, float]
Fonte = tuple[str, str | None, Any]


def _cor(hexa: str) -> Cor:
    return (int(hexa[0:2], 16) / 255, int(hexa[2:4], 16) / 255, int(hexa[4:6], 16) / 255)


# O desenho usa uma grade de 960 x 540; o PDF sai em 1920 x 1080 (16:9 em Full HD), ampliado sem perda (vetorial).
LARGURA, ALTURA = 960.0, 540.0
LARGURA_SAIDA, ALTURA_SAIDA = 1920.0, 1080.0
X0, X1 = 64.0, 896.0
Y_EYEBROW, Y_TITULO, Y_RODAPE = 84.0, 124.0, 512.0

ESCURO, CLARO, AREIA = _cor("22303C"), _cor("FAF7F0"), _cor("F0E6D6")
MARROM, AZUL, OURO = _cor("9B5B47"), _cor("0077B3"), _cor("E3A238")
CINZA, CREME, LINHA = _cor("55606B"), _cor("EFE4D4"), _cor("D9CDBB")
CORES_CLUBES = (AZUL, MARROM, OURO, _cor("3C8D5A"), _cor("7A5C99"), _cor("2F6F8F"))
COR_SEM_CLUBE, COR_OUTROS = _cor("8C96A0"), _cor("C9B79F")
MAX_FATIAS_CLUBES = len(CORES_CLUBES)
MAX_LINHAS_CLUBES = 12

MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


# ---------------------------------------------------------------------------------------------------------------
# Formatação
# ---------------------------------------------------------------------------------------------------------------
def formatarInteiro(valor: int | Decimal) -> str:
    """Inteiro com separador de milhar em pt-BR (1.234)."""
    return f"{int(valor):,}".replace(",", ".")


def formatarDecimal(valor: Decimal) -> str:
    """Uma casa decimal com vírgula; sem a casa quando o valor é inteiro (124 e 138,8)."""
    if valor == valor.to_integral_value():
        return formatarInteiro(valor)
    return f"{valor:.1f}".replace(".", ",")


def formatarKm(metros: int) -> str:
    """Metros em km com uma casa decimal e vírgula (294,4)."""
    km = (Decimal(metros) / 1000).quantize(Decimal("0.1"), ROUND_HALF_UP)
    return f"{km:.1f}".replace(".", ",")


def formatarDataCurta(data: str) -> str:
    """`2026-05-31` vira `31/mai`; outro formato volta como veio."""
    partes = data.split("-")
    if len(partes) == 3 and all(p.isdigit() for p in partes) and 1 <= int(partes[1]) <= 12:
        return f"{partes[2]}/{MESES[int(partes[1]) - 1]}"
    return data


def percentual(parte: int, total: int) -> int:
    """Percentual inteiro com a metade para cima (0 quando o total é zero)."""
    if total == 0:
        return 0
    return int((Decimal(parte) * 100 / Decimal(total)).quantize(Decimal("1"), ROUND_HALF_UP))


def juntarLista(itens: Sequence[str]) -> str:
    """`a`, `a e b`, `a, b e c`."""
    if len(itens) <= 1:
        return "".join(itens)
    return ", ".join(itens[:-1]) + " e " + itens[-1]


def plural(quantidade: int, singular: str, plural_: str) -> str:
    return singular if quantidade == 1 else plural_


# ---------------------------------------------------------------------------------------------------------------
# Desenho
# ---------------------------------------------------------------------------------------------------------------
@dataclass
class _Deck:
    doc: Any
    regular: Fonte
    negrito: Fonte
    rodape: str
    paginas: int = 0
    logos: dict[str, Any] = field(default_factory=dict)

    def novoSlide(self, fundo: Cor) -> Any:
        import pymupdf as fitz

        page = self.doc.new_page(width=LARGURA, height=ALTURA)
        page.draw_rect(fitz.Rect(0, 0, LARGURA, ALTURA), color=None, fill=fundo)
        self.paginas += 1
        return page

    def texto(
        self, page: Any, x0: float, x1: float, y: float, texto: str, tam: float,
        cor: Cor = ESCURO, alinhamento: str = "left", negrito: bool = False, minimo: float = 8.0,
    ) -> float:
        """Uma linha de texto; reduz o corpo até caber em `x1 - x0` e, no limite, corta com reticências."""
        fonte = self.negrito if negrito else self.regular
        tam = self.corpoQueCabe(texto, fonte, tam, x1 - x0, minimo)
        while fonte[2].text_length(texto, fontsize=tam) > x1 - x0 and len(texto) > 4:
            texto = texto[:-4].rstrip() + "..."
        return _inserirTextoAlinhado(page, x0, x1, y, texto, fonte, tam, alinhamento, cor)

    @staticmethod
    def corpoQueCabe(texto: str, fonte: Fonte, tam: float, largura: float, minimo: float) -> float:
        while tam > minimo and fonte[2].text_length(texto, fontsize=tam) > largura:
            tam -= 0.5
        return tam

    def quebrar(self, texto: str, tam: float, largura: float, negrito: bool = False) -> list[str]:
        """Quebra o texto em linhas que cabem na largura, só nos espaços."""
        fonte = self.negrito if negrito else self.regular
        linhas: list[str] = []
        atual = ""
        for palavra in texto.split():
            tentativa = f"{atual} {palavra}".strip()
            if atual and fonte[2].text_length(tentativa, fontsize=tam) > largura:
                linhas.append(atual)
                atual = palavra
            else:
                atual = tentativa
        if atual:
            linhas.append(atual)
        return linhas

    def paragrafo(
        self, page: Any, x0: float, y: float, largura: float, texto: str, tam: float,
        cor: Cor = ESCURO, negrito: bool = False, entrelinha: float = 1.3,
    ) -> float:
        """Parágrafo com quebra automática a partir da linha de base `y`; devolve a base da próxima linha."""
        for linha in self.quebrar(texto, tam, largura, negrito):
            self.texto(page, x0, x0 + largura, y, linha, tam, cor, negrito=negrito)
            y += tam * entrelinha
        return y

    def cabecalho(self, page: Any, eyebrow: str, titulo: str) -> None:
        self.texto(page, X0, X1, Y_EYEBROW, eyebrow.upper(), 13, MARROM, negrito=True)
        self.texto(page, X0, X1, Y_TITULO, titulo, 32, ESCURO, negrito=True, minimo=20)

    def rodapeNumerado(self, page: Any) -> None:
        self.texto(page, X0, X1 - 60, Y_RODAPE, self.rodape, 10, CINZA)
        self.texto(page, X1 - 60, X1, Y_RODAPE, str(self.paginas), 10, CINZA, "right")


def _retangulo(page: Any, x0: float, y0: float, x1: float, y1: float, cor: Cor, raio: float = 0.0) -> None:
    import pymupdf as fitz

    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return
    if raio:
        page.draw_rect(fitz.Rect(x0, y0, x1, y1), color=None, fill=cor, radius=raio)
    else:
        page.draw_rect(fitz.Rect(x0, y0, x1, y1), color=None, fill=cor)


def _linha(page: Any, x0: float, y0: float, x1: float, y1: float, cor: Cor, largura: float = 1.0,
           tracejada: bool = False) -> None:
    import pymupdf as fitz

    page.draw_line(fitz.Point(x0, y0), fitz.Point(x1, y1), color=cor, width=largura,
                   dashes="[6 4] 0" if tracejada else None)


def _corDoTextoSobre(fundo: Cor) -> Cor:
    luminancia = 0.299 * fundo[0] + 0.587 * fundo[1] + 0.114 * fundo[2]
    return ESCURO if luminancia > 0.6 else CLARO


def _tabela(
    deck: _Deck, page: Any, y: float, larguras: Sequence[float], linhas: Sequence[Sequence[str]],
    alinhamentos: Sequence[str], tam: float = 14, altura: float = 32, destacarUltima: bool = False,
) -> float:
    """Tabela com cabeçalho na primeira linha; devolve o y do fim."""
    x = X0
    posicoes = []
    for largura in larguras:
        posicoes.append((x, x + largura))
        x += largura
    for indice, linha in enumerate(linhas):
        cabecalho = indice == 0
        ultima = destacarUltima and indice == len(linhas) - 1
        if cabecalho or ultima:
            _retangulo(page, X0, y, x, y + altura, AREIA)
        for (c0, c1), valor, alinhamento in zip(posicoes, linha, alinhamentos, strict=True):
            deck.texto(page, c0 + 8, c1 - 8, y + altura * 0.64, valor, tam, ESCURO, alinhamento,
                       negrito=cabecalho or ultima)
        y += altura
        _linha(page, X0, y, x, y, LINHA, 0.8)
    return y


def _legenda(deck: _Deck, page: Any, x: float, y: float, itens: Sequence[tuple[Cor, str, bool]]) -> float:
    """Itens de legenda (cor, texto, tracejado); devolve o y depois do último."""
    for cor, texto, tracejado in itens:
        if tracejado:
            _linha(page, x, y - 5, x + 16, y - 5, cor, 2.0, tracejada=True)
        else:
            _retangulo(page, x, y - 12, x + 14, y + 2, cor, 0.15)
        deck.texto(page, x + 24, X1, y, texto, 14)
        y += 24
    return y


@dataclass(frozen=True)
class _Grupo:
    rotulo: str
    valores: tuple[int, ...]


def _colunasAgrupadas(
    deck: _Deck, page: Any, grupos: Sequence[_Grupo], cores: Sequence[Cor], x0: float, x1: float,
    base: float, alturaMax: float, valoresDentro: bool, maximo: int | None = None, sufixo: str = "",
) -> tuple[float, int]:
    """Colunas lado a lado por grupo; devolve (altura em pt por unidade, máximo usado na escala)."""
    maior = maximo or max((v for g in grupos for v in g.valores), default=1) or 1
    escala = alturaMax / maior
    larguraGrupo = (x1 - x0) / max(len(grupos), 1)
    series = len(cores)
    larguraBarra = min(46.0, larguraGrupo * 0.7 / series)
    vao = 6.0
    for indice, grupo in enumerate(grupos):
        centro = x0 + larguraGrupo * (indice + 0.5)
        inicio = centro - (series * larguraBarra + (series - 1) * vao) / 2
        for serie, (valor, cor) in enumerate(zip(grupo.valores, cores, strict=True)):
            bx = inicio + serie * (larguraBarra + vao)
            altura = valor * escala
            _retangulo(page, bx, base - altura, bx + larguraBarra, base, cor)
            if valoresDentro and altura >= 22:
                deck.texto(page, bx, bx + larguraBarra, base - 8, formatarInteiro(valor) + sufixo, 13,
                           _corDoTextoSobre(cor), "center", negrito=True)
            else:
                deck.texto(page, bx - 6, bx + larguraBarra + 6, base - altura - 6, formatarInteiro(valor) + sufixo,
                           13, ESCURO, "center", negrito=True)
        deck.texto(page, centro - larguraGrupo / 2, centro + larguraGrupo / 2, base + 20, grupo.rotulo, 14,
                   ESCURO, "center")
    _linha(page, x0, base, x1, base, ESCURO, 1.5)
    return escala, maior


def _pizza(page: Any, cx: float, cy: float, raio: float, fatias: Sequence[tuple[int, Cor]]) -> list[float]:
    """Desenha a pizza a partir do topo, em sentido horário; devolve o ângulo central de cada fatia (radianos)."""
    import pymupdf as fitz

    total = sum(v for v, _ in fatias) or 1
    angulo = -math.pi / 2
    centros = []
    for valor, cor in fatias:
        varredura = 2 * math.pi * valor / total
        passos = max(2, int(math.degrees(varredura) / 2))
        pontos = [fitz.Point(cx, cy)]
        for passo in range(passos + 1):
            a = angulo + varredura * passo / passos
            pontos.append(fitz.Point(cx + raio * math.cos(a), cy + raio * math.sin(a)))
        if valor:
            page.draw_polyline(pontos, color=CLARO, fill=cor, width=1.5, closePath=True)
        centros.append(angulo + varredura / 2)
        angulo += varredura
    return centros


# ---------------------------------------------------------------------------------------------------------------
# Slides
# ---------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class BlocoCompeticao:
    """Bloco de uma competição (CCO ou CCOS) para compor a apresentação anual única."""

    competicao: str
    edicaoRomanos: str
    edicoes: Sequence[EstatisticasEdicao]
    caminhoLogo: str | None = None
    notasComparativo: Sequence[str] = ()


@dataclass(frozen=True)
class _Termos:
    competicao: str
    nome: str
    sing: str
    plur: str
    ord: str
    artigoSing: str
    artigoPlur: str
    rotular: bool = False   # no roteiro comparativo, todo slide por competição leva o nome dela, também o CCO


def _prefixo(t: _Termos) -> str:
    """`CCOS: ` nos títulos dos slides por competição; vazio no CCO do roteiro de uma competição só."""
    return f"{t.competicao}: " if t.rotular or t.competicao != "CCO" else ""


_TERMOS_POR_COMPETICAO: dict[str, _Termos] = {
    "CCO": _Termos("CCO", "Campeonato Cearense de Orientação", "etapa", "etapas", "ª", "na", "nas"),
    "CCOS": _Termos("CCOS", "Campeonato Cearense de Orientação Sprint", "percurso", "percursos", "º", "no", "nos"),
}


def _termos(competicao: str) -> _Termos:
    return _TERMOS_POR_COMPETICAO.get(competicao.upper(), _TERMOS_POR_COMPETICAO["CCO"])


def _capa(deck: _Deck, ano: int, edicao: str, extras: Sequence[BlocoCompeticao] = ()) -> None:
    import pymupdf as fitz

    # Fundo escuro, como o encerramento; as logos ficam em cartões claros para manter o contraste.
    page = deck.novoSlide(ESCURO)
    _retangulo(page, X0, 140, X0 + 250, 204, CLARO, 0.15)
    if deck.logos.get("fecori"):
        page.insert_image(fitz.Rect(X0 + 16, 150, X0 + 234, 194), filename=deck.logos["fecori"], keep_proportion=True)
    else:
        deck.texto(page, X0 + 16, X0 + 234, 184, "FECORI", 30, ESCURO, "center", negrito=True)
    deck.texto(page, X0, 540, 290, f"Estatísticas {ano}", 60, CLARO, negrito=True)
    subtitulos = [f"{edicao} Campeonato Cearense de Orientação"] + [
        f"{b.edicaoRomanos} {_termos(b.competicao).nome}" for b in extras
    ]
    tamSub = 22 if not extras else 18
    ySub = 330.0
    for linhaSub in subtitulos:
        ySub = deck.paragrafo(page, X0, ySub, 520, linhaSub, tamSub, CREME) + 6.0
    logos = [lg for lg in (deck.logos.get("edicao"), *deck.logos.get("extras", ())) if lg]
    if len(logos) == 1:
        _retangulo(page, 616, 110, X1, 430, CLARO, 0.06)
        page.insert_image(fitz.Rect(636, 130, X1 - 20, 410), stream=logos[0], keep_proportion=True)
    elif logos:
        # Uma logo por competição, em cartões empilhados.
        altura = (320 - 16 * (len(logos) - 1)) / len(logos)
        for indice, logo in enumerate(logos):
            topo = 110 + indice * (altura + 16)
            _retangulo(page, 616, topo, X1, topo + altura, CLARO, 0.06)
            page.insert_image(fitz.Rect(636, topo + 10, X1 - 20, topo + altura - 10), stream=logo, keep_proportion=True)


def _calendario(deck: _Deck, est: EstatisticasEdicao, t: _Termos) -> None:
    page = deck.novoSlide(CLARO)
    organizadores = sorted({e.organizador for e in est.etapas if e.organizador})
    n, k = len(est.etapas), len(organizadores)
    titulo = f"Calendário {est.ano}" if t.competicao == "CCO" else f"Calendário {t.competicao} {est.ano}"
    deck.cabecalho(page, titulo,
                   f"{n} {plural(n, t.sing, t.plur)}, {k} {plural(k, 'clube organizador', 'clubes organizadores')}")
    linhas = [[t.sing.capitalize(), "Data", "Local", "Organização", "Árbitro"]] + [
        [f"{e.numero}{t.ord}", formatarDataCurta(e.data), e.local, e.organizador, e.arbitro or "-"] for e in est.etapas
    ]
    larguras = [0.11 * 832, 0.11 * 832, 0.28 * 832, 0.15 * 832, 0.35 * 832]
    altura = min(40.0, 320 / max(len(linhas), 1))
    _tabela(deck, page, 165, larguras, linhas, ["left"] * 5, tam=15, altura=altura)
    deck.rodapeNumerado(page)


def _numeros(deck: _Deck, est: EstatisticasEdicao, edicao: str, t: _Termos) -> None:
    page = deck.novoSlide(CLARO)
    deck.cabecalho(page, f"{edicao} {t.competicao} em números", f"O campeonato de {est.ano}")
    n = len(est.etapas)
    semClube = est.atletasSemClube
    clubes = (f"clubes, mais {semClube} {plural(semClube, 'atleta', 'atletas')} sem clube" if semClube
              else plural(est.clubesComAtletas, "clube", "clubes"))
    cartoes = [
        (formatarInteiro(est.atletas), f"atletas competiram em pelo menos um{'a' if t.ord == 'ª' else ''} {t.sing}"),
        (formatarInteiro(est.inscricoes), f"inscrições {t.artigoPlur} {n} {t.plur}"),
        (formatarInteiro(est.participacoes), "participações efetivas (largadas)"),
        (formatarInteiro(est.categorias), "categorias com atletas"),
        (formatarInteiro(est.clubesComAtletas), clubes),
        (formatarInteiro(len(est.federacoes)), "federações: " + juntarLista(list(est.federacoes))),
    ]
    largura = (832 - 32) / 3
    for indice, (numero, legenda) in enumerate(cartoes):
        x = X0 + (indice % 3) * (largura + 16)
        y = 165 + (indice // 3) * 156
        _retangulo(page, x, y, x + largura, y + 140, AREIA, 0.08)
        deck.texto(page, x + 20, x + largura - 20, y + 62, numero, 44, MARROM, negrito=True)
        deck.paragrafo(page, x + 20, y + 92, largura - 40, legenda, 14)
    deck.rodapeNumerado(page)


def _etapas(deck: _Deck, est: EstatisticasEdicao, t: _Termos) -> None:
    page = deck.novoSlide(CLARO)
    maisPresente = max(est.etapas, key=lambda e: (e.competiram, -e.numero))
    prefixo = _prefixo(t)
    deck.cabecalho(page, f"{prefixo}Atletas por {t.sing}",
                   f"{'A' if t.ord == 'ª' else 'O'} {maisPresente.numero}{t.ord} {t.sing} teve a maior presença")
    base, alturaMax = 440.0, 250.0
    grupos = [_Grupo(f"{e.numero}{t.ord} {t.sing}", (e.inscritos, e.competiram)) for e in est.etapas]
    escala, _ = _colunasAgrupadas(deck, page, grupos, (OURO, MARROM), X0, 620, base, alturaMax, valoresDentro=True)
    media = est.mediaPorEtapa
    yMedia = base - float(media) * escala
    _linha(page, X0, yMedia, 620, yMedia, ESCURO, 2.0, tracejada=True)

    _legenda(deck, page, 660, 190, [(OURO, "Inscritos", False), (MARROM, "Competiram", False),
                                    (ESCURO, "Média de quem competiu", True)])
    deck.texto(page, 660, X1, 320, formatarDecimal(media), 54, MARROM, negrito=True)
    deck.texto(page, 660, X1, 345, f"atletas por {t.sing}, em média", 15)
    acima = [f"{e.numero}{t.ord}" for e in est.etapas if e.competiram > media]
    abaixo = [f"{e.numero}{t.ord}" for e in est.etapas if e.competiram < media]
    nota = []
    if acima:
        nota.append(f"Acima da média: {juntarLista(acima)} {plural(len(acima), t.sing, t.plur)}.")
    if abaixo:
        nota.append(f"Abaixo: {juntarLista(abaixo)} {plural(len(abaixo), t.sing, t.plur)}.")
    nota.append(f"{'Na' if t.ord == 'ª' else 'No'} {maisPresente.numero}{t.ord}, "
                f"{maisPresente.competiram} dos {maisPresente.inscritos} inscritos "
                f"largaram ({percentual(maisPresente.competiram, maisPresente.inscritos)}%).")
    deck.paragrafo(page, 660, 380, 236, " ".join(nota), 12, CINZA)
    deck.rodapeNumerado(page)


def _gruposClubes(est: EstatisticasEdicao) -> list[tuple[GrupoSexo, Cor]]:
    """Clubes com cor: os maiores ganham cor própria; os demais viram "Outros clubes"; "Sem clube" fica por último."""
    clubes = [c for c in est.clubes if c.nome != SEM_CLUBE]
    semClube = [c for c in est.clubes if c.nome == SEM_CLUBE]
    cabe = MAX_LINHAS_CLUBES - len(semClube)
    corte = len(clubes) if len(clubes) <= cabe else cabe - 1
    proprios, resto = clubes[:corte], clubes[corte:]
    grupos = [(c, CORES_CLUBES[i] if i < MAX_FATIAS_CLUBES else COR_OUTROS) for i, c in enumerate(proprios)]
    if resto:
        grupos.append((GrupoSexo(f"Outros {len(resto)} clubes", sum(c.homens for c in resto),
                                 sum(c.damas for c in resto), sum(c.semSexo for c in resto)), COR_OUTROS))
    grupos.extend((c, COR_SEM_CLUBE) for c in semClube)
    return grupos


def _clubes(deck: _Deck, est: EstatisticasEdicao) -> None:
    page = deck.novoSlide(CLARO)
    reais = [c for c in est.clubes if c.nome != SEM_CLUBE]
    if len(reais) >= 2:
        titulo = (f"{reais[0].nome} e {reais[1].nome} somam "
                  f"{percentual(reais[0].total + reais[1].total, est.atletas)}% dos atletas")
    else:
        titulo = "Atletas por clube"
    deck.cabecalho(page, "Atletas por clube", titulo)

    grupos = _gruposClubes(est)
    # Na pizza, os clubes sem cor própria se somam numa fatia só.
    fatias: list[tuple[int, Cor]] = []
    for grupo, cor in grupos:
        if cor == COR_OUTROS and fatias and fatias[-1][1] == COR_OUTROS:
            fatias[-1] = (fatias[-1][0] + grupo.total, cor)
        else:
            fatias.append((grupo.total, cor))
    cx, cy, raio = 214.0, 325.0, 140.0
    for (valor, cor), angulo in zip(fatias, _pizza(page, cx, cy, raio, fatias), strict=True):
        parte = percentual(valor, est.atletas)
        if parte >= 5:
            x, y = cx + raio * 0.66 * math.cos(angulo), cy + raio * 0.66 * math.sin(angulo)
            deck.texto(page, x - 30, x + 30, y + 5, f"{parte}%", 14, _corDoTextoSobre(cor), "center", negrito=True)

    larguras = (210.0, 90.0, 90.0, 90.0)
    xTab = 400.0
    linhas = [("Clube", "Homens", "Damas", "Total")] + [
        (g.nome, formatarInteiro(g.homens), formatarInteiro(g.damas), formatarInteiro(g.total)) for g, _ in grupos
    ] + [("Total", formatarInteiro(est.homens), formatarInteiro(est.damas), formatarInteiro(est.atletas))]
    altura = min(26.0, 315 / len(linhas))
    tam = min(14.0, altura * 0.56)
    y = 160.0
    for indice, linha in enumerate(linhas):
        destaque = indice in (0, len(linhas) - 1)
        if destaque:
            _retangulo(page, xTab, y, xTab + sum(larguras), y + altura, AREIA)
        if 0 < indice < len(linhas) - 1:
            _retangulo(page, xTab + 8, y + altura / 2 - 5, xTab + 18, y + altura / 2 + 5, grupos[indice - 1][1])
        x = xTab
        for coluna, (celula, largura) in enumerate(zip(linha, larguras, strict=True)):
            recuo = 26 if coluna == 0 and 0 < indice < len(linhas) - 1 else 8
            deck.texto(page, x + recuo, x + largura - 8, y + altura * 0.66, celula, tam, ESCURO,
                       "left" if coluna == 0 else "right", negrito=destaque)
            x += largura
        y += altura
        _linha(page, xTab, y, xTab + sum(larguras), y, LINHA, 0.8)
    if est.semSexo:
        deck.texto(page, xTab, X1, y + 16,
                   f"{est.semSexo} {plural(est.semSexo, 'atleta sem sexo informado entra', 'atletas sem sexo informado entram')} só no total.",
                   10, CINZA)
    deck.rodapeNumerado(page)


def _niveis(deck: _Deck, est: EstatisticasEdicao) -> None:
    page = deck.novoSlide(CLARO)
    maior = max(est.niveis, key=lambda g: g.total)
    deck.cabecalho(page, "Atletas por nível de dificuldade", f"O nível {maior.nome} reúne o maior grupo")
    grupos = [_Grupo(g.nome, (g.homens, g.damas)) for g in est.niveis]
    _colunasAgrupadas(deck, page, grupos, (AZUL, OURO), X0, 620, 440, 240, valoresDentro=False)
    _legenda(deck, page, 660, 190, [(AZUL, "Homens", False), (OURO, "Damas", False)])
    nota = f"Nível da última categoria em que o atleta competiu em {est.ano}."
    if est.semSexo:
        nota += (f" {est.semSexo} {plural(est.semSexo, 'atleta sem sexo informado fica', 'atletas sem sexo informado ficam')}"
                 " fora das barras.")
    deck.paragrafo(page, 660, 260, 236, nota, 12, CINZA)
    deck.rodapeNumerado(page)


def _frequencia(deck: _Deck, est: EstatisticasEdicao, t: _Termos) -> None:
    page = deck.novoSlide(CLARO)
    prefixo = _prefixo(t)
    deck.cabecalho(page, f"{prefixo}Frequência no campeonato", f"Quant{'a' if t.ord == 'ª' else 'o'}s {t.plur} cada atleta correu")
    n = len(est.etapas)
    todas = est.atletasTodasEtapas
    deck.texto(page, X0, 330, 250, formatarInteiro(todas), 72, MARROM, negrito=True)
    artigo = "as" if t.ord == "ª" else "os"
    deck.paragrafo(page, X0, 280, 266,
                   f"atletas correram {artigo} {n} {t.plur} ({percentual(todas, est.atletas)}% do total)", 16)
    umaSo = dict(est.frequencia).get(1, 0)
    umTexto = f"um{'a' if t.ord == 'ª' else ''} {t.sing} só."
    deck.paragrafo(page, X0, 345, 266, f"{formatarInteiro(umaSo)} {plural(umaSo, 'atleta correu', 'atletas correram')} "
                   f"{umTexto}", 12, CINZA)
    linhas = list(reversed(est.frequencia))
    maior = max((q for _, q in linhas), default=1) or 1
    altura = min(48.0, 280 / max(len(linhas), 1))
    y = 300 - altura * len(linhas) / 2 + altura / 2
    for etapas, quantidade in linhas:
        deck.texto(page, 360, 440, y + 5, f"{etapas} {plural(etapas, t.sing, t.plur)}", 14, ESCURO, "right")
        largura = 380 * quantidade / maior
        _retangulo(page, 452, y - 11, 452 + largura, y + 11, MARROM, 0.1)
        deck.texto(page, 460 + largura, X1, y + 5, formatarInteiro(quantidade), 14, ESCURO, negrito=True)
        y += altura
    deck.rodapeNumerado(page)


def _percursos(deck: _Deck, est: EstatisticasEdicao, t: _Termos) -> None:
    page = deck.novoSlide(CLARO)
    metros = sum(p.metrosSomados for p in est.percursos)
    prefixo = _prefixo(t)
    deck.cabecalho(page, f"{prefixo}Os percursos", f"{formatarKm(metros)} km de percursos traçados")
    maisLongo = max(est.percursos, key=lambda p: (p.maiorMetros, -p.numero))
    quantidade = sum(p.quantidade for p in est.percursos)
    semDados = [e.numero for e in est.etapas if e.numero not in {p.numero for p in est.percursos}]
    escopo = f"percursos em {len(est.percursos)} {plural(len(est.percursos), t.sing, t.plur)}"
    cartoes = [
        (formatarInteiro(quantidade), escopo),
        (f"{formatarKm(metros)} km", "somando a distância de todos eles"),
        (f"{formatarKm(maisLongo.maiorMetros)} km", f"o percurso mais longo, {t.artigoSing} {maisLongo.numero}{t.ord} {t.sing}"),
    ]
    largura = (832 - 32) / 3
    for indice, (numero, legenda) in enumerate(cartoes):
        x = X0 + indice * (largura + 16)
        _retangulo(page, x, 160, x + largura, 262, AREIA, 0.08)
        deck.texto(page, x + 20, x + largura - 20, 208, numero, 36, MARROM, negrito=True)
        deck.paragrafo(page, x + 20, 234, largura - 40, legenda, 13)
    porEtapa = {p.numero: p for p in est.percursos}
    linhas = [[t.sing.capitalize(), "Percursos", "Km somados", "Mais longo", "Postos"]]
    for etapa in est.etapas:
        p = porEtapa.get(etapa.numero)
        if p is None:
            linhas.append([f"{etapa.numero}{t.ord}", "sem dados", "-", "-", "-"])
        else:
            # Distância ausente no Helga fica ausente ("-"), nunca zero.
            linhas.append([f"{etapa.numero}{t.ord}", formatarInteiro(p.quantidade),
                           formatarKm(p.metrosSomados) if p.metrosSomados else "-",
                           f"{formatarKm(p.maiorMetros)} km" if p.maiorMetros else "-",
                           formatarInteiro(p.postos) if p.postos else "-"])
    altura = min(32.0, 200 / len(linhas))
    fim = _tabela(deck, page, 282, [0.16 * 832] + [0.21 * 832] * 4, linhas, ["left"] * 5, tam=14, altura=altura)
    if semDados:
        rotulos = juntarLista([f"{n}{t.ord}" for n in semDados])
        deck.texto(page, X0, X1, fim + 18, f"Sem percursos no banco do Helga: {rotulos} "
                   f"{plural(len(semDados), t.sing, t.plur)}.", 10, CINZA)
    deck.rodapeNumerado(page)


def _evolucao(deck: _Deck, edicoes: Sequence[EstatisticasEdicao], notas: Sequence[str], prefixo: str = "") -> None:
    page = deck.novoSlide(CLARO)
    anos = [e.ano for e in edicoes]
    deck.cabecalho(page, f"{prefixo}Evolução", f"Os últimos {len(anos)} anos: {anos[0]} a {anos[-1]}")
    cabecalho = ["Indicador", *[str(a) for a in anos], f"{anos[-1]} x {anos[-2]}"]
    linhas = [cabecalho]
    for indicador in compararEdicoes(edicoes):
        variacao = variacaoPercentual(indicador.valores[-2], indicador.valores[-1])
        textoVariacao = "-" if variacao is None else (f"+{variacao}%" if variacao > 0 else f"{variacao}%")
        linhas.append([indicador.nome, *[formatarDecimal(v) for v in indicador.valores], textoVariacao])
    colunasAno = len(anos) + 1
    larguras = [832 * 0.40] + [832 * 0.60 / colunasAno] * colunasAno
    altura = min(30.0, 300 / len(linhas))
    fim = _tabela(deck, page, 155, larguras, linhas, ["left"] + ["right"] * colunasAno, tam=14, altura=altura)
    y = fim + 20
    for nota in notas:
        y = deck.paragrafo(page, X0, y, 832, nota, 10, CINZA)
    deck.rodapeNumerado(page)


Trecho = tuple[str, bool, float]   # texto, negrito, largura em pt


def _quebrarNomes(
    deck: _Deck, nomes: Sequence[str], emDestaque: frozenset[str], tam: float, largura: float,
) -> list[list[Trecho]]:
    """Linhas de nomes separados por vírgula; a quebra cai entre nomes e os de `emDestaque` saem em negrito.

    Cada nome é um trecho com o peso próprio; a vírgula (e o espaço) que o segue é um trecho à parte, sempre normal.
    """
    def medir(texto: str, negrito: bool) -> float:
        return float((deck.negrito if negrito else deck.regular)[2].text_length(texto, fontsize=tam))

    linhas: list[list[Trecho]] = [[]]
    usado = 0.0
    for indice, nome in enumerate(nomes):
        negrito = nome in emDestaque
        separador = ", " if indice < len(nomes) - 1 else ""
        larguraNome, larguraSeparador = medir(nome, negrito), medir(separador, False)
        if linhas[-1] and usado + larguraNome + medir(separador.rstrip(), False) > largura:
            linhas[-1][-1] = (linhas[-1][-1][0].rstrip(), False, medir(linhas[-1][-1][0].rstrip(), False))
            linhas.append([])
            usado = 0.0
        linhas[-1].append((nome, negrito, larguraNome))
        if separador:
            linhas[-1].append((separador, False, larguraSeparador))
        usado += larguraNome + larguraSeparador
    return linhas


def _voluntarios(deck: _Deck, est: EstatisticasEdicao, t: _Termos) -> None:
    page = deck.novoSlide(CLARO)
    prefixo = _prefixo(t)
    artigo = "as" if t.ord == "ª" else "os"
    deck.cabecalho(page, f"{prefixo}A equipe de voluntários", f"Quem fez {artigo} {t.plur} acontecerem")
    porClube = juntarLista([f"{sigla} {quantidade}" for sigla, quantidade in est.voluntariosPorClube])
    k = len(est.voluntariosPorClube)
    resumo = (f"{est.totalVoluntarios} voluntários em {est.convocacoes} convocações, "
              f"de {k} {plural(k, 'clube', 'clubes')}: {porClube}.")
    y = deck.paragrafo(page, X0, 165, 832, resumo, 15)
    if any(v.emVariasEtapas for v in est.voluntarios):
        feminino = "a" if t.ord == "ª" else ""
        y = deck.paragrafo(page, X0, y + 2, 832,
                           f"Em negrito, quem atuou em mais de um{feminino} {t.sing}.", 11, CINZA)
    larguraNomes = 832 * 0.9 - 16
    for tam in (12.0, 11.0, 10.0, 9.0, 8.0):
        blocos = [_quebrarNomes(deck, v.nomes, v.emVariasEtapas, tam, larguraNomes) for v in est.voluntarios]
        alturaTotal = 26 + sum(len(b) * tam * 1.3 + 12 for b in blocos)
        if y + alturaTotal <= 490:
            break
    topo = y + 4
    _retangulo(page, X0, topo, X1, topo + 26, AREIA)
    deck.texto(page, X0 + 8, X0 + 832 * 0.1, topo + 17, t.sing.capitalize(), 13, negrito=True)
    deck.texto(page, X0 + 832 * 0.1, X1, topo + 17, "Voluntários", 13, negrito=True)
    y = topo + 26
    _linha(page, X0, y, X1, y, LINHA, 0.8)
    for voluntarios, bloco in zip(est.voluntarios, blocos, strict=True):
        altura = len(bloco) * tam * 1.3 + 12
        deck.texto(page, X0 + 8, X0 + 832 * 0.1, y + 6 + tam, f"{voluntarios.numero}{t.ord}", tam)
        linhaY = y + 6 + tam
        for linha in bloco:
            x = X0 + 832 * 0.1
            for trecho, negrito, largura in linha:
                deck.texto(page, x, x + largura + 1, linhaY, trecho, tam, negrito=negrito)
                x += largura
            linhaY += tam * 1.3
        y += altura
        _linha(page, X0, y, X1, y, LINHA, 0.8)
    deck.rodapeNumerado(page)


# ---------------------------------------------------------------------------------------------------------------
# Roteiro comparativo (CCO e CCOS no mesmo slide)
# ---------------------------------------------------------------------------------------------------------------
COR_CCO, COR_CCOS = MARROM, AZUL
MAX_LINHAS_CLUBES_COMPARADOS = 11


@dataclass(frozen=True)
class _Lado:
    """Uma das duas competições do roteiro comparativo, com a cor que a identifica em todos os slides."""

    t: _Termos
    est: EstatisticasEdicao
    cor: Cor
    romanos: str

    @property
    def sigla(self) -> str:
        return self.t.competicao


def _paineis(a: _Lado, b: _Lado) -> tuple[tuple[_Lado, float, float], tuple[_Lado, float, float]]:
    """Dois painéis lado a lado, de largura igual, com um vão no meio."""
    return (a, X0, X0 + 400.0), (b, X1 - 400.0, X1)


def _legendaHorizontal(deck: _Deck, page: Any, x: float, y: float, itens: Sequence[tuple[Cor, str, bool]]) -> None:
    for cor, texto, tracejado in itens:
        if tracejado:
            _linha(page, x, y - 4, x + 16, y - 4, cor, 2.0, tracejada=True)
        else:
            _retangulo(page, x, y - 10, x + 12, y + 2, cor, 0.15)
        deck.texto(page, x + 22, X1, y, texto, 12)
        x += 22 + deck.regular[2].text_length(texto, fontsize=12) + 24


def _panorama(deck: _Deck, a: _Lado, b: _Lado) -> None:
    page = deck.novoSlide(CLARO)
    deck.cabecalho(page, f"Panorama {a.est.ano}", f"{a.sigla} e {b.sigla} em números")
    larguras = (300.0, 120.0, 120.0)
    linhas = [["Indicador", a.sigla, b.sigla]]
    for indicador in compararCompeticoes(a.est, b.est):
        sufixo = "%" if "%" in indicador.nome else ""
        linhas.append([indicador.nome, *[formatarDecimal(v) + sufixo for v in indicador.valores]])
    altura = min(26.0, 320 / len(linhas))
    _tabela(deck, page, 150, larguras, linhas, ["left", "right", "right"], tam=min(13.0, altura * 0.55), altura=altura)
    # Faixa na cor da competição sob o título da coluna: a mesma cor identifica a competição nos demais slides.
    _retangulo(page, X0 + larguras[0], 150 + altura - 3, X0 + larguras[0] + larguras[1], 150 + altura, a.cor)
    _retangulo(page, X0 + larguras[0] + larguras[1], 150 + altura - 3, X0 + sum(larguras), 150 + altura, b.cor)

    comum = atletasNasDuasCompeticoes(a.est, b.est)
    xCartao = X0 + sum(larguras) + 36
    _retangulo(page, xCartao, 150, X1, 360, AREIA, 0.08)
    deck.texto(page, xCartao + 20, X1 - 20, 220, formatarInteiro(comum), 54, MARROM, negrito=True)
    y = deck.paragrafo(page, xCartao + 20, 250, X1 - xCartao - 40,
                       f"{plural(comum, 'atleta correu', 'atletas correram')} as duas competições", 15)
    deck.paragrafo(page, xCartao + 20, y + 6, X1 - xCartao - 40,
                   f"{percentual(comum, b.est.atletas)}% dos atletas do {b.sigla} e "
                   f"{percentual(comum, a.est.atletas)}% dos do {a.sigla}.", 12, CINZA)
    deck.rodapeNumerado(page)


def _calendarioAno(deck: _Deck, a: _Lado, b: _Lado) -> None:
    page = deck.novoSlide(CLARO)
    eventos = sorted(
        ((e, lado) for lado in (a, b) for e in lado.est.etapas),
        key=lambda par: (par[0].data, 0 if par[1] is a else 1, par[0].numero),
    )
    na, nb = len(a.est.etapas), len(b.est.etapas)
    deck.cabecalho(page, f"Calendário {a.est.ano}",
                   f"{na} {plural(na, a.t.sing, a.t.plur)} do {a.sigla} e {nb} {plural(nb, b.t.sing, b.t.plur)} do {b.sigla}")
    linhas = [["Competição", "Evento", "Data", "Local", "Organização", "Árbitro"]] + [
        [lado.sigla, f"{lado.t.sing.capitalize()} {e.numero}", formatarDataCurta(e.data), e.local, e.organizador,
         e.arbitro or "-"]
        for e, lado in eventos
    ]
    larguras = [w * 832 for w in (0.12, 0.13, 0.10, 0.25, 0.15, 0.25)]
    altura = min(40.0, 320 / len(linhas))
    _tabela(deck, page, 165, larguras, linhas, ["left"] * 6, tam=15, altura=altura)
    for indice, (_, lado) in enumerate(eventos):
        topo = 165 + altura * (indice + 1)
        _retangulo(page, X0 - 8, topo + 3, X0 - 4, topo + altura - 3, lado.cor)
    deck.rodapeNumerado(page)


def _presenca(deck: _Deck, a: _Lado, b: _Lado) -> None:
    page = deck.novoSlide(CLARO)
    deck.cabecalho(page, "Atletas por etapa e percurso", "A presença nas duas competições, na mesma escala")
    maior = max(e.inscritos for lado in (a, b) for e in lado.est.etapas) or 1
    base, alturaMax = 430.0, 210.0
    for lado, x0, x1 in _paineis(a, b):
        est, n = lado.est, len(lado.est.etapas)
        deck.texto(page, x0, x1, 168, f"{lado.sigla}: {n} {plural(n, lado.t.sing, lado.t.plur)}", 16, lado.cor,
                   negrito=True)
        deck.texto(page, x0, x1, 188, f"média de {formatarDecimal(est.mediaPorEtapa)} atletas por {lado.t.sing}", 12,
                   CINZA)
        grupos = [_Grupo(f"{e.numero}{lado.t.ord}", (e.inscritos, e.competiram)) for e in est.etapas]
        escala, _ = _colunasAgrupadas(deck, page, grupos, (OURO, lado.cor), x0, x1, base, alturaMax,
                                      valoresDentro=True, maximo=maior)
        yMedia = base - float(est.mediaPorEtapa) * escala
        _linha(page, x0, yMedia, x1, yMedia, ESCURO, 2.0, tracejada=True)
    _legendaHorizontal(deck, page, X0, 488, [
        (OURO, "Inscritos", False), (a.cor, f"Competiram no {a.sigla}", False),
        (b.cor, f"Competiram no {b.sigla}", False), (ESCURO, "Média de quem competiu", True),
    ])
    deck.rodapeNumerado(page)


def _agruparClubesComparados(
    pares: Sequence[tuple[GrupoSexo, GrupoSexo]],
) -> list[tuple[str, GrupoSexo, GrupoSexo]]:
    """Cabe nas linhas do slide: os maiores clubes, "Outros N clubes" somados e "Sem clube" por último."""
    reais = [p for p in pares if p[0].nome != SEM_CLUBE]
    semClube = [p for p in pares if p[0].nome == SEM_CLUBE]
    cabe = MAX_LINHAS_CLUBES_COMPARADOS - len(semClube)
    corte = len(reais) if len(reais) <= cabe else cabe - 1
    linhas = [(p[0].nome, p[0], p[1]) for p in reais[:corte]]
    resto = reais[corte:]
    if resto:
        nome = f"Outros {len(resto)} clubes"
        somas = tuple(
            GrupoSexo(nome, sum(p[i].homens for p in resto), sum(p[i].damas for p in resto),
                      sum(p[i].semSexo for p in resto))
            for i in (0, 1)
        )
        linhas.append((nome, somas[0], somas[1]))
    linhas.extend((SEM_CLUBE, p[0], p[1]) for p in semClube)
    return linhas


def _clubesLadoALado(deck: _Deck, a: _Lado, b: _Lado) -> None:
    page = deck.novoSlide(CLARO)
    liderA = next((c.nome for c in a.est.clubes if c.nome != SEM_CLUBE), None)
    liderB = next((c.nome for c in b.est.clubes if c.nome != SEM_CLUBE), None)
    if liderA and liderA == liderB:
        titulo = f"{liderA} tem mais atletas nas duas competições"
    elif liderA and liderB:
        titulo = f"{liderA} lidera o {a.sigla} e {liderB} o {b.sigla}"
    else:
        titulo = "Atletas por clube nas duas competições"
    deck.cabecalho(page, "Atletas por clube", titulo)

    linhas = _agruparClubesComparados(clubesComparados(a.est, b.est))
    wClube, wBarras, wNum = 190.0, 230.0, 68.0
    xBarras, xNum = X0 + wClube, X0 + wClube + wBarras
    altura = min(24.0, 300 / (len(linhas) + 3))
    tam = min(13.0, altura * 0.58)
    y = 150.0
    _retangulo(page, X0, y, X1, y + 2 * altura, AREIA)
    deck.texto(page, X0 + 8, xBarras, y + altura * 0.7, "Clube", tam, negrito=True)
    for lado, inicio in ((a, xNum), (b, xNum + 3 * wNum)):
        deck.texto(page, inicio, inicio + 3 * wNum, y + altura * 0.7, lado.sigla, tam, lado.cor, "center", negrito=True)
        for indice, rotulo in enumerate(("Homens", "Damas", "Total")):
            deck.texto(page, inicio + wNum * indice + 4, inicio + wNum * (indice + 1) - 8, y + altura * 1.7, rotulo,
                       max(tam - 1, 8.0), ESCURO, "right", negrito=True)
    # Chaves das barras no cabeçalho.
    _retangulo(page, xBarras + 8, y + altura * 0.25, xBarras + 20, y + altura * 0.25 + 9, a.cor, 0.15)
    deck.texto(page, xBarras + 26, xBarras + 90, y + altura * 0.7, a.sigla, tam - 1, ESCURO)
    _retangulo(page, xBarras + 100, y + altura * 0.25, xBarras + 112, y + altura * 0.25 + 9, b.cor, 0.15)
    deck.texto(page, xBarras + 118, xBarras + 190, y + altura * 0.7, b.sigla, tam - 1, ESCURO)
    y += 2 * altura
    _linha(page, X0, y, X1, y, LINHA, 0.8)

    maiorTotal = max((g.total for _, ga, gb in linhas for g in (ga, gb)), default=1) or 1
    escala = (wBarras - 24) / maiorTotal
    for nome, ga, gb in linhas:
        deck.texto(page, X0 + 8, xBarras - 4, y + altura * 0.68, nome, tam)
        for indice, (grupo, lado) in enumerate(((ga, a), (gb, b))):
            topo = y + altura * (0.16 + 0.36 * indice)
            _retangulo(page, xBarras + 8, topo, xBarras + 8 + max(grupo.total * escala, 1.0 if grupo.total else 0.0),
                       topo + altura * 0.30, lado.cor)
        for grupo, inicio in ((ga, xNum), (gb, xNum + 3 * wNum)):
            for indice, valor in enumerate((grupo.homens, grupo.damas, grupo.total)):
                deck.texto(page, inicio + wNum * indice + 4, inicio + wNum * (indice + 1) - 8, y + altura * 0.68,
                           formatarInteiro(valor) if valor else "-", tam, ESCURO, "right", negrito=indice == 2)
        y += altura
        _linha(page, X0, y, X1, y, LINHA, 0.8)
    _retangulo(page, X0, y, X1, y + altura, AREIA)
    deck.texto(page, X0 + 8, xBarras, y + altura * 0.68, "Total", tam, negrito=True)
    for lado, inicio in ((a, xNum), (b, xNum + 3 * wNum)):
        for indice, valor in enumerate((lado.est.homens, lado.est.damas, lado.est.atletas)):
            deck.texto(page, inicio + wNum * indice + 4, inicio + wNum * (indice + 1) - 8, y + altura * 0.68,
                       formatarInteiro(valor), tam, ESCURO, "right", negrito=True)
    y += altura
    semSexo = {lado.sigla: lado.est.semSexo for lado in (a, b) if lado.est.semSexo}
    if semSexo:
        detalhe = juntarLista([f"{n} no {sigla}" for sigla, n in semSexo.items()])
        deck.texto(page, X0, X1, y + 16, f"Atletas sem sexo informado ({detalhe}) entram só no total.", 10, CINZA)
    deck.rodapeNumerado(page)


def _niveisLadoALado(deck: _Deck, a: _Lado, b: _Lado) -> None:
    page = deck.novoSlide(CLARO)
    nomes = [n for n in ORDEM_NIVEIS if any(g.nome == n for lado in (a, b) for g in lado.est.niveis)]
    contagens = [{g.nome: g.total for g in lado.est.niveis} for lado in (a, b)]
    maiorA = max(a.est.niveis, key=lambda g: g.total).nome
    maiorB = max(b.est.niveis, key=lambda g: g.total).nome
    titulo = (f"O nível {maiorA} é o maior nas duas competições" if maiorA == maiorB
              else f"O nível {maiorA} lidera o {a.sigla} e o {maiorB} o {b.sigla}")
    deck.cabecalho(page, "Atletas por nível de dificuldade", titulo)
    grupos = [_Grupo(n, (percentual(contagens[0].get(n, 0), a.est.atletas),
                         percentual(contagens[1].get(n, 0), b.est.atletas))) for n in nomes]
    _colunasAgrupadas(deck, page, grupos, (a.cor, b.cor), X0, 620, 430, 230, valoresDentro=False, sufixo="%")
    larguraGrupo = (620 - X0) / max(len(nomes), 1)
    for indice, nome in enumerate(nomes):
        deck.texto(page, X0 + larguraGrupo * indice, X0 + larguraGrupo * (indice + 1), 468,
                   f"{contagens[0].get(nome, 0)} · {contagens[1].get(nome, 0)}", 12, CINZA, "center")
    _legenda(deck, page, 660, 190, [(a.cor, a.sigla, False), (b.cor, b.sigla, False)])
    nota = (f"Cada barra é a % dos atletas da competição ({a.sigla}: {formatarInteiro(a.est.atletas)}; "
            f"{b.sigla}: {formatarInteiro(b.est.atletas)}). Sob cada nível, o número de atletas: "
            f"{a.sigla} · {b.sigla}. Vale o nível da última categoria em que o atleta competiu.")
    deck.paragrafo(page, 660, 260, 236, nota, 12, CINZA)
    deck.rodapeNumerado(page)


def _frequenciaLadoALado(deck: _Deck, a: _Lado, b: _Lado) -> None:
    page = deck.novoSlide(CLARO)
    deck.cabecalho(page, "Frequência", "Quantas etapas ou percursos cada atleta correu")
    maior = max((percentual(q, lado.est.atletas) for lado in (a, b) for _, q in lado.est.frequencia), default=1) or 1
    for lado, x0, x1 in _paineis(a, b):
        est, t = lado.est, lado.t
        n, todas = len(est.etapas), est.atletasTodasEtapas
        artigo = "as" if t.ord == "ª" else "os"
        deck.texto(page, x0, x1, 170, lado.sigla, 16, lado.cor, negrito=True)
        deck.texto(page, x0, x1, 230, f"{percentual(todas, est.atletas)}%", 48, lado.cor, negrito=True)
        deck.paragrafo(page, x0, 252, x1 - x0,
                       f"dos atletas correram {artigo} {n} {plural(n, t.sing, t.plur)} "
                       f"({formatarInteiro(todas)} de {formatarInteiro(est.atletas)})", 13)
        linhas = list(reversed(est.frequencia))
        altura = min(34.0, 190 / max(len(linhas), 1))
        y = 322.0
        for vezes, quantidade in linhas:
            parte = percentual(quantidade, est.atletas)
            deck.texto(page, x0, x0 + 86, y + 5, f"{vezes} {plural(vezes, t.sing, t.plur)}", 13, ESCURO, "right")
            largura = 220 * parte / maior
            _retangulo(page, x0 + 96, y - 10, x0 + 96 + largura, y + 10, lado.cor, 0.1)
            deck.texto(page, x0 + 104 + largura, x1, y + 5, f"{parte}% ({formatarInteiro(quantidade)})", 13, ESCURO,
                       negrito=True)
            y += altura
    deck.rodapeNumerado(page)


def _renderizarComparativo(
    deck: _Deck, edicoesCco: Sequence[EstatisticasEdicao], romanosCco: str, notasCco: Sequence[str],
    extra: BlocoCompeticao,
) -> None:
    """CCO e a competição extra no mesmo slide onde o dado é comparável; o que é de cada uma vem em seguida."""
    a = _Lado(replace(_termos("CCO"), rotular=True), edicoesCco[-1], COR_CCO, romanosCco)
    b = _Lado(replace(_termos(extra.competicao), rotular=True), extra.edicoes[-1], COR_CCOS, extra.edicaoRomanos)
    _panorama(deck, a, b)
    _calendarioAno(deck, a, b)
    _presenca(deck, a, b)
    _clubesLadoALado(deck, a, b)
    _niveisLadoALado(deck, a, b)
    _frequenciaLadoALado(deck, a, b)
    historicos = ((a, edicoesCco, notasCco), (b, extra.edicoes, extra.notasComparativo))
    for lado, _, _ in historicos:
        if lado.est.percursos:
            _percursos(deck, lado.est, lado.t)
    for lado, edicoes, notas in historicos:
        if len(edicoes) >= 2:
            _evolucao(deck, edicoes, notas, _prefixo(lado.t))
    for lado, _, _ in historicos:
        if lado.est.voluntarios:
            _voluntarios(deck, lado.est, lado.t)


def _encerramento(deck: _Deck, edicao: str, multiCompeticao: bool = False) -> None:
    import pymupdf as fitz

    page = deck.novoSlide(ESCURO)
    if deck.logos.get("fecori"):
        # Cartão horizontal, na proporção da logo da FECORI, alinhado ao bloco de texto.
        _retangulo(page, X0, 218, X0 + 300, 318, CLARO, 0.06)
        page.insert_image(fitz.Rect(X0 + 16, 230, X0 + 284, 306), filename=deck.logos["fecori"], keep_proportion=True)
        x = X0 + 340
    else:
        x = X0
    deck.texto(page, x, X1, 270, "Muito obrigado!", 54, CLARO, negrito=True)
    mensagem = (
        "A todos os atletas, clubes, árbitros e voluntários das competições cearenses."
        if multiCompeticao
        else f"A todos os atletas, clubes, árbitros e voluntários do {edicao} CCO."
    )
    deck.paragrafo(page, x, 310, X1 - x, mensagem, 20, CREME)


def _renderizarBloco(
    deck: _Deck,
    edicoes: Sequence[EstatisticasEdicao],
    edicaoRomanos: str,
    competicao: str,
    notasComparativo: Sequence[str],
) -> None:
    t = _termos(competicao)
    atual = edicoes[-1]
    _calendario(deck, atual, t)
    _numeros(deck, atual, edicaoRomanos, t)
    _etapas(deck, atual, t)
    _clubes(deck, atual)
    _niveis(deck, atual)
    _frequencia(deck, atual, t)
    if atual.percursos:
        _percursos(deck, atual, t)
    if len(edicoes) >= 2:
        _evolucao(deck, edicoes, notasComparativo)
    if atual.voluntarios:
        _voluntarios(deck, atual, t)


# ---------------------------------------------------------------------------------------------------------------
# Entrada
# ---------------------------------------------------------------------------------------------------------------
def gerarApresentacaoAnual(
    edicoes: Sequence[EstatisticasEdicao],
    edicaoRomanos: str,
    caminhoSaidaPdf: str,
    caminhoLogo: str | None = None,
    caminhoLogoFecori: str | None = None,
    notasComparativo: Sequence[str] = (),
    blocosExtras: Sequence[BlocoCompeticao] = (),
) -> int:
    """Gera o PDF da apresentação anual única.

    Só CCO: roteiro de uma competição. Com o CCOS (bloco extra com atletas): roteiro comparativo, com as duas
    competições lado a lado onde o dado é comparável.
    """
    import pymupdf as fitz

    if not edicoes:
        raise ValueError("Nenhuma edição recebida para a apresentação.")
    atual = edicoes[-1]
    if not atual.etapas or not atual.atletas:
        raise ValueError(f"A edição de {atual.ano} não tem etapas com atletas que competiram.")
    extras = [b for b in blocosExtras if b.edicoes and b.edicoes[-1].etapas and b.edicoes[-1].atletas]
    if len(extras) > 1:
        raise ValueError("A apresentação comparativa comporta o CCO e uma única competição extra (CCOS).")

    fontes = _obterMapaFontesPdf()
    doc = fitz.open()
    rodape = (f"{edicaoRomanos} CCO e {extras[0].edicaoRomanos} {extras[0].competicao} · {atual.ano}" if extras
              else f"{edicaoRomanos} Campeonato Cearense de Orientação · {atual.ano}")
    deck = _Deck(doc, fontes["regular"], fontes["bold"], rodape)
    if caminhoLogoFecori and os.path.isfile(caminhoLogoFecori):
        deck.logos["fecori"] = caminhoLogoFecori
    # Aplicada sobre a cor do cartão da capa: sem máscara de transparência, o visualizador do GitHub a desenha.
    corCartao = (round(CLARO[0] * 255), round(CLARO[1] * 255), round(CLARO[2] * 255))
    logo = carregarBytesLogoSemFundo(caminhoLogo, corFundo=corCartao)
    if logo:
        deck.logos["edicao"] = logo
    logosExtras = [carregarBytesLogoSemFundo(b.caminhoLogo, corFundo=corCartao) for b in extras]
    deck.logos["extras"] = [lg for lg in logosExtras if lg]

    _capa(deck, atual.ano, edicaoRomanos, extras)
    if extras:
        _renderizarComparativo(deck, edicoes, edicaoRomanos, notasComparativo, extras[0])
    else:
        _renderizarBloco(deck, edicoes, edicaoRomanos, "CCO", notasComparativo)
    _encerramento(deck, edicaoRomanos, multiCompeticao=bool(extras))

    assunto = f"Estatísticas do {edicaoRomanos} CCO" + (f" e do {extras[0].edicaoRomanos} {extras[0].competicao}" if extras else "")
    total = deck.paginas
    final = _ampliarParaSaida(doc)
    doc.close()
    final.set_metadata({"title": f"Estatísticas {atual.ano}", "subject": assunto})
    os.makedirs(os.path.dirname(os.path.abspath(caminhoSaidaPdf)), exist_ok=True)
    final.save(caminhoSaidaPdf, garbage=3, deflate=True)
    final.close()
    return total


def _ampliarParaSaida(doc: Any) -> Any:
    """Documento novo com cada slide da grade de desenho ampliado para `LARGURA_SAIDA` x `ALTURA_SAIDA` (vetorial)."""
    import pymupdf as fitz

    saida = fitz.open()
    for numero in range(doc.page_count):
        pagina = saida.new_page(width=LARGURA_SAIDA, height=ALTURA_SAIDA)
        pagina.show_pdf_page(pagina.rect, doc, numero)
    return saida
