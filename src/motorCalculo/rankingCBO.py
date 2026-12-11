# -*- coding: utf-8 -*-
"""Motor puro de cálculo do Ranking Nacional da CBO (ROP 2026: itens 2, 19.6, 21 e 32.4).

Funções puras e determinísticas, sem acesso a banco de dados nem sistema de arquivos.
"""
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
import re
from typing import Any
import unicodedata

from src.motorCalculo.pontuacao import (
    ClassificacaoAtletaCategoria,
    atletaFiliadoCBO,
    ehCategoriaSemPontuacao,
)

STATUS_ENQUADRAMENTO_VALIDOS: frozenset[str] = frozenset({
    "OK",
    "PENDENTE_SISCBO",
    "PENDENTE_FECORI",
    "EXCLUIDO_ROP_2_11",
    "EXCLUIDO_NAO_FILIADO",
})

STATUS_PENDENTES_BLOQUEANTES: frozenset[str] = frozenset({
    "PENDENTE_SISCBO",
    "PENDENTE_FECORI",
})

# Categorias competitivas padrão CBO de grau A e B (ROP 2.1.3 e 21.3).
PADRAO_CATEGORIA_CBO_AB = re.compile(
    r"^[HD](?:12B|(?:14|16|18|20|21|35|40|45|50|55|60|65|70|75)[AB]|(?:80|85|90|95)B)$"
)

_PADRAO_CATEGORIA_ESTADUAL_DIRETA = re.compile(r"^([HD])(\d{2})([AB])$")

# ROP 21.5.1: pontuação estadual CBO do 1º ao 26º colocado e 10 pontos a partir do 27º.
TABELA_PONTOS_ESTADUAL_CBO: tuple[int, ...] = (
    40, 37, 35, 33, 32, 31, 30, 29, 28, 27, 26, 25, 24,
    23, 22, 21, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11,
)
PONTOS_ESTADUAL_CBO_A_PARTIR_27 = 10
PONTOS_POR_ETAPA_MUNICIPAL = 5
MAX_ETAPAS_MUNICIPAIS = 4
MAX_PONTOS_MUNICIPAIS = 20
MINIMO_PERCURSOS_SOMATORIO_ROP_21_1_5 = 3

MODALIDADE_POR_COMPETICAO: dict[str, str] = {
    "CCO": "Floresta / RNO",
    "CCOS": "Sprint / RNS",
}

ABAS_RANKING_CBO: tuple[str, ...] = (
    "estadualFloresta",
    "estadualSprint",
    "municipalFloresta",
    "municipalSprint",
)

ROTULO_ABA_RANKING_CBO: dict[str, str] = {
    "estadualFloresta": "Estadual Floresta",
    "estadualSprint": "Estadual Sprint",
    "municipalFloresta": "Municipal Floresta",
    "municipalSprint": "Municipal Sprint",
}

ABA_ESTADUAL_POR_COMPETICAO: dict[str, str] = {
    "CCO": "estadualFloresta",
    "CCOS": "estadualSprint",
}

ABA_MUNICIPAL_POR_MODALIDADE: dict[str, str] = {
    "FLORESTA": "municipalFloresta",
    "SPRINT": "municipalSprint",
}

MODALIDADE_MUNICIPAL_POR_COMPETICAO: dict[str, str] = {
    "CCO": "FLORESTA",
    "CCOS": "SPRINT",
}


@dataclass(frozen=True)
class RegistroEnquadramentoCBO:
    """Linha validada da tabela principal de enquadramento etário CBO."""

    cbo: int
    atleta: str
    clube: str
    categoriaEstadual: str
    categoriaCBO: str
    status: str
    observacao: str = ""


@dataclass(frozen=True)
class ParticipacaoMunicipalCBO:
    """Participação validada de atleta em Eventos Municipais válidos (ROP 21.4)."""

    cbo: int
    categoriaCBO: str
    etapas: tuple[int, int, int, int]
    modalidade: str = "FLORESTA"
    atleta: str = ""
    clube: str = ""
    categoriaRegional: str = ""


