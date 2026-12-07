import argparse
import math
import os
import random
import sys
import time
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("STREAMLIT_LOGGER_LEVEL", "error")  # silencia avisos do Streamlit
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

MILI = Decimal("0.001")
USUARIO_PADRAO = "carga.dados@sistema"
INICIO_PADRAO = date(2025, 12, 1)

# ======================================================================
# CATÁLOGO DO NEGÓCIO
# ======================================================================
FORNECEDORES = {
    # chave: (nome, telefone, prazo de pagamento em dias, dias de compra [0=seg], quinzenal)
    "atacadao": ("Atacadão Agreste", "(87) 3761-0101", 15, [0], False),
    "docemel": ("Distribuidora Doce Mel", "(81) 3421-2200", 28, [0, 3], False),
    "granja": ("Granja Boa Vista", "(87) 99961-2030", 7, [0, 3], False),
    "embalagens": ("Embalagens Pernambuco", "(81) 3224-5510", 0, [0], True),
}

INSUMOS = {
    # chave: (nome, unidade, estoque mínimo, custo base, fornecedor, múltiplo de compra)
    "farinha": ("Farinha de trigo", "kg", 10, 5.20, "atacadao", 5),
    "acucar": ("Açúcar", "kg", 10, 4.50, "atacadao", 5),
    "manteiga": ("Manteiga", "kg", 5, 38.00, "docemel", 1),
    "ovo": ("Ovo", "un", 120, 0.85, "granja", 30),
    "leitecond": ("Leite condensado", "un", 40, 7.20, "docemel", 12),
    "cremeleite": ("Creme de leite", "un", 30, 3.80, "docemel", 12),
    "chocpo": ("Chocolate em pó 50%", "kg", 3, 28.00, "docemel", 1),
    "granulado": ("Chocolate granulado", "kg", 2, 22.00, "docemel", 1),
    "chocbarra": ("Chocolate ao leite (barra)", "kg", 5, 42.00, "docemel", 2),
    "leite": ("Leite integral", "l", 10, 5.30, "granja", 12),
    "forminha": ("Forminha para doces", "un", 300, 0.12, "embalagens", 100),
    "pote": ("Embalagem pote 250 ml", "un", 60, 1.10, "embalagens", 50),
    "caixa": ("Embalagem caixa", "un", 20, 3.50, "embalagens", 20),
}

PRODUTOS = {
    # receita = quantidade de insumo para 1 unidade do produto
    "brigadeiro": dict(
        nome="Brigadeiro", preco=3.50, minimo=20, lote=10, dias=[0, 2, 4], janelas=None,
        receita={"leitecond": 0.04, "chocpo": 0.0012, "manteiga": 0.0006,
                 "granulado": 0.006, "chocbarra": 0.004, "forminha": 1},
    ),
    "pote": dict(
        nome="Bolo de pote", preco=9.00, minimo=6, lote=4, dias=[1, 4], janelas=None,
        receita={"farinha": 0.04, "acucar": 0.03, "ovo": 0.5, "manteiga": 0.02,
                 "leite": 0.03, "leitecond": 0.1, "cremeleite": 0.1,
                 "chocpo": 0.01, "pote": 1},
    ),
    "bolo": dict(
        nome="Bolo de chocolate", preco=55.00, minimo=2, lote=1, dias=[3, 5], janelas=None,
        receita={"farinha": 0.45, "acucar": 0.35, "ovo": 4, "manteiga": 0.2,
                 "leite": 0.25, "chocpo": 0.12, "cremeleite": 1, "caixa": 1},
    ),
    "brownie": dict(
        nome="Brownie", preco=7.00, minimo=6, lote=6, dias=[2, 5], janelas=None,
        receita={"chocbarra": 0.03, "manteiga": 0.025, "acucar": 0.03,
                 "ovo": 0.5, "farinha": 0.02, "forminha": 1},
    ),
    "ovo_pascoa": dict(
        nome="Ovo de Páscoa 250g", preco=45.00, minimo=3, lote=2, dias=[0, 2, 4],
        janelas=[(date(2026, 2, 23), date(2026, 4, 4))],
        receita={"chocbarra": 0.22, "cremeleite": 0.5, "caixa": 1, "granulado": 0.01},
    ),
    "panetone": dict(
        nome="Panetone trufado", preco=65.00, minimo=3, lote=2, dias=[0, 3],
        janelas=[(date(2025, 11, 15), date(2025, 12, 24)),
                 (date(2026, 11, 14), date(2026, 12, 24))],
        receita={"farinha": 0.5, "ovo": 4, "manteiga": 0.1, "acucar": 0.15,
                 "chocbarra": 0.2, "cremeleite": 1, "caixa": 1, "leite": 0.2},
    ),
}

