"""PULSAR COMERCIAL - processa as planilhas locais e gera dados/pulsar.json.

Entradas (relativas a esta pasta):
  Dados/<Mês>/cupom_venda_*.xlsx   cupons de venda exportados do Retaguarda GB
  Metas/Metas_Canal_Loja.xlsx      meta diarizada por loja (PDV x dia)
  dCentros/dCentros.xlsx           cadastro de lojas e hierarquia (GVO, GCVO/GPVO, GRVO...)

Saída:
  dados/pulsar.json   mês corrente (dia a dia por loja e por consultor) + período de referência

Uso:
  python processar_dados.py
"""
import json
import re
import shutil
import subprocess
import tempfile
import unicodedata
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
PASTA_VENDAS = BASE / "Dados"
ARQ_METAS = BASE / "Metas" / "Metas_Canal_Loja.xlsx"          # meta diarizada: dá o formato (peso de cada dia)
PASTA_METAS_CONS = BASE / "Metas" / "Consultores"                # metas mensais por consultor (ver LEIA-ME da pasta)
PASTA_METAS = BASE / "Metas"                                    # metas mensais: "METAS <MÊS> VAREJO*.xlsx", aba VAREJO
MESES_PT = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO",
            "OUTUBRO", "NOVEMBRO", "DEZEMBRO"]
ARQ_CENTROS = BASE / "dCentros" / "dCentros.xlsx"
ARQ_PLANO = BASE / "Plano BM" / "Plano_BM_2026.xlsx"
PASTA_CACHE = BASE / ".cache"
ARQ_SAIDA = BASE / "data" / "pulsar.json"     # site publicado (não confundir com a pasta Dados, das vendas)

# Canais de venda (código do "Canal de vendas" do Retaguarda) e alavancas comparadas no cluster
CANAIS = {"cal": ["24"], "vfl": ["20"], "wpp": ["3", "4"], "exp": ["13", "14", "15", "16", "17", "18"],
          "par": ["11"], "vic": ["10", "25"]}
ALAVANCAS = list(CANAIS) + ["cl", "cb", "fc"]
RECEITA = "Receita liquida"   # mesma base da meta (receita líquida dos cupons efetivados)
# Consultores digitais (atendem pela carteira no WhatsApp, em várias lojas): comparados só entre si, fora do time das lojas.
# Código do Retaguarda -> nome. Para incluir alguém, acrescente o código aqui.
DIGITAIS = {
    "1130": "Allana Karoline Constantino dos Santos (São Luís)",
    "1413": "João Gabriel Carvalho Barros (São Luís)",
    "1282": "Wanessa Caroline dos Santos Menezes (Natal)",
    "795": "Emilly Kailany Vicente da Silva (Natal)",
}
SARRAFO_BP = 120.0            # boleto elegível ao Boleto Promocional: receita do cupom a partir de R$ 120
LIMITE_BRINDE = 1.0           # cupom com receita abaixo disso é brinde (ex.: Ação de Fluxo), não venda
MESES_REFERENCIA = 3          # IPB e preço médio "normais" de cada loja = média dos 3 meses anteriores


try:
    import python_calamine  # noqa: F401  leitor de Excel bem mais rápido, se instalado
    MOTOR = "calamine"
except ImportError:
    MOTOR = None


def ler_csv(caminho: Path, **kw) -> pd.DataFrame:
    """Export do Retaguarda em CSV (separador ;, vírgula decimal, latin-1): mesmas colunas do Excel."""
    return pd.read_csv(caminho, sep=";", decimal=",", thousands=".", encoding="latin-1", low_memory=False,
                       usecols=kw.get("usecols"), nrows=kw.get("nrows"), dtype={"Loja": str, "Data": str, "Hora": str})


def ler_excel(caminho: Path, **kw) -> pd.DataFrame:
    """Lê um Excel (ou CSV do Retaguarda); se estiver aberto (bloqueado), lê uma cópia temporária."""
    if Path(caminho).suffix.lower() == ".csv":
        return ler_csv(Path(caminho), **kw)
    reserva = PASTA_CACHE / caminho.name
    try:
        df = pd.read_excel(caminho, engine=MOTOR, **kw)
        if caminho.stat().st_size < 5_000_000:  # guarda cópia dos arquivos pequenos (metas, cadastro)
            PASTA_CACHE.mkdir(exist_ok=True)
            shutil.copy2(caminho, reserva)
        return df
    except PermissionError:
        copia = Path(tempfile.gettempdir()) / f"pulsar_{caminho.name}"
        try:
            try:
                shutil.copy2(caminho, copia)
            except PermissionError:
                # o Excel bloqueia a leitura pelo Python, mas o Windows ainda consegue copiar o arquivo
                cmd = f"Copy-Item -LiteralPath '{caminho.resolve()}' -Destination '{copia}' -Force"
                if subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True).returncode != 0:
                    raise PermissionError(caminho)
        except PermissionError:
            if not reserva.exists():
                raise SystemExit(f"Feche o arquivo {caminho.name} no Excel e rode de novo.")
            print(f"  {caminho.name} está aberto no Excel; usando a última cópia salva.")
            copia = reserva
        return pd.read_excel(copia, engine=MOTOR, **kw)


def cod_loja(valor) -> str:
    # "12175.1" (quiosque) é somado à loja 12175, que é onde as vendas dele caem.
    return str(valor).strip().split(".")[0]


def nome_curto(texto: str) -> str:
    partes = [p for p in re.split(r"\s+", str(texto).strip()) if p]
    if not partes:
        return str(texto)
    nome = partes[0] if len(partes) == 1 else f"{partes[0]} {partes[-1]}"
    return nome.title()


# ---------------------------------------------------------------- vendas
def ler_cupons(arq: Path) -> pd.DataFrame:
    """Devolve um cupom efetivado por linha: Loja, Data, Qtd itens, receita, Consultores.

    Aceita os dois formatos exportados pelo Retaguarda:
      - por cupom (Qtd itens, Receita liquida, Consultores), usado a partir de setembro;
      - item a item (Quantidade, Receita liquida total, Consultor), usado até agosto.
    A sacola entra como item no Retaguarda e distorce IPB e %B1. No formato item a item ela é retirada
    pela descrição; no formato por cupom, desconta-se 1 item quando o cupom tem a campanha da sacola
    (testado em agosto: %B1 estimado a 0,3 p.p. do exato).
    """
    cab = list(ler_excel(arq, nrows=0).columns)
    if "Qtd itens" in cab:
        v = ler_excel(arq, usecols=["Loja", "Data", "Status cupom", "Qtd itens", RECEITA, "Consultores", "Campanhas",
                                    "Canal de vendas"])
        v = v[v["Status cupom"] == "Efetivado"].rename(columns={RECEITA: "receita"})
        sacola = v["Campanhas"].astype(str).str.upper().str.contains("SACOLA")
        v["Qtd itens"] = (v["Qtd itens"] - sacola.astype(int)).clip(lower=0)
        return v
    v = ler_excel(arq, usecols=["Loja", "Data", "Status cupom", "Status produto", "N. Doc", "Sequencial",
                                "Descricao produto", "Quantidade", "Receita liquida total", "Consultor", "Campanhas",
                                "Canal de vendas"])
    v = v[(v["Status cupom"] == "Efetivado") & (v["Status produto"].astype(str).str.upper() == "EFETIVADO")].copy()
    v.loc[v["Descricao produto"].astype(str).str.upper().str.contains("SACOLA"), "Quantidade"] = 0
    return (v.groupby(["Loja", "Data", "Sequencial", "N. Doc"], dropna=False)
              .agg(**{"Qtd itens": ("Quantidade", "sum"), "receita": ("Receita liquida total", "sum"),
                      "Consultores": ("Consultor", "first"),
                      "Campanhas": ("Campanhas", lambda x: " | ".join(x.dropna().astype(str))),
                      "Canal de vendas": ("Canal de vendas", "first")})
              .reset_index())