@dataclass(frozen=True)
class EtapaMunicipalCBO:
    """Metadados descritivos de uma etapa de Evento Municipal válido (ROP 21.4)."""

    modalidade: str
    numero: int
    data: str
    local: str
    descricao: str
    clubeOrganizador: str = ""


@dataclass(frozen=True)
class EnquadramentoCBO:
    """Conjunto validado do arquivo `enquadramentoCBO.md`."""

    registros: tuple[RegistroEnquadramentoCBO, ...]
    municipais: tuple[ParticipacaoMunicipalCBO, ...] = ()
    etapasMunicipais: tuple[EtapaMunicipalCBO, ...] = ()


@dataclass(frozen=True)
class LinhaRankingCBO:
    """Linha consolidada de atleta na tabela do modelo ROP 21.5.5."""

    cbo: int
    atleta: str
    clube: str
    federacao: str
    categoriaEstadual: str
    categoriaCBO: str
    pontosEtapas: dict[int, Decimal]
    etapasDescartadas: frozenset[int]
    etapasVoluntario: frozenset[int]
    etapasParticipadas: frozenset[int]
    esTotal: Decimal
    colocacaoEstadualReposicionada: int
    pontosClassEstadual: int
    emEtapas: tuple[int, int, int, int]
    emTotal: int
    pontosEnviadosCBO: int
    posicaoRankingEstadual: int
    empateEstadual: bool = False


@dataclass(frozen=True)
class ItemAuditoriaRankingCBO:
    """Registro não incluído na tabela principal (pendência ou exclusão normativa)."""

    cbo: int
    atleta: str
    clube: str
    categoriaEstadual: str
    categoriaCBO: str
    status: str
    observacao: str


@dataclass(frozen=True)
class EtapaRankingCBO:
    """Metadados descritivos de uma etapa/percurso estadual apurado no Ranking CBO."""

    numero: int
    codigoPlanilha: str
    descricao: str
    data: str
    local: str
    clubeOrganizador: str = ""


@dataclass(frozen=True)
class ResultadoRankingCBO:
    """Resultado completo e auditável da geração do Ranking Nacional CBO."""

    ano: int
    competicao: str
    modalidade: str
    numerosEtapas: tuple[int, ...]
    descarteAplicado: bool
    percursosSomatorioFinal: int
    validoRop2115: bool
    linhasPorCategoria: dict[str, tuple[LinhaRankingCBO, ...]]
    auditoria: tuple[ItemAuditoriaRankingCBO, ...]
    pendenciasAbertas: tuple[ItemAuditoriaRankingCBO, ...]
    totalAtletasOK: int
    etapas: tuple[EtapaRankingCBO, ...] = ()


@dataclass(frozen=True)
class LinhaAbaRankingCBO:
    """Linha padronizada de entrega CBO com as 7 colunas oficiais."""

    classificacao: int
    cbo: int
    atleta: str
    clube: str
    categoriaRegional: str
    categoriaNacional: str
    pontosRanking: int


@dataclass(frozen=True)
class AbaRankingCBO:
    """Conteúdo consolidado de uma aba da planilha anual do Ranking CBO."""

    nomeAba: str
    rotuloModalidade: str
    tituloCompeticao: str
    etapas: tuple[EtapaRankingCBO, ...]
    linhas: tuple[LinhaAbaRankingCBO, ...]
    descarteAplicado: bool = False
    percursosSomatorioFinal: int = 0
    validoRop2115: bool = True
    resultadoEstadual: ResultadoRankingCBO | None = None


@dataclass(frozen=True)
class ResultadoAnualRankingCBO:
    """Consolidação anual completa (CCO, CCOS e municipais) para entrega à CBO."""

    ano: int
    abas: tuple[AbaRankingCBO, ...]
    auditoria: tuple[ItemAuditoriaRankingCBO, ...]
    pendenciasAbertas: tuple[ItemAuditoriaRankingCBO, ...]
    abasOmitidas: tuple[str, ...]