CLIENTES = [
    "Ana Beatriz Lima", "Carlos Eduardo Souza", "Mariana Albuquerque", "João Pedro Santos",
    "Fernanda Cavalcanti", "Rafael Barbosa", "Juliana Pereira", "Lucas Gomes",
    "Camila Rodrigues", "Thiago Menezes", "Patrícia Nogueira", "Bruno Carvalho",
    "Larissa Duarte", "Gustavo Ribeiro", "Vanessa Torres", "Eduardo Tavares",
    "Aline Monteiro", "Diego Farias", "Renata Siqueira", "Felipe Andrade",
    "Cristina Valença", "Marcos Vinícius Leite", "Débora Falcão", "Rodrigo Bezerra",
    "Sabrina Macedo", "Igor Holanda", "Letícia Arruda", "Paulo Henrique Maciel",
]

# ---------------- sazonalidade (Pernambuco) ----------------
FAIXAS_SAZONAIS = [  # (início, fim, fator) — faixas posteriores sobrepõem as anteriores
    (date(2025, 12, 1), date(2025, 12, 10), 1.4),
    (date(2025, 12, 11), date(2025, 12, 24), 1.9),   # Natal
    (date(2025, 12, 25), date(2025, 12, 31), 0.5),
    (date(2026, 1, 1), date(2026, 1, 31), 0.7),
    (date(2026, 2, 1), date(2026, 2, 28), 0.85),
    (date(2026, 2, 14), date(2026, 2, 18), 0.4),     # Carnaval
    (date(2026, 3, 1), date(2026, 3, 19), 0.95),
    (date(2026, 3, 20), date(2026, 3, 29), 1.7),     # semana antes da Páscoa
    (date(2026, 3, 30), date(2026, 4, 4), 2.2),      # Páscoa
    (date(2026, 4, 5), date(2026, 4, 6), 0.5),
    (date(2026, 5, 1), date(2026, 5, 6), 1.5),       # Dia das Mães
    (date(2026, 5, 7), date(2026, 5, 10), 2.0),
    (date(2026, 6, 6), date(2026, 6, 12), 1.4),      # Dia dos Namorados
    (date(2026, 6, 15), date(2026, 6, 24), 1.3),     # São João
    (date(2026, 7, 1), date(2026, 7, 31), 1.15),     # Festival de Inverno de Garanhuns
    (date(2026, 8, 3), date(2026, 8, 9), 1.1),       # Dia dos Pais
    (date(2026, 9, 1), date(2026, 9, 30), 0.9),
    (date(2026, 10, 5), date(2026, 10, 12), 1.5),    # Dia das Crianças
    (date(2026, 11, 1), date(2026, 11, 13), 0.95),
    (date(2026, 11, 14), date(2026, 11, 30), 1.25),  # pré-Natal
]
BOOSTS = [  # aumento da preferência por produtos em datas específicas
    (date(2026, 5, 1), date(2026, 5, 10), {"bolo": 2.0, "brigadeiro": 1.3}),
    (date(2026, 10, 5), date(2026, 10, 12), {"brigadeiro": 1.6, "brownie": 1.4}),
    (date(2026, 6, 6), date(2026, 6, 12), {"brownie": 1.5, "pote": 1.3}),
    (date(2025, 12, 11), date(2025, 12, 24), {"bolo": 1.4}),
]
DIA_SEMANA = {0: 0.7, 1: 0.8, 2: 0.9, 3: 1.0, 4: 1.3, 5: 1.5, 6: 0.6}
LAMBDA_BASE = 1.9       # vendas por dia (antes dos fatores)
CRESCIMENTO = 0.25      # o negócio cresce 25% ao longo do ano

PESO_BASE = {"brigadeiro": 0.38, "pote": 0.27, "bolo": 0.14, "brownie": 0.13}

# fração do estoque mínimo mantida como segurança nas compras (1.0 = sempre sobra o mínimo).
# Insumos com 0 trabalham "no limite" e geram alertas de estoque baixo de vez em quando.
SEGURANCA = {"granulado": 0.0, "caixa": 0.0}

