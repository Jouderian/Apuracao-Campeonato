# -*- coding: utf-8 -*-
"""Estatísticas de participação de uma edição do CCO, para a apresentação anual (spec apresentacao-anual).

Funções puras sobre os JSON higienizados (`carregarDadosDoAno`, percursos, parciais) e o `voluntariosCCO.md` já
lido. O resultado é informativo: não altera pontuação, descarte, desempate nem clubes.
"""
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from src.motorCalculo.pontuacao import CATEGORIAS_ACOMPANHADAS, STATUS_SEM_PARTICIPACAO, ehCategoriaSemPontuacao

SEXO_HOMEM, SEXO_DAMA = 1, 2
POSTO_CHEGADA = 999
SEM_CLUBE = "Sem clube"

ELITE, ALFA, BRAVO, NOVATO = "Elite", "Alfa", "Bravo", "Novato"
ACOMPANHADAS, ABERTO, OUTROS = "Acompanhadas", "Aberto", "Outros"
ORDEM_NIVEIS = (ELITE, ALFA, BRAVO, NOVATO, ACOMPANHADAS, ABERTO, OUTROS)
LETRA_NIVEL = {"E": ELITE, "A": ALFA, "B": BRAVO, "N": NOVATO}


@dataclass(frozen=True)
class EtapaResumo:
    numero: int
    data: str
    local: str
    organizador: str
    arbitro: str | None
    inscritos: int
    competiram: int


@dataclass(frozen=True)
class GrupoSexo:
    """Contagem de atletas de um grupo (clube ou nível), separada por sexo."""

    nome: str
    homens: int
    damas: int
    semSexo: int

    @property
    def total(self) -> int:
        return self.homens + self.damas + self.semSexo


@dataclass(frozen=True)
class PercursosEtapa:
    numero: int
    quantidade: int
    metrosSomados: int
    maiorMetros: int
    postos: int | None


@dataclass(frozen=True)
class VoluntariosEtapa:
    numero: int
    nomes: tuple[str, ...]


@dataclass(frozen=True)
class EstatisticasEdicao:
    ano: int
    etapas: tuple[EtapaResumo, ...]
    atletas: int
    inscricoes: int
    participacoes: int
    categorias: int
    clubes: tuple[GrupoSexo, ...]
    federacoes: tuple[str, ...]
    niveis: tuple[GrupoSexo, ...]
    frequencia: tuple[tuple[int, int], ...]
    percursos: tuple[PercursosEtapa, ...]
    voluntarios: tuple[VoluntariosEtapa, ...]
    totalVoluntarios: int
    voluntariosPorClube: tuple[tuple[str, int], ...]

    @property
    def homens(self) -> int:
        return sum(c.homens for c in self.clubes)

    @property
    def damas(self) -> int:
        return sum(c.damas for c in self.clubes)

    @property
    def semSexo(self) -> int:
        return sum(c.semSexo for c in self.clubes)

    @property
    def mediaPorEtapa(self) -> Decimal:
        """Participações efetivas ÷ etapas, arredondada para o inteiro, com a metade para cima."""
        if not self.etapas:
            return Decimal(0)
        return (Decimal(self.participacoes) / Decimal(len(self.etapas))).quantize(Decimal("1"), ROUND_HALF_UP)

    @property
    def clubesComAtletas(self) -> int:
        return sum(1 for c in self.clubes if c.nome != SEM_CLUBE)

    @property
    def atletasSemClube(self) -> int:
        return sum(c.total for c in self.clubes if c.nome == SEM_CLUBE)

    @property
    def atletasTodasEtapas(self) -> int:
        return dict(self.frequencia).get(len(self.etapas), 0)

    @property
    def convocacoes(self) -> int:
        return sum(len(v.nomes) for v in self.voluntarios)


@dataclass(frozen=True)
class IndicadorComparado:
    nome: str
    valores: tuple[Decimal, ...]


def nivelDaCategoria(categoria: str) -> str:
    """Nível pela letra final da categoria (E, A, B, N); acompanhadas e aberto ficam em grupos próprios."""
    limpa = categoria.strip()
    if limpa.upper() in CATEGORIAS_ACOMPANHADAS or "ACOMPANHAD" in limpa.upper():
        return ACOMPANHADAS
    if ehCategoriaSemPontuacao(limpa):
        return ABERTO
    letra = re.search(r"([EABN])$", limpa)
    return LETRA_NIVEL[letra.group(1)] if letra else OUTROS