def normalizarTextoCategoria(texto: str) -> str:
    """Remove acentos, normaliza espaços e converte para maiúsculas."""
    decomposed = unicodedata.normalize("NFKD", texto.strip().upper())
    semAcentos = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(semAcentos.split())


def ehCategoriaRankingCBO(categoria: str) -> bool:
    """Indica se a categoria estadual é competitiva de grau A ou B elegível à tabela ROP 21.5.5.

    ROP 21.3 e 21.5: contempla exclusivamente categorias competitivas de grau A e B,
    excluindo Novatos (N), Elite (E), Acompanhadas (HN1..3/DN1..3) e percursos Abertos.
    """
    limpa = categoria.strip()
    if not limpa or ehCategoriaSemPontuacao(limpa):
        return False
    norm = normalizarTextoCategoria(limpa)
    if norm.startswith(("H ", "D ")):
        partes = norm.split()
        return len(partes) >= 3 and partes[-1] in ("A", "B")
    return bool(_PADRAO_CATEGORIA_ESTADUAL_DIRETA.match(norm))


def calcularPontosEstadualCBO(colocacao: int) -> int:
    """Retorna a pontuação do Ranking Nacional para a colocação estadual (ROP 21.5.1)."""
    if colocacao < 1:
        raise ValueError(f"Colocação estadual deve ser positiva: {colocacao}")
    if colocacao <= len(TABELA_PONTOS_ESTADUAL_CBO):
        return TABELA_PONTOS_ESTADUAL_CBO[colocacao - 1]
    return PONTOS_ESTADUAL_CBO_A_PARTIR_27


def calcularPontosMunicipais(etapasEm: Sequence[int]) -> tuple[tuple[int, int, int, int], int]:
    """Calcula a pontuação em Eventos Municipais (ROP 21.4.1: 5 pontos/etapa, até 4 etapas, teto 20)."""
    valores = list(etapasEm[:MAX_ETAPAS_MUNICIPAIS])
    while len(valores) < MAX_ETAPAS_MUNICIPAIS:
        valores.append(0)
    for v in valores:
        if v not in (0, PONTOS_POR_ETAPA_MUNICIPAL):
            raise ValueError(
                f"Pontuação de etapa municipal deve ser 0 ou {PONTOS_POR_ETAPA_MUNICIPAL} (ROP 21.4.1): {v}"
            )
    tuplaEtapas = (valores[0], valores[1], valores[2], valores[3])
    total = min(MAX_PONTOS_MUNICIPAIS, sum(tuplaEtapas))
    return (tuplaEtapas, total)


def chaveOrdenacaoCategoriaCBO(categoriaCBO: str) -> tuple[str, int, str]:
    """Ordena categorias padrão CBO por sexo (D, H), faixa etária crescente e grau (A antes de B)."""
    norm = categoriaCBO.strip().upper()
    m = _PADRAO_CATEGORIA_ESTADUAL_DIRETA.match(norm)
    if not m:
        return ("Z", 999, norm)
    sexo, idadeStr, grau = m.groups()
    return (sexo, int(idadeStr), grau)


def _vetorDesempateEstadual(
    ficha: ClassificacaoAtletaCategoria,
    numerosEtapas: Sequence[int],
) -> tuple[Decimal, ...]:
    notasReversas = tuple(ficha.etapas[et].pontosFinais for et in reversed(numerosEtapas))
    return (ficha.pontuacaoTotal, *notasReversas)


def _ordenarFichasReposicionadas(
    fichas: list[ClassificacaoAtletaCategoria],
    numerosEtapas: Sequence[int],
) -> None:
    """Preserva a ordem relativa estadual dentro da mesma categoria e usa notas reversas entre categorias."""
    # Se todas vêm da mesma categoria estadual, a ordem estadual (`colocacaoFinal`) já reflete inclusive
    # eventual resolução formal (`posicoesOficiais`); caso contrário, ordena por pontuação e notas reversas.
    categoriasOrigem = {f.categoria for f in fichas}
    if len(categoriasOrigem) <= 1:
        fichas.sort(key=lambda f: (f.colocacaoFinal, f.cbo))
        return

    fichas.sort(
        key=lambda f: (_vetorDesempateEstadual(f, numerosEtapas), -f.colocacaoFinal, -f.cbo),
        reverse=True,
    )


