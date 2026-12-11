"""PULSAR COMERCIAL - Acompanhamento Diário (Varejo, VD e Total canais), visão do dia e do mês.

Mesmo racional do acompanhamento da Beauty Week (processar_beauty.py), para todos os dias do mês. Grava data/dia.json.

Metas
  Varejo: meta diária de cada loja do mês, a mesma do painel do mês: Metas/Metas_Canal_Loja.xlsx (diarizada), trocada pela
          meta mensal de "Metas/METAS <MÊS> VAREJO*.xlsx" quando houver, e lojas de Rua e Galeria sem meta aos domingos.
  VD e HUB: Acompanhamento Beauty Week/METAS/METAS DIA.xlsx, abas VD e HUB (PDV, ER/LOJA, PRAÇA, GVO, META, DIA).
          Dia sem linha na aba = ER sem meta (aparece com o realizado e "sem meta").
  Praça e GVO: os da planilha METAS DIA (última linha de cada PDV), senão os do dCentros.

Realizado
  Dia com arquivo em Acompanhamento Beauty Week/REALIZADOS (ou Dados/Hoje): pelo arquivo, com a venda de cada hora.
  Varejo sem arquivo do dia: o fechamento do painel do mês (data/pulsar_AAAA-MM.json), sem as horas.
  VD: só os dias com arquivo de pedidos.

Curva do dia (quanto se vende em cada hora), por canal (Varejo ainda separa shopping x demais):
  1. média dos últimos 4 dias fechados com arquivo do mesmo dia da semana; 2. do mesmo tipo de dia (útil, sábado, domingo);
  3. Varejo: mesmo dia da semana nos arquivos do mês e do mês anterior em Dados/ (cupons por hora);
     VD: média dos dias fechados; 4. uniforme no horário de funcionamento.
  Os dias da Beauty Week (26 a 29/11/2026) só entram se não houver outro dia, porque a venda por hora foi fora do padrão.
Projeção do dia: igual à da Beauty Week, com A = atingimento dos dias já fechados do mês.
"""
import json
import re
from datetime import date, datetime

import pandas as pd

import processar_beauty as pb
import processar_dados as p
from processar_hoje import receita_por_hora

ARQ_SAIDA = p.BASE / "data" / "dia.json"
FORA_DO_PADRAO = {"2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"}   # Beauty Week
# Meta total de um canal num dia específico, só para este acompanhamento (as bases de metas não mudam).
# Cada PDV recebe a meta do canal na proporção da sua meta do dia (peso do PDV).
AJUSTES = {
    "2026-11-30": {"varejo": 729_000, "vd": 3_900_000},
}


def ajustar(metas, canal):
    """Reescala a meta do dia de cada PDV para o total do canal em AJUSTES (metas = {(pdv, dia): meta})."""
    for dia, tot in AJUSTES.items():
        alvo = tot.get(canal)
        if alvo is None:
            continue
        atual = sum(v for (i, d), v in metas.items() if d == dia and v > 0)
        if not atual:
            print(f"  AJUSTE {canal} {dia}: sem meta de PDV para distribuir R$ {alvo:,.0f}")
            continue
        f = alvo / atual
        for k in [k for k, v in metas.items() if k[1] == dia and v > 0]:
            metas[k] = metas[k] * f
        print(f"  AJUSTE {canal} {dia}: meta R$ {atual:,.0f} -> R$ {alvo:,.0f}, pelo peso de cada PDV")
TIPO = ["dias úteis"] * 5 + ["sábados", "domingos"]
tipo_dia = lambda x: TIPO[pd.Timestamp(x).dayofweek]
media = lambda cs: [round(sum(c[i] for c in cs) / len(cs), 5) for i in range(24)] if cs else None
fmt = lambda d: f"{d[8:]}/{d[5:7]}"


def uniforme(abre, fecha):
    s = [1.0 if abre <= h < fecha else 0.0 for h in range(24)]
    return [round(x / sum(s), 5) for x in s]


def metas_varejo(ini, fim, centros):
    m = p.ler_metas(ini.year)
    m = m[(m["data"] >= ini) & (m["data"] <= fim)]
    forma, arq_f = p.diarizacao_do_mes(ini, "Canal Loja")   # formato dos dias do mês, se houver (mesma regra do painel do mês)
    lojas_forma = set()
    if forma is not None:
        lojas_forma = set(forma["loja"])
        m = pd.concat([m[~m["loja"].isin(lojas_forma)], forma], ignore_index=True)
        print(f"  Formato dos dias do Varejo: {arq_f.name} ({len(lojas_forma)} lojas)")
    meta_mes, info, arq = p.ler_meta_mensal(ini.month)
    if meta_mes is not None:
        m = p.diarizar(m, meta_mes, info)
        print(f"  Metas Varejo: {arq.name} (R$ {meta_mes.sum():,.0f}), diarizadas pelo formato de {p.ARQ_METAS.name}")
    else:
        print(f"  Metas Varejo: {p.ARQ_METAS.name} (R$ {m['meta'].sum():,.0f})")
    return p.ajustar_peso_rede(p.sem_domingo(m, centros, lojas_forma), ini, "PESO % VAREJO")