def ehSemClube(sigla: str | None) -> bool:
    """Inscrição avulsa (`INDIV`, `Individual`, `INDIVIDUAL`) ou sem sigla."""
    return not sigla or sigla.strip().upper().startswith("INDIV")


def _participou(registro: dict[str, Any]) -> bool:
    return registro["statusCodigo"] not in STATUS_SEM_PARTICIPACAO


def _chaveAtleta(registro: dict[str, Any], unificacoes: dict[int, int]) -> int | str:
    cbo = registro.get("cbo")
    if isinstance(cbo, int):
        return unificacoes.get(cbo, cbo)
    return f"nome:{registro.get('nome', '')}"


def _contarPorSexo(nome: str, sexos: Sequence[Any]) -> GrupoSexo:
    homens = sum(1 for s in sexos if s == SEXO_HOMEM)
    damas = sum(1 for s in sexos if s == SEXO_DAMA)
    return GrupoSexo(nome, homens, damas, len(sexos) - homens - damas)


def _resumirPercursos(
    percursos: dict[str, Any] | None, parciais: dict[str, Any] | None, etapaPorCompeticao: dict[int, int]
) -> tuple[PercursosEtapa, ...]:
    if not percursos:
        return ()
    usados = {v["percursoId"] for v in percursos["categoriaPercurso"]}
    postosPorPercurso: dict[int, set[int]] | None = None
    if parciais:
        postosPorPercurso = {
            p["percursoId"]: {posto["codigoPosto"] for posto in p["postos"] if posto["codigoPosto"] != POSTO_CHEGADA}
            for p in parciais["percursos"]
        }
    porEtapa: dict[int, list[dict[str, Any]]] = {}
    for percurso in percursos["percursos"]:
        etapa = etapaPorCompeticao.get(percurso["competitionId"])
        if etapa is not None and percurso["percursoId"] in usados:
            porEtapa.setdefault(etapa, []).append(percurso)
    resumo = []
    for etapa in sorted(porEtapa):
        lista = porEtapa[etapa]
        distancias = [p["distanciaM"] or 0 for p in lista]
        postos: int | None = None
        if postosPorPercurso is not None:
            codigos: set[int] = set()
            for p in lista:
                codigos.update(postosPorPercurso.get(p["percursoId"], set()))
            postos = len(codigos) or None
        resumo.append(PercursosEtapa(etapa, len(lista), sum(distancias), max(distancias), postos))
    return tuple(resumo)