def agregar_arquivo(arq: Path) -> pd.DataFrame:
    """Cupons efetivados -> loja x consultor x dia. Guarda em cache até o arquivo mudar."""
    cache = PASTA_CACHE / f"{arq.stem}_v6.pkl"   # v6: + boletos elegíveis ao BP (a partir de R$ 120)
    if cache.exists() and cache.stat().st_mtime >= arq.stat().st_mtime:
        return pd.read_pickle(cache)
    print(f"  lendo {arq.relative_to(BASE)} ...", flush=True)
    v = ler_cupons(arq).copy()
    v["data"] = pd.to_datetime(v["Data"], format="%d/%m/%Y")
    v["loja"] = v["Loja"].astype(str).str.extract(r"^(\d+)")[0]
    v["loja_nome"] = v["Loja"].astype(str).str.replace(r"^\d+\s*-\s*", "", regex=True)
    v["consultor"] = v["Consultores"].fillna("").astype(str).str.strip().replace("", "0 - SEM CONSULTOR")
    # Brinde (ex.: Ação de Fluxo com receita de centavos) não é boleto de venda: fica fora de boletos, IPB, %B1 e BM.
    venda = v["receita"] >= LIMITE_BRINDE
    v["bol"] = venda.astype(int)
    v["it"] = v["Qtd itens"].where(venda, 0)
    v["b1"] = (venda & (v["Qtd itens"] <= 1)).astype(int)   # cupom de venda com 1 produto
    v["br"] = (~venda).astype(int)
    # Penetração: o cupom de venda tem a tag de Boleto Turbinado / Boleto Promocional na coluna Campanhas
    camp = v["Campanhas"].fillna("").astype(str).str.upper()
    v["bt"] = (venda & camp.str.contains("BOLETO TURBINADO")).astype(int)
    v["bp"] = (venda & camp.str.contains("BOLETO PROMOCIONAL")).astype(int)
    # Penetração = boletos com a tag ÷ boletos elegíveis. BT: todo boleto com item pago (o "bol").
    # BP: só o boleto que chegou ao sarrafo (receita a partir de R$ 120).
    v["bpe"] = (venda & (v["receita"] >= SARRAFO_BP)).astype(int)
    # Alavancas comparadas entre lojas do mesmo cluster (só cupons de venda)
    canal = v["Canal de vendas"].astype(str).str.extract(r"^(\d+)")[0]
    for col, codigos in CANAIS.items():
        v[col] = (venda & canal.isin(codigos)).astype(int)
    v["cl"] = (venda & camp.str.contains("COMPRE E LEVE")).astype(int)
    v["cb"] = (venda & camp.str.contains("CASHBACK")).astype(int)
    v["fc"] = (venda & camp.str.contains("FLUXO")).astype(int)        # cliente da Ação de Fluxo que comprou
    g = (v.groupby(["data", "loja", "loja_nome", "consultor"])
           .agg(rec=("receita", "sum"), bol=("bol", "sum"), it=("it", "sum"), b1=("b1", "sum"), br=("br", "sum"),
                bt=("bt", "sum"), bp=("bp", "sum"), bpe=("bpe", "sum"), **{c: (c, "sum") for c in ALAVANCAS})
           .reset_index())
    PASTA_CACHE.mkdir(exist_ok=True)
    g.to_pickle(cache)
    return g


def mes_do_arquivo(arq: Path):
    """(ano, mês) pelo nome: cupom_venda_2026_04 ou cupom_venda_2026-08-01_a_2026-08-13."""
    m = re.search(r"(\d{4})[_-](\d{2})", arq.stem)
    return (int(m.group(1)), int(m.group(2))) if m else None


def ler_vendas(alvo=None) -> pd.DataFrame:
    # Dados/Hoje é a venda parcial do dia (processar_hoje.py): fica fora do fechamento D-1
    # só os exports de cupons (cupom_venda_*.xlsx): outras planilhas salvas em Dados/ ficam de fora
    arquivos = sorted(a for a in PASTA_VENDAS.rglob("cupom_venda*.xlsx") if not a.name.startswith("~$") and "Hoje" not in a.parts)
    # só o mês atual e os meses de referência
    meses = [mes_do_arquivo(a) for a in arquivos]
    conhecidos = [m for m in meses if m]
    if conhecidos:
        ano, mes = alvo or max(conhecidos)
        fim = ano * 12 + mes - 1
        corte = fim - MESES_REFERENCIA
        arquivos = [a for a, m in zip(arquivos, meses) if m is None or corte <= (m[0] * 12 + m[1] - 1) <= fim]
    partes = [agregar_arquivo(a) for a in arquivos]
    v = pd.concat(partes, ignore_index=True)
    # se dois arquivos cobrirem o mesmo dia, fica o último lido
    return v.drop_duplicates(["data", "loja", "consultor"], keep="last")


def ler_ano_anterior(ini_mes):
    """Mesmo mês do ano anterior (ex.: Dados/Outubro 2025/cupom_venda_2025-10-01_a_2025-10-31.xlsx).
    Mesmas regras do mês atual (só efetivados, brinde fora, sacola descontada). None se não houver arquivo."""
    alvo = (ini_mes.year - 1, ini_mes.month)
    arqs = sorted(a for a in list(PASTA_VENDAS.rglob("cupom_venda*.xlsx")) + list(PASTA_VENDAS.rglob("cupom_venda*.csv"))
                  if not a.name.startswith("~$") and "Hoje" not in a.parts and mes_do_arquivo(a) == alvo)
    vistos = set()   # o mesmo export salvo em duas pastas conta uma vez
    arqs = [a for a in arqs if not (a.name in vistos or vistos.add(a.name))]
    if not arqs:
        return None, []
    v = pd.concat([agregar_arquivo(a) for a in arqs], ignore_index=True)
    return v.drop_duplicates(["data", "loja", "consultor"], keep="last"), arqs


# ---------------------------------------------------------------- metas
def ler_metas(ano: int) -> pd.DataFrame:
    m = ler_excel(ARQ_METAS, header=None)
    cab_dia = m.iloc[2]
    linhas = m.iloc[4:]
    linhas = linhas[pd.to_numeric(linhas[0], errors="coerce").notna()]
    registros = []
    for col in range(4, m.shape[1]):
        rot = str(cab_dia[col]).strip()
        if not re.fullmatch(r"\d{2}/\d{2}", rot):
            continue
        dia, mes = map(int, rot.split("/"))
        valores = pd.to_numeric(linhas[col], errors="coerce").fillna(0)
        for pdv, nome, valor in zip(linhas[0], linhas[1], valores):
            registros.append((cod_loja(pdv), str(nome).strip(), pd.Timestamp(date(ano, mes, dia)), float(valor)))
    metas = pd.DataFrame(registros, columns=["loja", "loja_nome", "data", "meta"])
    return metas.groupby(["loja", "data"], as_index=False).agg(meta=("meta", "sum"), loja_nome=("loja_nome", "first"))