ARQ_DIARIZACAO_VD = p.BASE / "Metas" / "Diarização_VD.xlsx"


def metas_vd(ini, fim):
    """Meta diária do VD com a mesma mecânica do Varejo: meta mensal de cada ER (aba VD do "METAS <MÊS> VAREJO - VD")
    distribuída pelo formato da Diarização_VD.xlsx (mesmo layout da Metas_Canal_Loja). Sem meta mensal: vale a diarização."""
    if not ARQ_DIARIZACAO_VD.exists():
        return {}
    orig = p.ARQ_METAS
    try:
        p.ARQ_METAS = ARQ_DIARIZACAO_VD
        m = p.ler_metas(ini.year)
    finally:
        p.ARQ_METAS = orig
    m = m[(m["data"] >= ini) & (m["data"] <= fim)]
    forma, arq_f = p.diarizacao_do_mes(ini, "Canal VD")   # formato dos dias do VD no mês, se houver
    if forma is not None:
        m = pd.concat([m[~m["loja"].isin(set(forma["loja"]))], forma], ignore_index=True)
        print(f"  Formato dos dias do VD: {arq_f.name} ({forma['loja'].nunique()} ERs)")
    arqs = [a for a in p.PASTA_METAS.glob("*.xlsx") if not a.name.startswith("~$")
            and p.MESES_PT[ini.month - 1] in a.name.upper() and "VD" in a.name.upper()]
    mensal = None
    for arq in sorted(arqs, key=lambda a: a.stat().st_mtime, reverse=True):
        try:
            v = p.ler_excel(arq, sheet_name="VD")
        except Exception:
            continue
        cols = {p.normalizar(c): c for c in v.columns}
        c_meta = next((c for k, c in cols.items() if "META" in k), None)
        c_pdv = cols.get("PDV")
        if c_meta is None or c_pdv is None:
            continue
        v = v[pd.to_numeric(v[c_pdv], errors="coerce").notna()].copy()
        v["loja"] = v[c_pdv].map(p.cod_loja)
        mensal = v.groupby("loja")[c_meta].sum()
        info = v.groupby("loja").agg(nome=(cols.get("ER", c_pdv), "first"), praca=(cols.get("PRACA", c_pdv), "first"))
        m = p.diarizar(m, mensal, info)
        print(f"  Metas VD: {arq.name}, aba VD (R$ {mensal.sum():,.0f}), diarizadas pelo formato de {ARQ_DIARIZACAO_VD.name}")
        break
    if mensal is None:
        print(f"  Metas VD: {ARQ_DIARIZACAO_VD.name} (R$ {m['meta'].sum():,.0f}), sem meta mensal do VD para o mês")
    m = p.ajustar_peso_rede(m, ini, "PESO % VD")
    return {(l, d.strftime("%Y-%m-%d")): float(v) for l, d, v in zip(m["loja"], m["data"], m["meta"])}


def cadastro(aba):
    """Última linha de cada PDV da aba da METAS DIA (nome, praça, GVO), mesmo sem meta."""
    n = len(pb.AVISOS)
    try:
        m = pb.ler_metas(aba, dia_padrao="2000-01-01", sem_meta_ok=True)
        del pb.AVISOS[n:]   # metas repetidas são avisadas na leitura das metas, não aqui
    except Exception:
        return pd.DataFrame(columns=["id", "nome", "praca", "gvo"]).set_index("id")
    return m.sort_values("dia").drop_duplicates("id", keep="last").set_index("id")[["nome", "praca", "gvo"]]


def grade(ids, dias, metas, cad, centros, hoje):
    """Uma linha por PDV e dia do mês (meta do dia ou 0) no formato de pb.montar. Dias futuros só com meta."""
    linhas = []
    for i in ids:
        c = cad.loc[i] if i in cad.index else None
        cen = centros.loc[i] if i in centros.index else None
        nome = c["nome"] if c is not None else (cen["LOJA"] if cen is not None else i)
        praca = c["praca"] if c is not None else (cen["PRAÇA"] if cen is not None else "—")
        # GVO: o do cadastro de lojas (dCentros) manda; sem ele, o da planilha de metas
        gvo = cen["GVO"] if cen is not None and pd.notna(cen["GVO"]) and str(cen["GVO"]).strip() else (c["gvo"] if c is not None else "—")
        for d in dias:
            mt = float(metas.get((i, d), 0.0))
            if d > hoje and mt <= 0:
                continue
            linhas.append({"id": i, "nome": nome, "praca": praca, "gvo": gvo, "meta": mt, "dia": d})
    return pd.DataFrame(linhas, columns=["id", "nome", "praca", "gvo", "meta", "dia"])


