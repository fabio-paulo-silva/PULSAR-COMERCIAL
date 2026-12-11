"""
Atualização automática do Acompanhamento Diário (beauty.html), antes da Beauty Week.

Fica vigiando as pastas de realizado (Varejo e VD). Quando um arquivo novo é salvo:
  1. espera o arquivo terminar de gravar;
  2. roda o processar_dia.py;
  3. grava o data/dia.json nas branches main e develop (sem trocar de branch nem mexer em outros arquivos);
  4. envia as duas para o GitHub (o site publica em 1 a 2 minutos).

Uso:
  python beauty_auto.py            vigia as pastas sem parar (dois cliques em "Beauty Week - atualizar sozinho.bat"; feche a janela para parar)
  python beauty_auto.py --uma-vez  roda uma vez e termina (para a tarefa agendada do Windows, de hora em hora).
                                   Só processa e publica se algum arquivo de realizado ou a planilha de metas mudou
                                   desde a última publicação. O que acontece fica em "Acompanhamento Beauty Week/atualizacao_automatica.log".
"""
import json
import re
import shutil
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
PASTAS = [BASE / "Acompanhamento Beauty Week" / "REALIZADOS" / "VAREJO",
          BASE / "Acompanhamento Beauty Week" / "REALIZADOS" / "VD",
          BASE / "Acompanhamento Beauty Week" / "REALIZADOS" / "VD CNPJ"]
METAS = BASE / "Acompanhamento Beauty Week" / "METAS" / "METAS DIA.xlsx"
# também refaz quando mudam as metas mensais do Varejo ou o fechamento do painel do mês
OUTROS = [BASE / "Metas", BASE / "data"]
ESTADO = BASE / ".cache" / "beauty_auto_estado.json"   # arquivos da última publicação (modo --uma-vez)
LOG = BASE / "Acompanhamento Beauty Week" / "atualizacao_automatica.log"
DADOS = "data/dia.json"
SCRIPT = "processar_dia.py"
INTERVALO = 30      # segundos entre as checagens
ESTAVEL = 20        # segundos sem mudar de tamanho para considerar o arquivo pronto
BRANCHES = ["main", "develop"]