def ler_meta_mensal(mes: int):
    """Meta mensal do Canal Varejo (aba VAREJO) do mês, se houver o arquivo "METAS <MÊS> VAREJO...xlsx".
    O código da loja é a coluna (fora a META) com mais valores numéricos, mesmo que o título esteja trocado
    (em novembro a coluna "PRAÇA" trazia o código e a "PDV" trazia a praça)."""
    arqs = [a for a in PASTA_METAS.glob("*.xlsx") if not a.name.startswith("~$")
            and MESES_PT[mes - 1] in a.name.upper() and "VAREJO" in a.name.upper()]
    if not arqs:
        return None, None, None
    arq = max(arqs, key=lambda a: a.stat().st_mtime)
    m = ler_excel(arq, sheet_name="VAREJO")
    cols = {normalizar(c): c for c in m.columns}
    c_meta = next(c for k, c in cols.items() if "META" in k)
    outras = [c for c in m.columns if c != c_meta]
    c_pdv = max(outras, key=lambda c: pd.to_numeric(m[c], errors="coerce").notna().sum())
    texto = [c for c in outras if c != c_pdv]
    c_loja = next((c for c in texto if normalizar(c) == "LOJA"), texto[0] if texto else c_pdv)
    c_praca = next((c for c in texto if c != c_loja), c_loja)
    m = m[pd.to_numeric(m[c_pdv], errors="coerce").notna()].copy()
    m["loja"] = m[c_pdv].map(cod_loja)   # 12175.1 (quiosque) soma na 12175
    m["META"] = pd.to_numeric(m[c_meta], errors="coerce").fillna(0)
    meta = m.groupby("loja")["META"].sum()
    info = m.groupby("loja").agg(nome=(c_loja, "first"), praca=(c_praca, "first"))
    return meta, info, arq


def ler_meta_consultores(mes: int):
    """Meta mensal por consultor (Metas/Consultores). Usa o arquivo com o nome do mês (ex.: "NOVEMBRO");
    se houver um só arquivo na pasta, usa ele. Colunas reconhecidas pelo nome (a linha de cabeçalho pode não ser a 1ª):
      loja      -> "PDV", "BCPS", "Cód. loja" ou "Loja" (o código no começo do texto, ex.: "7423 - NATAL SHOPPING")
      consultor -> "Consultor", "Vendedor", "Matrícula" ou "Código" (o código no começo, ex.: "1130 - ALLANA ...")
      meta      -> a coluna com "META" no nome
    Devolve (DataFrame loja/codigo/nome/meta, arquivo) ou (None, None)."""
    if not PASTA_METAS_CONS.exists():
        return None, None
    arqs = [a for a in PASTA_METAS_CONS.iterdir() if a.suffix.lower() in (".xlsx", ".xls", ".csv") and not a.name.startswith("~$")]
    # só o arquivo com o nome do mês (ex.: NOVEMBRO): outubro não pode usar a meta de novembro
    arqs = [a for a in arqs if normalizar(MESES_PT[mes - 1]) in normalizar(a.name)]
    if not arqs:
        return None, None
    arq = max(arqs, key=lambda a: a.stat().st_mtime)
    bruto = pd.read_csv(arq, header=None, sep=None, engine="python", dtype=str) if arq.suffix.lower() == ".csv" else ler_excel(arq, header=None)
    # cabeçalho = primeira linha (das 15 primeiras) com uma coluna de META e uma de loja (títulos acima são ignorados)
    def eh_cab(vals):
        n = [normalizar(v) for v in vals]
        return any("META" in c for c in n) and any(k in c for c in n for k in ("PDV", "BCPS", "LOJA") if "META" not in c)
    ini = next((i for i in range(min(15, len(bruto))) if eh_cab(bruto.iloc[i].tolist())), None)
    if ini is None:
        raise ValueError(f"{arq.name}: não achei a linha de cabeçalho com as colunas de loja e de META")
    cab = [normalizar(v) for v in bruto.iloc[ini].tolist()]
    def col(*chaves, evita=()):
        for ch in chaves:
            for i, c in enumerate(cab):
                if ch in c and not any(e in c for e in evita):
                    return i
        return None
    # com mais de uma coluna de meta (ex.: "Meta padrão" e "META SALÁRIO"), vale a META SALÁRIO (meta ajustada por consultor)
    c_meta = col("META SALARIO")
    c_meta = c_meta if c_meta is not None else col("META")
    c_loja = col("PDV", "BCPS", "COD. LOJA", "COD LOJA", "LOJA", evita=("META",))
    c_cons = col("MATRICULA", "COD. CONSULTOR", "COD CONSULTOR", "CODIGO", "CONSULTOR", "CPMSULTOR", "CONSULT", "VENDEDOR", "NOME",
                 evita=("META", "LOJA", "PDV"))
    c_nome = col("NOME", evita=("LOJA",))
    if c_nome == c_cons:
        c_nome = None
    if c_cons is None:      # sem título reconhecível: a coluna de texto que não é a da loja
        c_cons = next((i for i, c in enumerate(cab) if i not in (c_loja, c_meta) and c), None)
    if c_loja is None or c_cons is None:
        raise ValueError(f"{arq.name}: preciso das colunas de loja e de consultor (achei: {', '.join(c for c in cab if c)})")
    d = bruto.iloc[ini + 1:]
    cod = lambda v: (re.match(r"\s*(\d+)", str(v)) or [None, ""])[1]
    out = pd.DataFrame({
        "loja": d[c_loja].map(lambda v: cod_loja(cod(v)) if cod(v) else ""),
        "codigo": d[c_cons].map(cod),
        "nome": (d[c_nome] if c_nome is not None else d[c_cons]).astype(str).str.replace(r"^\s*\d+\s*-\s*", "", regex=True).str.strip(),
        "meta": pd.to_numeric(d[c_meta].astype(str).str.replace("R$", "", regex=False).str.replace(".", "", regex=False)
                              .str.replace(",", ".", regex=False).str.strip(), errors="coerce")
               if d[c_meta].dtype == object and d[c_meta].astype(str).str.contains(",").any()
               else pd.to_numeric(d[c_meta], errors="coerce"),
    })
    out["digital"] = d[c_loja].astype(str).str.upper().str.contains("DIGITAL").values
    out = out[(out["loja"] != "") & (out["meta"] > 0) & (out["nome"].map(normalizar) != "TOTAL")]
    # sem código: a chave é o nome normalizado (o código vem depois, pelo nome, nas vendas)
    out["codigo"] = out["codigo"].where(out["codigo"] != "", "")
    out["chave"] = out["codigo"].where(out["codigo"] != "", out["nome"].map(normalizar))
    return out.groupby(["loja", "chave"], as_index=False).agg(codigo=("codigo", "first"), nome=("nome", "first"),
                                                              meta=("meta", "sum"), digital=("digital", "max")), arq