def _estanEmpatadasNoEstadual(
    anterior: ClassificacaoAtletaCategoria,
    atual: ClassificacaoAtletaCategoria,
    numerosEtapas: Sequence[int],
) -> bool:
    if _vetorDesempateEstadual(anterior, numerosEtapas) != _vetorDesempateEstadual(atual, numerosEtapas):
        return False
    if anterior.categoria == atual.categoria:
        return anterior.empateNaoResolvido and atual.empateNaoResolvido
    return True


def calcularRankingCBO(
    ano: int,
    competicao: str,
    resultadoApuracao: dict[str, Any],
    enquadramento: EnquadramentoCBO,
    *,
    federacaoPorClube: dict[int, str] | None = None,
) -> ResultadoRankingCBO:
    """Reposiciona categorias aglutinadas (ROP 32.4.1) e calcula o Ranking Nacional CBO (ROP 21.5).

    Regras aplicadas:
    - ROP 21.1.5 e 32.2: verifica se o somatório final possui ao menos 3 percursos.
    - ROP 21.3 e 21.5: considera apenas categorias competitivas de grau A e B.
    - ROP 21.1.4: exige atleta filiado à CBO (`cbo < 100000` e `clubeFiliadoCBO == True`).
    - ROP 2.11: exclui atletas marcados como `EXCLUIDO_ROP_2_11`.
    - ROP 32.4.1: reposiciona aglutinadas mantendo ordem relativa estadual.
    - ROP 19.6: empates recebem a mesma colocação e deixam vaga a seguinte.
    - ROP 21.4.1 e 21.5.1: aplica tabela 40..11/10 e soma Eventos Municipais válidos.
    """
    siglaComp = competicao.strip().upper()
    modalidade = MODALIDADE_POR_COMPETICAO.get(siglaComp, siglaComp)
    etapasOrdenadas = sorted(resultadoApuracao["etapas"], key=lambda e: int(e["numeroEtapa"]))
    numerosEtapas = tuple(int(e["numeroEtapa"]) for e in etapasOrdenadas)
    etapasResumo = tuple(
        EtapaRankingCBO(
            numero=int(e["numeroEtapa"]),
            codigoPlanilha=f"ES {int(e['numeroEtapa'])}ª etapa",
            descricao=str(e.get("descricao") or ""),
            data=str(e.get("data") or ""),
            local=str(e.get("local") or ""),
            clubeOrganizador=str(e.get("clubeOrganizadorSigla") or ""),
        )
        for e in etapasOrdenadas
    )
    descarteAplicado = bool(resultadoApuracao.get("descarteAplicado", False))
    percursosSomatorioFinal = max(0, len(numerosEtapas) - (1 if descarteAplicado else 0))
    validoRop2115 = percursosSomatorioFinal >= MINIMO_PERCURSOS_SOMATORIO_ROP_21_1_5

    mapaFederacao: dict[int, str] = {}
    for clubeInfo in resultadoApuracao.get("classificacaoClubes", []):
        if "clubeId" in clubeInfo and clubeInfo.get("federacaoSigla"):
            mapaFederacao[int(clubeInfo["clubeId"])] = str(clubeInfo["federacaoSigla"])
    if federacaoPorClube:
        for cid, fed in federacaoPorClube.items():
            if fed:
                mapaFederacao[int(cid)] = str(fed)

    registrosPorChave: dict[tuple[int, str], RegistroEnquadramentoCBO] = {
        (reg.cbo, normalizarTextoCategoria(reg.categoriaEstadual)): reg
        for reg in enquadramento.registros
    }
    modalidadeMun = MODALIDADE_MUNICIPAL_POR_COMPETICAO.get(siglaComp, "FLORESTA")
    municipaisPorChave: dict[tuple[int, str], ParticipacaoMunicipalCBO] = {
        (m.cbo, m.categoriaCBO.strip().upper()): m
        for m in enquadramento.municipais
        if m.modalidade.strip().upper() == modalidadeMun
    }

    fichasPorCat: dict[str, list[ClassificacaoAtletaCategoria]] = resultadoApuracao["fichasPorCategoria"]
    fichasPorCategoriaCBO: dict[str, list[ClassificacaoAtletaCategoria]] = {}
    auditoria: list[ItemAuditoriaRankingCBO] = []
    pendenciasAbertas: list[ItemAuditoriaRankingCBO] = []

    for cat in sorted(fichasPorCat.keys()):
        if not ehCategoriaRankingCBO(cat):
            continue
        catNorm = normalizarTextoCategoria(cat)
        for ficha in fichasPorCat[cat]:
            if not (ficha.categoriaValidaFinal and ficha.pontuacaoTotal > 0):
                continue

            reg = registrosPorChave.get((ficha.cbo, catNorm))
            if reg is None:
                itemAusente = ItemAuditoriaRankingCBO(
                    cbo=ficha.cbo,
                    atleta=ficha.nome,
                    clube=ficha.clubeSigla,
                    categoriaEstadual=ficha.categoria,
                    categoriaCBO="",
                    status="PENDENTE_SISCBO",
                    observacao="Atleta elegível A/B ausente em enquadramentoCBO",
                )
                auditoria.append(itemAusente)
                pendenciasAbertas.append(itemAusente)
                continue

            if reg.status != "OK":
                itemNaoOk = ItemAuditoriaRankingCBO(
                    cbo=ficha.cbo,
                    atleta=ficha.nome,
                    clube=ficha.clubeSigla,
                    categoriaEstadual=ficha.categoria,
                    categoriaCBO=reg.categoriaCBO,
                    status=reg.status,
                    observacao=reg.observacao,
                )
                auditoria.append(itemNaoOk)
                if reg.status in STATUS_PENDENTES_BLOQUEANTES:
                    pendenciasAbertas.append(itemNaoOk)
                continue

            if not ficha.clubeFiliadoCBO:
                auditoria.append(
                    ItemAuditoriaRankingCBO(
                        cbo=ficha.cbo,
                        atleta=ficha.nome,
                        clube=ficha.clubeSigla,
                        categoriaEstadual=ficha.categoria,
                        categoriaCBO=reg.categoriaCBO,
                        status="EXCLUIDO_NAO_FILIADO",
                        observacao="Clube sem filiação à CBO (ROP 21.1.4)",
                    )
                )
                continue

            if not atletaFiliadoCBO(ficha.cbo):
                itemProv = ItemAuditoriaRankingCBO(
                    cbo=ficha.cbo,
                    atleta=ficha.nome,
                    clube=ficha.clubeSigla,
                    categoriaEstadual=ficha.categoria,
                    categoriaCBO=reg.categoriaCBO,
                    status="PENDENTE_SISCBO",
                    observacao="CBO provisório (>= 100000) não pode pontuar sem unificação (ROP 21.1.4)",
                )
                auditoria.append(itemProv)
                pendenciasAbertas.append(itemProv)
                continue

            fichasPorCategoriaCBO.setdefault(reg.categoriaCBO, []).append(ficha)

    linhasPorCategoria: dict[str, tuple[LinhaRankingCBO, ...]] = {}
    totalAtletasOK = 0

    for catCBO in sorted(fichasPorCategoriaCBO.keys(), key=chaveOrdenacaoCategoriaCBO):
        fichas = fichasPorCategoriaCBO[catCBO]
        _ordenarFichasReposicionadas(fichas, numerosEtapas)

        # Atribui colocação estadual reposicionada com regra de empate da ROP 19.6.
        colocacoesReposicionadas: list[int] = []
        empatesFlags: list[bool] = []
        for idx, ficha in enumerate(fichas):
            if idx > 0 and _estanEmpatadasNoEstadual(fichas[idx - 1], ficha, numerosEtapas):
                colocacoesReposicionadas.append(colocacoesReposicionadas[idx - 1])
                empatesFlags[idx - 1] = True
                empatesFlags.append(True)
            else:
                colocacoesReposicionadas.append(idx + 1)
                empatesFlags.append(False)

        linhasPreliminares: list[LinhaRankingCBO] = []
        for ficha, colocEst, empatou in zip(fichas, colocacoesReposicionadas, empatesFlags, strict=True):
            pontosClassEst = calcularPontosEstadualCBO(colocEst)
            regMun = municipaisPorChave.get((ficha.cbo, catCBO))
            emEtapas, emTotal = calcularPontosMunicipais(regMun.etapas if regMun is not None else ())
            pontosEnviados = pontosClassEst + emTotal

            pontosEtapas = {et: ficha.etapas[et].pontosFinais for et in numerosEtapas}
            etapasDescartadas = frozenset(et for et in numerosEtapas if ficha.etapas[et].descartada)
            etapasVoluntario = frozenset(et for et in numerosEtapas if ficha.etapas[et].atuouComoVoluntario)
            etapasParticipadas = frozenset(
                et
                for et in numerosEtapas
                if ficha.etapas[et].inscrito or ficha.etapas[et].atuouComoVoluntario or ficha.etapas[et].ajustadoOficial
            )

            linhasPreliminares.append(
                LinhaRankingCBO(
                    cbo=ficha.cbo,
                    atleta=ficha.nome,
                    clube=ficha.clubeSigla,
                    federacao=mapaFederacao.get(ficha.clubeId, ""),
                    categoriaEstadual=ficha.categoria,
                    categoriaCBO=catCBO,
                    pontosEtapas=pontosEtapas,
                    etapasDescartadas=etapasDescartadas,
                    etapasVoluntario=etapasVoluntario,
                    etapasParticipadas=etapasParticipadas,
                    esTotal=ficha.pontuacaoTotal,
                    colocacaoEstadualReposicionada=colocEst,
                    pontosClassEstadual=pontosClassEst,
                    emEtapas=emEtapas,
                    emTotal=emTotal,
                    pontosEnviadosCBO=pontosEnviados,
                    posicaoRankingEstadual=0,
                    empateEstadual=empatou,
                )
            )

        # Ordena por Pontos Enviados à CBO decrescente, usando colocação estadual reposicionada no desempate.
        linhasOrdenadas = sorted(
            linhasPreliminares,
            key=lambda linha: (-linha.pontosEnviadosCBO, linha.colocacaoEstadualReposicionada, linha.cbo),
        )
        linhasFinais: list[LinhaRankingCBO] = []
        for idx, linha in enumerate(linhasOrdenadas):
            if (
                idx > 0
                and linhasOrdenadas[idx - 1].pontosEnviadosCBO == linha.pontosEnviadosCBO
                and linhasOrdenadas[idx - 1].colocacaoEstadualReposicionada == linha.colocacaoEstadualReposicionada
            ):
                posRanking = linhasFinais[idx - 1].posicaoRankingEstadual
            else:
                posRanking = idx + 1
            linhasFinais.append(replace(linha, posicaoRankingEstadual=posRanking))

        linhasPorCategoria[catCBO] = tuple(linhasFinais)
        totalAtletasOK += len(linhasFinais)

    return ResultadoRankingCBO(
        ano=ano,
        competicao=siglaComp,
        modalidade=modalidade,
        numerosEtapas=numerosEtapas,
        descarteAplicado=descarteAplicado,
        percursosSomatorioFinal=percursosSomatorioFinal,
        validoRop2115=validoRop2115,
        linhasPorCategoria=linhasPorCategoria,
        auditoria=tuple(auditoria),
        pendenciasAbertas=tuple(pendenciasAbertas),
        totalAtletasOK=totalAtletasOK,
        etapas=etapasResumo,
    )


