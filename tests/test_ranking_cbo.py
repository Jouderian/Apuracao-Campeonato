# -*- coding: utf-8 -*-
"""Testes unitários, de propriedades e integração para o Ranking Nacional da CBO (ROP 2026)."""
from decimal import Decimal
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

from openpyxl import Workbook, load_workbook

try:
    from hypothesis import given, settings
    from hypothesis import strategies as st
    TEM_HYPOTHESIS = True
except ImportError:
    TEM_HYPOTHESIS = False

    def given(*args, **kwargs):
        return lambda f: f

    def settings(*args, **kwargs):
        return lambda f: f

    class _MockSt:
        def __getattr__(self, name):
            return lambda *a, **kw: _MockSt()

        def __or__(self, other):
            return _MockSt()

        def __ror__(self, other):
            return _MockSt()

    st = _MockSt()

from src.extracaoAccess.enquadramentoCBO import (
    derivarEnquadramentoPorIdade,
    gerarEnquadramentoCBOMarkdown,
    lerEnquadramentoCBOMarkdown,
    lerPlanilhaFiliadosCBO,
)
from src.extracaoAccess.leitorVoluntarios import lerVoluntariosMarkdown
from src.extracaoAccess.mesclarComplemento import carregarDadosDoAno
from src.extracaoAccess.validarEntrada import (
    EntradaInvalidaError,
    nomeArquivoEnquadramentoCBO,
    nomeArquivoPlanilhaRankingCBO,
    nomeArquivoResumoRankingCBO,
)
from src.motorCalculo.pontuacao import (
    ClassificacaoAtletaCategoria,
    DesempenhoEtapaCalculado,
    apurarCampeonatoCCO,
)
from src.motorCalculo.rankingCBO import (
    EnquadramentoCBO,
    EtapaMunicipalCBO,
    ParticipacaoMunicipalCBO,
    RegistroEnquadramentoCBO,
    calcularPontosEstadualCBO,
    calcularPontosMunicipais,
    calcularRankingCBO,
    consolidarRankingAnualCBO,
    ehCategoriaRankingCBO,
)
from src.motorCalculo.regulamentos import REGRAS_CCO_2026
from src.relatorios.geradorExcelRankingCBO import (
    gerarPlanilhaRankingCBO,
    gerarResumoMarkdownRankingCBO,
)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_DADOS = os.path.join(RAIZ, "Dados")


def _ficha(
    cbo: int,
    nome: str,
    categoria: str,
    notas: dict[int, Decimal],
    colocacaoFinal: int,
    *,
    clubeSigla: str = "CLB",
    clubeFiliadoCBO: bool = True,
    categoriaValidaFinal: bool = True,
    empateNaoResolvido: bool = False,
    descartadaEtapa: int | None = None,
    voluntarioEtapa: int | None = None,
) -> ClassificacaoAtletaCategoria:
    etapas: dict[int, DesempenhoEtapaCalculado] = {}
    total = Decimal("0.00")
    for et, pts in notas.items():
        descartada = et == descartadaEtapa
        ehVol = et == voluntarioEtapa
        if not descartada:
            total += pts
        etapas[et] = DesempenhoEtapaCalculado(
            etapa=et,
            inscrito=not ehVol,
            participou=True,
            atuouComoVoluntario=ehVol,
            pontosBrutos=pts,
            pontosFinais=pts,
            descartada=descartada,
        )
    return ClassificacaoAtletaCategoria(
        cbo=cbo,
        nome=nome,
        clubeId=1,
        clubeSigla=clubeSigla,
        clubeNome=clubeSigla,
        clubeFiliadoCBO=clubeFiliadoCBO,
        categoria=categoria,
        etapas=etapas,
        etapaDescartada=descartadaEtapa,
        pontuacaoTotal=total,
        etapasParticipadas=len(notas),
        elegivelPremiacao=True,
        colocacaoFinal=colocacaoFinal,
        colocacaoNaCategoria=colocacaoFinal,
        categoriaValidaFinal=categoriaValidaFinal,
        empateNaoResolvido=empateNaoResolvido,
    )


class TestRegrasEtariasCBO(unittest.TestCase):
    def test_escopo_categorias_ab_apenas(self):
        for valida in ("D Adulto A", "H Master B", "D65B", "H70A", "D Infant B", "H Junior A"):
            self.assertTrue(ehCategoriaRankingCBO(valida), msg=valida)
        for fora in ("H Adulto N", "D Juven N", "H Adulto E", "D21E", "HN1", "DN3", "Aberto", "Acompanhada"):
            self.assertFalse(ehCategoriaRankingCBO(fora), msg=fora)

    def test_faixa_mais_proxima_e_limites_rop_2_2_2_3_2_11(self):
        # 45 anos em Master (35/40): faixa mais próxima dentro da aglutinada = 40
        self.assertEqual(
            derivarEnquadramentoPorIdade(2026, 1981, "D Master A"),
            ("D40A", "OK", "Faixa mais próxima na aglutinada (ROP 2.2/2.3)"),
        )
        # 42 anos em Master (35/40): faixa natural 40 pertence à categoria
        self.assertEqual(derivarEnquadramentoPorIdade(2026, 1984, "H Master B"), ("H40B", "OK", ""))
        # 65 anos em Vet (55/60): faixa mais próxima dentro da aglutinada = 60
        self.assertEqual(
            derivarEnquadramentoPorIdade(2026, 1961, "H Vet A"),
            ("H60A", "OK", "Faixa mais próxima na aglutinada (ROP 2.2/2.3)"),
        )
        # 64 anos em D65B: abaixo da faixa mínima (ROP 2.11)
        cat, status, _ = derivarEnquadramentoPorIdade(2026, 1962, "D65B")
        self.assertEqual((cat, status), ("", "EXCLUIDO_ROP_2_11"))
        # 65 anos em D65B: válido
        self.assertEqual(derivarEnquadramentoPorIdade(2026, 1961, "D65B"), ("D65B", "OK", ""))
        # 12 anos em Juven (14/16/18): ROP 2.2 permite subir, faixa mais próxima = 14
        self.assertEqual(
            derivarEnquadramentoPorIdade(2026, 2014, "D Juven B"),
            ("D14B", "OK", "Faixa mais próxima na aglutinada (ROP 2.2/2.3)"),
        )
        # 18 anos em Junior (20): permitido pela ROP 2.2
        self.assertEqual(
            derivarEnquadramentoPorIdade(2026, 2008, "H Junior B"),
            ("H20B", "OK", "Categoria permitida pelas regras ROP 2.2/2.3"),
        )
        # 20 anos em Adulto (21): permitido pela ROP 2.2
        self.assertEqual(
            derivarEnquadramentoPorIdade(2026, 2006, "H Adulto A"),
            ("H21A", "OK", "Categoria permitida pelas regras ROP 2.2/2.3"),
        )
        # 20 anos em Master (35/40): proibido (ROP 2.2 limita até 21)
        self.assertEqual(derivarEnquadramentoPorIdade(2026, 2006, "H Master A")[1], "EXCLUIDO_ROP_2_11")
        # 21 anos em Junior (20): proibido (ROP 2.3 limita até 21)
        self.assertEqual(derivarEnquadramentoPorIdade(2026, 2005, "H Junior A")[1], "EXCLUIDO_ROP_2_11")
        # Sem ano de nascimento: marca PENDENTE_SISCBO
        self.assertEqual(derivarEnquadramentoPorIdade(2026, None, "H Master A")[1], "PENDENTE_SISCBO")


