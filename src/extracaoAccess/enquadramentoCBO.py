# -*- coding: utf-8 -*-
"""Leitor/validador do enquadramento etário CBO (`enquadramentoCBO<competicao>.md`) e
pré-preenchedor local (planilha SISCBO ou ODBC), preservando a ADR-003 (sem ano de nascimento nos versionados).
"""
from dataclasses import dataclass
from datetime import date, datetime
import json
import os
import re
# Uso restrito ao executável fixo do Windows PowerShell, sem shell (ADR-004).
import subprocess  # nosec B404
from typing import Any
import warnings

from openpyxl import load_workbook

from src.extracaoAccess.validarEntrada import (
    CAMPOS_PROIBIDOS,
    EntradaInvalidaError,
    TAMANHO_MAXIMO_TEXTO,
)
from src.motorCalculo.pontuacao import (
    ClassificacaoAtletaCategoria,
    atletaFiliadoCBO,
)
from src.motorCalculo.rankingCBO import (
    EnquadramentoCBO,
    PADRAO_CATEGORIA_CBO_AB,
    ParticipacaoMunicipalCBO,
    RegistroEnquadramentoCBO,
    STATUS_ENQUADRAMENTO_VALIDOS,
    ehCategoriaRankingCBO,
    normalizarTextoCategoria,
)

_PADRAO_CATEGORIA_ESTADUAL_DIRETA = re.compile(r"^([HD])(\d{2})([AB])$")

_CAMPOS_PROIBIDOS_ENQUADRAMENTO: frozenset[str] = CAMPOS_PROIBIDOS | frozenset({
    "idade",
    "age",
    "nomedamae",
    "validadeseguro",
    "atualizacaodados",
})

_FAIXAS_AGLUTINADAS: dict[str, tuple[int, ...]] = {
    "INFANT": (12,),
    "JUVEN": (14, 16, 18),
    "JUNIOR": (20,),
    "ADULTO": (21,),
    "MASTER": (35, 40),
    "SENIOR": (45, 50),
    "VET": (55, 60),
}


@dataclass(frozen=True)
class AjusteEnquadramentoCBO:
    """Adequação manual/formal de categoria CBO preservada em regenerações."""

    cbo: int
    categoriaEstadual: str
    categoriaCBO: str
    motivo: str


@dataclass(frozen=True)
class RegistroFiliadoPlanilha:
    """Dados mínimos lidos em memória da planilha SISCBO (nunca serializados em disco)."""

    cbo: int
    nomeNormalizado: str
    anoNascimento: int | None
    situacao: str
    clube: str


def _normalizarTexto(texto: str) -> str:
    return normalizarTextoCategoria(texto)


def _normalizarIdentificador(texto: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _normalizarTexto(texto).lower())


def obterFaixasCategoriaEstadual(categoria: str) -> tuple[str, tuple[int, ...], str]:
    """Retorna `(sexo, faixasEtarias, grau)` para uma categoria competitiva A/B.

    Lança `ValueError` para categorias fora do escopo A/B (N, E, Acompanhada, Aberta).
    """
    if not ehCategoriaRankingCBO(categoria):
        raise ValueError(f"Categoria fora do escopo A/B da ROP 21.5.5: {categoria!r}")
    norm = _normalizarTexto(categoria)
    mDireta = _PADRAO_CATEGORIA_ESTADUAL_DIRETA.match(norm)
    if mDireta:
        sexo, idadeStr, grau = mDireta.groups()
        return (sexo, (int(idadeStr),), grau)

    partes = norm.split()
    sexo = partes[0]
    grau = partes[-1]
    chave = " ".join(partes[1:-1])
    if chave not in _FAIXAS_AGLUTINADAS:
        raise ValueError(f"Categoria estadual não reconhecida para reposicionamento CBO: {categoria!r}")
    return (sexo, _FAIXAS_AGLUTINADAS[chave], grau)