def ligar_por_nome(meta_cons, vendas):
    """Preenche o código do consultor pelo nome (planilha sem código), usando os nomes das vendas (mês e referência).
    Ordem: nome completo na mesma loja; nome completo em qualquer loja; primeiro + último nome na mesma loja.
    Devolve a planilha com "codigo" preenchido (vazio se não achou) e a lista dos que não foram encontrados."""
    if meta_cons is None:
        return None, []
    nomes = vendas[["loja", "consultor"]].drop_duplicates()
    nomes = nomes[nomes["consultor"].str.contains(" - ")]
    nomes["codigo"] = nomes["consultor"].str.partition(" - ")[0].str.strip()
    nomes["n"] = nomes["consultor"].str.partition(" - ")[2].map(normalizar)
    por_loja = {(r.loja, r.n): r.codigo for r in nomes.itertuples()}
    geral = {}
    for r in nomes.itertuples():
        geral.setdefault(r.n, r.codigo)
    pe = lambda n: (n.split()[0], n.split()[-1]) if n.split() else ("", "")
    curto = {}
    for r in nomes.itertuples():
        curto.setdefault((r.loja, pe(r.n)), set()).add(r.codigo)
    faltam = []
    cods = []
    for r in meta_cons.itertuples():
        if r.codigo:
            cods.append(r.codigo); continue
        n = normalizar(r.nome)
        c = por_loja.get((r.loja, n)) or geral.get(n)
        if not c and len(n) >= 25:
            # nome cortado na planilha (ex.: 40 caracteres): o nome das vendas começa com ele (mesma loja, depois qualquer)
            cand = {cd for (lj, nv), cd in por_loja.items() if lj == r.loja and nv.startswith(n)} or                    {cd for nv, cd in geral.items() if nv.startswith(n)}
            c = next(iter(cand)) if len(cand) == 1 else ""
        if not c:
            cand = curto.get((r.loja, pe(n)), set())
            c = next(iter(cand)) if len(cand) == 1 else ""
        if not c:
            # nome abreviado (ex.: "Raquel Barros"): todas as palavras dele estão no nome das vendas; um só candidato
            ws = [w for w in n.split() if len(w) > 2]
            tem = lambda nv: ws and all(w in nv.split() for w in ws)
            cand = {cd for (lj, nv), cd in por_loja.items() if lj == r.loja and tem(nv)} or {cd for nv, cd in geral.items() if tem(nv)}
            c = next(iter(cand)) if len(cand) == 1 else ""
        if not c:
            # erro de digitação (ex.: FERNANDIA x FERLANDIA): nome muito parecido, só na mesma loja
            notas = sorted(((SequenceMatcher(None, n, nv[:len(n) + 3]).ratio(), cd) for (lj, nv), cd in por_loja.items() if lj == r.loja), reverse=True)
            if notas and notas[0][0] >= .86 and (len(notas) == 1 or notas[1][0] < notas[0][0] - .05):
                c = notas[0][1]
        if not c:
            faltam.append(f"{r.nome} ({r.loja})")
        cods.append(c)
    meta_cons = meta_cons.copy()
    meta_cons["codigo"] = cods
    return meta_cons, faltam


def diarizacao_do_mes(ini, canal):
    """Diarização própria do mês, se houver em Metas/ um arquivo com "DIARIZA" e o nome do mês (ex.: "Diarização Dezembro 2026.xlsx"),
    no formato longo: Data, Canal ("Canal Loja" ou "Canal VD"), BCPS, Loja, Meta_Dia. Só o peso de cada dia de cada PDV é usado
    (meta do dia ÷ meta do mês do PDV); o valor do mês vem da meta mensal por PDV. Devolve (loja, data, meta, loja_nome) e o arquivo."""
    mes = normalizar(MESES_PT[ini.month - 1])
    arqs = [a for a in PASTA_METAS.glob("*.xlsx") if not a.name.startswith("~$")
            and "DIARIZA" in normalizar(a.name) and mes in normalizar(a.name)]
    if not arqs:
        return None, None
    arq = max(arqs, key=lambda a: a.stat().st_mtime)
    d = ler_excel(arq)
    d = d[d["Canal"].astype(str).map(normalizar) == normalizar(canal)].copy()
    d["data"] = pd.to_datetime(d["Data"], errors="coerce")
    d = d[(d["data"].dt.year == ini.year) & (d["data"].dt.month == ini.month)]
    if d.empty:
        return None, None
    d["loja"] = d["BCPS"].map(cod_loja)
    d["meta"] = pd.to_numeric(d["Meta_Dia"], errors="coerce").fillna(0)
    d = d.groupby(["loja", "data"], as_index=False).agg(meta=("meta", "sum"), loja_nome=("Loja", "first"))
    return d[["loja", "data", "meta", "loja_nome"]], arq


def peso_rede_do_mes(ini, coluna):
    """Peso de cada dia na rede para o mês, se houver em Metas/ um arquivo com "PESO" e o nome do mês
    (ex.: "Peso Diário Rede Dezembro 2026.xlsx", colunas DATA, "PESO % VAREJO", "PESO % VD")."""
    mes = normalizar(MESES_PT[ini.month - 1])
    arqs = [a for a in PASTA_METAS.glob("*.xlsx") if not a.name.startswith("~$")
            and "PESO" in normalizar(a.name) and mes in normalizar(a.name)]
    if not arqs:
        return None, None
    arq = max(arqs, key=lambda a: a.stat().st_mtime)
    d = ler_excel(arq)
    cols = {normalizar(c): c for c in d.columns}
    c_data = next((c for k, c in cols.items() if k.startswith("DATA")), None)
    c_peso = next((c for k, c in cols.items() if k.replace(" ", "") == normalizar(coluna).replace(" ", "")), None)
    if c_data is None or c_peso is None:
        return None, None
    d = d[[c_data, c_peso]].dropna()
    d[c_data] = pd.to_datetime(d[c_data], errors="coerce")
    d = d[(d[c_data].dt.year == ini.year) & (d[c_data].dt.month == ini.month)]
    w = pd.to_numeric(d[c_peso], errors="coerce").fillna(0)
    return pd.Series(w.values, index=d[c_data].dt.normalize()), arq


def ajustar_peso_rede(metas, ini, coluna):
    """Mantém o desenho de cada loja (dias zerados continuam zero) e reescala para que a soma da rede em cada dia siga o peso
    novo, sem mudar a meta do mês de nenhuma loja (ajuste proporcional iterativo em linhas e colunas)."""
    w, arq = peso_rede_do_mes(ini, coluna)
    if w is None or metas.empty:
        return metas
    import numpy as np
    m = metas.copy()
    m["data"] = pd.to_datetime(m["data"]).dt.normalize()
    pv = m.pivot_table(index="loja", columns="data", values="meta", aggfunc="sum", fill_value=0.0)
    alvo_loja = pv.sum(axis=1).values
    X = pv.values.astype(float)
    aberto = X.sum(axis=0) > 0
    wd = w.reindex(pv.columns).fillna(0).values * aberto       # dia sem nenhuma loja com meta não recebe peso
    if wd.sum() <= 0:
        return metas
    alvo_dia = wd / wd.sum() * alvo_loja.sum()
    for _ in range(300):
        col = X.sum(axis=0); X *= np.divide(alvo_dia, col, out=np.ones_like(col), where=col > 0)
        lin = X.sum(axis=1); X *= np.divide(alvo_loja, lin, out=np.ones_like(lin), where=lin > 0)[:, None]
    desvio = np.abs(X.sum(axis=0) - alvo_dia).max()
    longo = pd.DataFrame(X, index=pv.index, columns=pv.columns).stack().rename("meta").reset_index()
    nomes = m.groupby("loja")["loja_nome"].first() if "loja_nome" in m.columns else None
    if nomes is not None:
        longo["loja_nome"] = longo["loja"].map(nomes)
    print(f"  Peso dos dias na rede: {arq.name} ({coluna}); desenho de cada loja mantido, maior diferença de um dia R$ {desvio:,.0f}")
    return longo