RECEITA_DIA = "Receita liquida (-) trocas"   # realizado do Acompanhamento Diário (loja e consultor): receita líquida menos trocas


def cupons_agregados(arq):
    """Cupons efetivados de um export (por cupom) -> dia x loja x consultor: receita (−) trocas, boletos, itens e B1.
    Mesmas regras do painel (brinde abaixo de R$ 1 fora dos boletos; sacola fora dos itens). Cache até o arquivo mudar."""
    cache = p.PASTA_CACHE / f"dia_{arq.stem}_v2.pkl"   # v2: + BT, BP e elegíveis ao BP
    chave = (arq.stat().st_size, int(arq.stat().st_mtime))
    if cache.exists():
        try:
            k, df = pd.read_pickle(cache)
            if k == chave:
                return df
        except Exception:
            pass
    cols = ["Loja", "Data", "Status cupom", "Qtd itens", "Campanhas", "Consultores", RECEITA_DIA]
    if not set(cols) <= set(p.ler_excel(arq, nrows=0).columns):
        return None   # formato antigo (item a item): fica com o fechamento do painel
    v = p.ler_excel(arq, usecols=cols)
    v = v[v["Status cupom"] == "Efetivado"]
    camp = v["Campanhas"].fillna("").astype(str).str.upper()
    sacola = camp.str.contains("SACOLA")
    itens = (v["Qtd itens"] - sacola.astype(int)).clip(lower=0)
    venda = v[RECEITA_DIA] >= p.LIMITE_BRINDE
    df = pd.DataFrame({"dia": pd.to_datetime(v["Data"], format="%d/%m/%Y").dt.strftime("%Y-%m-%d"),
                       "loja": v["Loja"].map(pb.cod).replace(pb.SOMAR_EM),
                       "consultor": v["Consultores"].fillna("").astype(str).str.strip(),
                       "rec": v[RECEITA_DIA], "bol": venda.astype(int), "it": itens.where(venda, 0), "b1": (venda & (itens <= 1)).astype(int),
                       "bt": (venda & camp.str.contains("BOLETO TURBINADO")).astype(int),
                       "bp": (venda & camp.str.contains("BOLETO PROMOCIONAL")).astype(int),
                       "bpe": (venda & (v[RECEITA_DIA] >= p.SARRAFO_BP)).astype(int)})
    df = df.groupby(["dia", "loja", "consultor"], as_index=False)[["rec", "bol", "it", "b1", "bt", "bp", "bpe"]].sum()
    p.PASTA_CACHE.mkdir(exist_ok=True)
    pd.to_pickle((chave, df), cache)
    return df


def cupons_do_mes(ini, dias_mes):
    """dia -> cupons agregados (dia x loja x consultor). Para cada dia vale o arquivo gravado por último:
    primeiro os exports de Dados/<Mês> (fechamento), depois os de REALIZADOS/VAREJO e Dados/Hoje (mais novos)."""
    dados = [a for a in sorted(p.PASTA_VENDAS.rglob("cupom_venda*.xlsx")) if not a.name.startswith("~$")
             and "Hoje" not in a.parts and p.mes_do_arquivo(a) == (ini.year, ini.month)]
    arqs = sorted(dados, key=lambda a: a.stat().st_mtime) + list(pb.arquivos_varejo())
    por_dia = {}
    for a in arqs:
        g = cupons_agregados(a)
        if g is None:
            continue
        for d, gg in g.groupby("dia"):
            if d in dias_mes:
                por_dia[d] = gg
    return por_dia


def varejo_dos_cupons(por_dia, dias_arquivo):
    """Realizado por loja dos dias sem arquivo com hora (REALIZADOS): dos exports de Dados/<Mês>, receita (−) trocas."""
    fr = [g.groupby(["dia", "loja"], as_index=False)[["rec", "bol", "it", "b1"]].sum() for d, g in por_dia.items() if d not in dias_arquivo]
    if not fr:
        return pd.DataFrame(columns=["id", "dia", "hm", "valor", "bol", "it", "b1"])
    g = pd.concat(fr, ignore_index=True)
    return pd.DataFrame({"id": g["loja"], "dia": g["dia"], "hm": None, "valor": g["rec"], "bol": g["bol"], "it": g["it"], "b1": g["b1"]})