def log(msg):
    linha = f"{datetime.now():%d/%m %H:%M:%S}  {msg}"
    print(linha, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(linha + "\n")


def git(*args, env=None):
    r = subprocess.run(["git", *args], cwd=BASE, capture_output=True, text=True, encoding="utf-8", env=env)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def assinatura():
    """Nome, tamanho e hora de cada arquivo de realizado (ignora temporários do Excel)."""
    arqs = sorted(a for p in PASTAS if p.exists() for a in p.glob("*.xlsx") if not a.name.startswith("~$"))
    return tuple((str(a), a.stat().st_size, a.stat().st_mtime) for a in arqs)


def assinatura_com_metas():
    m = ((str(METAS), METAS.stat().st_size, METAS.stat().st_mtime),) if METAS.exists() else ()
    o = tuple((str(a), a.stat().st_size, a.stat().st_mtime) for a in sorted(OUTROS[0].glob("*.xlsx")) + sorted(OUTROS[1].glob("pulsar_*.json"))
              if not a.name.startswith("~$"))
    return assinatura() + m + o


def pronto(sig, ler=assinatura):
    """Arquivo terminou de gravar: tamanho igual por ESTAVEL segundos e dá para abrir."""
    time.sleep(ESTAVEL)
    if ler() != sig:
        return False
    try:
        # só os arquivos de realizado precisam abrir; planilha de metas aberta no Excel é lida por cópia no processamento
        pastas = tuple(str(p) for p in PASTAS)
        for nome, _, _ in sig:
            if not nome.startswith(pastas):
                continue
            with open(nome, "rb"):
                pass
    except OSError:
        return False
    return True


def publicar(resumo, arquivos=None, titulo="Acompanhamento Diário: atualização automática"):
    """Grava os arquivos (padrão: DADOS) como um commit em main e develop sem trocar de branch."""
    arquivos = arquivos or [DADOS]
    # trava do git esquecida (processo interrompido, ex.: computador suspenso no meio): apaga se tiver mais de 10 min
    trava = BASE / ".git" / "index.lock"
    if trava.exists() and time.time() - trava.stat().st_mtime > 600:
        trava.unlink(missing_ok=True)
        log("Trava antiga do git (index.lock) removida.")
    blobs = {a: git("hash-object", "-w", a) for a in arquivos}
    msg = f"{titulo} ({resumo})\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
    atual = git("branch", "--show-current")
    mudou = False
    for b in BRANCHES:
        def no_branch(a):
            try:
                return git("rev-parse", f"{b}:{a}")
            except RuntimeError:
                return None
        novos = {a: h for a, h in blobs.items() if no_branch(a) != h}
        if not novos:
            continue  # já está igual nessa branch
        idx = BASE / ".git" / f"beauty_auto_{b}.index"
        env = {**os.environ, "GIT_INDEX_FILE": str(idx)}
        for tentativa in range(5):
            base = git("rev-parse", b)   # a branch como está agora; se mudar no meio (outra publicação), refaz em cima da nova
            try:
                git("read-tree", base, env=env)
                for a, h in novos.items():
                    git("update-index", "--add", "--cacheinfo", f"100644,{h},{a}", env=env)
                arvore = git("write-tree", env=env)
            finally:
                idx.unlink(missing_ok=True)
            commit = git("commit-tree", arvore, "-p", base, "-m", msg)
            try:
                git("update-ref", f"refs/heads/{b}", commit, base)   # só grava se a branch ainda estiver em "base"
                break
            except RuntimeError:
                time.sleep(2)
        else:
            raise RuntimeError(f"a branch {b} mudou durante a publicação 5 vezes seguidas")
        if b == atual:
            try:
                git("reset", "-q", "--", *novos)  # deixa o índice da branch aberta em dia com o commit novo
            except RuntimeError as e:  # não impede a publicação
                log(f"Aviso: índice local não atualizado ({str(e).splitlines()[0][:120]})")
        mudou = True
    # envia sempre: também manda commits que ficaram sem enviar numa rodada anterior (sem internet, trava etc.)
    pendente = any(git("rev-list", "--count", f"origin/{b}..{b}") != "0" for b in BRANCHES)
    if not mudou and not pendente:
        log("Dados iguais aos já publicados; nada a enviar.")
        return
    for b in BRANCHES:  # uma de cada vez
        git("push", "-q", "origin", b)
    log(f"Publicado nas branches {' e '.join(BRANCHES)}: {resumo}" + ("" if mudou else " (commits pendentes)"))


# ---------------------------------------------------------------- painel do mês (fechamento D-1)
PASTA_DADOS = BASE / "Dados"
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
NOME_DIA = re.compile(r"cupom_venda_(\d{4}-\d{2}-\d{2})_a_(\d{4}-\d{2}-\d{2})")


def coberto(dia):
    """O dia já está num arquivo de vários dias do painel (ex.: cupom_venda_2026-11-19_a_2026-11-22)."""
    for a in PASTA_DADOS.rglob("cupom_venda_*_a_*.xlsx"):
        m = NOME_DIA.fullmatch(a.stem)
        if m and "Hoje" not in a.parts and m[1] != m[2] and m[1] <= dia <= m[2]:
            return True
    return False


HORA_FECHA_HOJE = 18   # a partir desta hora, a venda de hoje já alimenta o painel do mês


def fechar_dias():
    """Cupons de dias já encerrados (REALIZADOS/VAREJO, últimos 7 dias) vão para Dados/<Mês> quando são mais novos que
    o que o painel tem; se algum entrou, roda o processar_dados.py e publica os dados do painel do mês.
    A partir das 18:00 (HORA_FECHA_HOJE) o arquivo mais recente de HOJE também vai: o painel do mês (D-1) passa a mostrar
    o dia de hoje como fechado (ex.: em 10/12 às 19:35 ele já fica com vendas até 10/12). A cada rodada, se o arquivo
    de hoje mudou, ele é copiado de novo; na madrugada, o arquivo final do dia substitui o último da noite."""
    hoje = date.today()
    ate = hoje + timedelta(days=1) if datetime.now().hour >= HORA_FECHA_HOJE else hoje   # dias antes de "ate" entram
    copiados = []
    for a in sorted(PASTAS[0].glob("cupom_venda_*_a_*.xlsx")):
        m = NOME_DIA.fullmatch(a.stem)
        if not m or m[1] != m[2] or not (hoje - timedelta(days=7)).isoformat() <= m[1] < ate.isoformat():
            continue
        destino = PASTA_DADOS / MESES[int(m[1][5:7]) - 1] / a.name
        if destino.exists() and destino.stat().st_mtime >= a.stat().st_mtime:
            continue  # o painel já tem esse dia igual ou mais novo
        if not destino.exists() and coberto(m[1]):
            continue
        destino.parent.mkdir(exist_ok=True)
        shutil.copy2(a, destino)
        copiados.append(m[1])
        log(f"Painel do mês: {a.name} copiado para {destino.parent.relative_to(BASE)}")
    if not copiados:
        return
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "processar_dados.py"], cwd=BASE, capture_output=True, text=True, encoding="utf-8", env=env)
    if r.returncode:
        raise RuntimeError("processar_dados.py falhou:\n" + (r.stderr or r.stdout)[-1500:])
    for l in r.stdout.splitlines():
        if l.startswith(("Receita do mês", "Vs 20", "Atenção")):
            log("  " + l)
    arquivos = ["data/pulsar.json", "data/meses.json"] + sorted(str(x.relative_to(BASE)).replace("\\", "/") for x in (BASE / "data").glob("pulsar_*.json"))
    ult = max(copiados)
    publicar(f"dados até {ult[8:]}/{ult[5:7]}", arquivos, "Painel do mês: fechamento automático")