PERDA_PRODUTO = {  # (probabilidade por dia com o produto à venda, faixa de quantidade, motivos)
    "brigadeiro": (0.03, (3, 12), ["derreteu no calor", "embalagem amassada", "caiu no chão"]),
    "pote": (0.025, (1, 3), ["pote vazou", "validade vencida"]),
    "bolo": (0.02, (1, 1), ["bolo queimado", "quebrou na entrega"]),
    "brownie": (0.02, (1, 4), ["passou do ponto", "caiu no chão"]),
    "ovo_pascoa": (0.03, (1, 1), ["casca rachou"]),
    "panetone": (0.03, (1, 1), ["massa solada"]),
}
PERDA_INSUMO = {  # uma por mês, aproximadamente
    "leite": (2, "validade vencida"),
    "cremeleite": (3, "validade vencida"),
    "ovo": (6, "quebrou no transporte"),
}


# ======================================================================
# UTILIDADES
# ======================================================================
def fator_sazonal(d: date) -> float:
    f = 1.0
    for ini, fim, fator in FAIXAS_SAZONAIS:
        if ini <= d <= fim:
            f = fator
    return f


def poisson(rng: random.Random, lam: float) -> int:
    limite, k, p = math.exp(-lam), 0, 1.0
    while True:
        k += 1
        p *= rng.random()
        if p <= limite:
            return k - 1


def janelas_do_produto(pk, inicio, fim):
    """Lista de (início, fim) em que o produto é vendido, cortada ao período."""
    jan = PRODUTOS[pk]["janelas"]
    if jan is None:
        return [(inicio, fim)]
    saida = []
    for ini, f in jan:
        ini, f = max(ini, inicio), min(f, fim)
        if ini <= f:
            saida.append((ini, f))
    return saida


def disponivel(pk, d, janelas):
    return any(a <= d <= b for a, b in janelas[pk])


def teto_multiplo(x: int, m: int) -> int:
    return int(math.ceil(x / m) * m)


def slug(txt: str) -> str:
    s = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode()
    return ".".join(s.lower().split()[:2])


def qtd_venda(rng, pk) -> int:
    tabelas = {
        "brigadeiro": ([10, 12, 20, 25, 30, 40, 50, 60, 100], [8, 6, 14, 14, 16, 14, 10, 8, 3]),
        "pote": ([1, 2, 3, 4, 6, 8, 12, 20], [24, 22, 16, 14, 10, 6, 5, 3]),
        "bolo": ([1, 2], [85, 15]),
        "brownie": ([1, 2, 4, 6, 12], [18, 24, 26, 22, 10]),
        "ovo_pascoa": ([1, 2, 3, 5], [45, 30, 18, 7]),
        "panetone": ([1, 2, 3, 6], [40, 32, 20, 8]),
    }
    valores, pesos = tabelas[pk]
    return rng.choices(valores, pesos)[0]


def peso_produto(pk, d, janelas):
    if pk in PESO_BASE:
        peso = PESO_BASE[pk]
    else:
        ini, fim = next(j for j in PRODUTOS[pk]["janelas"] if j[0] <= d <= j[1])
        prog = (d - ini).days / max(1, (fim - ini).days)
        peso = 0.15 + 0.7 * prog**2 if pk == "ovo_pascoa" else 0.25 + 0.35 * prog
    for a, b, mult in BOOSTS:
        if a <= d <= b and pk in mult:
            peso *= mult[pk]
    return peso