def varejo_do_painel(ini, dias_arquivo):
    """Fechamento do painel do mês (pulsar_AAAA-MM.json) dos dias sem arquivo de cupons: realizado, boletos, itens e B1."""
    arq = p.BASE / "data" / f"pulsar_{ini:%Y-%m}.json"
    if not arq.exists():
        return pd.DataFrame(columns=["id", "dia", "hm", "valor", "bol", "it", "b1"]), None
    P = json.loads(arq.read_text(encoding="utf-8"))
    fr = []
    for l in P["lojas"]:
        for k, v in enumerate(l.get("rec") or []):
            d = (ini + pd.Timedelta(days=k)).strftime("%Y-%m-%d")
            if d in dias_arquivo or not (v or (l.get("bol") or [0] * 99)[k]):
                continue
            g = lambda c: float((l.get(c) or [0] * 99)[k] or 0)
            fr.append({"id": l["id"], "dia": d, "hm": None, "valor": float(v), "bol": g("bol"), "it": g("it"), "b1": g("b1")})
    return pd.DataFrame(fr, columns=["id", "dia", "hm", "valor", "bol", "it", "b1"]), P.get("ontem")


def consultores_mes(ini, dias_mes, por_dia=None):
    """Meta e realizado por consultor e dia (Varejo). Meta: a diarizada do painel do mês (data/pulsar_AAAA-MM.json, mesma
    regra: meta do mês do consultor no formato da loja). Realizado: o arquivo de cupons do dia (REALIZADOS/VAREJO ou
    Dados/Hoje; o mais novo de cada dia), com as regras do painel do mês; dia sem arquivo usa o fechamento do painel."""
    arq = p.BASE / "data" / f"pulsar_{ini:%Y-%m}.json"
    if not arq.exists():
        return None
    P = json.loads(arq.read_text(encoding="utf-8"))
    ontem = P.get("ontem") or ""
    if por_dia is None:
        por_dia = cupons_do_mes(ini, dias_mes)
    real, info, completo = {}, {}, {}
    for d, gg in por_dia.items():
        for r in gg.itertuples():
            cod, _, nome = str(r.consultor).partition(" - ")
            cod = cod.strip()
            if cod in ("", "0") or "SEM CONSULTOR" in str(r.consultor).upper():
                continue
            i = f"{cod}@{r.loja}"
            x = real.setdefault((i, d), [0.0, 0, 0, 0, 0, 0, 0])
            for j, k in enumerate(("rec", "bol", "it", "b1", "bt", "bp", "bpe")):
                x[j] += float(getattr(r, k)) if j == 0 else int(getattr(r, k))
            info.setdefault(i, [p.nome_curto(nome or r.consultor), str(r.loja)])
            completo.setdefault((str(r.loja), p.normalizar(nome)), i)
    linhas = []
    for c in P.get("consultores", []):
        # meta ligada só pelo nome (consultor sem venda até o fechamento do painel): se já vendeu hoje na mesma loja, usa o código dele
        if str(c["id"]).startswith("n:"):
            nm, _, lj = c["id"][2:].rpartition("@")
            cod = completo.get((lj, p.normalizar(nm)))
            if cod:
                c = {**c, "id": cod}
        info[c["id"]] = [c["nome"], c["loja"]]
        meta, rec = c.get("meta") or [], c.get("rec") or []
        ser = lambda nome, k: float((c.get(nome) or [])[k]) if k < len(c.get(nome) or []) else 0
        for k, d in enumerate(dias_mes):
            m = meta[k] if k < len(meta) else 0
            if (c["id"], d) in real:
                x = real.pop((c["id"], d))
            elif d not in por_dia and d <= ontem and k < len(rec):   # dia sem export de cupons: fechamento do painel
                x = [rec[k]] + [ser(n, k) for n in ("bol", "it", "b1", "bt", "bp", "bpe")]
            else:
                x = [0] * 7
            if m or x[0]:
                linhas.append([c["id"], d, round(float(m), 2), round(float(x[0]), 2)] + [int(v) for v in x[1:]])
    for (i, d), x in real.items():    # quem vendeu e ainda não está no painel do mês
        if x[0]:
            linhas.append([i, d, 0.0, round(x[0], 2)] + [int(v) for v in x[1:]])
    return {"info": info, "linhas": linhas}


# ---------------------------------------------------------------- comparação com o ano anterior
DATAS_FIXAS = {"12-24", "12-25", "12-31"}   # comparadas com o mesmo dia do calendário; os demais dias, com o mesmo dia da semana


def dia_ano_anterior(d):
    """Dia equivalente do ano anterior: mesmo dia da semana (364 dias antes; 11/12/2026 = 12/12/2025);
    nas datas fixas (24, 25 e 31/12), o mesmo dia do calendário."""
    t = pd.Timestamp(d)
    if d[5:] in DATAS_FIXAS:
        return t.replace(year=t.year - 1).strftime("%Y-%m-%d")
    return (t - pd.Timedelta(days=364)).strftime("%Y-%m-%d")