def diarizar(diaria: pd.DataFrame, mensal: pd.Series, info: pd.DataFrame) -> pd.DataFrame:
    """Distribui a meta mensal nova pelos dias com o mesmo formato da meta diarizada.

    Loja com diarização: meta do dia = meta mensal × (meta do dia ÷ meta do mês) da planilha diarizada.
    Loja sem diarização: usa o formato médio das lojas da mesma praça (ou da rede, se a praça não tiver).
    """
    tot = diaria.groupby("loja")["meta"].transform("sum")
    diaria = diaria.assign(peso=diaria["meta"] / tot.where(tot > 0))
    praca_da = info["praca"].to_dict()
    diaria["praca"] = diaria["loja"].map(praca_da)
    forma_praca = diaria.groupby(["praca", "data"])["meta"].sum()
    forma_praca = forma_praca / forma_praca.groupby(level=0).transform("sum")
    forma_rede = diaria.groupby("data")["meta"].sum()
    forma_rede = forma_rede / forma_rede.sum()
    linhas = []
    for loja, valor in mensal.items():
        d = diaria[(diaria["loja"] == loja) & diaria["peso"].notna()]
        if len(d):
            pesos = d.set_index("data")["peso"]
        elif praca_da.get(loja) in forma_praca.index.get_level_values(0):
            pesos = forma_praca.loc[praca_da[loja]]
        else:
            pesos = forma_rede
        nome = d["loja_nome"].iloc[0] if len(d) else str(info.loc[loja, "nome"])
        for data, w in pesos.items():
            linhas.append((loja, data, float(valor) * float(w), nome))
    return pd.DataFrame(linhas, columns=["loja", "data", "meta", "loja_nome"])


# Lojas de Rua e Galeria não abrem aos domingos: a meta do domingo vai para os outros dias do mês, na proporção
# da diarização (o total do mês não muda). A meta dos consultores segue a da loja. Exceções: lojas desses clusters
# que abrem no domingo (código da loja em LOJAS_ABREM_DOMINGO).
CLUSTERS_SEM_DOMINGO = {"RUA", "GALERIA"}
LOJAS_ABREM_DOMINGO: set = set()


def sem_domingo(metas: pd.DataFrame, centros: pd.DataFrame, excluir=frozenset()) -> pd.DataFrame:
    """excluir: lojas cuja diarização do mês já define o domingo (não mexe nelas)."""
    clu = centros["CLUSTER"].astype(str).str.strip().str.upper() if "CLUSTER" in centros.columns else pd.Series(dtype=str)
    lojas = set(clu[clu.isin(CLUSTERS_SEM_DOMINGO)].index) - LOJAS_ABREM_DOMINGO - set(excluir)
    m = metas.copy()
    alvo = m["loja"].isin(lojas)
    domingo = alvo & (pd.to_datetime(m["data"]).dt.weekday == 6)
    if not domingo.any():
        return m
    tot = m[alvo].groupby("loja")["meta"].sum()
    m.loc[domingo, "meta"] = 0.0
    resto = m[alvo].groupby("loja")["meta"].sum()
    fator = (tot / resto.where(resto > 0)).fillna(1.0)
    m.loc[alvo, "meta"] = m.loc[alvo, "meta"] * m.loc[alvo, "loja"].map(fator)
    print(f"  Domingo sem meta (Rua e Galeria): {len(lojas & set(m['loja']))} lojas; "
          f"R$ {(tot.sum() - resto.sum()):,.0f} de meta de domingo redistribuídos nos outros dias")
    return m


# ---------------------------------------------------------------- cadastro
ARQ_CENTROS_COMPL = BASE / "dCentros" / "complemento" / "dCentros_complemento.xlsx"   # REGIONAL, CLUSTER, UF e CIDADE de reserva


def arquivo_centros() -> Path:
    """A planilha mais recente da pasta dCentros (o nome pode mudar, ex.: dCentros_1.xlsx)."""
    arqs = [a for a in (BASE / "dCentros").glob("*.xlsx") if not a.name.startswith("~$")]
    return max(arqs, key=lambda a: a.stat().st_mtime) if arqs else ARQ_CENTROS


def ler_centros() -> pd.DataFrame:
    c = ler_excel(arquivo_centros())
    c = c[pd.to_numeric(c["BCPS"], errors="coerce").notna()].copy()   # linhas de conta/total no fim da planilha ficam de fora
    c["loja"] = c["BCPS"].map(cod_loja)
    c = c.drop_duplicates("loja").set_index("loja")
    # planilha sem REGIONAL/CLUSTER/UF/CIDADE: completa pela versão anterior (por loja) e a regional pela praça
    falta = [k for k in ("REGIONAL", "CLUSTER", "UF", "CIDADE") if k not in c.columns]
    if falta and ARQ_CENTROS_COMPL.exists():
        b = ler_excel(ARQ_CENTROS_COMPL)
        b = b[pd.to_numeric(b["BCPS"], errors="coerce").notna()].copy()
        b["loja"] = b["BCPS"].map(cod_loja)
        b = b.drop_duplicates("loja").set_index("loja")
        for k in falta:
            if k in b.columns:
                c[k] = c.index.map(b[k])
        if "REGIONAL" in falta and "REGIONAL" in b.columns:
            reg = b.dropna(subset=["REGIONAL"]).groupby("PRAÇA")["REGIONAL"].first()
            c["REGIONAL"] = c["REGIONAL"].fillna(c["PRAÇA"].map(reg))
    return c


# Usuários fora do cadastro de lojas que também aparecem na identificação (interno = não conta como gestor na aba Uso)
USUARIOS_EXTRAS = [{"nome": "TIME IAF", "papeis": ["IAF"], "lojas": [], "interno": True}]


def pessoas_do_cadastro(centros, ids_painel):
    """Nomes distintos de GVO, GCVO/GPVO e GRVO do dCentros (todos os canais), com os papéis e as lojas do painel.
    Usados na identificação de quem acessa o painel (aba Uso)."""
    pessoas = {}
    for loja, cad in centros.iterrows():
        for col in ("GVO", "GCVO/GPVO", "GRVO"):
            nome = txt(cad.get(col))
            if not nome:
                continue
            pe = pessoas.setdefault(nome, {"nome": nome, "papeis": [], "lojas": []})
            if col not in pe["papeis"]:
                pe["papeis"].append(col)
            if loja in ids_painel and loja not in pe["lojas"]:
                pe["lojas"].append(loja)
    ordem = {"GRVO": 0, "GCVO/GPVO": 1, "GVO": 2}
    for pe in pessoas.values():
        pe["papeis"].sort(key=ordem.get)
    return sorted(pessoas.values(), key=lambda x: x["nome"]) + [dict(u) for u in USUARIOS_EXTRAS]