def faixaNaturalCBO(idade: int) -> int:
    """Retorna a faixa etária padrão CBO natural do atleta no ano-calendário (ROP 2.1.3, 2.2 e 2.3)."""
    if idade <= 10:
        return 10
    if idade <= 12:
        return 12
    if idade <= 14:
        return 14
    if idade <= 16:
        return 16
    if idade <= 18:
        return 18
    if idade <= 20:
        return 20
    if idade < 35:
        return 21
    return min(95, (idade // 5) * 5)


def faixaPermitidaPorIdade(idade: int, faixaCBO: int) -> bool:
    """Verifica se um atleta com `idade` no ano-calendário pode competir na `faixaCBO` (ROP 2.2 e 2.3)."""
    if idade <= 20:
        return idade <= faixaCBO <= 21
    return 21 <= faixaCBO <= idade


def derivarEnquadramentoPorIdade(
    anoCompeticao: int,
    anoNascimento: int | None,
    categoriaEstadual: str,
) -> tuple[str, str, str]:
    """Deriva `(categoriaCBO, status, observacao)` sem expor o ano de nascimento (ADR-013).

    Critério (ROP 2.2, 2.3, 2.11 e 32.4.1):
    - Se a faixa natural do atleta pertencer às faixas da categoria estadual, usa a faixa natural.
    - Se o atleta competiu fora da faixa natural nos termos permitidos pelas regras 2.2/2.3,
      adota a faixa padrão CBO mais próxima da idade atual dentro da categoria estadual disputada.
    - Se nenhuma faixa da categoria for permitida para a idade, retorna `EXCLUIDO_ROP_2_11`.
    """
    sexo, faixas, grau = obterFaixasCategoriaEstadual(categoriaEstadual)
    if anoNascimento is None:
        if len(faixas) == 1:
            cat = f"{sexo}{faixas[0]}{grau}"
            if PADRAO_CATEGORIA_CBO_AB.match(cat):
                return (cat, "PENDENTE_SISCBO", "Sem ano de nascimento na fonte local; confirmar idade no SISCBO (ROP 2.11)")
        return ("", "PENDENTE_SISCBO", "Sem ano de nascimento na fonte local; consultar SISCBO")

    idade = anoCompeticao - anoNascimento
    permitidas = [f for f in faixas if faixaPermitidaPorIdade(idade, f)]
    if not permitidas:
        return (
            "",
            "EXCLUIDO_ROP_2_11",
            "Competiu fora dos limites de idade permitidos (ROP 2.2, 2.3 e 2.11)",
        )

    natural = faixaNaturalCBO(idade)
    if natural in permitidas:
        cat = f"{sexo}{natural}{grau}"
        if not PADRAO_CATEGORIA_CBO_AB.match(cat):
            return ("", "EXCLUIDO_ROP_2_11", f"Categoria CBO resultante inexistente na tabela ROP 2.1.3: {cat}")
        return (cat, "OK", "")

    # Utiliza a faixa mais próxima da idade atual dentro da categoria estadual disputada.
    faixaEscolhida = min(permitidas, key=lambda f: (abs(natural - f), -f))
    cat = f"{sexo}{faixaEscolhida}{grau}"
    if not PADRAO_CATEGORIA_CBO_AB.match(cat):
        return ("", "EXCLUIDO_ROP_2_11", f"Categoria CBO resultante inexistente na tabela ROP 2.1.3: {cat}")

    if len(faixas) > 1:
        return (cat, "OK", "Faixa mais próxima na aglutinada (ROP 2.2/2.3)")
    return (cat, "OK", "Categoria permitida pelas regras ROP 2.2/2.3")


def _validarTextoCelula(origem: str, texto: str) -> str:
    limpo = texto.strip()
    if len(limpo) > TAMANHO_MAXIMO_TEXTO:
        raise EntradaInvalidaError(f"{origem}: texto excede {TAMANHO_MAXIMO_TEXTO} caracteres")
    if any(ord(c) < 32 for c in limpo):
        raise EntradaInvalidaError(f"{origem}: texto contém caractere de controle")
    return limpo


def _validarCabecalhoSemDadosPessoais(origem: str, celulas: list[str]) -> None:
    for cel in celulas:
        ident = _normalizarIdentificador(cel)
        for proibido in _CAMPOS_PROIBIDOS_ENQUADRAMENTO:
            if proibido in ident:
                raise EntradaInvalidaError(
                    f"{origem}: coluna proibida detectada ({cel!r}); ADR-003 veda dados pessoais/idade no Markdown"
                )


def _limparCelulaMarkdown(texto: str) -> str:
    return texto.replace("|", "/").replace("\r", " ").replace("\n", " ").strip()


def _analisarEnquadramentoCBOMarkdown(
    textoMd: str,
) -> tuple[list[RegistroEnquadramentoCBO], list[AjusteEnquadramentoCBO], list[ParticipacaoMunicipalCBO]]:
    """Analisa e valida as seções de `enquadramentoCBO.md` sem aplicar sobrescritas."""
    registros: list[RegistroEnquadramentoCBO] = []
    ajustes: list[AjusteEnquadramentoCBO] = []
    municipais: list[ParticipacaoMunicipalCBO] = []
    chavesVistas: set[tuple[int, str]] = set()
    chavesAjustesVistas: set[tuple[int, str]] = set()
    chavesMunicipaisVistas: set[tuple[int, str]] = set()

    secao = "principal"
    cabecalhoPrincipalVisto = False
    cabecalhoAjustesVisto = False
    cabecalhoMunicipalVisto = False

    for numLinha, linha in enumerate(textoMd.splitlines(), start=1):
        limpa = linha.strip()
        if limpa.startswith("## "):
            titulo = _normalizarTexto(limpa[3:])
            if "MUNICIP" in titulo or "ROP 21.4" in titulo:
                secao = "municipais"
                cabecalhoMunicipalVisto = False
            elif "AJUST" in titulo:
                secao = "ajustes"
                cabecalhoAjustesVisto = False
            else:
                secao = "principal"
            continue

        if not limpa.startswith("|"):
            continue
        if re.match(r"^\|[\s:|-]+\|?$", limpa):
            continue

        celulas = [c.strip() for c in limpa.strip("|").split("|")]
        origem = f"linha {numLinha}"
        for c in celulas:
            _validarTextoCelula(origem, c)

        if secao == "principal":
            primeira = _normalizarIdentificador(celulas[0])
            if not cabecalhoPrincipalVisto and primeira == "cbo":
                _validarCabecalhoSemDadosPessoais(origem, celulas)
                esperadas = ["cbo", "atleta", "clube", "categoriaestadual", "categoriacbo", "status", "observacao"]
                encontradas = [_normalizarIdentificador(c) for c in celulas[:7]]
                if len(celulas) < 6 or encontradas[:6] != esperadas[:6]:
                    raise EntradaInvalidaError(
                        f"{origem}: cabeçalho esperado '| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |'"
                    )
                cabecalhoPrincipalVisto = True
                continue

            if len(celulas) < 6:
                raise EntradaInvalidaError(f"{origem}: linha da tabela principal com menos de 6 colunas")

            try:
                cbo = int(celulas[0])
            except ValueError as erro:
                raise EntradaInvalidaError(f"{origem}: CBO inválido ({celulas[0]!r})") from erro
            if cbo <= 0:
                raise EntradaInvalidaError(f"{origem}: CBO deve ser positivo ({cbo})")

            atleta = celulas[1]
            clube = celulas[2]
            categoriaEstadual = celulas[3]
            categoriaCBO = celulas[4].strip().upper()
            status = celulas[5].strip().upper()
            observacao = celulas[6].strip() if len(celulas) >= 7 else ""

            if not atleta or not categoriaEstadual:
                raise EntradaInvalidaError(f"{origem}: atleta e categoria estadual são obrigatórios")
            if status not in STATUS_ENQUADRAMENTO_VALIDOS:
                raise EntradaInvalidaError(f"{origem}: status inválido {status!r}")
            if status == "OK" and not PADRAO_CATEGORIA_CBO_AB.match(categoriaCBO):
                raise EntradaInvalidaError(
                    f"{origem}: categoria CBO inválida para status OK ({categoriaCBO!r})"
                )
            if status != "OK" and categoriaCBO and not PADRAO_CATEGORIA_CBO_AB.match(categoriaCBO):
                raise EntradaInvalidaError(f"{origem}: categoria CBO inválida ({categoriaCBO!r})")

            chave = (cbo, _normalizarTexto(categoriaEstadual))
            if chave in chavesVistas:
                raise EntradaInvalidaError(
                    f"{origem}: registro duplicado para CBO {cbo} em {categoriaEstadual!r}"
                )
            chavesVistas.add(chave)

            registros.append(
                RegistroEnquadramentoCBO(
                    cbo=cbo,
                    atleta=atleta,
                    clube=clube,
                    categoriaEstadual=categoriaEstadual,
                    categoriaCBO=categoriaCBO,
                    status=status,
                    observacao=observacao,
                )
            )
            continue

        if secao == "ajustes":
            primeiraAjuste = _normalizarIdentificador(celulas[0])
            if not cabecalhoAjustesVisto and primeiraAjuste == "cbo":
                _validarCabecalhoSemDadosPessoais(origem, celulas)
                esperadasAj = ["cbo", "categoriaestadual", "categoriacbo"]
                encontradasAj = [_normalizarIdentificador(c) for c in celulas[:3]]
                if len(celulas) < 4 or encontradasAj != esperadasAj:
                    raise EntradaInvalidaError(
                        f"{origem}: cabeçalho esperado '| CBO | Categoria Estadual | Categoria CBO | Motivo / Decisão |'"
                    )
                cabecalhoAjustesVisto = True
                continue

            if len(celulas) < 4:
                raise EntradaInvalidaError(
                    f"{origem}: tabela de ajustes exige 4 colunas (CBO, Categoria Estadual, Categoria CBO, Motivo / Decisão)"
                )

            try:
                cboAjuste = int(celulas[0])
            except ValueError as erro:
                raise EntradaInvalidaError(f"{origem}: CBO inválido na seção de ajustes ({celulas[0]!r})") from erro
            if cboAjuste <= 0:
                raise EntradaInvalidaError(f"{origem}: CBO deve ser positivo na seção de ajustes ({cboAjuste})")

            catEstAjuste = celulas[1].strip()
            catCBOAjuste = celulas[2].strip().upper()
            motivoAjuste = celulas[3].strip()
            if not catEstAjuste or not motivoAjuste:
                raise EntradaInvalidaError(
                    f"{origem}: categoria estadual e motivo/decisão são obrigatórios na seção de ajustes"
                )
            if not PADRAO_CATEGORIA_CBO_AB.match(catCBOAjuste):
                raise EntradaInvalidaError(
                    f"{origem}: categoria CBO inválida na seção de ajustes ({catCBOAjuste!r})"
                )

            chaveAjuste = (cboAjuste, _normalizarTexto(catEstAjuste))
            if chaveAjuste in chavesAjustesVistas:
                raise EntradaInvalidaError(
                    f"{origem}: ajuste duplicado para CBO {cboAjuste} em {catEstAjuste!r}"
                )
            chavesAjustesVistas.add(chaveAjuste)

            ajustes.append(
                AjusteEnquadramentoCBO(
                    cbo=cboAjuste,
                    categoriaEstadual=catEstAjuste,
                    categoriaCBO=catCBOAjuste,
                    motivo=motivoAjuste,
                )
            )
            continue

        # Seção de Eventos Municipais Válidos (ROP 21.4)
        primeiraMun = _normalizarIdentificador(celulas[0])
        if not cabecalhoMunicipalVisto and primeiraMun == "cbo":
            _validarCabecalhoSemDadosPessoais(origem, celulas)
            cabecalhoMunicipalVisto = True
            continue

        if len(celulas) < 6:
            raise EntradaInvalidaError(f"{origem}: tabela municipal exige 6 colunas (CBO, Categoria CBO, Etapa 1..4)")

        try:
            cboMun = int(celulas[0])
        except ValueError as erro:
            raise EntradaInvalidaError(f"{origem}: CBO inválido na seção municipal ({celulas[0]!r})") from erro
        if cboMun <= 0 or not atletaFiliadoCBO(cboMun):
            raise EntradaInvalidaError(f"{origem}: apenas atletas filiados (< 100000) pontuam em municipais (CBO {cboMun})")

        catCBOMun = celulas[1].strip().upper()
        if not PADRAO_CATEGORIA_CBO_AB.match(catCBOMun):
            raise EntradaInvalidaError(f"{origem}: categoria CBO inválida na seção municipal ({catCBOMun!r})")

        etapasLista: list[int] = []
        for idxEt in range(2, 6):
            bruto = celulas[idxEt].strip() or "0"
            try:
                pts = int(bruto)
            except ValueError as erro:
                raise EntradaInvalidaError(f"{origem}: pontuação municipal inválida ({bruto!r})") from erro
            if pts not in (0, 5):
                raise EntradaInvalidaError(
                    f"{origem}: etapa municipal deve valer 0 ou 5 pontos pela ROP 21.4.1 (recebido {pts})"
                )
            etapasLista.append(pts)

        chaveMun = (cboMun, catCBOMun)
        if chaveMun in chavesMunicipaisVistas:
            raise EntradaInvalidaError(f"{origem}: entrada municipal duplicada para CBO {cboMun} ({catCBOMun})")
        chavesMunicipaisVistas.add(chaveMun)

        municipais.append(
            ParticipacaoMunicipalCBO(
                cbo=cboMun,
                categoriaCBO=catCBOMun,
                etapas=(etapasLista[0], etapasLista[1], etapasLista[2], etapasLista[3]),
            )
        )

    if not cabecalhoPrincipalVisto:
        raise EntradaInvalidaError("Tabela principal '| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |' ausente")

    return registros, ajustes, municipais


def lerEnquadramentoCBOMarkdown(textoMd: str) -> EnquadramentoCBO:
    """Lê e valida o Markdown `enquadramentoCBO.md`, aplicando os ajustes manuais.

    Recusa colunas de dados pessoais (ADR-003), status desconhecidos, categorias CBO inválidas
    e registros duplicados.
    """
    registros, ajustes, municipais = _analisarEnquadramentoCBOMarkdown(textoMd)
    if ajustes:
        mapaAjustes = {(a.cbo, _normalizarTexto(a.categoriaEstadual)): a for a in ajustes}
        registrosFinais: list[RegistroEnquadramentoCBO] = []
        for reg in registros:
            ajuste = mapaAjustes.get((reg.cbo, _normalizarTexto(reg.categoriaEstadual)))
            if ajuste is not None:
                registrosFinais.append(
                    RegistroEnquadramentoCBO(
                        cbo=reg.cbo,
                        atleta=reg.atleta,
                        clube=reg.clube,
                        categoriaEstadual=reg.categoriaEstadual,
                        categoriaCBO=ajuste.categoriaCBO,
                        status="OK",
                        observacao=f"Ajuste manual: {ajuste.motivo}",
                    )
                )
            else:
                registrosFinais.append(reg)
        registros = registrosFinais

    return EnquadramentoCBO(registros=tuple(registros), municipais=tuple(municipais))


def lerPlanilhaFiliadosCBO(
    caminhoXlsx: str,
) -> tuple[dict[int, RegistroFiliadoPlanilha], dict[str, list[RegistroFiliadoPlanilha]]]:
    """Lê apenas em memória o CBO, nome normalizado, ano de nascimento e situação da planilha SISCBO.

    Nunca grava ou retorna CPF, e-mail, nome da mãe ou dia/mês de nascimento (ADR-003).
    """
    porCbo: dict[int, RegistroFiliadoPlanilha] = {}
    porNome: dict[str, list[RegistroFiliadoPlanilha]] = {}

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        wb = load_workbook(caminhoXlsx, read_only=True, data_only=True)
        try:
            nomeAba = "filiados" if "filiados" in wb.sheetnames else wb.sheetnames[0]
            ws = wb[nomeAba]
            linhas = ws.iter_rows(values_only=True)
            cabecalhoBruto = next(linhas, None)
            if cabecalhoBruto is None:
                raise ValueError(f"Planilha SISCBO vazia: {caminhoXlsx}")
            cabecalho = [_normalizarIdentificador(str(col or "")) for col in cabecalhoBruto]
            try:
                idxCbo = cabecalho.index("cbo")
                idxNome = cabecalho.index("nome")
                idxNasc = cabecalho.index("nascimento")
            except ValueError as erro:
                raise ValueError(
                    f"Planilha SISCBO sem colunas obrigatórias (CBO, Nome, nascimento): {caminhoXlsx}"
                ) from erro
            idxSit = cabecalho.index("situacao") if "situacao" in cabecalho else -1
            idxClube = cabecalho.index("clubes") if "clubes" in cabecalho else -1

            for row in linhas:
                if idxCbo >= len(row) or row[idxCbo] is None:
                    continue
                try:
                    cbo = int(str(row[idxCbo]).strip())
                except ValueError:
                    continue
                nome = str(row[idxNome] if idxNome < len(row) and row[idxNome] is not None else "").strip()
                nasc = row[idxNasc] if idxNasc < len(row) else None
                anoNasc = int(nasc.year) if isinstance(nasc, (date, datetime)) else None
                situacao = str(row[idxSit] if 0 <= idxSit < len(row) and row[idxSit] is not None else "").strip()
                clube = str(row[idxClube] if 0 <= idxClube < len(row) and row[idxClube] is not None else "").strip()
                reg = RegistroFiliadoPlanilha(
                    cbo=cbo,
                    nomeNormalizado=_normalizarTexto(nome),
                    anoNascimento=anoNasc,
                    situacao=situacao,
                    clube=clube,
                )
                porCbo[cbo] = reg
                if reg.nomeNormalizado:
                    porNome.setdefault(reg.nomeNormalizado, []).append(reg)
        finally:
            wb.close()

    return (porCbo, porNome)


def _caminhoPowerShell() -> str:
    raizWindows = os.environ.get("SystemRoot", r"C:\Windows")
    return os.path.join(raizWindows, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def extrairAnosNascimentoViaOdbc(caminhoMdb: str) -> dict[int, int]:
    """Lê `Code` e `YearOfBirth` de `Person` via ODBC local apenas em memória (ADR-013)."""
    psScript = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$dbq = $env:CCO_MDB_CAMINHO
$conn = New-Object System.Data.Odbc.OdbcConnection("Driver={Microsoft Access Driver (*.mdb, *.accdb)};Dbq=$dbq;ReadOnly=1;")
$conn.Open()
try {
    $cmd = $conn.CreateCommand()
    $cmd.CommandText = "SELECT Code, YearOfBirth FROM Person WHERE Code IS NOT NULL AND YearOfBirth IS NOT NULL"
    $da = New-Object System.Data.Odbc.OdbcDataAdapter($cmd)
    $dt = New-Object System.Data.DataTable
    [void]$da.Fill($dt)
    $mapa = @{}
    foreach ($r in $dt.Rows) {
        $cbo = [int]$r.Code
        $ano = [int]$r.YearOfBirth
        if ($cbo -gt 0 -and $ano -gt 1900) {
            $mapa["$cbo"] = $ano
        }
    }
    $mapa | ConvertTo-Json -Compress
} finally {
    $conn.Close()
}
"""
    ambiente = os.environ.copy()
    ambiente["CCO_MDB_CAMINHO"] = os.path.abspath(caminhoMdb)
    # Executável fixo do Windows, sem shell; caminho do banco via variável de ambiente.
    res = subprocess.run(  # noqa: S603  # nosec B603
        [_caminhoPowerShell(), "-NoProfile", "-NonInteractive", "-Command", psScript],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        env=ambiente,
    )
    bruto = res.stdout.strip()
    if not bruto:
        return {}
    mapaStr: dict[str, int] = json.loads(bruto)
    return {int(k): int(v) for k, v in mapaStr.items()}


def gerarEnquadramentoCBOMarkdown(
    ano: int,
    competicao: str,
    edicao: str,
    resultadoApuracao: dict[str, Any],
    *,
    filiadosPorCbo: dict[int, RegistroFiliadoPlanilha] | None = None,
    filiadosPorNome: dict[str, list[RegistroFiliadoPlanilha]] | None = None,
    anosNascimentoOdbc: dict[int, int] | None = None,
    textoExistente: str | None = None,
) -> str:
    """Gera o conteúdo Markdown de `enquadramentoCBO.md` sem incluir ano de nascimento.

    Quando `textoExistente` é informado, preserva registros de outros eventos do mesmo ano,
    a seção `## Ajustes de Enquadramento CBO` (aplicando-os à tabela principal) e a seção
    `## Eventos Municipais Válidos (ROP 21.4)`.
    """
    registrosExistentes: list[RegistroEnquadramentoCBO] = []
    ajustesExistentes: list[AjusteEnquadramentoCBO] = []
    municipaisExistentes: list[ParticipacaoMunicipalCBO] = []
    if textoExistente:
        registrosExistentes, ajustesExistentes, municipaisExistentes = _analisarEnquadramentoCBOMarkdown(
            textoExistente
        )
    mapaAjustes = {(a.cbo, _normalizarTexto(a.categoriaEstadual)): a for a in ajustesExistentes}

    fichasPorCat: dict[str, list[ClassificacaoAtletaCategoria]] = resultadoApuracao["fichasPorCategoria"]
    fichasElegiveis: list[ClassificacaoAtletaCategoria] = []
    for cat in sorted(fichasPorCat.keys()):
        if not ehCategoriaRankingCBO(cat):
            continue
        for f in fichasPorCat[cat]:
            if f.categoriaValidaFinal and f.pontuacaoTotal > 0:
                fichasElegiveis.append(f)

    registrosPorChave: dict[tuple[int, str], RegistroEnquadramentoCBO] = {
        (r.cbo, _normalizarTexto(r.categoriaEstadual)): r for r in registrosExistentes
    }

    for f in fichasElegiveis:
        if not f.clubeFiliadoCBO:
            catCBO = ""
            status = "EXCLUIDO_NAO_FILIADO"
            obs = "Clube sem filiação à CBO (ROP 21.1.4)"
        elif not atletaFiliadoCBO(f.cbo):
            catCBO = ""
            candidatos = (filiadosPorNome or {}).get(_normalizarTexto(f.nome), [])
            oficiais = [c for c in candidatos if atletaFiliadoCBO(c.cbo) and c.situacao.lower() == "ativa"]
            if len(oficiais) == 1:
                status = "PENDENTE_SISCBO"
                obs = f"CBO provisório; localizado CBO oficial {oficiais[0].cbo} ({oficiais[0].clube or f.clubeSigla}) no SISCBO — confirmar unificação (ROP 21.1.4)"
            elif len(oficiais) > 1:
                status = "PENDENTE_SISCBO"
                listaCbos = ", ".join(str(c.cbo) for c in oficiais)
                obs = f"CBO provisório; múltiplos homônimos no SISCBO ({listaCbos}) — confirmar (ROP 21.1.4)"
            elif filiadosPorNome is not None:
                status = "EXCLUIDO_NAO_FILIADO"
                obs = "Sem filiação oficial (< 100000) na lista exportada do SISCBO (ROP 21.1.4)"
            else:
                status = "PENDENTE_SISCBO"
                obs = "CBO provisório (>= 100000); confirmar regularização de filiação no SISCBO (ROP 21.1.4)"
        else:
            regSiscbo = filiadosPorCbo.get(f.cbo) if filiadosPorCbo is not None else None
            if filiadosPorCbo is not None and regSiscbo is None:
                catCBO = ""
                status = "EXCLUIDO_NAO_FILIADO"
                obs = "Não consta na lista exportada do SISCBO (ROP 21.1.4)"
            elif regSiscbo is not None and regSiscbo.situacao and regSiscbo.situacao.lower() != "ativa":
                catCBO = ""
                status = "EXCLUIDO_NAO_FILIADO"
                obs = f"Sem filiação ativa no SISCBO ({regSiscbo.situacao}; ROP 21.1.4)"
            else:
                anoNasc = regSiscbo.anoNascimento if regSiscbo is not None else None
                if anoNasc is None and anosNascimentoOdbc is not None:
                    anoNasc = anosNascimentoOdbc.get(f.cbo)
                catCBO, status, obs = derivarEnquadramentoPorIdade(ano, anoNasc, f.categoria)

        chave = (f.cbo, _normalizarTexto(f.categoria))
        registrosPorChave[chave] = RegistroEnquadramentoCBO(
            cbo=f.cbo,
            atleta=f.nome,
            clube=f.clubeSigla,
            categoriaEstadual=f.categoria,
            categoriaCBO=catCBO,
            status=status,
            observacao=obs,
        )

    linhasTabela: list[str] = []
    registrosOrdenados = sorted(
        registrosPorChave.values(),
        key=lambda r: (_normalizarTexto(r.categoriaEstadual), r.cbo),
    )
    for r in registrosOrdenados:
        ajuste = mapaAjustes.get((r.cbo, _normalizarTexto(r.categoriaEstadual)))
        catFinal = ajuste.categoriaCBO if ajuste is not None else r.categoriaCBO
        statusFinal = "OK" if ajuste is not None else r.status
        obsFinal = f"Ajuste manual: {ajuste.motivo}" if ajuste is not None else r.observacao
        linhasTabela.append(
            f"| {r.cbo} | {_limparCelulaMarkdown(r.atleta)} | {_limparCelulaMarkdown(r.clube)} "
            f"| {_limparCelulaMarkdown(r.categoriaEstadual)} | {catFinal} | {statusFinal} | {_limparCelulaMarkdown(obsFinal)} |"
        )

    linhasAjustes = [
        f"| {a.cbo} | {_limparCelulaMarkdown(a.categoriaEstadual)} | {a.categoriaCBO} | {_limparCelulaMarkdown(a.motivo)} |"
        for a in ajustesExistentes
    ]
    linhasMunicipais = [
        f"| {m.cbo} | {m.categoriaCBO} | {m.etapas[0]} | {m.etapas[1]} | {m.etapas[2]} | {m.etapas[3]} |"
        for m in municipaisExistentes
    ]

    cabecalhoDoc = [
        f"# Enquadramento Etário CBO — {ano}",
        "",
        f"Enquadramento auditável dos atletas das categorias competitivas **A** e **B** da temporada **{ano}** (atualizado via **{edicao}**) para envio ao Ranking Nacional da CBO (**ROP 21.4.3**, **21.5.4**, **32.4.1** e **ADR-013**).",
        "",
        "- **Privacidade (ADR-003):** este arquivo registra apenas a categoria padrão CBO derivada, sem ano ou data de nascimento.",
        "- **Critério ROP 2.2/2.3 vs. 32.4.1:** atletas em categoria aglutinada fora da faixa natural recebem a faixa padrão CBO **mais próxima da idade atual dentro da aglutinada disputada**.",
        "",
        "| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |",
        "| :---: | :--- | :---: | :--- | :---: | :---: | :--- |",
        *linhasTabela,
        "",
        "## Ajustes de Enquadramento CBO",
        "",
        "| CBO | Categoria Estadual | Categoria CBO | Motivo / Decisão |",
        "| :---: | :--- | :---: | :--- |",
        *linhasAjustes,
        "",
        "## Eventos Municipais Válidos (ROP 21.4)",
        "",
        "| CBO | Categoria CBO | Etapa 1 | Etapa 2 | Etapa 3 | Etapa 4 |",
        "| :---: | :---: | :---: | :---: | :---: | :---: |",
        *linhasMunicipais,
        "",
    ]
    return "\n".join(cabecalhoDoc)