def _cache_aa(nome, arqs, ler):
    chave = "|".join(f"{a.name}:{a.stat().st_size}:{int(a.stat().st_mtime)}" for a in arqs)
    cache = p.PASTA_CACHE / f"dia_aa_{nome}.pkl"
    if cache.exists():
        try:
            k, df = pd.read_pickle(cache)
            if k == chave:
                return df
        except Exception:
            pass
    df = pd.concat([ler(a) for a in arqs], ignore_index=True).groupby(["loja", "dia", "h"], as_index=False)["v"].sum()
    p.PASTA_CACHE.mkdir(exist_ok=True)
    pd.to_pickle((chave, df), cache)
    return df


def ano_anterior(ini):
    """Venda do ano anterior por loja, dia e hora (Varejo: cupons, receita líquida (−) trocas; VD: pedidos com NF)
    para os meses que a comparação usa (o mês e o anterior, por causa dos 364 dias)."""
    alvos = {(ini.year - 1, ini.month), ((ini - pd.Timedelta(days=1)).year - 1, (ini - pd.Timedelta(days=1)).month)}
    vistos, cup = set(), []
    for a in sorted(list(p.PASTA_VENDAS.rglob("cupom_venda*.xlsx")) + list(p.PASTA_VENDAS.rglob("cupom_venda*.csv"))):
        if a.name.startswith("~$") or "Hoje" in a.parts or p.mes_do_arquivo(a) not in alvos or a.name in vistos:
            continue
        vistos.add(a.name); cup.append(a)
    def ler_v(a):
        v = p.ler_excel(a, usecols=["Loja", "Data", "Hora", "Status cupom", RECEITA_DIA])
        v = v[v["Status cupom"] == "Efetivado"]
        return pd.DataFrame({"loja": v["Loja"].map(pb.cod).replace(pb.SOMAR_EM),
                             "dia": pd.to_datetime(v["Data"], format="%d/%m/%Y").dt.strftime("%Y-%m-%d"),
                             "h": pd.to_numeric(v["Hora"].astype(str).str.slice(0, 2), errors="coerce").fillna(0).astype(int),
                             "v": v[RECEITA_DIA]})
    ped = []
    for a in sorted(p.PASTA_VENDAS.rglob("pedidos_nf_emitida*.xlsx")):
        m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", a.name)
        if m and (int(m[3]), int(m[2])) in alvos and not a.name.startswith("~$"):
            ped.append(a)
    def ler_d(a):
        v = pb.ler_pedidos(a)
        v = v[v["DetalheSituaçãoComercial"].astype(str).str.strip().str.upper() != pb.CANCELADO_VD]
        aut = pd.to_datetime(v["DataAutorizaçãoFaturamento"], format="%d/%m/%Y %H:%M", errors="coerce")
        return pd.DataFrame({"loja": v["EstruturaPai"].map(pb.cod).fillna(v["CanalDistribuicao"].map(pb.cod)).replace(pb.SOMAR_EM),
                             "dia": pd.to_datetime(v["DataFaturamento"], format="%d/%m/%Y", errors="coerce").dt.strftime("%Y-%m-%d"),
                             "h": aut.dt.hour.fillna(0).astype(int), "v": v["ValorPedido"]})
    out = {}
    if cup:
        out["varejo"] = _cache_aa(f"varejo_{ini:%Y%m}", cup, ler_v)
        print(f"  Ano anterior Varejo: {', '.join(a.name for a in cup)}")
    if ped:
        out["vd"] = _cache_aa(f"vd_{ini:%Y%m}", ped, ler_d)
        print(f"  Ano anterior VD: {', '.join(a.name for a in ped)}")
    return out


def marcar_ano_anterior(ls, aa, ultimo):
    """aa = venda do dia equivalente do ano anterior (dia inteiro)."""
    if aa is None or aa.empty:
        return
    tot = aa.groupby(["loja", "dia"])["v"].sum()
    for x in ls:
        k = (x["id"], dia_ano_anterior(x["dia"]))
        if k in tot.index:
            x["aa"] = round(float(tot[k]), 2)


def hist_dados(ini):
    """Venda por loja, dia e hora dos arquivos do mês e do mês anterior em Dados/ (cache por arquivo)."""
    ant = (ini - pd.Timedelta(days=1))
    meses = {(ini.year, ini.month), (ant.year, ant.month)}
    arqs = [a for a in sorted(p.PASTA_VENDAS.rglob("cupom_venda*.xlsx")) if not a.name.startswith("~$")
            and "Hoje" not in a.parts and p.mes_do_arquivo(a) in meses]
    if not arqs:
        return None
    h = pd.concat([receita_por_hora(a) for a in arqs], ignore_index=True)
    return pd.DataFrame({"id": h["loja"], "d": h["data"].dt.strftime("%Y-%m-%d"), "h": h["hora"], "v": h["rec"]})