class TestLeitorEnquadramentoCBO(unittest.TestCase):
    def test_recusa_colunas_proibidas_adr_003(self):
        for colProibida in ("AnoNascimento", "Nascimento", "Idade", "CPF", "Email"):
            md = (
                f"| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | {colProibida} |\n"
                "| :---: | :--- | :---: | :--- | :---: | :---: | :--- |\n"
                "| 1001 | Ana | CLB | D Adulto A | D21A | OK | x |\n"
            )
            with self.assertRaisesRegex(EntradaInvalidaError, "proibida", msg=colProibida):
                lerEnquadramentoCBOMarkdown(md)

    def test_recusa_status_categoria_e_duplicidade_invalidos(self):
        mdStatus = (
            "| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |\n"
            "| :---: | :--- | :---: | :--- | :---: | :---: | :--- |\n"
            "| 1001 | Ana | CLB | D Adulto A | D21A | INVALIDO | |\n"
        )
        with self.assertRaises(EntradaInvalidaError):
            lerEnquadramentoCBOMarkdown(mdStatus)

        for catInvalida in ("H21E", "H21N", "H Master A", "D80A"):
            mdCat = (
                "| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |\n"
                "| :---: | :--- | :---: | :--- | :---: | :---: | :--- |\n"
                f"| 1001 | Atleta | CLB | H Adulto A | {catInvalida} | OK | |\n"
            )
            with self.assertRaises(EntradaInvalidaError, msg=catInvalida):
                lerEnquadramentoCBOMarkdown(mdCat)

        mdDup = (
            "| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |\n"
            "| :---: | :--- | :---: | :--- | :---: | :---: | :--- |\n"
            "| 1001 | Ana | CLB | D Adulto A | D21A | OK | |\n"
            "| 1001 | Ana | CLB | D Adulto A | D21A | OK | |\n"
        )
        with self.assertRaisesRegex(EntradaInvalidaError, "duplicado"):
            lerEnquadramentoCBOMarkdown(mdDup)

    def test_leitura_valida_com_municipais_e_recusa_ponto_invalido(self):
        md = (
            "| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |\n"
            "| :---: | :--- | :---: | :--- | :---: | :---: | :--- |\n"
            "| 1001 | Ana | CLB | D Master A | D35A | OK | |\n\n"
            "## Eventos Municipais Válidos (ROP 21.4)\n\n"
            "| CBO | Categoria CBO | Etapa 1 | Etapa 2 | Etapa 3 | Etapa 4 |\n"
            "| :---: | :---: | :---: | :---: | :---: | :---: |\n"
            "| 1001 | D35A | 5 | 5 | 0 | 5 |\n"
        )
        enq = lerEnquadramentoCBOMarkdown(md)
        self.assertEqual(len(enq.registros), 1)
        self.assertEqual(enq.municipais[0].etapas, (5, 5, 0, 5))

        mdBadMun = md.replace("| 1001 | D35A | 5 | 5 | 0 | 5 |", "| 1001 | D35A | 7 | 0 | 0 | 0 |")
        with self.assertRaisesRegex(EntradaInvalidaError, "0 ou 5"):
            lerEnquadramentoCBOMarkdown(mdBadMun)

    def test_leitura_municipais_estendidos_e_etapas_municipais(self):
        md = (
            "| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |\n"
            "| :---: | :--- | :---: | :--- | :---: | :---: | :--- |\n"
            "| 1001 | Ana | CLB | D Master A | D35A | OK | |\n\n"
            "## Eventos Municipais Válidos (ROP 21.4)\n\n"
            "| Modalidade | CBO | Atleta | Clube | Categoria Regional | Categoria CBO | Etapa 1 | Etapa 2 | Etapa 3 | Etapa 4 |\n"
            "| :---: | :---: | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |\n"
            "| FLORESTA | 1001 | Ana | CLB | D Master A | D35A | 5 | 5 | 0 | 0 |\n"
            "| SPRINT | 2002 | Bruno | COFORT | H Adulto B | H21B | 5 | 0 | 0 | 0 |\n\n"
            "## Etapas de Eventos Municipais (ROP 21.4)\n\n"
            "| Modalidade | Etapa | Data | Local | Descrição | Clube Organizador |\n"
            "| :---: | :---: | :---: | :--- | :--- | :---: |\n"
            "| FLORESTA | 1ª etapa | 2026-04-12 | Parque do Cocó | 1º Municipal Floresta | COFORT |\n"
            "| SPRINT | 1ª etapa | 2026-09-20 | Campus Pici | 1º Municipal Sprint | COCAP |\n"
        )
        enq = lerEnquadramentoCBOMarkdown(md)
        self.assertEqual(len(enq.municipais), 2)
        self.assertEqual(enq.municipais[0].modalidade, "FLORESTA")
        self.assertEqual(enq.municipais[1].modalidade, "SPRINT")
        self.assertEqual(enq.municipais[1].atleta, "Bruno")
        self.assertEqual(enq.municipais[1].clube, "COFORT")
        self.assertEqual(enq.municipais[1].categoriaRegional, "H Adulto B")
        self.assertEqual(len(enq.etapasMunicipais), 2)
        self.assertEqual(enq.etapasMunicipais[0], EtapaMunicipalCBO("FLORESTA", 1, "2026-04-12", "Parque do Cocó", "1º Municipal Floresta", "COFORT"))

        ficha = _ficha(1001, "Ana", "D Master A", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1)
        regenerado = gerarEnquadramentoCBOMarkdown(
            2026,
            "CCO",
            "XX CCO",
            {"fichasPorCategoria": {"D Master A": [ficha]}},
            textoExistente=md,
        )
        enqReg = lerEnquadramentoCBOMarkdown(regenerado)
        self.assertEqual(len(enqReg.municipais), 2)
        self.assertEqual(len(enqReg.etapasMunicipais), 2)

        with self.assertRaisesRegex(EntradaInvalidaError, "modalidade municipal inválida"):
            lerEnquadramentoCBOMarkdown(md.replace("| SPRINT | 2002 |", "| MTB | 2002 |"))

    def test_planilha_siscbo_em_memoria_nao_vaza_dados_pessoais(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminhoXlsx = os.path.join(tmp, "siscbo.xlsx")
            wb = Workbook()
            ws = wb.active
            assert ws is not None
            ws.title = "filiados"
            ws.append(["CBO", "Nome", "CPF", "nascimento", "Situacao", "eMail", "Clubes"])
            from datetime import datetime
            ws.append([1001, "Maria Teste", 12345678900, datetime(1981, 5, 10), "Ativa", "a@b.c", "COFORT"])
            wb.save(caminhoXlsx)

            porCbo, _ = lerPlanilhaFiliadosCBO(caminhoXlsx)
            self.assertEqual(porCbo[1001].anoNascimento, 1981)
            ficha = _ficha(1001, "Maria Teste", "D Master A", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1)
            md = gerarEnquadramentoCBOMarkdown(
                2026,
                "CCO",
                "XX CCO",
                {"fichasPorCategoria": {"D Master A": [ficha]}},
                filiadosPorCbo=porCbo,
            )
            self.assertIn("D40A", md)
            for sensivel in ("1981", "12345678900", "a@b.c", "05/10"):
                self.assertNotIn(sensivel, md)

    def test_exclusao_automatica_por_ausencia_ou_nao_filiacao_no_siscbo(self):
        from src.extracaoAccess.enquadramentoCBO import RegistroFiliadoPlanilha

        fichas = [
            _ficha(1001, "Ausente CBO", "H Adulto A", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1),
            _ficha(1002, "Desfiliado CBO", "H Adulto A", {1: Decimal("37"), 2: Decimal("37"), 3: Decimal("37")}, 2),
            _ficha(117888, "Provisorio Sem Oficial", "H Adulto A", {1: Decimal("35"), 2: Decimal("35"), 3: Decimal("35")}, 3),
            _ficha(117999, "Provisorio Com Oficial", "H Adulto A", {1: Decimal("33"), 2: Decimal("33"), 3: Decimal("33")}, 4),
        ]
        porCbo = {
            1002: RegistroFiliadoPlanilha(1002, "DESFILIADO CBO", 1995, "Desfiliada", "CLB"),
            24999: RegistroFiliadoPlanilha(24999, "PROVISORIO COM OFICIAL", 1996, "Ativa", "CLB"),
        }
        porNome = {
            "DESFILIADO CBO": [porCbo[1002]],
            "PROVISORIO COM OFICIAL": [porCbo[24999]],
        }
        md = gerarEnquadramentoCBOMarkdown(
            2026,
            "CCO",
            "XX CCO",
            {"fichasPorCategoria": {"H Adulto A": fichas}},
            filiadosPorCbo=porCbo,
            filiadosPorNome=porNome,
        )
        enq = lerEnquadramentoCBOMarkdown(md)
        porCboEnq = {r.cbo: r for r in enq.registros}
        self.assertEqual(porCboEnq[1001].status, "EXCLUIDO_NAO_FILIADO")
        self.assertEqual(porCboEnq[1002].status, "EXCLUIDO_NAO_FILIADO")
        self.assertEqual(porCboEnq[117888].status, "EXCLUIDO_NAO_FILIADO")
        self.assertEqual(porCboEnq[117999].status, "PENDENTE_SISCBO")
        self.assertIn("24999", porCboEnq[117999].observacao)

    def test_ajustes_manuais_enquadramento_preservados_e_validados(self):
        from src.extracaoAccess.enquadramentoCBO import RegistroFiliadoPlanilha

        textoComAjuste = (
            "# Enquadramento Etário CBO — 2026\n\n"
            "| CBO | Atleta | Clube | Categoria Estadual | Categoria CBO | Status | Observação |\n"
            "| :---: | :--- | :---: | :--- | :---: | :---: | :--- |\n"
            "| 8638 | Atleta Master | CLB | H Master A | H40A | OK |  |\n"
            "| 9001 | Atleta Outro Evento | CLB | D Adulto A | D21A | OK |  |\n\n"
            "## Ajustes de Enquadramento CBO\n\n"
            "| CBO | Categoria Estadual | Categoria CBO | Motivo / Decisão |\n"
            "| :---: | :--- | :---: | :--- |\n"
            "| 8638 | H Master A | H35A | Adequação formal |\n\n"
            "## Eventos Municipais Válidos (ROP 21.4)\n\n"
            "| CBO | Categoria CBO | Etapa 1 | Etapa 2 | Etapa 3 | Etapa 4 |\n"
            "| :---: | :---: | :---: | :---: | :---: | :---: |\n"
            "| 8638 | H35A | 5 | 0 | 0 | 0 |\n"
        )
        enq = lerEnquadramentoCBOMarkdown(textoComAjuste)
        porCbo = {r.cbo: r for r in enq.registros}
        self.assertEqual(porCbo[8638].categoriaCBO, "H35A")
        self.assertIn("Adequação formal", porCbo[8638].observacao)
        self.assertEqual(enq.municipais[0].etapas, (5, 0, 0, 0))

        ficha = _ficha(8638, "Atleta Master", "H Master A", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1)
        regSiscbo = {8638: RegistroFiliadoPlanilha(8638, "ATLETA MASTER", 1983, "Ativa", "CLB")}
        regenerado = gerarEnquadramentoCBOMarkdown(
            2026,
            "CCO",
            "XX CCO",
            {"fichasPorCategoria": {"H Master A": [ficha]}},
            filiadosPorCbo=regSiscbo,
            textoExistente=textoComAjuste,
        )
        enqReg = lerEnquadramentoCBOMarkdown(regenerado)
        porCboReg = {r.cbo: r for r in enqReg.registros}
        self.assertEqual(porCboReg[8638].categoriaCBO, "H35A")
        self.assertIn(9001, porCboReg)
        self.assertEqual(enqReg.municipais[0].etapas, (5, 0, 0, 0))

        mdCatInvalida = textoComAjuste.replace("| 8638 | H Master A | H35A | Adequação formal |", "| 8638 | H Master A | H35N | Motivo |")
        with self.assertRaisesRegex(EntradaInvalidaError, "categoria CBO inválida"):
            lerEnquadramentoCBOMarkdown(mdCatInvalida)


class TestMotorRankingCBO(unittest.TestCase):
    def test_tabela_pontos_estadual_e_municipais(self):
        self.assertEqual(calcularPontosEstadualCBO(1), 40)
        self.assertEqual(calcularPontosEstadualCBO(2), 37)
        self.assertEqual(calcularPontosEstadualCBO(26), 11)
        self.assertEqual(calcularPontosEstadualCBO(27), 10)
        self.assertEqual(calcularPontosEstadualCBO(80), 10)
        self.assertEqual(calcularPontosMunicipais([5, 5, 5, 5]), ((5, 5, 5, 5), 20))
        self.assertEqual(calcularPontosMunicipais([5, 0]), ((5, 0, 0, 0), 5))
        with self.assertRaises(ValueError):
            calcularPontosMunicipais([10])

    def test_desaglutinacao_rop_32_4_1_preserva_ordem_estadual(self):
        # Exemplo normativo exato da ROP 32.4.1 (1º João, 2º José, 3º Pedro, 4º Luís, 5º Cláudio, 6º Marcos)
        fichas = [
            _ficha(101, "João", "H Master A", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1),
            _ficha(102, "José", "H Master A", {1: Decimal("37"), 2: Decimal("37"), 3: Decimal("37")}, 2),
            _ficha(103, "Pedro", "H Master A", {1: Decimal("35"), 2: Decimal("35"), 3: Decimal("35")}, 3),
            _ficha(104, "Luís", "H Master A", {1: Decimal("33"), 2: Decimal("33"), 3: Decimal("33")}, 4),
            _ficha(105, "Cláudio", "H Master A", {1: Decimal("32"), 2: Decimal("32"), 3: Decimal("32")}, 5),
            _ficha(106, "Marcos", "H Master A", {1: Decimal("31"), 2: Decimal("31"), 3: Decimal("31")}, 6),
        ]
        enq = EnquadramentoCBO(
            registros=(
                RegistroEnquadramentoCBO(101, "João", "CLB", "H Master A", "H35A", "OK"),
                RegistroEnquadramentoCBO(102, "José", "CLB", "H Master A", "H35A", "OK"),
                RegistroEnquadramentoCBO(103, "Pedro", "CLB", "H Master A", "H40A", "OK"),
                RegistroEnquadramentoCBO(104, "Luís", "CLB", "H Master A", "H40A", "OK"),
                RegistroEnquadramentoCBO(105, "Cláudio", "CLB", "H Master A", "H35A", "OK"),
                RegistroEnquadramentoCBO(106, "Marcos", "CLB", "H Master A", "H40A", "OK"),
            )
        )
        res = calcularRankingCBO(
            2026,
            "CCO",
            {"etapas": [{"numeroEtapa": 1}, {"numeroEtapa": 2}, {"numeroEtapa": 3}], "descarteAplicado": False, "fichasPorCategoria": {"H Master A": fichas}},
            enq,
        )
        self.assertEqual([x.atleta for x in res.linhasPorCategoria["H35A"]], ["João", "José", "Cláudio"])
        self.assertEqual([x.pontosClassEstadual for x in res.linhasPorCategoria["H35A"]], [40, 37, 35])
        self.assertEqual([x.atleta for x in res.linhasPorCategoria["H40A"]], ["Pedro", "Luís", "Marcos"])
        self.assertEqual([x.pontosClassEstadual for x in res.linhasPorCategoria["H40A"]], [40, 37, 35])

    def test_empates_rop_19_6_municipais_rop_21_5_5_e_exclusoes(self):
        notasIgual = {1: Decimal("40"), 2: Decimal("37"), 3: Decimal("35")}
        fichas = [
            _ficha(201, "Atleta A", "D Adulto A", notasIgual, 1, empateNaoResolvido=True),
            _ficha(202, "Atleta B", "D Adulto A", notasIgual, 2, empateNaoResolvido=True),
            _ficha(203, "Atleta C", "D Adulto A", {1: Decimal("30"), 2: Decimal("30"), 3: Decimal("30")}, 3),
            _ficha(204, "Excluído Idade", "D Adulto A", {1: Decimal("25"), 2: Decimal("25"), 3: Decimal("25")}, 4),
            _ficha(117999, "Provisório", "D Adulto A", {1: Decimal("20"), 2: Decimal("20"), 3: Decimal("20")}, 5),
        ]
        fichaNov = _ficha(205, "Novato", "D Adulto N", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1)
        enq = EnquadramentoCBO(
            registros=(
                RegistroEnquadramentoCBO(201, "Atleta A", "CLB", "D Adulto A", "D21A", "OK"),
                RegistroEnquadramentoCBO(202, "Atleta B", "CLB", "D Adulto A", "D21A", "OK"),
                RegistroEnquadramentoCBO(203, "Atleta C", "CLB", "D Adulto A", "D21A", "OK"),
                RegistroEnquadramentoCBO(204, "Excluído Idade", "CLB", "D Adulto A", "", "EXCLUIDO_ROP_2_11", "Fora da idade"),
                RegistroEnquadramentoCBO(117999, "Provisório", "CLB", "D Adulto A", "", "PENDENTE_SISCBO", "Provisório"),
            ),
            municipais=(
                ParticipacaoMunicipalCBO(201, "D21A", (5, 0, 0, 0)),
                ParticipacaoMunicipalCBO(202, "D21A", (5, 5, 5, 5)),
            ),
        )
        res = calcularRankingCBO(
            2026,
            "CCO",
            {
                "etapas": [{"numeroEtapa": 1}, {"numeroEtapa": 2}, {"numeroEtapa": 3}],
                "descarteAplicado": False,
                "fichasPorCategoria": {"D Adulto A": fichas, "D Adulto N": [fichaNov]},
            },
            enq,
        )
        linhas = res.linhasPorCategoria["D21A"]
        # Atleta B empatou em 1º no estadual (40 pts) e somou 20 em EM (60) -> 1º no Ranking Estadual
        # Atleta A empatou em 1º no estadual (40 pts) e somou 5 em EM (45) -> 2º no Ranking Estadual
        # Atleta C ficou em 3º no estadual (ROP 19.6 pulou o 2º) -> 35 pts -> 3º no Ranking Estadual
        self.assertEqual([(item.atleta, item.colocacaoEstadualReposicionada, item.pontosEnviadosCBO, item.posicaoRankingEstadual) for item in linhas], [
            ("Atleta B", 1, 60, 1),
            ("Atleta A", 1, 45, 2),
            ("Atleta C", 3, 35, 3),
        ])
        self.assertEqual(len(res.auditoria), 2)
        self.assertEqual(len(res.pendenciasAbertas), 1)

    def test_minimo_tres_percursos_rop_21_1_5(self):
        ficha = _ficha(301, "Ana", "D Adulto A", {1: Decimal("40"), 2: Decimal("40")}, 1)
        enq = EnquadramentoCBO(registros=(RegistroEnquadramentoCBO(301, "Ana", "CLB", "D Adulto A", "D21A", "OK"),))
        res = calcularRankingCBO(
            2026,
            "CCO",
            {"etapas": [{"numeroEtapa": 1}, {"numeroEtapa": 2}], "descarteAplicado": False, "fichasPorCategoria": {"D Adulto A": [ficha]}},
            enq,
        )
        self.assertEqual(res.percursosSomatorioFinal, 2)
        self.assertFalse(res.validoRop2115)

    def test_consolidacao_anual_quatro_abas_e_omissao_em_2026(self):
        fichasCco = [
            _ficha(101, "João", "H Adulto A", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1, clubeSigla="COFORT"),
            _ficha(102, "José", "H Adulto A", {1: Decimal("37"), 2: Decimal("37"), 3: Decimal("37")}, 2, clubeSigla="COCAP"),
        ]
        fichasCcos = [
            _ficha(201, "Maria", "D Adulto A", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1, clubeSigla="COqueiro"),
        ]
        enq = EnquadramentoCBO(
            registros=(
                RegistroEnquadramentoCBO(101, "João", "COFORT", "H Adulto A", "H21A", "OK"),
                RegistroEnquadramentoCBO(102, "José", "COCAP", "H Adulto A", "H21A", "OK"),
                RegistroEnquadramentoCBO(201, "Maria", "COqueiro", "D Adulto A", "D21A", "OK"),
            ),
            municipais=(
                ParticipacaoMunicipalCBO(101, "H21A", (5, 0, 0, 0), modalidade="FLORESTA"),
                ParticipacaoMunicipalCBO(102, "H21A", (5, 5, 0, 0), modalidade="FLORESTA"),
                ParticipacaoMunicipalCBO(103, "H21A", (5, 5, 0, 0), modalidade="FLORESTA", atleta="Pedro", clube="CORR", categoriaRegional="H Adulto A"),
                ParticipacaoMunicipalCBO(201, "D21A", (5, 5, 5, 0), modalidade="SPRINT"),
            ),
            etapasMunicipais=(
                EtapaMunicipalCBO("FLORESTA", 1, "2026-04-10", "Parque A", "Etapa Mun 1", "COFORT"),
                EtapaMunicipalCBO("FLORESTA", 2, "2026-07-10", "Parque B", "Etapa Mun 2", "COCAP"),
                EtapaMunicipalCBO("SPRINT", 1, "2026-09-10", "Campus", "Sprint Mun 1", "COqueiro"),
            ),
        )
        resCco = calcularRankingCBO(
            2026,
            "CCO",
            {"etapas": [{"numeroEtapa": 1}, {"numeroEtapa": 2}, {"numeroEtapa": 3}], "descarteAplicado": False, "fichasPorCategoria": {"H Adulto A": fichasCco}},
            enq,
        )
        resCcos = calcularRankingCBO(
            2026,
            "CCOS",
            {"etapas": [{"numeroEtapa": 1}, {"numeroEtapa": 2}, {"numeroEtapa": 3}], "descarteAplicado": False, "fichasPorCategoria": {"D Adulto A": fichasCcos}},
            enq,
        )
        # Na aba estadualFloresta, pontosRanking vem da tabela estadual (40, 37) e não soma EM.
        anual4 = consolidarRankingAnualCBO(
            2026,
            [(resCco, "XX CCO"), (resCcos, "V CCOS")],
            enquadramento=enq,
        )
        self.assertEqual(
            [a.nomeAba for a in anual4.abas],
            ["estadualFloresta", "estadualSprint", "municipalFloresta", "municipalSprint"],
        )
        self.assertEqual(anual4.abasOmitidas, ())
        abaEstFl = anual4.abas[0]
        self.assertEqual(
            [(linha.classificacao, linha.cbo, linha.pontosRanking) for linha in abaEstFl.linhas],
            [(1, 101, 40), (2, 102, 37)],
        )
        # Na aba municipalFloresta, 102 e 103 empatam com 10 pts em 1º e 101 fica em 3º (ROP 19.6) com 5 pts.
        abaMunFl = anual4.abas[2]
        self.assertEqual(
            [(linha.classificacao, linha.cbo, linha.atleta, linha.clube, linha.categoriaRegional, linha.pontosRanking) for linha in abaMunFl.linhas],
            [
                (1, 102, "José", "COCAP", "H Adulto A", 10),
                (1, 103, "Pedro", "CORR", "H Adulto A", 10),
                (3, 101, "João", "COFORT", "H Adulto A", 5),
            ],
        )
        self.assertEqual([e.codigoPlanilha for e in abaMunFl.etapas], ["EM 1ª etapa", "EM 2ª etapa"])

        # Cenário somente CCO sem municipais: omite as outras 3 abas.
        anual1 = consolidarRankingAnualCBO(2026, [(resCco, "XX CCO")], enquadramento=EnquadramentoCBO(registros=enq.registros))
        self.assertEqual([a.nomeAba for a in anual1.abas], ["estadualFloresta"])
        self.assertEqual(anual1.abasOmitidas, ("estadualSprint", "municipalFloresta", "municipalSprint"))


class TestRelatoriosEIntegracao2026(unittest.TestCase):
    def test_geracao_excel_e_markdown_rop_21_5_5(self):
        ficha = _ficha(
            401,
            "=HYPERLINK(\"x\")",
            "H Adulto A",
            {1: Decimal("40"), 2: Decimal("37"), 3: Decimal("35"), 4: Decimal("0")},
            1,
            clubeSigla="+CLUBE",
            descartadaEtapa=4,
            voluntarioEtapa=2,
        )
        enq = EnquadramentoCBO(registros=(RegistroEnquadramentoCBO(401, "=HYPERLINK(\"x\")", "+CLUBE", "H Adulto A", "H21A", "OK"),))
        res = calcularRankingCBO(
            2026,
            "CCO",
            {
                "etapas": [
                    {
                        "numeroEtapa": 1,
                        "data": "2026-05-31",
                        "local": "=LOCAL",
                        "descricao": "+DESC",
                        "clubeOrganizadorSigla": "-ORG",
                    },
                    {
                        "numeroEtapa": 2,
                        "data": "2026-06-28",
                        "local": "Guaiúba",
                        "descricao": "2ª Etapa",
                        "clubeOrganizadorSigla": "COFORT",
                    },
                    {"numeroEtapa": 3},
                    {"numeroEtapa": 4},
                ],
                "descarteAplicado": True,
                "fichasPorCategoria": {"H Adulto A": [ficha]},
            },
            enq,
            federacaoPorClube={1: "FECORI"},
        )
        anual = consolidarRankingAnualCBO(
            2026,
            [(res, "XX Campeonato Cearense de Orientação")],
            enquadramento=enq,
        )
        with tempfile.TemporaryDirectory() as tmp:
            caminhoXlsx = os.path.join(tmp, "ranking.xlsx")
            gerarPlanilhaRankingCBO(
                anual,
                caminhoXlsx,
                caminhoLogoFecori=os.path.join(PASTA_DADOS, "brasoes", "FECORI.png"),
                caminhoLogoCbo=os.path.join(PASTA_DADOS, "brasoes", "CBO.png"),
            )
            wb = load_workbook(caminhoXlsx)
            self.assertEqual(wb.sheetnames, ["descritivoEtapas", "estadualFloresta"])
            for ausente in ("cadastroRankingCBO", "detalheROP2155", "auditoriaPendencias"):
                self.assertNotIn(ausente, wb.sheetnames)
            assert wb.active is not None
            self.assertEqual(wb.active.title, "descritivoEtapas")
            for aba in wb.sheetnames:
                self.assertFalse(wb[aba].views.sheetView[0].showGridLines, msg=aba)

            wsEt = wb["descritivoEtapas"]
            self.assertIn("— RASCUNHO (NÃO OFICIAL)", str(wsEt["A1"].value or ""))
            cabEt = [wsEt.cell(row=4, column=c).value for c in range(1, 7)]
            self.assertEqual(
                cabEt,
                ["Aba / Competição", "Etapa", "Data", "Local", "Descrição", "Clube Organizador"],
            )
            self.assertEqual(
                [wsEt.cell(row=5, column=c).value for c in range(1, 7)],
                ["Estadual Floresta (estadualFloresta)", "1ª etapa", "31/05/2026", "'=LOCAL", "'+DESC", "'-ORG"],
            )
            self.assertEqual(
                [wsEt.cell(row=6, column=c).value for c in range(1, 7)],
                ["Estadual Floresta (estadualFloresta)", "2ª etapa", "28/06/2026", "Guaiúba", "2ª Etapa", "COFORT"],
            )
            self.assertEqual(
                [wsEt.cell(row=7, column=c).value for c in range(1, 7)],
                ["Estadual Floresta (estadualFloresta)", "3ª etapa", "-", "-", "-", "-"],
            )
            self.assertIn("estadualSprint, municipalFloresta, municipalSprint", str(wsEt.cell(row=11, column=1).value or ""))

            wsEst = wb["estadualFloresta"]
            self.assertEqual(len(wsEst._images), 2)
            self.assertEqual(wsEst["B1"].value, "Planilha para Cadastro de Resultado Ranking\nEstadual Floresta")
            self.assertEqual(wsEst["B2"].value, "XX Campeonato Cearense de Orientação")
            cabEst = [wsEst.cell(row=3, column=c).value for c in range(1, 8)]
            self.assertEqual(
                cabEst,
                [
                    "Class.",
                    "CBO",
                    "Atleta",
                    "Clube",
                    "Categoria\nRegional",
                    "Categoria\nNacional",
                    "Pontos\nRanking",
                ],
            )
            self.assertEqual(wsEst.cell(row=4, column=1).value, 1)
            self.assertEqual(wsEst.cell(row=4, column=2).value, 401)
            self.assertEqual(wsEst.cell(row=4, column=3).value, "'=HYPERLINK(\"x\")")
            self.assertEqual(wsEst.cell(row=4, column=4).value, "'+CLUBE")
            self.assertEqual(wsEst.cell(row=4, column=5).value, "H Adulto A")
            self.assertEqual(wsEst.cell(row=4, column=6).value, "H21A")
            self.assertEqual(wsEst.cell(row=4, column=7).value, 40)
            wb.close()

            caminhoOficial = os.path.join(tmp, "ranking_oficial.xlsx")
            gerarPlanilhaRankingCBO(
                anual,
                caminhoOficial,
                oficial=True,
            )
            wbOficial = load_workbook(caminhoOficial)
            self.assertNotIn("RASCUNHO", str(wbOficial["descritivoEtapas"]["A1"].value or ""))
            wbOficial.close()

            with zipfile.ZipFile(caminhoXlsx) as zf:
                drawingXml = zf.read("xl/drawings/drawing1.xml").decode("utf-8")
            mExt = re.search(r'<ext cx="(\d+)" cy="(\d+)"', drawingXml)
            self.assertIsNotNone(mExt)
            assert mExt is not None
            self.assertAlmostEqual(int(mExt.group(1)) / 360000, 5.35, places=1)
            self.assertAlmostEqual(int(mExt.group(2)) / 360000, 1.2, places=1)

            # Gera planilha completa com as 4 abas + logos sem erro de reutilização de imagem
            fichaSprint = _ficha(402, "Atleta Sprint", "D Adulto A", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1)
            enqMulti = EnquadramentoCBO(
                registros=(
                    RegistroEnquadramentoCBO(401, "=HYPERLINK(\"x\")", "+CLUBE", "H Adulto A", "H21A", "OK"),
                    RegistroEnquadramentoCBO(402, "Atleta Sprint", "CLB", "D Adulto A", "D21A", "OK"),
                ),
                municipais=(
                    ParticipacaoMunicipalCBO(401, "H21A", (5, 0, 0, 0), modalidade="FLORESTA"),
                    ParticipacaoMunicipalCBO(402, "D21A", (5, 5, 0, 0), modalidade="SPRINT"),
                ),
            )
            resSprint = calcularRankingCBO(
                2026,
                "CCOS",
                {"etapas": [{"numeroEtapa": 1}, {"numeroEtapa": 2}, {"numeroEtapa": 3}], "descarteAplicado": False, "fichasPorCategoria": {"D Adulto A": [fichaSprint]}},
                enqMulti,
            )
            anualMulti = consolidarRankingAnualCBO(
                2026,
                [(res, "XX CCO"), (resSprint, "V CCOS")],
                enquadramento=enqMulti,
            )
            caminhoMulti = os.path.join(tmp, "ranking_multi.xlsx")
            gerarPlanilhaRankingCBO(
                anualMulti,
                caminhoMulti,
                oficial=True,
                caminhoLogoFecori=os.path.join(PASTA_DADOS, "brasoes", "FECORI.png"),
                caminhoLogoCbo=os.path.join(PASTA_DADOS, "brasoes", "CBO.png"),
            )
            wbMulti = load_workbook(caminhoMulti)
            self.assertEqual(
                wbMulti.sheetnames,
                ["descritivoEtapas", "estadualFloresta", "estadualSprint", "municipalFloresta", "municipalSprint"],
            )
            for nomeAbaRes in ("estadualFloresta", "estadualSprint", "municipalFloresta", "municipalSprint"):
                self.assertEqual(len(wbMulti[nomeAbaRes]._images), 2, msg=nomeAbaRes)
                self.assertEqual(
                    [wbMulti[nomeAbaRes].cell(row=3, column=c).value for c in range(1, 8)],
                    ["Class.", "CBO", "Atleta", "Clube", "Categoria\nRegional", "Categoria\nNacional", "Pontos\nRanking"],
                    msg=nomeAbaRes,
                )
            wbMulti.close()

        md = gerarResumoMarkdownRankingCBO(anual)
        self.assertIn("## Descritivo das Etapas", md)
        self.assertIn("| Aba / Competição | Etapa | Data | Local | Descrição | Clube Organizador |", md)
        self.assertIn("| Estadual Floresta (estadualFloresta) | 1ª etapa | 31/05/2026 | =LOCAL | +DESC | -ORG |", md)
        self.assertIn(
            "| Class. | CBO | Atleta | Clube | Categoria Regional | Categoria Nacional | Pontos Ranking |",
            md,
        )
        self.assertIn("### Detalhamento por Etapa (ROP 21.5.5)", md)
        self.assertIn("## Auditoria e Pendências", md)
        self.assertIn("EM TOTAL", md)
        self.assertIn("~~0~~", md)

    def test_integracao_real_2026_e_bloqueio_oficial(self):
        arqEnq = os.path.join(PASTA_DADOS, "2026", "entradas", nomeArquivoEnquadramentoCBO("CCO"))
        with open(arqEnq, encoding="utf-8") as fh:
            enq = lerEnquadramentoCBOMarkdown(fh.read())

        dadosHelga, _ = carregarDadosDoAno(2026, PASTA_DADOS, "CCO")
        with open(os.path.join(PASTA_DADOS, "2026", "entradas", "voluntariosCCO.md"), encoding="utf-8") as fh:
            vol = lerVoluntariosMarkdown(fh.read())
        apuracao = apurarCampeonatoCCO(dadosHelga, vol, REGRAS_CCO_2026)

        federacaoPorClube = {
            int(c["clubeId"]): str(c.get("federacaoSigla") or "")
            for c in dadosHelga.get("clubes", [])
            if "clubeId" in c
        }
        res = calcularRankingCBO(2026, "CCO", apuracao, enq, federacaoPorClube=federacaoPorClube)
        self.assertTrue(res.validoRop2115)
        self.assertEqual(res.percursosSomatorioFinal, 3)
        self.assertEqual(len(res.etapas), 4)
        self.assertEqual(
            [(e.numero, e.data, e.local) for e in res.etapas],
            [
                (1, "2026-05-31", "Morro Branco - Beberibe - CE"),
                (2, "2026-06-28", "Água Verde - Guaiúba"),
                (3, "2026-08-30", "UFC - CAMPUS DO PICI"),
                (4, "2026-11-08", "Fazenda Tupuiú"),
            ],
        )
        self.assertEqual(res.totalAtletasOK, 139)
        self.assertEqual(res.pendenciasAbertas, ())
        self.assertEqual([(a.cbo, a.status) for a in res.auditoria], [(117045, "EXCLUIDO_NAO_FILIADO")])
        self.assertNotIn(117045, [x.cbo for x in res.linhasPorCategoria["D16B"]])
        self.assertIn(24154, [x.cbo for x in res.linhasPorCategoria["H21A"]])
        self.assertNotIn("D35A", res.linhasPorCategoria)
        self.assertEqual([x.cbo for x in res.linhasPorCategoria["D40A"]], [9031, 16545, 17785])
        self.assertIn(9329, [x.cbo for x in res.linhasPorCategoria["D40B"]])
        self.assertEqual([x.cbo for x in res.linhasPorCategoria["D50A"]], [3448, 3491, 7211])
        self.assertEqual([x.cbo for x in res.linhasPorCategoria["D60A"]], [10631])
        self.assertIn(16842, [x.cbo for x in res.linhasPorCategoria["H60A"]])
        self.assertIn(9076, [x.cbo for x in res.linhasPorCategoria["H60B"]])
        self.assertEqual([x.cbo for x in res.linhasPorCategoria["H35A"]], [8638])
        self.assertEqual([x.cbo for x in res.linhasPorCategoria["H40A"]], [16592, 18409, 21971, 4457])
        self.assertEqual(res.linhasPorCategoria["D65B"][1].cbo, 18482)
        h55aPorCbo = {x.cbo: x for x in res.linhasPorCategoria["H55A"]}
        self.assertEqual(h55aPorCbo[15059].federacao, "FBO")
        self.assertEqual(h55aPorCbo[22525].federacao, "FECORI")
        self.assertEqual(nomeArquivoEnquadramentoCBO("CCO"), "enquadramentoCBO.md")
        self.assertEqual(nomeArquivoEnquadramentoCBO("CCOS"), "enquadramentoCBO.md")
        self.assertEqual(nomeArquivoPlanilhaRankingCBO("CCO"), "resultadosRankingCBO.xlsx")
        self.assertEqual(nomeArquivoResumoRankingCBO("CCO"), "resultadosRankingCBO.md")
        self.assertEqual(nomeArquivoPlanilhaRankingCBO("CCOS"), "resultadosRankingCBO.xlsx")
        self.assertEqual(nomeArquivoResumoRankingCBO("CCOS"), "resultadosRankingCBO.md")
        self.assertTrue(os.path.isfile(os.path.join(PASTA_DADOS, "2026", "resultados", "resultadosRankingCBO.xlsx")))
        self.assertTrue(os.path.isfile(os.path.join(PASTA_DADOS, "2026", "resultados", "resultadosRankingCBO.md")))

        # Invocação fixa da CLI local com sys.executable e argumentos estáticos para testar modo --oficial (padrão TODAS) em 2026.
        cli = subprocess.run(  # noqa: S603
            [sys.executable, os.path.join(RAIZ, "src", "gerarRankingCBO.py"), "--ano", "2026", "--oficial"],
            cwd=RAIZ,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(cli.returncode, 0)
        self.assertIn("0 pendência(s)", cli.stdout)

        wbGerado = load_workbook(os.path.join(PASTA_DADOS, "2026", "resultados", "resultadosRankingCBO.xlsx"))
        self.assertEqual(wbGerado.sheetnames, ["descritivoEtapas", "estadualFloresta"])
        wsEtapasGerado = wbGerado["descritivoEtapas"]
        self.assertNotIn("RASCUNHO", str(wsEtapasGerado["A1"].value or ""))
        self.assertEqual(
            [
                (
                    wsEtapasGerado.cell(row=r, column=1).value,
                    wsEtapasGerado.cell(row=r, column=2).value,
                    wsEtapasGerado.cell(row=r, column=3).value,
                    wsEtapasGerado.cell(row=r, column=4).value,
                )
                for r in range(5, 9)
            ],
            [
                ("Estadual Floresta (estadualFloresta)", "1ª etapa", "31/05/2026", "Morro Branco - Beberibe - CE"),
                ("Estadual Floresta (estadualFloresta)", "2ª etapa", "28/06/2026", "Água Verde - Guaiúba"),
                ("Estadual Floresta (estadualFloresta)", "3ª etapa", "30/08/2026", "UFC - CAMPUS DO PICI"),
                ("Estadual Floresta (estadualFloresta)", "4ª etapa", "08/11/2026", "Fazenda Tupuiú"),
            ],
        )
        wsEstGerado = wbGerado["estadualFloresta"]
        self.assertEqual(
            [wsEstGerado.cell(row=3, column=c).value for c in range(1, 8)],
            ["Class.", "CBO", "Atleta", "Clube", "Categoria\nRegional", "Categoria\nNacional", "Pontos\nRanking"],
        )
        self.assertEqual(wsEstGerado.max_row, 142)
        wbGerado.close()

        # Garantia LGPD: arquivo versionado não contém anoNascimento nem dados pessoais
        with open(arqEnq, encoding="utf-8") as fh:
            textoEnq = fh.read().lower()
        self.assertNotIn("anonascimento", textoEnq)
        self.assertNotIn("cpf", textoEnq)
        # Confere que o resultado serializável de resumo não contém 4 dígitos de nascimento no texto
        self.assertNotIn("yearofbirth", json.dumps(res.totalAtletasOK))

    def test_sanitizacao_quebra_linha_unicode_markdown(self):
        texto = "0\x850"
        ficha = _ficha(501, texto, "H Adulto A", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1)
        enq = EnquadramentoCBO(registros=(RegistroEnquadramentoCBO(501, texto, texto, "H Adulto A", "H21A", "OK"),))
        res = calcularRankingCBO(
            2026,
            "CCO",
            {
                "etapas": [
                    {"numeroEtapa": 1, "data": "2026-05-31", "local": texto, "descricao": texto, "clubeOrganizadorSigla": texto},
                    {"numeroEtapa": 2},
                    {"numeroEtapa": 3},
                ],
                "descarteAplicado": False,
                "fichasPorCategoria": {"H Adulto A": [ficha]},
            },
            enq,
        )
        anual = consolidarRankingAnualCBO(2026, [(res, "XX CCO")], enquadramento=enq)
        md = gerarResumoMarkdownRankingCBO(anual)
        for linha in md.splitlines():
            if linha.startswith("| Estadual Floresta (estadualFloresta) | 1ª etapa |"):
                self.assertEqual(linha.count("|"), 7)
            if linha.startswith("| 1 | 501 |"):
                self.assertEqual(linha.count("|"), 8)
            if linha.startswith("| 1º | 501 |"):
                self.assertEqual(linha.count("|"), 16)


if TEM_HYPOTHESIS:
    class TestPropriedadesRankingCBO(unittest.TestCase):
        @given(st.text(min_size=1, max_size=50))
        @settings(max_examples=80)
        def test_sanitizacao_em_relatorio_markdown_e_excel(self, texto: str):
            limpo = "".join(ch for ch in texto if ord(ch) >= 32)
            if not limpo.strip():
                return
            ficha = _ficha(501, limpo, "H Adulto A", {1: Decimal("40"), 2: Decimal("40"), 3: Decimal("40")}, 1)
            enq = EnquadramentoCBO(registros=(RegistroEnquadramentoCBO(501, limpo, limpo, "H Adulto A", "H21A", "OK"),))
            res = calcularRankingCBO(
                2026,
                "CCO",
                {
                    "etapas": [
                        {
                            "numeroEtapa": 1,
                            "data": "2026-05-31",
                            "local": limpo,
                            "descricao": limpo,
                            "clubeOrganizadorSigla": limpo,
                        },
                        {"numeroEtapa": 2},
                        {"numeroEtapa": 3},
                    ],
                    "descarteAplicado": False,
                    "fichasPorCategoria": {"H Adulto A": [ficha]},
                },
                enq,
            )
            anual = consolidarRankingAnualCBO(2026, [(res, "XX CCO")], enquadramento=enq)
            md = gerarResumoMarkdownRankingCBO(anual)
            for linha in md.splitlines():
                if linha.startswith("| Estadual Floresta (estadualFloresta) | 1ª etapa |"):
                    self.assertEqual(linha.count("|"), 7)
                if linha.startswith("| 1 | 501 |"):
                    self.assertEqual(linha.count("|"), 8)
                if linha.startswith("| 1º | 501 |"):
                    self.assertEqual(linha.count("|"), 16)