# ---------------------------------------------------------------- Plano de Ação de Boleto Médio
def normalizar(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().upper()


def num(v):
    try:
        f = float(v)
        return None if f != f else round(f, 4)
    except (TypeError, ValueError):
        return None


def txt(v):
    s = "" if v is None or (isinstance(v, float) and v != v) else str(v).strip()
    return "" if s in ("—", "-", "nan") else s


def ler_plano_bm():
    """Lê o Plano BM: BM saudável (mediana do cluster) e diagnóstico por loja; papel e alvos por consultor."""
    if not ARQ_PLANO.exists():
        print("  Plano BM não encontrado; seguindo sem ele.")
        return {}, {}, None
    lj = ler_excel(ARQ_PLANO, sheet_name="Lojas", header=2)
    lj = lj[pd.to_numeric(lj["BPCS"], errors="coerce").notna()]
    lojas = {}
    for _, r in lj.iterrows():
        lojas[cod_loja(int(r["BPCS"]))] = {
            "cluster": txt(r["Cluster"]), "categoria": txt(r["Categoria"]),
            "bmSaudavel": num(r["Mediana BM do cluster (R$)"]), "bm25": num(r["BM 2025 YTD (R$)"]), "bm26": num(r["BM 2026 YTD (R$)"]),
            "b1Loja": num(r["%B1 da loja, ponderado"]), "prioridade": txt(r["Prioridade estrutural"]),
            "grupo": txt(r["Grupo do teste"]), "diagnostico": txt(r["Diagnóstico"]), "acao": txt(r["Ação estrutural sugerida"]),
            "nUti": int(num(r["Nº consultores UTI"]) or 0),
        }
    cs = ler_excel(ARQ_PLANO, sheet_name="Consultores", header=2)
    cs = cs[pd.to_numeric(cs["BPCS"], errors="coerce").notna()]
    consultores = {}
    for _, r in cs.iterrows():
        consultores[(cod_loja(int(r["BPCS"])), normalizar(r["Consultor"]))] = {
            "papel": txt(r["Papel"]), "grupo": txt(r["Grupo do teste"]), "mult": txt(r["Multiplicador"]) == "Sim",
            "foco": txt(r["Foco da ficha"]), "bm26": num(r["BM 2026 (R$)"]), "b126": num(r["% B1"]),
            "bmAlvo": num(r["BM alvo (R$)"]), "b1Alvo": num(r["%B1 alvo"]), "receitaInc": num(r["Receita incremental estimada (R$)"]),
        }
    # BM alvo da loja: média do BM Alvo dos consultores da aba Acompanhamento, ponderada pelos boletos 2026
    # de cada um (aba Consultores). Lojas sem consultor no Acompanhamento ficam com o BM do cluster.
    loja_de = {normalizar(r["Consultor"]): (cod_loja(int(r["BPCS"])), num(r["Boletos 2026"]) or 0) for _, r in cs.iterrows()}
    ac = ler_excel(ARQ_PLANO, sheet_name="Acompanhamento", header=11)
    ac = ac[ac["Consultor"].notna() & pd.to_numeric(ac["BM alvo (R$)"], errors="coerce").notna()]
    soma = {}
    for _, r in ac.iterrows():
        loja, peso = loja_de.get(normalizar(r["Consultor"]), (None, 0))
        if loja and peso:
            t = soma.setdefault(loja, [0.0, 0.0, 0])
            t[0] += float(r["BM alvo (R$)"]) * peso; t[1] += peso; t[2] += 1
    for loja, d in lojas.items():
        if loja in soma:
            d["bmAlvo"], d["bmAlvoFonte"], d["bmAlvoN"] = round(soma[loja][0] / soma[loja][1], 2), "consultores", soma[loja][2]
        else:
            d["bmAlvo"], d["bmAlvoFonte"], d["bmAlvoN"] = d["bmSaudavel"], "cluster", 0
    # metas de %B1 do plano (aba Plano de Ação, bloco de indicadores)
    pa = ler_excel(ARQ_PLANO, sheet_name="Plano de Ação", header=None)
    rede = {}
    for _, r in pa.iterrows():
        rot = str(r[0])
        vals = [x for x in (num(v) for v in r.tolist()[1:]) if x is not None]  # [atual, meta]
        if rot.startswith("%B1 médio da rede") and len(vals) >= 2:
            rede["b1Atual"], rede["b1Meta"] = vals[0], vals[1]
        elif rot.startswith("%B1 médio do grupo UTI") and len(vals) >= 2:
            rede["b1UtiAtual"], rede["b1UtiMeta"] = vals[0], vals[1]
    return lojas, consultores, rede


def achar_plano(plano_cons, loja, nome):
    """Casa o consultor da venda com o do plano: nome igual na mesma loja, ou um nome começando pelo outro."""
    n = normalizar(nome)
    if (loja, n) in plano_cons:
        return plano_cons[(loja, n)]
    for (l, np_), dados in plano_cons.items():
        if l == loja and len(n) >= 10 and (np_.startswith(n) or n.startswith(np_)):
            return dados
    return None


def meses_com_dados():
    """Meses (ano, mês) com vendas em Dados/ (exceto o ano anterior) e meta diarizada no Metas_Canal_Loja."""
    arqs = [a for a in PASTA_VENDAS.rglob("cupom_venda*.xlsx") if not a.name.startswith("~$") and "Hoje" not in a.parts]
    meses = sorted({m for m in map(mes_do_arquivo, arqs) if m})
    if not meses:
        return []
    ultimo = max(meses)
    metas = ler_metas(ultimo[0])
    com_meta = {(d.year, d.month) for d in metas.loc[metas["meta"] > 0, "data"]}
    return [m for m in meses if m in com_meta and m[0] == ultimo[0] or m == ultimo]


def main(alvo=None, saida_arq=None):
    print("Lendo vendas...")
    vendas = ler_vendas(alvo)
    if alvo:
        vendas_mes = vendas[(vendas["data"].dt.year == alvo[0]) & (vendas["data"].dt.month == alvo[1])]
        ontem = vendas_mes["data"].max()
    else:
        ontem = vendas["data"].max()
    ini_mes = ontem.replace(day=1)
    dias_mes = (ini_mes + pd.offsets.MonthEnd(0)).day
    ini_ref = ini_mes - pd.DateOffset(months=MESES_REFERENCIA)
    print(f"Vendas até {ontem:%d/%m/%Y}. Referência: {ini_ref:%d/%m/%Y} a {ini_mes - pd.Timedelta(days=1):%d/%m/%Y}")

    print("Lendo metas e cadastro...")
    metas = ler_metas(ontem.year)
    metas = metas[(metas["data"] >= ini_mes) & (metas["data"] <= ini_mes + pd.offsets.MonthEnd(0))]
    # diarização própria do mês (só o formato de cada dia por loja) no lugar da Metas_Canal_Loja, para as lojas que ela tem
    forma, arq_forma = diarizacao_do_mes(ini_mes, "Canal Loja")
    lojas_forma = set()
    if forma is not None:
        lojas_forma = set(forma["loja"])
        metas = pd.concat([metas[~metas["loja"].isin(lojas_forma)], forma], ignore_index=True)
        print(f"  Formato dos dias: {arq_forma.name} ({len(lojas_forma)} lojas); as demais pela {ARQ_METAS.name}")
    mensal = ler_meta_mensal(ini_mes.month)
    if mensal[0] is not None:
        meta_mes, info_mes, arq_mes = mensal
        sem_forma = sorted(set(meta_mes.index) - set(metas.loc[metas["meta"] > 0, "loja"]))
        metas = diarizar(metas, meta_mes, info_mes)
        print(f"  Metas: {arq_mes.name} (R$ {meta_mes.sum():,.0f}), diarizadas pelo formato de {ARQ_METAS.name}"
              + (f"; pela praça: {', '.join(sem_forma)}" if sem_forma else ""))
    centros = ler_centros()
    metas = sem_domingo(metas, centros, lojas_forma)
    metas = ajustar_peso_rede(metas, ini_mes, "PESO % VAREJO")
    meta_cons, arq_mc = ler_meta_consultores(ini_mes.month)
    meta_cons, sem_nome = ligar_por_nome(meta_cons, vendas)
    if meta_cons is not None:
        print(f"  Metas por consultor: {arq_mc.name} ({len(meta_cons)} consultores, R$ {meta_cons['meta'].sum():,.0f}),"
              f" diarizadas pelo formato da loja de cada um")
    aa, arqs_aa = ler_ano_anterior(ini_mes)
    if aa is not None:
        print(f"  Ano anterior: {', '.join(a.name for a in arqs_aa)} (R$ {aa['rec'].sum():,.0f}, até {aa['data'].max():%d/%m/%Y})")
    else:
        print(f"  Ano anterior: sem arquivo de {ini_mes.month:02d}/{ini_mes.year - 1} em Dados/ (comparação desligada)")
    plano_lojas, plano_cons, plano_rede = ler_plano_bm()

    mes = vendas[vendas["data"] >= ini_mes]
    ref = vendas[(vendas["data"] >= ini_ref) & (vendas["data"] < ini_mes)]
    nomes_venda = mes.groupby("loja")["loja_nome"].first().to_dict()

    lojas_meta = set(metas.loc[metas["meta"] > 0, "loja"])
    sem_meta = sorted(set(mes["loja"]) - lojas_meta)
    lojas_out, cons_out = [], []

    def serie(df, campo):
        s = df.groupby(df["data"].dt.day)[campo].sum()
        return [round(float(s.get(d, 0)), 2) for d in range(1, ontem.day + 1)]

    # últimos 21 dias do mês anterior (dia a dia): base da avaliação das ações no começo do mês
    # ("ant"[i] = dia ini_mes - 21 + i; o painel compara com o mesmo dia da semana das 3 semanas anteriores)
    ANT = 21
    ini_ant = ini_mes - pd.Timedelta(days=ANT)
    v_ant = ref[ref["data"] >= ini_ant]

    def serie_ant(df):
        if df.empty:
            return None
        out = {}
        for campo in ("rec", "bol", "it"):
            s = df.groupby(df["data"])[campo].sum()
            out[campo] = [round(float(s.get(ini_ant + pd.Timedelta(days=i), 0)), 2) for i in range(ANT)]
        return out

    def resumo_ref(df):
        if df.empty:
            return None
        return {"rec": round(float(df["rec"].sum()), 2), "bol": int(df["bol"].sum()), "it": int(df["it"].sum()),
                "b1": int(df["b1"].sum()), "br": int(df["br"].sum()),
                "bt": int(df["bt"].sum()), "bp": int(df["bp"].sum()), "bpe": int(df["bpe"].sum()), "dias": int(df["data"].nunique())}

    def serie_aa(loja):
        # mesmo dia do calendário do ano anterior (12/10 com 12/10): o mês inteiro, para comparar o período e o fechamento
        if aa is None:
            return None
        df = aa[aa["loja"] == loja]
        if df.empty or df["rec"].sum() <= 0:
            return None
        out = {}
        for campo in ("rec", "bol", "it", "b1", "br"):
            s = df.groupby(df["data"].dt.day)[campo].sum()
            out[campo] = [round(float(s.get(d, 0)), 2) for d in range(1, dias_mes + 1)]
        return out

    for loja in sorted(lojas_meta):
        cad = centros.loc[loja] if loja in centros.index else None
        ml = metas[metas["loja"] == loja]
        mt = ml.set_index(ml["data"].dt.day)["meta"]
        vl = mes[mes["loja"] == loja]
        nome = (cad["LOJA"] if cad is not None else None) or nomes_venda.get(loja) or metas.loc[metas["loja"] == loja, "loja_nome"].iloc[0]
        lojas_out.append({
            "id": loja,
            "nome": str(nome).strip().title(),
            "praca": str(cad["PRAÇA"]) if cad is not None else "",
            "gestor": str(cad["GVO"]) if cad is not None else "Sem gestor",
            "canal": str(cad["GCVO/GPVO"]) if cad is not None else "",
            "grvo": str(cad["GRVO"]) if cad is not None else "",
            "regional": str(cad["REGIONAL"]) if cad is not None else "",
            "cluster": str(cad["CLUSTER"]) if cad is not None else "",
            "meta": [round(float(mt.get(d, 0)), 2) for d in range(1, dias_mes + 1)],
            "rec": serie(vl, "rec"), "bol": serie(vl, "bol"), "it": serie(vl, "it"), "b1": serie(vl, "b1"), "br": serie(vl, "br"),
            "bt": serie(vl, "bt"), "bp": serie(vl, "bp"), "bpe": serie(vl, "bpe"),
            "alav": {c: serie(vl, c) for c in ALAVANCAS},
            "ref": resumo_ref(ref[ref["loja"] == loja]),
            "ant": serie_ant(v_ant[v_ant["loja"] == loja]),
            "aa": serie_aa(loja),
            "plano": plano_lojas.get(loja),
        })
        # meta do consultor: meta do mês × peso de cada dia na meta da loja (mesma diarização da loja)
        tot_loja = sum(float(mt.get(d, 0)) for d in range(1, dias_mes + 1))
        pesos = [float(mt.get(d, 0)) / tot_loja if tot_loja else 1 / dias_mes for d in range(1, dias_mes + 1)]
        mc_loja = {} if meta_cons is None else {(r.codigo or "n:" + normalizar(r.nome)): (r.meta, r.nome)
                                                 for r in meta_cons[meta_cons["loja"] == loja].itertuples()}
        diarizada = lambda v: [round(v * w, 2) for w in pesos]
        vistos = set()
        for consultor, vc in vl.groupby("consultor"):
            codigo, _, nome_c = consultor.partition(" - ")
            if codigo.strip() in ("0", "") or "SEM CONSULTOR" in consultor.upper():
                continue
            vistos.add(codigo.strip())
            rc = ref[(ref["loja"] == loja) & (ref["consultor"] == consultor)]
            cons_out.append({
                "id": f"{codigo.strip()}@{loja}", "nome": nome_curto(nome_c or consultor), "loja": loja,
                **({"digital": True} if codigo.strip() in DIGITAIS else {}),
                **({"meta": diarizada(mc_loja[codigo.strip()][0])} if codigo.strip() in mc_loja else {}),
                "rec": serie(vc, "rec"), "bol": serie(vc, "bol"), "it": serie(vc, "it"), "b1": serie(vc, "b1"), "br": serie(vc, "br"),
                "bt": serie(vc, "bt"), "bp": serie(vc, "bp"), "bpe": serie(vc, "bpe"),
                "ref": resumo_ref(rc),
                "ant": serie_ant(v_ant[(v_ant["loja"] == loja) & (v_ant["consultor"] == consultor)]),
                "plano": achar_plano(plano_cons, loja, nome_c),
            })
        # consultor com meta e ainda sem venda no mês também aparece
        zeros = [0.0] * ontem.day
        for codigo, (valor, nome_c) in mc_loja.items():
            if codigo in vistos:
                continue
            cons_out.append({"id": f"{codigo}@{loja}", "nome": nome_curto(nome_c), "loja": loja, "nome_completo": str(nome_c).title(),
                             **({"digital": True} if codigo in DIGITAIS else {}), "meta": diarizada(valor),
                             **{k: list(zeros) for k in ("rec", "bol", "it", "b1", "br", "bt", "bp", "bpe")},
                             "ref": None, "plano": achar_plano(plano_cons, loja, nome_c),
                             "ant": serie_ant(v_ant[(v_ant["loja"] == loja) & v_ant["consultor"].str.startswith(f"{codigo} - ")])})

    saida = {
        "geradoEm": datetime.now().isoformat(timespec="minutes"),
        "ontem": ontem.strftime("%Y-%m-%d"),
        "diasMes": dias_mes,
        "referencia": {"inicio": ini_ref.strftime("%Y-%m-%d"), "fim": (ini_mes - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                       "diasComVenda": int(ref["data"].nunique())},
        # loja com venda e sem meta no mês: vai com o cadastro e a venda por dia (o painel mostra "sem meta", fora do %)
        "lojasSemMeta": [{"id": l, "nome": str((centros.loc[l, "LOJA"] if l in centros.index else None) or nomes_venda.get(l, l)).strip().title(),
                          **({"praca": str(centros.loc[l, "PRAÇA"]), "gestor": str(centros.loc[l, "GVO"]), "canal": str(centros.loc[l, "GCVO/GPVO"]),
                              "grvo": str(centros.loc[l, "GRVO"]), "regional": str(centros.loc[l, "REGIONAL"]), "cluster": str(centros.loc[l, "CLUSTER"])}
                             if l in centros.index else {}),
                          "rec": serie(mes[mes["loja"] == l], "rec"), "bol": serie(mes[mes["loja"] == l], "bol")} for l in sem_meta],
        "planoBM": plano_rede,
        "pessoas": pessoas_do_cadastro(centros, {l["id"] for l in lojas_out}),
        "anoAnterior": None if aa is None else {"ano": ini_mes.year - 1, "ultimoDia": int(aa["data"].max().day),
                                                "arquivos": [a.name for a in arqs_aa]},
        "lojas": lojas_out,
        "consultores": cons_out,
    }
    destino = saida_arq or ARQ_SAIDA
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(json.dumps(saida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    rec = sum(sum(l["rec"]) for l in lojas_out)
    meta_ate = sum(sum(l["meta"][:ontem.day]) for l in lojas_out)
    print(f"OK: {len(lojas_out)} lojas, {len(cons_out)} consultores -> {destino.name}")
    print(f"Receita do mês até ontem R$ {rec:,.0f} | meta até ontem R$ {meta_ate:,.0f} | {rec / meta_ate:.1%}")
    if meta_cons is not None:
        com = [c for c in cons_out if c.get("meta")]
        sem_loja = sorted(set(meta_cons["loja"]) - lojas_meta)
        print(f"Metas por consultor: {len(com)} consultores com meta diarizada (R$ {sum(sum(c['meta']) for c in com):,.0f})"
              + (f" | lojas da planilha fora do painel: {', '.join(sem_loja)}" if sem_loja else ""))
        if sem_nome:
            print(f"  Sem venda com esse nome (aparecem só com a meta): {len(sem_nome)} -> {'; '.join(sem_nome[:12])}"
                  + (" ..." if len(sem_nome) > 12 else ""))
    if plano_lojas:
        n_l = sum(1 for l in lojas_out if l["plano"])
        n_c = sum(1 for c in cons_out if c["plano"])
        print(f"Plano BM: {n_l} de {len(lojas_out)} lojas e {n_c} consultores ligados ao plano ({len(plano_cons)} no plano).")
    if aa is not None:
        comp = [l for l in lojas_out if l["aa"]]
        r26 = sum(sum(l["rec"]) for l in comp)
        r25 = sum(sum(l["aa"]["rec"][:ontem.day]) for l in comp)
        print(f"Vs {ini_mes.year - 1}: {len(comp)} de {len(lojas_out)} lojas comparáveis | 01 a {ontem:%d/%m}: "
              f"R$ {r26:,.0f} vs R$ {r25:,.0f} ({r26 / r25 - 1:+.1%})")
    if sem_meta:
        print(f"Atenção: {len(sem_meta)} loja(s) com venda e sem meta, fora do painel: {', '.join(sem_meta)}")



# ---------------- Constância: o que faz a loja bater a meta todo dia (não só no dia de sorte)
JANELA_CONST = 30      # últimos 30 dias com meta (atravessa o mês anterior)
DIA_RUIM = 0.70        # dia ruim = venda abaixo de 70% da meta do dia


def selo_constancia(bat, ruim):
    # constante: bate em metade dos dias ou mais e tem no máximo 20% de dias ruins
    # inconstante: bate em menos de 1 a cada 4 dias ou tem 40% ou mais de dias ruins
    if bat >= 0.50 and ruim <= 0.20:
        return "constante"
    if bat < 0.25 or ruim >= 0.40:
        return "inconstante"
    return "oscila"


def calcular_constancia(arquivos):
    """Acrescenta em cada loja de cada arquivo mensal o bloco 'const' (janela dos últimos 30 dias com meta até ontem)."""
    dados = [json.loads(a.read_text(encoding="utf-8")) for a in arquivos]
    hist = {}  # loja -> lista de dias (ordem cronológica) acumulada mês a mês
    for arq, d in zip(arquivos, dados):
        ate = int(d["ontem"][-2:])
        for l in d["lojas"]:
            h = hist.setdefault(l["id"], [])
            # 'pm': últimos 30 dias com meta dos meses anteriores. O painel junta com o mês e recalcula a constância
            # para o dia escolhido no filtro de data.
            ant = [x for x in h if x["meta"] > 0][-JANELA_CONST:]
            l["pm"] = {k: [round(x[k], 2) for x in ant] for k in ("meta", "rec", "bol", "it", "b1", "aab")} if ant else None
            aa = l.get("aa") or {}
            for i in range(ate):
                h.append(dict(meta=l["meta"][i], rec=l["rec"][i], bol=l["bol"][i], it=l["it"][i], b1=l["b1"][i],
                              aab=(aa.get("bol") or [0] * 31)[i] if aa else 0))
        for l in d["lojas"]:
            dias = [x for x in hist.get(l["id"], []) if x["meta"] > 0][-JANELA_CONST:]
            if len(dias) < 10:
                l["const"] = None
                continue
            bate = [x for x in dias if x["rec"] >= x["meta"]]
            nao = [x for x in dias if x["rec"] < x["meta"]]
            ruim = sum(1 for x in dias if x["rec"] < DIA_RUIM * x["meta"])
            B = sum(x["bol"] for x in dias) or 1
            I = sum(x["it"] for x in dias)
            R = sum(x["rec"] for x in dias)
            comp = [x for x in dias if x["aab"] > 0]
            def grupo(g):
                b = sum(x["bol"] for x in g)
                return None if not g or not b else [round(b / len(g), 1), round(sum(x["it"] for x in g) / b, 2),
                                                    round(sum(x["rec"] for x in g) / b, 1)]
            bat, rr = len(bate) / len(dias), ruim / len(dias)
            l["const"] = dict(n=len(dias), bate=len(bate), ruim=ruim, selo=selo_constancia(bat, rr),
                              ipb=round(I / B, 2), b1=round(sum(x["b1"] for x in dias) / B, 3), bm=round(R / B, 1),
                              yoyb=round(sum(x["bol"] for x in comp) / sum(x["aab"] for x in comp) - 1, 3) if comp else None,
                              bom=grupo(bate), mau=grupo(nao))  # [boletos/dia, IPB, BM] no dia que bate × não bate
        arq.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    sel = {}
    for l in dados[-1]["lojas"]:
        if l.get("const"):
            sel[l["const"]["selo"]] = sel.get(l["const"]["selo"], 0) + 1
    print(f"Constância (últimos {JANELA_CONST} dias com meta): {sel}")


if __name__ == "__main__":
    # um arquivo por mês (filtro de mês do painel) + data/pulsar.json = mês mais recente; data/meses.json lista os meses
    meses = meses_com_dados()
    lista = []
    for i, (a, m) in enumerate(meses):
        print(f"\n===== {MESES_PT[m - 1].title()} {a} =====")
        arq = ARQ_SAIDA.parent / f"pulsar_{a}-{m:02d}.json"
        main((a, m), arq)
        lista.append({"mes": f"{a}-{m:02d}", "nome": f"{MESES_PT[m - 1].title()} {a}", "arquivo": arq.name})
    if lista:
        calcular_constancia([ARQ_SAIDA.parent / x["arquivo"] for x in lista])
        shutil.copyfile(ARQ_SAIDA.parent / lista[-1]["arquivo"], ARQ_SAIDA)
        (ARQ_SAIDA.parent / "meses.json").write_text(json.dumps(lista, ensure_ascii=False), encoding="utf-8")
        print(f"\nPainel inicial: {lista[-1]['nome']} (data/pulsar.json) | meses no filtro: {', '.join(x['nome'] for x in lista)}")