def projecao(dias, rv, rd, lv, ld, shopping, hist, hoje):
    v_h, d_h = pb.por_hora(rv.dropna(subset=["hm"])), pb.por_hora(rd)
    tipo = lambda df: {"shopping": pb.partes(df[df["id"].isin(shopping)]), "demais": pb.partes(df[~df["id"].isin(shopping)])}
    ok_v = lambda c: c and c["shopping"] and c["demais"]
    pad_v = {"shopping": uniforme(10, pb.FECHA_SHOPPING), "demais": uniforme(9, pb.FECHA_DEMAIS)}
    pad_d = uniforme(pb.VD_ABRE, pb.VD_FECHA)
    out = {c: {"curvas": {}, "refs": {}, "prior": {}, "base": {}} for c in ("varejo", "vd")}
    cache_v, cache_d = {}, {}
    cv = lambda x: cache_v.setdefault(x, tipo(v_h[v_h["d"] == x]))
    cd = lambda x: cache_d.setdefault(x, pb.partes(d_h[d_h["d"] == x]))

    def escolher(fech, d, curva, ok):
        normais = [x for x in fech if x not in FORA_DO_PADRAO]
        for rot, cands in ((f"média das últimas {SEMANA[pd.Timestamp(d).dayofweek]}s", [x for x in normais if pd.Timestamp(x).dayofweek == pd.Timestamp(d).dayofweek]),
                           (f"média dos últimos {tipo_dia(d)}", [x for x in normais if tipo_dia(x) == tipo_dia(d)])):
            cs = [x for x in cands if ok(curva(x))][-4:]
            if cs:
                return cs, f"{rot} ({', '.join(fmt(x) for x in cs)})"
        return [], None

    for d in dias:
        fech_v = sorted(x for x in set(v_h["d"]) if x < d and x < hoje)
        fech_d = sorted(x for x in set(d_h["d"]) if x < d and x < hoje)
        # Varejo
        cs, rot = escolher(fech_v, d, cv, ok_v)
        hc = None
        if hist is not None:
            g = hist[(hist["d"] < d) & ~hist["d"].isin(FORA_DO_PADRAO)]
            g = g[pd.to_datetime(g["d"]).dt.dayofweek == pd.Timestamp(d).dayofweek]
            g = g[g["d"].isin(sorted(set(g["d"]))[-4:])]
            hc = tipo(g) if len(g) else None
        if cs:
            out["varejo"]["curvas"][d] = {k: media([cv(x)[k] for x in cs]) for k in ("shopping", "demais")}
            out["varejo"]["base"][d] = rot
        elif ok_v(hc):
            out["varejo"]["curvas"][d] = hc
            out["varejo"]["base"][d] = f"média das últimas {SEMANA[pd.Timestamp(d).dayofweek]}s (cupons por hora em Dados/)"
        elif [x for x in fech_v if ok_v(cv(x))]:
            xs = [x for x in fech_v if ok_v(cv(x))][-4:]
            out["varejo"]["curvas"][d] = {k: media([cv(x)[k] for x in xs]) for k in ("shopping", "demais")}
            out["varejo"]["base"][d] = f"média dos dias fechados ({', '.join(fmt(x) for x in xs)})"
        else:
            out["varejo"]["curvas"][d] = pad_v
            out["varejo"]["base"][d] = "uniforme no horário das lojas"
        refs = [cv(x) for x in fech_v[-6:]] + [hc, pad_v]
        out["varejo"]["refs"][d] = [r for r in refs if ok_v(r)]
        # VD
        cs, rot = escolher(fech_d, d, cd, bool)
        todos = [x for x in fech_d if cd(x)]
        normais = [x for x in todos if x not in FORA_DO_PADRAO]
        if cs:
            out["vd"]["curvas"][d], out["vd"]["base"][d] = media([cd(x) for x in cs]), rot
        elif normais or todos:
            xs = (normais or todos)[-4:]
            out["vd"]["curvas"][d] = media([cd(x) for x in xs])
            out["vd"]["base"][d] = f"média dos dias fechados ({', '.join(fmt(x) for x in xs)})"
        else:
            out["vd"]["curvas"][d], out["vd"]["base"][d] = pad_d, "uniforme das 8h às 19h"
        out["vd"]["refs"][d] = [r for r in [cd(x) for x in todos[-6:]] + [pad_d] if r]
        # atingimento dos dias fechados do mês (só lojas/ERs com meta)
        for c, ls in (("varejo", lv), ("vd", ld)):
            m = sum(x["meta"] for x in ls if x["dia"] < d and x["dia"] < hoje and x["meta"] > 0)
            r = sum(x["real"] for x in ls if x["dia"] < d and x["dia"] < hoje and x["meta"] > 0)
            out[c]["prior"][d] = round(r / m, 4) if m else None
    return out


SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def main(mes=None):
    """Processa um mês (AAAA-MM; padrão: o mês atual). Mês passado: todos os dias contam como fechados."""
    pb.AVISOS.clear()
    pb.VISTOS.clear()   # pedidos do VD já lidos: zera a cada mês processado
    hoje_d = date.today()
    passado = False
    if mes and mes != hoje_d.strftime("%Y-%m"):
        ini_m = pd.Timestamp(mes + "-01")
        hoje_d = (ini_m + pd.offsets.MonthEnd(0) + pd.Timedelta(days=1)).date()
        passado = True
        hoje_d_mes = ini_m
    centros = p.ler_centros()
    clu = centros["CLUSTER"].astype(str).str.strip().str.upper()
    shopping = set(clu[clu == "SHOPPING"].index)
    ini = hoje_d_mes if passado else pd.Timestamp(hoje_d.replace(day=1))
    fim = ini + pd.offsets.MonthEnd(0)
    dias_mes = [d.strftime("%Y-%m-%d") for d in pd.date_range(ini, fim)]
    hoje = hoje_d.strftime("%Y-%m-%d")
    no_mes = lambda df: df[df["dia"].isin(dias_mes)]

    # realizado
    rv_arq = no_mes(pb.realizado_varejo())
    por_dia = cupons_do_mes(ini, dias_mes)
    rv_dados = varejo_dos_cupons(por_dia, set(rv_arq["dia"]))
    rv_pan, ontem_painel = varejo_do_painel(ini, set(rv_arq["dia"]) | set(rv_dados["dia"]))
    rv_pan = pd.concat([rv_dados, rv_pan], ignore_index=True)
    rv = pd.concat([rv_arq, rv_pan], ignore_index=True)
    rd = no_mes(pb.realizado_vd())
    rh = rd.drop(columns="id").rename(columns={"hub": "id"})

    # metas e cadastro
    mv = metas_varejo(ini, fim, centros)
    mv_d = {(l, d.strftime("%Y-%m-%d")): v for l, d, v in zip(mv["loja"], mv["data"], mv["meta"])}
    # lojas com meta no mês + lojas do cadastro com venda no mês e sem meta (aparecem com o realizado e "sem meta", fora do %)
    lojas_v = sorted(set(mv.loc[mv["meta"] > 0, "loja"]) | (set(rv["id"].dropna()) & set(centros.index)))
    md, mh = pb.ler_metas("VD"), pb.ler_metas("HUB")
    md_d = metas_vd(ini, fim)
    # linha da METAS DIA (aba VD) para a ER no dia vale por cima da diarização
    md_d.update({(i, d): v for i, d, v in zip(md["id"], md["dia"], md["meta"]) if d in dias_mes})
    # dia passado sem nenhum arquivo de pedidos do VD (antes de a extração começar): sem meta, para não contar como venda zero
    sem_vd = {d for d in dias_mes if d < hoje and d not in set(rd["dia"].dropna())}
    if sem_vd:
        md_d = {k: v for k, v in md_d.items() if k[1] not in sem_vd}
        print(f"  VD sem pedidos de {len(sem_vd)} dia(s) passados do mês ({fmt(min(sem_vd))} a {fmt(max(sem_vd))}): meta desses dias fora do acompanhamento")
    mh_d = {(i, d): v for i, d, v in zip(mh["id"], mh["dia"], mh["meta"]) if d in dias_mes}
    for canal, metas in (("varejo", mv_d), ("vd", md_d)):
        ajustar(metas, canal)
    cad_v, cad_d, cad_h = cadastro("VAREJO"), cadastro("VD"), cadastro("HUB")
    gv = grade(lojas_v, dias_mes, mv_d, cad_v, centros, hoje)
    gd = grade(sorted(set(cad_d.index) | {i for (i, _), v in md_d.items() if v > 0}), dias_mes, md_d, cad_d, centros, hoje)
    gh = grade(sorted(cad_h.index), dias_mes, mh_d, cad_h, centros, hoje)

    lv, sv, av = pb.montar(gv, rv, centros, lambda i: {"shopping": i in shopping, "fecha": pb.FECHA_SHOPPING if i in shopping else pb.FECHA_DEMAIS,
                                                        "cluster": str(centros["CLUSTER"].get(i, "Sem cluster")).strip()})
    ld, sd, ad = pb.montar(gd, rd, centros, lambda i: {"fecha": pb.VD_FECHA})
    lh, _, ah = pb.montar(gh, rh, centros, lambda i: {"fecha": pb.VD_FECHA})
    # gerente de canal (GCVO/GPVO) pelo dCentros; PDV fora do cadastro (algumas ERs) pelo GVO dele
    txt = lambda v: str(v).strip() if pd.notna(v) and str(v).strip() else None
    gcv_id = {i: txt(v) for i, v in centros["GCVO/GPVO"].items()}
    gcv_gvo = {}
    for g, v in zip(centros["GVO"], centros["GCVO/GPVO"]):
        if txt(g) and txt(v):
            gcv_gvo.setdefault(txt(g).upper(), txt(v))
    for ls in (lv, ld, lh):
        for x in ls:
            x["gcv"] = gcv_id.get(x["id"]) or gcv_gvo.get(str(x["gvo"]).strip().upper()) or "Sem cadastro"
    # dia fechado pelo painel do mês (sem hora): conta como dia inteiro
    for d in set(rv_pan["dia"]):
        av[d] = av.get(d) if isinstance(av.get(d), str) else "23:59"
    av = {d: h for d, h in av.items() if isinstance(h, str)}
    for ls in (lv, ld, lh):
        for x in ls:
            if not any(x["h"]):
                x["h"] = []
    for x in lh:
        x["temMeta"] = x["meta"] > 0

    aa = ano_anterior(ini)
    ult_dado = max(set(av) | set(ad)) if (av or ad) else hoje
    marcar_ano_anterior(lv, aa.get("varejo"), ult_dado)
    marcar_ano_anterior(ld, aa.get("vd"), ult_dado)
    com_dado = sorted(set(av) | set(ad))
    ultimo = min(max([hoje] + [d for d in com_dado if d <= dias_mes[-1]]), dias_mes[-1])
    dias = [d for d in dias_mes if d <= ultimo]
    pj = projecao(dias, rv, rd, lv, ld, shopping, hist_dados(ini), hoje if passado else (max(com_dado) if com_dado else hoje))
    saida = {"geradoEm": datetime.now().isoformat(timespec="minutes"), "mes": f"{ini:%Y-%m}", "dias": dias, "diasMes": len(dias_mes),
             "painelAte": ontem_painel,
             "varejo": {"ate": av, "lojas": lv, "semMeta": sv, **pj["varejo"]},
             "vd": {"ate": ad, "lojas": ld, "semMeta": sd, "curva": uniforme(pb.VD_ABRE, pb.VD_FECHA), "abre": pb.VD_ABRE, "fecha": pb.VD_FECHA,
                    "det": pb.detalhe_vd(rd), **pj["vd"]},
             "hub": {"ate": ah, "lojas": lh, "semMeta": [], "curva": uniforme(pb.VD_ABRE, pb.VD_FECHA)}, "avisos": pb.AVISOS,
             "consultores": consultores_mes(ini, dias_mes, por_dia)}
    texto = json.dumps(saida, ensure_ascii=False, separators=(",", ":"))
    arq_mes = ARQ_SAIDA.with_name(f"dia_{ini:%Y-%m}.json")
    arq_mes.write_text(texto, encoding="utf-8")
    if not passado:
        ARQ_SAIDA.write_text(texto, encoding="utf-8")
    meses = sorted(a.stem[4:] for a in ARQ_SAIDA.parent.glob("dia_????-??.json"))
    ARQ_SAIDA.with_name("dia_meses.json").write_text(json.dumps(meses), encoding="utf-8")

    for canal, ls, ate in (("Varejo", lv, av), ("VD", ld, ad)):
        mm = sum(x["meta"] for x in ls); rm = sum(x["real"] for x in ls if x["dia"] <= ultimo)
        print(f"  {canal} mês {ini:%m/%Y}: meta R$ {mm:,.0f} | realizado até {fmt(ultimo)} R$ {rm:,.0f} ({rm / mm if mm else 0:.1%})")
    for canal, ls, sm, ate in (("Varejo", lv, sv, av), ("VD", ld, sd, ad)):
        d = ultimo
        m = sum(x["meta"] for x in ls if x["dia"] == d); r = sum(x["real"] for x in ls if x["dia"] == d)
        s = sum(x["real"] for x in sm if x["dia"] == d)
        print(f"{canal} {d}: meta R$ {m:,.0f} | realizado R$ {r:,.0f} ({r / m if m else 0:.1%}) até {ate.get(d, '—')}"
              + (f" | sem meta: R$ {s:,.0f} ({', '.join(x['id'] for x in sm if x['dia'] == d)})" if s else ""))
    print(f"Curva {ultimo}: Varejo pela {pj['varejo']['base'][ultimo]}; VD pela {pj['vd']['base'][ultimo]}; "
          f"atingimento dos dias fechados do mês: Varejo {pj['varejo']['prior'][ultimo]}, VD {pj['vd']['prior'][ultimo]}")
    print(f"OK -> {arq_mes.relative_to(p.BASE)} ({arq_mes.stat().st_size / 1e6:.1f} MB)" + ("" if passado else f" e {ARQ_SAIDA.relative_to(p.BASE)}"))


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        main(sys.argv[1])            # ex.: python processar_dia.py 2026-11
    else:
        hoje_ = date.today()
        if hoje_.day <= 3:           # começo do mês: refaz o mês anterior (o último dia ainda pode mudar na extração da manhã)
            main((pd.Timestamp(hoje_.replace(day=1)) - pd.Timedelta(days=1)).strftime("%Y-%m"))
        main()