def calcularEstatisticas(
    ano: int,
    dadosHelga: dict[str, Any],
    voluntarios: dict[str, Any] | None = None,
    percursos: dict[str, Any] | None = None,
    parciais: dict[str, Any] | None = None,
) -> EstatisticasEdicao:
    """Calcula as estatísticas de participação da edição (definições na spec apresentacao-anual)."""
    voluntarios = voluntarios or {}
    unificacoes = {u["cboProvisorio"]: u["cboOficial"] for u in voluntarios.get("unificacoesCbo", [])}
    arbitros = {a["etapa"]: a["nome"] for a in voluntarios.get("arbitros", [])}
    federacaoPorClube = {c["clubeId"]: c.get("federacaoSigla") for c in dadosHelga["clubes"]}

    registros = dadosHelga["registrosEtapas"]
    efetivos = sorted((r for r in registros if _participou(r)), key=lambda r: r["etapa"])

    etapas = tuple(
        EtapaResumo(
            numero=e["numeroEtapa"],
            data=e.get("data", ""),
            local=e.get("local", ""),
            organizador=e.get("clubeOrganizadorSigla", ""),
            arbitro=arbitros.get(e["numeroEtapa"]),
            inscritos=sum(1 for r in registros if r["etapa"] == e["numeroEtapa"]),
            competiram=sum(1 for r in efetivos if r["etapa"] == e["numeroEtapa"]),
        )
        for e in sorted(dadosHelga["etapas"], key=lambda e: e["numeroEtapa"])
    )

    ultimo: dict[int | str, dict[str, Any]] = {}
    etapasDoAtleta: dict[int | str, set[int]] = {}
    for r in efetivos:   # em ordem de etapa: o último registro é o da última etapa corrida
        chave = _chaveAtleta(r, unificacoes)
        ultimo[chave] = r
        etapasDoAtleta.setdefault(chave, set()).add(r["etapa"])

    sexosPorClube: dict[str, list[Any]] = {}
    sexosPorNivel: dict[str, list[Any]] = {}
    federacoes: set[str] = set()
    for r in ultimo.values():
        clube = SEM_CLUBE if ehSemClube(r.get("clubeSigla")) else r["clubeSigla"]
        sexosPorClube.setdefault(clube, []).append(r.get("sexo"))
        sexosPorNivel.setdefault(nivelDaCategoria(r["categoria"]), []).append(r.get("sexo"))
        federacao = federacaoPorClube.get(r.get("clubeId"))
        if federacao:
            federacoes.add(federacao)

    clubes = sorted(
        (_contarPorSexo(nome, sexos) for nome, sexos in sexosPorClube.items()),
        key=lambda g: (g.nome == SEM_CLUBE, -g.total, g.nome.upper()),
    )
    niveis = tuple(_contarPorSexo(n, sexosPorNivel[n]) for n in ORDEM_NIVEIS if n in sexosPorNivel)
    quantasEtapas = [len(s) for s in etapasDoAtleta.values()]
    frequencia = tuple((n, quantasEtapas.count(n)) for n in range(1, len(etapas) + 1))

    etapaPorCompeticao = {e["competitionId"]: e["numeroEtapa"] for e in dadosHelga["etapas"] if "competitionId" in e}
    perfis = dadosHelga.get("perfisAtletas", {})
    # O leitor do Markdown também lista os árbitros convocados como voluntários; aqui entram só os voluntários.
    convocados = [v for v in voluntarios.get("voluntarios", []) if v.get("funcao", "voluntario") == "voluntario"]
    nomesPorEtapa: dict[int, list[str]] = {}
    cbosVoluntarios: dict[int, str] = {}
    for v in convocados:
        nomesPorEtapa.setdefault(v["etapa"], []).append(v["nome"])
        cbo = unificacoes.get(v["cbo"], v["cbo"])
        perfil = perfis.get(str(cbo)) or perfis.get(str(v["cbo"])) or {}
        cbosVoluntarios[cbo] = SEM_CLUBE if ehSemClube(perfil.get("clubeSigla")) else perfil["clubeSigla"]
    porClube: dict[str, int] = {}
    for sigla in cbosVoluntarios.values():
        porClube[sigla] = porClube.get(sigla, 0) + 1

    return EstatisticasEdicao(
        ano=ano,
        etapas=etapas,
        atletas=len(ultimo),
        inscricoes=len(registros),
        participacoes=len(efetivos),
        categorias=len({r["categoria"] for r in efetivos}),
        clubes=tuple(clubes),
        federacoes=tuple(sorted(federacoes, key=lambda f: (f != "FECORI", f))),
        niveis=niveis,
        frequencia=frequencia,
        percursos=_resumirPercursos(percursos, parciais, etapaPorCompeticao),
        voluntarios=tuple(VoluntariosEtapa(n, tuple(nomesPorEtapa[n])) for n in sorted(nomesPorEtapa)),
        totalVoluntarios=len(cbosVoluntarios),
        voluntariosPorClube=tuple(sorted(porClube.items(), key=lambda item: (-item[1], item[0].upper()))),
    )


def compararEdicoes(edicoes: Sequence[EstatisticasEdicao]) -> tuple[IndicadorComparado, ...]:
    """Indicadores lado a lado, na ordem das edições recebidas (do ano mais antigo ao mais recente)."""
    def linha(nome: str, valores: Sequence[int | Decimal]) -> IndicadorComparado:
        return IndicadorComparado(nome, tuple(Decimal(v) for v in valores))

    return (
        linha("Etapas", [len(e.etapas) for e in edicoes]),
        linha("Atletas que competiram", [e.atletas for e in edicoes]),
        linha("Homens", [e.homens for e in edicoes]),
        linha("Damas", [e.damas for e in edicoes]),
        linha("Inscrições", [e.inscricoes for e in edicoes]),
        linha("Participações efetivas", [e.participacoes for e in edicoes]),
        linha("Média de atletas por etapa", [e.mediaPorEtapa for e in edicoes]),
        linha("Atletas em todas as etapas", [e.atletasTodasEtapas for e in edicoes]),
        linha("Clubes com atletas", [e.clubesComAtletas for e in edicoes]),
    )


def variacaoPercentual(anterior: Decimal, atual: Decimal) -> Decimal | None:
    """Variação de `anterior` para `atual` em %, inteira e com a metade para cima; None se `anterior` for zero."""
    if anterior == 0:
        return None
    return ((atual - anterior) * 100 / anterior).quantize(Decimal("1"), ROUND_HALF_UP)