# ======================================================================
# PLANEJAMENTO (100% em memória: não toca no banco)
# ======================================================================
def construir_plano(inicio: date, fim: date, semente: int) -> SimpleNamespace:
    rng = random.Random(semente)
    dias = [inicio + timedelta(n) for n in range((fim - inicio).days + 1)]
    janelas = {pk: janelas_do_produto(pk, inicio, fim) for pk in PRODUTOS}

    vendas = defaultdict(list)           # d -> [dict]
    perdas_prod = defaultdict(list)      # d -> [(pk, qtd, motivo)]
    perdas_ins = defaultdict(list)       # d -> [(ik, qtd, motivo)]
    demanda = {pk: defaultdict(int) for pk in PRODUTOS}   # pk -> d -> unidades
    pesos_cli = [1 / (i + 1) ** 0.8 for i in range(len(CLIENTES))]

    # ---- vendas e perdas de produto ----
    for d in dias:
        lam = (LAMBDA_BASE * DIA_SEMANA[d.weekday()] * fator_sazonal(d)
               * (1 + CRESCIMENTO * (d - inicio).days / 365))
        disp = [pk for pk in PRODUTOS if disponivel(pk, d, janelas)]
        if not disp:
            continue
        for _ in range(poisson(rng, lam)):
            cliente = None
            if rng.random() < 0.55:
                cliente = rng.choices(range(len(CLIENTES)), pesos_cli)[0]
            if cliente is None:
                forma = rng.choices(["pix", "dinheiro", "cartao"], [50, 22, 28])[0]
            else:
                forma = rng.choices(["pix", "cartao", "dinheiro", "fiado"], [40, 22, 8, 30])[0]
            prazo = rng.choices([7, 15, 30], [30, 50, 20])[0] if forma == "fiado" else 0

            k = min(len(disp), rng.choices([1, 2, 3], [55, 32, 13])[0])
            escolhidos, candidatos = [], list(disp)
            for _ in range(k):
                pesos = [peso_produto(pk, d, janelas) for pk in candidatos]
                pk = rng.choices(candidatos, pesos)[0]
                candidatos.remove(pk)
                escolhidos.append(pk)

            itens = []
            for pk in escolhidos:
                q = qtd_venda(rng, pk)
                fator = 1.0
                if pk == "brigadeiro" and q >= 50:
                    fator = 0.92
                elif rng.random() < 0.10:
                    fator = 0.95
                itens.append((pk, q, fator))
                demanda[pk][d] += q
            vendas[d].append(dict(cliente=cliente, forma=forma, prazo=prazo, itens=itens))

        for pk in disp:
            prob, (qa, qb), motivos = PERDA_PRODUTO[pk]
            if rng.random() < prob:
                q = rng.randint(qa, qb)
                perdas_prod[d].append((pk, q, rng.choice(motivos)))
                demanda[pk][d] += q

    # ---- produção: cobre as vendas e perdas até a próxima produção ----
    producoes = defaultdict(list)        # d -> [(pk, lote)]
    for pk, cfg in PRODUTOS.items():
        for ini, fim_seg in janelas[pk]:
            if cfg["janelas"] is None:
                dias_prod = [d for d in dias if d.weekday() in cfg["dias"]]
                dias_prod = sorted(set(dias_prod) | {ini})
            else:
                dias_prod = [d for d in dias
                             if max(inicio, ini - timedelta(3)) <= d <= fim_seg
                             and d.weekday() in cfg["dias"]]
                dias_prod = sorted(set(dias_prod) | {max(inicio, ini - timedelta(1))})
            estoque = 0
            for i, d in enumerate(dias_prod):
                prox = dias_prod[i + 1] if i + 1 < len(dias_prod) else fim_seg + timedelta(1)
                dem = sum(demanda[pk][x] for x in
                          (d + timedelta(n) for n in range((prox - d).days))
                          if ini <= x <= fim_seg)
                falta = max(0, dem - estoque)
                lote = teto_multiplo(falta, cfg["lote"]) if falta > 0 else 0
                if lote:
                    producoes[d].append((pk, lote))
                estoque = estoque + lote - dem
            # sobra de produto sazonal: descartada logo após a temporada
            if cfg["janelas"] is not None and estoque > 0 and fim_seg + timedelta(1) <= fim:
                perdas_prod[fim_seg + timedelta(1)].append((pk, estoque, "sobra da temporada"))

    # ---- consumo de insumos (produção + perdas de insumo) ----
    consumo = defaultdict(lambda: defaultdict(lambda: Decimal("0")))
    for d, lista in producoes.items():
        for pk, lote in lista:
            for ik, q in PRODUTOS[pk]["receita"].items():
                consumo[d][ik] += (Decimal(str(q)) * lote).quantize(MILI, ROUND_HALF_UP)

    meses = sorted({(d.year, d.month) for d in dias})
    for ano, mes in meses:
        do_mes = [d for d in dias if d.year == ano and d.month == mes]
        for ik, (q, motivo) in PERDA_INSUMO.items():
            d = rng.choice(do_mes)
            perdas_ins[d].append((ik, Decimal(q), motivo))
            consumo[d][ik] += Decimal(q)

    # ---- compras: cobrem o consumo até a próxima compra do fornecedor ----
    compras = defaultdict(list)          # d -> [(fornecedor, [(ik, qtd, custo)])]
    estoque_ins = defaultdict(lambda: Decimal("0"))
    for fk, (_, _, _, sem, quinzenal) in FORNECEDORES.items():
        dias_compra = [d for d in dias if d.weekday() in sem
                       and (not quinzenal or ((d - inicio).days // 7) % 2 == 0)]
        dias_compra = sorted(set(dias_compra) | {inicio})
        meus = [ik for ik, v in INSUMOS.items() if v[4] == fk]
        for i, d in enumerate(dias_compra):
            prox = dias_compra[i + 1] if i + 1 < len(dias_compra) else fim + timedelta(1)
            itens = []
            for ik in meus:
                janela = sum((consumo[d + timedelta(n)][ik]
                              for n in range((prox - d).days)), Decimal("0"))
                if janela <= 0:
                    continue
                seguranca = (Decimal(str(INSUMOS[ik][2]))
                             * Decimal(str(SEGURANCA.get(ik, 1.0))))
                precisa = janela * Decimal("1.08") + seguranca - estoque_ins[ik]
                if precisa > 0:
                    pacote = Decimal(INSUMOS[ik][5])
                    qtd = (precisa / pacote).to_integral_value(rounding=ROUND_CEILING) * pacote
                    itens.append((ik, qtd, custo_compra(rng, ik, d, inicio)))
                    estoque_ins[ik] += qtd
                estoque_ins[ik] -= janela
            if itens:
                compras[d].append((fk, itens))

    plano = SimpleNamespace(
        inicio=inicio, fim=fim, dias=dias, vendas=vendas, producoes=producoes,
        perdas_prod=perdas_prod, perdas_ins=perdas_ins, compras=compras,
        consumo=consumo, demanda=demanda,
    )
    verificar_plano(plano)
    return plano


def custo_compra(rng, ik, d: date, inicio: date) -> float:
    base = INSUMOS[ik][3]
    inflacao = 1 + 0.06 * (d - inicio).days / 365
    sazonal = 1.0
    if ik in ("chocbarra", "chocpo", "granulado") and date(2026, 2, 15) <= d <= date(2026, 4, 10):
        sazonal = 1.18                    # chocolate sobe na Páscoa
    if ik == "ovo" and (date(2026, 3, 1) <= d <= date(2026, 4, 10)
                        or date(2025, 12, 1) <= d <= date(2025, 12, 24)):
        sazonal = 1.12
    return max(0.05, round(base * inflacao * sazonal * rng.uniform(0.96, 1.04), 2))


def verificar_plano(p):
    """Garante, sem tocar no banco, que o plano nunca deixa um estoque negativo."""
    for pk in PRODUTOS:
        saldo = 0
        for d in p.dias:
            saldo += sum(l for k, l in p.producoes.get(d, []) if k == pk)
            saldo -= sum(q * 1 for v in p.vendas.get(d, []) for k, q, _ in v["itens"] if k == pk)
            saldo -= sum(q for k, q, _ in p.perdas_prod.get(d, []) if k == pk)
            assert saldo >= 0, f"plano inválido: estoque negativo de {pk} em {d}"
    for ik in INSUMOS:
        saldo = Decimal("0")
        for d in p.dias:
            for _, itens in p.compras.get(d, []):
                saldo += sum(q for k, q, _ in itens if k == ik)
            saldo -= p.consumo[d][ik] if d in p.consumo else Decimal("0")
            assert saldo >= 0, f"plano inválido: estoque negativo de {ik} em {d}"


def resumo_plano(p, usar_preco_catalogo=True) -> dict:
    n_vendas = sum(len(v) for v in p.vendas.values())
    fat = sum(
        round(PRODUTOS[k]["preco"] * f, 2) * q
        for v in p.vendas.values() for venda in v for k, q, f in venda["itens"]
    )
    custo = sum(round(c, 2) * float(q) for lst in p.compras.values()
                for _, itens in lst for _, q, c in itens)
    return dict(
        vendas=n_vendas,
        producoes=sum(len(v) for v in p.producoes.values()),
        compras=sum(len(v) for v in p.compras.values()),
        perdas=sum(len(v) for v in p.perdas_prod.values())
        + sum(len(v) for v in p.perdas_ins.values()),
        faturamento=fat, compras_valor=custo,
    )


def imprimir_resumo(p):
    r = resumo_plano(p)
    seg = (r["vendas"] * 16 + r["producoes"] * 25 + r["compras"] * 22
           + r["perdas"] * 6 + (r["compras"] + r["vendas"] * 0.3) * 6) * 0.06
    print(f"\nPeríodo: {p.inicio:%d/%m/%Y} a {p.fim:%d/%m/%Y} ({len(p.dias)} dias)")
    print(f"  Vendas ......... {r['vendas']:>6}   faturamento previsto R$ {r['faturamento']:>10,.2f}")
    print(f"  Compras ........ {r['compras']:>6}   valor previsto       R$ {r['compras_valor']:>10,.2f}")
    print(f"  Produções ...... {r['producoes']:>6}")
    print(f"  Perdas ......... {r['perdas']:>6}")
    print("\n  Faturamento previsto por mês:")
    por_mes = defaultdict(float)
    for d, lista in p.vendas.items():
        for v in lista:
            for k, q, f in v["itens"]:
                por_mes[(d.year, d.month)] += round(PRODUTOS[k]["preco"] * f, 2) * q
    for (a, m), val in sorted(por_mes.items()):
        barra = "█" * int(val / 700)
        print(f"    {m:02d}/{a}  R$ {val:>9,.2f}  {barra}")
    print(f"\n  Tempo estimado de gravação: ~{seg / 60:.0f} minutos (depende da internet).")


# ======================================================================
# EXECUÇÃO (usa os services do sistema)
# ======================================================================
def preparar_cadastros(usuario: str):
    from services import clientes as cli_svc
    from services import fornecedores as forn_svc
    from services import insumos as ins_svc
    from services import produtos as prod_svc

    print("\nPreparando cadastros (reaproveita o que já existir com o mesmo nome)...")
    ids = SimpleNamespace(ins={}, prod={}, forn={}, cli=[], preco={})

    # --- fornecedores ---
    df = forn_svc.listar_fornecedores()
    ex = {str(r.nome).strip().lower(): r for r in df.itertuples()}
    for fk, (nome, tel, *_ ) in FORNECEDORES.items():
        r = ex.get(nome.lower())
        ids.forn[fk] = int(r.id) if r is not None else forn_svc.criar_fornecedor(nome, tel, usuario)

    # --- insumos ---
    df = ins_svc.listar_insumos()
    ex = {str(r.nome).strip().lower(): r for r in df.itertuples()}
    for ik, (nome, un, minimo, *_ ) in INSUMOS.items():
        r = ex.get(nome.lower())
        if r is None:
            ids.ins[ik] = ins_svc.criar_insumo(nome, un, float(minimo), usuario)
            continue
        if r.unidade != un:
            raise SystemExit(f"O insumo '{r.nome}' já existe em '{r.unidade}' e o script usa '{un}'. "
                             "Ajuste o cadastro ou renomeie um deles e rode de novo.")
        if not r.ativo:
            raise SystemExit(f"O insumo '{r.nome}' está inativo. Reative-o e rode de novo.")
        if float(r.estoque_minimo) != float(minimo):
            ins_svc.atualizar_insumo(int(r.id), r.nome, r.unidade, float(minimo), True, usuario)
            print(f"  estoque mínimo de '{r.nome}' ajustado para {minimo}")
        ids.ins[ik] = int(r.id)

    # --- produtos e receitas ---
    df = prod_svc.listar_produtos()
    ex = {str(r.nome).strip().lower(): r for r in df.itertuples()}
    for pk, cfg in PRODUTOS.items():
        r = ex.get(cfg["nome"].lower())
        if r is None:
            ids.prod[pk] = prod_svc.criar_produto(cfg["nome"], cfg["preco"], cfg["minimo"], usuario)
            ids.preco[pk] = cfg["preco"]
        else:
            if not r.ativo:
                raise SystemExit(f"O produto '{r.nome}' está inativo. Reative-o e rode de novo.")
            ids.prod[pk] = int(r.id)
            ids.preco[pk] = float(r.preco_venda)
            print(f"  produto '{r.nome}' reaproveitado (preço R$ {ids.preco[pk]:.2f}); receita será padronizada")

        alvo = {ids.ins[ik]: q for ik, q in cfg["receita"].items()}
        atual = prod_svc.listar_receita(ids.prod[pk])
        for _, it in atual.iterrows():
            if int(it["insumo_id"]) not in alvo:
                prod_svc.remover_item_receita(int(it["id"]), ids.prod[pk], usuario)
        atuais = {int(it["insumo_id"]): float(it["quantidade"]) for _, it in atual.iterrows()}
        for ins_id, q in alvo.items():
            if abs(atuais.get(ins_id, -1) - q) > 1e-9:
                prod_svc.salvar_item_receita(ids.prod[pk], ins_id, q, usuario)

    # --- clientes ---
    df = cli_svc.listar_clientes()
    ex = {str(r.nome).strip().lower(): r for r in df.itertuples()}
    rng = random.Random(7)
    for nome in CLIENTES:
        r = ex.get(nome.lower())
        tel = f"(87) 9{rng.randint(8000, 9999)}-{rng.randint(1000, 9999)}"
        email = f"{slug(nome)}@exemplo.com.br" if rng.random() < 0.5 else ""
        if r is None:
            ids.cli.append(cli_svc.criar_cliente(nome, tel, email, usuario))
        else:
            if not r.ativo:
                raise SystemExit(f"O cliente '{r.nome}' está inativo. Reative-o e rode de novo.")
            ids.cli.append(int(r.id))
    print("  cadastros prontos.")
    return ids


def atraso_pagar(conta_id: int):
    r = random.Random(f"pagar-{conta_id}")
    x = r.random()
    if x < 0.80:
        return 0
    return r.randint(1, 5) if x < 0.95 else r.randint(6, 12)


def atraso_receber(conta_id: int):
    r = random.Random(f"receber-{conta_id}")
    x = r.random()
    if x < 0.07:
        return None                       # inadimplente: nunca paga
    if x < 0.68:
        return r.randint(0, 2)
    return r.randint(3, 15) if x < 0.88 else r.randint(20, 45)


def executar(plano, ids, usuario: str):
    from db.conexao import consultar, get_engine, registrar_log
    from services import compras as compras_svc
    from services import estoque as estoque_svc
    from services import financeiro as fin_svc
    from services import producao as producao_svc
    from services import vendas as vendas_svc
    from services.util import hoje
    import pandas as pd

    def como_data(x) -> date:
        return pd.to_datetime(x).date()

    contadores = defaultdict(int)
    falhas = []

    def tentar(tipo, d, fn):
        try:
            fn()
            contadores[tipo] += 1
        except ValueError as e:
            falhas.append((tipo, d, str(e)))

    feitos = set(
        consultar(
            "SELECT detalhe FROM log_operacoes WHERE acao = 'carga_dia' AND usuario_email = :u",
            {"u": usuario},
        )["detalhe"]
    )
    pendentes = [d for d in plano.dias if d.isoformat() not in feitos]
    if len(pendentes) < len(plano.dias):
        print(f"\nRetomando: {len(plano.dias) - len(pendentes)} dias já concluídos serão pulados.")

    t0, hoje_ = time.time(), hoje()
    mes_atual = None
    for n, d in enumerate(pendentes, 1):
        if (d.year, d.month) != mes_atual:
            mes_atual = (d.year, d.month)
            dec = time.time() - t0
            eta = dec / max(1, n - 1) * (len(pendentes) - n + 1) / 60 if n > 1 else 0
            print(f"\n[{d:%m/%Y}] dia {n}/{len(pendentes)}  "
                  f"({dec / 60:.1f} min decorridos, ~{eta:.0f} min restantes)  "
                  f"vendas={contadores['venda']} produções={contadores['producao']} "
                  f"compras={contadores['compra']} falhas={len(falhas)}", flush=True)

        # 1) compras
        for fk, itens in plano.compras.get(d, []):
            prazo = FORNECEDORES[fk][2]
            lista = [(ids.ins[ik], float(q), c) for ik, q, c in itens]
            tentar("compra", d, lambda: compras_svc.registrar_compra(
                ids.forn[fk], d, d + timedelta(days=prazo), lista, usuario))
        # 2) produções
        for pk, lote in plano.producoes.get(d, []):
            tentar("producao", d, lambda: producao_svc.registrar_producao(
                ids.prod[pk], lote, d, usuario))
        # 3) perdas de insumo
        for ik, q, motivo in plano.perdas_ins.get(d, []):
            tentar("perda", d, lambda: estoque_svc.registrar_ajuste(
                "insumo", ids.ins[ik], "perda", float(q), motivo, d, usuario))
        # 4) vendas
        for v in plano.vendas.get(d, []):
            cliente = ids.cli[v["cliente"]] if v["cliente"] is not None else None
            venc = d + timedelta(days=v["prazo"]) if v["forma"] == "fiado" else d
            itens = [(ids.prod[pk], q, round(ids.preco[pk] * f, 2)) for pk, q, f in v["itens"]]
            tentar("venda", d, lambda: vendas_svc.registrar_venda(
                cliente, d, v["forma"], venc, itens, usuario))
        # 5) perdas de produto
        for pk, q, motivo in plano.perdas_prod.get(d, []):
            tentar("perda", d, lambda: estoque_svc.registrar_ajuste(
                "produto", ids.prod[pk], "perda", q, motivo, d, usuario))
        # 6) pagamentos e recebimentos que caem nesta data
        a_pagar = consultar(
            "SELECT id, vencimento FROM contas_pagar WHERE status = 'aberta' AND vencimento <= :d",
            {"d": d})
        for _, c in a_pagar.iterrows():
            atraso = atraso_pagar(int(c["id"]))
            prevista = como_data(c["vencimento"]) + timedelta(days=atraso)
            if prevista <= d and prevista <= hoje_:
                tentar("pagamento", d, lambda: fin_svc.pagar_conta(int(c["id"]), prevista, usuario))
        a_receber = consultar(
            "SELECT id, vencimento FROM contas_receber WHERE status = 'aberta' AND vencimento <= :d",
            {"d": d})
        for _, c in a_receber.iterrows():
            atraso = atraso_receber(int(c["id"]))
            if atraso is None:
                continue
            prevista = como_data(c["vencimento"]) + timedelta(days=atraso)
            if prevista <= d and prevista <= hoje_:
                tentar("recebimento", d, lambda: fin_svc.receber_conta(int(c["id"]), prevista, usuario))

        with get_engine().begin() as conn:
            registrar_log(conn, usuario, "carga_dia", d.isoformat())

    # cancelamentos: só de vendas recentes (o cancelamento é registrado "agora")
    ja = consultar(
        "SELECT 1 FROM log_operacoes WHERE acao = 'carga_cancelamentos' AND usuario_email = :u LIMIT 1",
        {"u": usuario})
    if ja.empty:
        recentes = consultar(
            """SELECT id FROM vendas WHERE status = 'concluida' AND forma_pagamento <> 'fiado'
               AND data_venda >= :d AND usuario_email = :u ORDER BY id DESC LIMIT 2""",
            {"d": plano.fim - timedelta(days=1), "u": usuario})
        for vid in recentes["id"]:
            tentar("cancelamento", plano.fim, lambda: vendas_svc.cancelar_venda(int(vid), usuario))
        with get_engine().begin() as conn:
            registrar_log(conn, usuario, "carga_cancelamentos", "ok")

    dur = (time.time() - t0) / 60
    print(f"\nConcluído em {dur:.1f} min. Operações gravadas: "
          + ", ".join(f"{k}={v}" for k, v in sorted(contadores.items())))
    if falhas:
        print(f"\n{len(falhas)} operações foram recusadas pelas regras de negócio. As primeiras:")
        for tipo, d, msg in falhas[:10]:
            print(f"  - {d} {tipo}: {msg}")

    r = consultar(
        """SELECT
             (SELECT COUNT(*) FROM vendas WHERE usuario_email = :u) AS vendas,
             (SELECT COALESCE(SUM(total), 0) FROM vendas WHERE usuario_email = :u
                 AND status = 'concluida') AS faturamento,
             (SELECT COUNT(*) FROM compras WHERE usuario_email = :u) AS compras,
             (SELECT COALESCE(SUM(total), 0) FROM compras WHERE usuario_email = :u
                 AND status = 'recebida') AS compras_valor,
             (SELECT COUNT(*) FROM producoes WHERE usuario_email = :u) AS producoes,
             (SELECT COUNT(*) FROM contas_receber WHERE status = 'aberta') AS receber_abertas,
             (SELECT COUNT(*) FROM contas_pagar WHERE status = 'aberta') AS pagar_abertas""",
        {"u": usuario}).iloc[0]
    print("\nConferência no banco (registros criados pelo script):")
    print(f"  vendas {int(r['vendas'])}  faturamento R$ {float(r['faturamento']):,.2f}")
    print(f"  compras {int(r['compras'])}  valor R$ {float(r['compras_valor']):,.2f}")
    print(f"  produções {int(r['producoes'])}")
    print(f"  contas a receber em aberto {int(r['receber_abertas'])}, "
          f"a pagar em aberto {int(r['pagar_abertas'])}")


# ======================================================================
def main():
    ap = argparse.ArgumentParser(description="Gera um ano de dados usando os services do sistema.")
    ap.add_argument("--inicio", type=date.fromisoformat, default=INICIO_PADRAO)
    ap.add_argument("--fim", type=date.fromisoformat, default=None, help="padrão: hoje")
    ap.add_argument("--semente", type=int, default=2026)
    ap.add_argument("--usuario", default=USUARIO_PADRAO)
    ap.add_argument("--simular", action="store_true", help="só planeja; não grava nada")
    ap.add_argument("--sim", action="store_true", help="não pedir confirmação")
    a = ap.parse_args()

    if a.fim is None:
        from services.util import hoje
        a.fim = hoje()
    if a.inicio > a.fim:
        raise SystemExit("A data inicial não pode ser depois da final.")

    os.chdir(RAIZ)
    plano = construir_plano(a.inicio, a.fim, a.semente)
    imprimir_resumo(plano)

    if a.simular:
        print("\nSimulação concluída. Nada foi gravado no banco.")
        return
    if not (RAIZ / ".streamlit" / "secrets.toml").exists():
        raise SystemExit("Arquivo .streamlit/secrets.toml não encontrado.")

    print(f"\nOs registros serão gravados no banco com o usuário '{a.usuario}'.")
    if not a.sim and input("Digite SIM para continuar: ").strip().upper() != "SIM":
        raise SystemExit("Cancelado.")

    try:
        ids = preparar_cadastros(a.usuario)
        executar(plano, ids, a.usuario)
    except KeyboardInterrupt:
        print("\nInterrompido. Rode de novo para continuar de onde parou.")


if __name__ == "__main__":
    main()