def _resolverEtapasRankingCBO(resultado: ResultadoRankingCBO) -> tuple[EtapaRankingCBO, ...]:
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


def consolidarRankingAnualCBO(
    ano: int,
    resultadosEstaduais: Sequence[tuple[ResultadoRankingCBO, str]],
    *,
    enquadramento: EnquadramentoCBO | None = None,
) -> ResultadoAnualRankingCBO:
    """Consolida os resultados anuais da CBO por aba (`estadualFloresta`, `estadualSprint`, `municipalFloresta`, `municipalSprint`).

    Regras aplicadas (ROP 2026):
    - ROP 21.4.3 e 21.5.4: separa os resultados por âmbito (Estadual/Municipal) e modalidade (Floresta/Sprint),
      omitindo abas sem competições ou participações válidas no ano.
    - ROP 21.5.1 e 32.4.1: nas abas estaduais, usa a colocação estadual reposicionada e a pontuação da tabela
      `40..11/10` (`pontosClassEstadual`).
    - ROP 21.4.1 e 19.6: nas abas municipais, soma as participações em Eventos Municipais válidos (`5` pontos/etapa,
      teto `20`) e ranqueia por categoria CBO preservando empates.
    """
    abasPorNome: dict[str, AbaRankingCBO] = {}
    auditoria: list[ItemAuditoriaRankingCBO] = []
    pendencias: list[ItemAuditoriaRankingCBO] = []

    for res, tituloComp in resultadosEstaduais:
        auditoria.extend(res.auditoria)
        pendencias.extend(res.pendenciasAbertas)

        siglaComp = res.competicao.strip().upper()
        nomeAba = ABA_ESTADUAL_POR_COMPETICAO.get(siglaComp)
        if nomeAba is None:
            raise ValueError(f"Competição estadual não suportada para aba CBO: {res.competicao!r}")
        if res.totalAtletasOK == 0:
            continue

        linhasAba: list[LinhaAbaRankingCBO] = []
        for catCBO in sorted(res.linhasPorCategoria.keys(), key=chaveOrdenacaoCategoriaCBO):
            itensOrdenados = sorted(
                res.linhasPorCategoria[catCBO],
                key=lambda item: (item.colocacaoEstadualReposicionada, item.cbo),
            )
            for item in itensOrdenados:
                linhasAba.append(
                    LinhaAbaRankingCBO(
                        classificacao=item.colocacaoEstadualReposicionada,
                        cbo=item.cbo,
                        atleta=item.atleta,
                        clube=item.clube,
                        categoriaRegional=item.categoriaEstadual,
                        categoriaNacional=item.categoriaCBO,
                        pontosRanking=item.pontosClassEstadual,
                    )
                )

        abasPorNome[nomeAba] = AbaRankingCBO(
            nomeAba=nomeAba,
            rotuloModalidade=ROTULO_ABA_RANKING_CBO[nomeAba],
            tituloCompeticao=tituloComp,
            etapas=_resolverEtapasRankingCBO(res),
            linhas=tuple(linhasAba),
            descarteAplicado=res.descarteAplicado,
            percursosSomatorioFinal=res.percursosSomatorioFinal,
            validoRop2115=res.validoRop2115,
            resultadoEstadual=res,
        )

    if enquadramento is not None:
        regPorCboCat: dict[tuple[int, str], RegistroEnquadramentoCBO] = {}
        regPorCbo: dict[int, RegistroEnquadramentoCBO] = {}
        for reg in enquadramento.registros:
            catKey = reg.categoriaCBO.strip().upper()
            if catKey:
                regPorCboCat.setdefault((reg.cbo, catKey), reg)
            regPorCbo.setdefault(reg.cbo, reg)

        for modKey in ("FLORESTA", "SPRINT"):
            participacoesComTotal: list[tuple[ParticipacaoMunicipalCBO, int]] = []
            for m in enquadramento.municipais:
                if m.modalidade.strip().upper() != modKey:
                    continue
                _, emTotal = calcularPontosMunicipais(m.etapas)
                if emTotal > 0:
                    participacoesComTotal.append((m, emTotal))

            if not participacoesComTotal:
                continue

            porCat: dict[str, list[tuple[ParticipacaoMunicipalCBO, int]]] = {}
            for m, emTotal in participacoesComTotal:
                porCat.setdefault(m.categoriaCBO.strip().upper(), []).append((m, emTotal))

            linhasMun: list[LinhaAbaRankingCBO] = []
            for catCBO in sorted(porCat.keys(), key=chaveOrdenacaoCategoriaCBO):
                grupo = sorted(porCat[catCBO], key=lambda par: (-par[1], par[0].cbo))
                classificacoes: list[int] = []
                for idx, (_, emTotal) in enumerate(grupo):
                    if idx > 0 and emTotal == grupo[idx - 1][1]:
                        classificacoes.append(classificacoes[idx - 1])
                    else:
                        classificacoes.append(idx + 1)

                for (m, emTotal), classif in zip(grupo, classificacoes, strict=True):
                    regRef = regPorCboCat.get((m.cbo, catCBO)) or regPorCbo.get(m.cbo)
                    atleta = m.atleta.strip() or (regRef.atleta if regRef is not None else "")
                    clube = m.clube.strip() or (regRef.clube if regRef is not None else "")
                    catRegional = (
                        m.categoriaRegional.strip()
                        or (regRef.categoriaEstadual if regRef is not None else "")
                        or catCBO
                    )
                    linhasMun.append(
                        LinhaAbaRankingCBO(
                            classificacao=classif,
                            cbo=m.cbo,
                            atleta=atleta,
                            clube=clube,
                            categoriaRegional=catRegional,
                            categoriaNacional=catCBO,
                            pontosRanking=emTotal,
                        )
                    )

            etapasMod = sorted(
                (e for e in enquadramento.etapasMunicipais if e.modalidade.strip().upper() == modKey),
                key=lambda e: e.numero,
            )
            if etapasMod:
                etapasAba = tuple(
                    EtapaRankingCBO(
                        numero=e.numero,
                        codigoPlanilha=f"EM {e.numero}ª etapa",
                        descricao=e.descricao,
                        data=e.data,
                        local=e.local,
                        clubeOrganizador=e.clubeOrganizador,
                    )
                    for e in etapasMod
                )
            else:
                etapasAba = tuple(
                    EtapaRankingCBO(
                        numero=i,
                        codigoPlanilha=f"EM {i}ª etapa",
                        descricao="",
                        data="",
                        local="",
                        clubeOrganizador="",
                    )
                    for i in range(1, MAX_ETAPAS_MUNICIPAIS + 1)
                    if any(m.etapas[i - 1] > 0 for m, _ in participacoesComTotal)
                )

            nomeAba = ABA_MUNICIPAL_POR_MODALIDADE[modKey]
            nomeModalidade = "Floresta" if modKey == "FLORESTA" else "Sprint"
            abasPorNome[nomeAba] = AbaRankingCBO(
                nomeAba=nomeAba,
                rotuloModalidade=ROTULO_ABA_RANKING_CBO[nomeAba],
                tituloCompeticao=f"Eventos Municipais {nomeModalidade} — {ano}",
                etapas=etapasAba,
                linhas=tuple(linhasMun),
                descarteAplicado=False,
                percursosSomatorioFinal=len(etapasAba),
                validoRop2115=True,
                resultadoEstadual=None,
            )

    abasOrdenadas = tuple(abasPorNome[nome] for nome in ABAS_RANKING_CBO if nome in abasPorNome)
    abasOmitidas = tuple(nome for nome in ABAS_RANKING_CBO if nome not in abasPorNome)

    return ResultadoAnualRankingCBO(
        ano=ano,
        abas=abasOrdenadas,
        auditoria=tuple(auditoria),
        pendenciasAbertas=tuple(pendencias),
        abasOmitidas=abasOmitidas,
    )