def atualizar():
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, SCRIPT], cwd=BASE, capture_output=True, text=True, encoding="utf-8", env=env)
    if r.returncode:
        raise RuntimeError(f"{SCRIPT} falhou:\n" + (r.stderr or r.stdout)[-1500:])
    linhas = [l for l in r.stdout.splitlines() if l.startswith(("Varejo 20", "VD 20"))]
    for l in linhas:
        log("  " + l)
    resumo = " · ".join(l.split(" até ")[0].split(":")[0] + " até " + l.split(" até ")[1].split(" ")[0]
                        for l in linhas if " até " in l) or "dados novos"
    publicar(resumo, [DADOS, "data/dia_meses.json"] + sorted(f"data/{a.name}" for a in (BASE / "data").glob("dia_????-??.json")))


def uma_vez():
    try:
        acompanhamento()
    finally:
        try:
            fechar_dias()
        except Exception as e:
            log(f"ERRO no fechamento do painel do mês: {e}")


def acompanhamento():
    sig = assinatura_com_metas()
    try:
        antes = tuple(tuple(x) for x in json.loads(ESTADO.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        antes = None
    if sig == antes:
        log("Rodada agendada: nenhum arquivo novo de realizado ou de metas; nada a fazer.")
        return
    if not pronto(sig, assinatura_com_metas):
        log("Rodada agendada: arquivo ainda sendo gravado; fica para a próxima hora.")
        return
    log("Rodada agendada: arquivos novos, atualizando.")
    atualizar()
    ESTADO.parent.mkdir(exist_ok=True)
    ESTADO.write_text(json.dumps(sig), encoding="utf-8")


def main():
    log("Atualização automática ligada. Vigiando: " + ", ".join(str(p.relative_to(BASE)) for p in PASTAS))
    ultima = assinatura()
    while True:
        time.sleep(INTERVALO)
        sig = assinatura()
        if sig == ultima:
            continue
        if not pronto(sig):
            continue  # ainda gravando; tenta na próxima volta
        log("Arquivo de realizado novo: " + ", ".join(f"{Path(n).parent.name}/{Path(n).name} "
                                                       f"({datetime.fromtimestamp(m):%H:%M})" for n, _, m in sig))
        try:
            atualizar()
            ultima = sig
        except Exception as e:  # registra e tenta de novo na próxima volta
            log(f"ERRO: {e}")
            time.sleep(60)


if __name__ == "__main__":
    try:
        if "--uma-vez" in sys.argv:
            try:
                uma_vez()
            except Exception as e:
                log(f"ERRO na rodada agendada: {e}")
                sys.exit(1)
        else:
            main()
    except KeyboardInterrupt:
        log("Atualização automática desligada.")
