"""Testa a pagina de verdade num Chrome sem tela (Playwright), contra o servidor real.
Uso: python3 test_ui.py [pasta-para-capturas]   Saida 0 = tudo passou."""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import test_app as T  # noqa: E402  (reaproveita o Srv e as imagens)

T.PORTA = 18781
URL = "http://127.0.0.1:%d/" % T.PORTA
CAPT = sys.argv[1] if len(sys.argv) > 1 else None
falhas = []


def ok(cond, msg):
    if not cond:
        falhas.append(msg)
        print("   FALHOU:", msg, flush=True)


def espera(pg, expr, t=10):
    """Espera uma condicao da pagina sem eval (a CSP da pagina proibe): consulta com evaluate."""
    fim = time.time() + t
    while time.time() < fim:
        if pg.evaluate(expr):
            return
        time.sleep(0.05)
    raise AssertionError("tempo esgotado esperando: " + expr)


def api(s, metodo, caminho, corpo=None, **kw):
    return s.req(metodo, caminho, corpo, **kw)


def semente(s):
    mk = lambda **k: api(s, "POST", "/api/midias", k)[1]
    api(s, "POST", "/api/plataformas", {"nome": "PC"})
    return {
        "A": mk(tipo="filme", titulo="Duna", status="terminado", inicio="2026-12-05", fim="2026-12-07", minutos=155, criador="Villeneuve"),
        "B": mk(tipo="jogo", titulo="Hades", status="andamento", inicio="2026-11-20", minutos=600, plataforma="PC"),
        "C": mk(tipo="livro", titulo="Neuromancer", status="terminado", inicio="2026-11-02", fim="2026-11-25", kavita=400, paginas=300, criador="Gibson"),
        "D": mk(tipo="album", titulo="Kind of Blue", status="terminado", inicio="2026-12-07", fim="2026-12-07", minutos=46, criador="Miles Davis"),
        "E": mk(tipo="podcast", titulo="Hardcore History", status="abandonado", inicio="2026-10-10", fim="2026-10-30", tamanho="XXG"),
        "F": mk(tipo="serie", titulo="Dark", status="fila", temporada=2, minutos=480),
        "G": mk(tipo="audiolivro", titulo="Duna (áudio)", status="pausado", inicio="2026-12-01", minutos=1200),
    }


# rotulos dos filtros que nao cabem na caixa (cortados com "..."): mede cada opcao de cada filtro
JS_CORTADOS = """() => {
  const c = document.createElement('canvas').getContext('2d'), ruins = [];
  for (const s of document.querySelectorAll('#s1 .row select')) {
    const cs = getComputedStyle(s); c.font = cs.font;
    const cabe = s.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - 20;
    const antes = s.selectedIndex;
    for (let i = 0; i < s.options.length; i++) {
      const w = c.measureText(s.options[i].textContent).width;
      if (w > cabe) ruins.push([s.id, s.options[i].textContent, Math.round(w), Math.round(cabe)]);
    }
  }
  return ruins;
}"""

JS_CONTRASTE = """sel => {
  const rgb = c => { const m = c.match(/[0-9.]+/g).map(Number); return {r: m[0], g: m[1], b: m[2], a: m.length > 3 ? m[3] : 1}; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const el = document.querySelector(sel);
  if (!el) return null;
  const fg = rgb(getComputedStyle(el).color);
  let bg = null, n = el;
  while (n) { const c = rgb(getComputedStyle(n).backgroundColor); if (c.a > 0.99) { bg = c; break; } n = n.parentElement; }
  if (!bg) bg = rgb(getComputedStyle(document.documentElement).backgroundColor);
  const a = lum(fg), b = lum(bg);
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}"""


def main():
    img = T.imagens()
    pasta_img = tempfile.mkdtemp()
    for ext, b in img.items():
        open(os.path.join(pasta_img, "foto." + ext), "wb").write(b)
    # uma foto grande de verdade (3000x4500) para ver se a pagina reduz antes de enviar
    grande = os.path.join(pasta_img, "grande.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=3000x4500", "-frames:v", "1", grande], check=True)
    data = tempfile.mkdtemp(prefix="midias-ui-")
    s = T.Srv(data).start()
    erros_console = []
    try:
        with sync_playwright() as pw:
            nav = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            ctx = nav.new_context(viewport={"width": 390, "height": 844}, locale="pt-BR", timezone_id="America/Bahia")
            pg = ctx.new_page()
            pg.clock.set_fixed_time("2026-12-07T10:00:00-03:00")
            pg.on("console", lambda m: erros_console.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: erros_console.append("pageerror: %s" % e))
            DLG = {"texto": None}   # resposta do prompt() do navegador (renomear plataforma)
            pg.on("dialog", lambda d: d.accept(DLG["texto"]) if (d.type == "prompt" and DLG["texto"] is not None) else d.accept())

            def sem_erros(nome):
                ok(not erros_console, "%s: erros no console: %s" % (nome, erros_console))
                erros_console.clear()

            def sem_rolagem(nome):
                w = pg.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
                ok(w[0] <= w[1], "%s: rolagem horizontal na pagina (%s)" % (nome, w))

            def cap(nome):
                if CAPT:
                    pg.screenshot(path=os.path.join(CAPT, nome + ".png"), full_page=nome in ("registro", "resumo"))

            # ---- vazio
            pg.goto(URL)
            pg.wait_for_selector(".vazio")
            ok("Nada por aqui ainda" in pg.inner_text("#lista"), "mensagem de lista vazia")
            sem_erros("vazio")

            # ---- novo filme pela tela
            pg.click("#novo")
            ok(pg.is_visible("#dlg") and pg.input_value("#ftipo") == "filme", "abre o formulario com filme")
            ok(not pg.is_visible("#ftemp") and pg.is_visible("#fpla") and pg.is_visible("#fano") and not pg.is_visible("#fpag") and pg.is_visible("#fh"), "campos de filme (plataforma e ano em todos os tipos)")
            ok(pg.inner_text("#fcrl") == "Direção", "rotulo do criador em filme: %s" % pg.inner_text("#fcrl"))
            pg.fill("#ftit", "Dúna")
            pg.fill("#fcri", "Denis Villeneuve")
            pg.fill("#fh", "2")
            pg.fill("#fm", "35")
            ok(pg.input_value("#ftam") == "XG" and "Pela régua" in pg.inner_text("#dica"), "tamanho automatico XG (2h35): %s / %s" % (pg.input_value("#ftam"), pg.inner_text("#dica")))
            pg.select_option("#fst", "andamento")
            ok(pg.input_value("#fini") == "2026-12-07" and pg.input_value("#ffim") == "", "andamento preenche o inicio com hoje: %s" % pg.input_value("#fini"))
            ok(pg.inner_text("#fst option:checked") == "Assistindo", "rotulo de status em filme")
            pg.select_option("#fst", "terminado")
            ok(pg.input_value("#ffim") == "2026-12-07", "terminado preenche o fim com hoje")
            pg.fill("#fini", "2026-12-05")
            ok(pg.is_visible("#fnota") and pg.input_value("#fnota") == "", "nota comeca vazia")
            opn = pg.eval_on_selector_all("#fnota option", "els => els.map(e => e.textContent)")
            ok(opn == ["Sem nota"] + [str(i) for i in range(1, 11)], "opcoes da nota de 1 a 10: %s" % opn)
            ok("Nota" in pg.inner_text("#dlg") and "Observações" in pg.inner_text("#dlg") and "Notas" not in pg.inner_text("#dlg"), "rotulos: Nota e Observações")
            ok(pg.is_visible("#frev") and pg.input_value("#frev") == "0" and "É a primeira vez?" in pg.inner_text("#dlg"), "primeira vez: comeca como experiencia nova")
            opr = pg.eval_on_selector_all("#frev option", "els => els.map(e => e.textContent)")
            ok(opr == ["Sim, experiência nova", "Não, já consumi antes"], "opcoes do ja consumi antes: %s" % opr)
            larg = pg.evaluate("[document.querySelector('#fnota').getBoundingClientRect().width, document.querySelector('#fst').getBoundingClientRect().width]")
            ok(larg[0] >= 70 and larg[1] >= 70, "nota e status cabem lado a lado no celular (larguras %s)" % larg)
            pg.select_option("#fnota", "9")
            pg.set_input_files("#ffoto", os.path.join(pasta_img, "foto.jpg"))
            espera(pg, "!document.querySelector('#fprev').hidden")
            ok(pg.is_visible("#frem"), "botao de tirar foto aparece")
            cap("form-novo")
            sem_rolagem("form aberto")
            pg.click("#fsalvar")
            pg.wait_for_selector(".it")
            ok(not pg.is_visible("#dlg"), "fecha o formulario ao salvar")
            it = pg.locator(".it").first
            ok("Dúna" in it.inner_text() and "XG" in it.inner_text() and "Terminado" in it.inner_text() and "05/12/2026 → 07/12/2026" in it.inner_text() and "2h35" in it.inner_text() and "Denis Villeneuve" in it.inner_text(), "linha do item: %r" % it.inner_text())
            ok("★ 9" in it.inner_text() and it.locator(".nota").count() == 1, "nota aparece na lista: %r" % it.inner_text())
            ok(pg.evaluate("[...document.querySelectorAll('.it .m')].every(m => [...m.childNodes].every(n => n.nodeType === 1))"), "a linha do item nao tem texto solto (um 0 de item nao marcado): %r" % pg.locator(".it .m").first.inner_html())
            espera(pg, "document.querySelector('.it img') && document.querySelector('.it img').naturalWidth > 0")
            lista = api(s, "GET", "/api/midias")[1]["itens"]
            ok(len(lista) == 1 and lista[0]["foto"] and lista[0]["tamanho"] == "XG" and lista[0]["minutos"] == 155 and lista[0]["nota"] == 9, "gravou no servidor: %s" % lista)
            ok(lista[0]["revisto"] == 0 and "De novo" not in it.inner_text() and it.locator(".pill:has-text('De novo')").count() == 0, "item novo nao vem marcado como ja consumido: %r" % it.inner_text())
            sem_erros("criar filme")

            # ---- editar: tamanho manual, dica "Usar", trocar tipo
            pg.click(".it")
            ok(pg.input_value("#ftit") == "Dúna" and pg.input_value("#fh") == "2" and pg.input_value("#fm") == "35" and pg.input_value("#fst") == "terminado" and pg.is_visible("#fexc") and pg.inner_text("#fhd") == "Editar" and pg.input_value("#fnota") == "9", "formulario preenchido para editar (nota %s)" % pg.input_value("#fnota"))
            ok(pg.is_visible("#fprev"), "mostra a foto atual")
            pg.select_option("#ftam", "P")
            ok("A régua diz XG" in pg.inner_text("#dica"), "dica quando manual difere: %s" % pg.inner_text("#dica"))
            pg.fill("#fm", "40")
            ok(pg.input_value("#ftam") == "P", "tamanho manual nao muda sozinho")
            pg.click("#dica .lk")
            ok(pg.input_value("#ftam") == "XG" and "Pela régua" in pg.inner_text("#dica"), "Usar XG")
            pg.select_option("#ftam", "")
            ok(pg.input_value("#ftam") == "XG", "Automatico volta para a sugestao")
            pg.click("#fsalvar")
            espera(pg, "!document.querySelector('#dlg').open")
            ok(api(s, "GET", "/api/midias")[1]["itens"][0]["minutos"] == 160, "edicao gravada")
            ok(api(s, "GET", "/api/midias")[1]["itens"][0]["nota"] == 9, "editar sem mexer na nota mantem a nota")
            ok(api(s, "GET", "/api/midias")[1]["itens"][0]["revisto"] == 0, "editar sem mexer mantem o ja consumi antes")
            ok(api(s, "GET", "/api/midias")[1]["itens"][0]["foto"] == lista[0]["foto"], "editar sem mexer na foto mantem a foto")
            # tirar a foto
            pg.click(".it")
            pg.click("#frem")
            ok(not pg.is_visible("#fprev"), "tirar foto esconde a previa")
            pg.click("#fsalvar")
            espera(pg, "!document.querySelector('#dlg').open")
            ok(api(s, "GET", "/api/midias")[1]["itens"][0]["foto"] is None, "foto removida no servidor")
            ok(os.listdir(os.path.join(data, "fotos")) == [], "arquivo da foto removido")
            sem_erros("editar")

            # ---- erro do servidor aparece no formulario e nao fecha
            pg.click(".it")
            pg.fill("#fini", "2026-12-07")
            pg.fill("#ffim", "2026-12-01")
            pg.click("#fsalvar")
            espera(pg, "document.querySelector('#ferr').textContent.length > 0")
            ok("antes da data de inicio" in pg.inner_text("#ferr") and pg.is_visible("#dlg"), "erro do servidor na tela: %s" % pg.inner_text("#ferr"))
            ok(not pg.is_disabled("#fsalvar"), "botao Salvar volta a funcionar apos erro")
            erros_console.clear()  # o 400 esperado aparece no console
            pg.click("#fcanc")
            ok(not pg.is_visible("#dlg"), "cancelar fecha")
            ok(api(s, "GET", "/api/midias")[1]["itens"][0]["fim"] == "2026-12-07", "cancelar nao gravou")

            # ---- foto grande e reduzida antes de enviar; png vira jpeg
            pg.click(".it")
            pg.set_input_files("#ffoto", grande)
            espera(pg, "!document.querySelector('#fprev').hidden")
            pg.click("#fsalvar")
            espera(pg, "!document.querySelector('#dlg').open")
            f = api(s, "GET", "/api/midias")[1]["itens"][0]["foto"]
            b = api(s, "GET", "/foto/" + f, bruto=True)[1]
            ok(f.endswith(".jpg") and len(b) < 400000, "foto grande foi reduzida e virou jpg: %s %d bytes" % (f, len(b)))
            dim = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", "-"], input=b, capture_output=True).stdout.decode().strip()
            w, h = [int(x) for x in dim.split("x")]
            ok(max(w, h) == 720 and abs(w / h - 2 / 3) < 0.01, "dimensao da foto reduzida: %s" % dim)
            # arquivo que nao e imagem
            pg.click(".it")
            txt = os.path.join(pasta_img, "nao-e-imagem.txt")
            open(txt, "w").write("oi")
            pg.set_input_files("#ffoto", txt)
            espera(pg, "document.querySelector('#ferr').textContent.length > 0")
            ok("imagem" in pg.inner_text("#ferr"), "recusa arquivo que nao e imagem: %s" % pg.inner_text("#ferr"))
            pg.click("#fcanc")
            sem_erros("fotos")

            # ---- excluir pela tela
            pg.click(".it")
            pg.click("#fexc")
            pg.wait_for_selector(".vazio")
            ok(api(s, "GET", "/api/midias")[1]["itens"] == [] and os.listdir(os.path.join(data, "fotos")) == [], "excluir apaga item e foto")

            # ---- XSS: titulo com HTML vira texto
            xss = "<img src=x onerror=window.__xss=1><b>negrito</b>"
            pg.click("#novo")
            pg.fill("#ftit", xss)
            pg.fill("#fcri", "<script>window.__xss=2</script>")
            pg.fill("#fnot", "<svg onload=window.__xss=3>")
            pg.click("#fsalvar")
            pg.wait_for_selector(".it")
            ok(pg.evaluate("window.__xss") is None, "HTML do titulo executou codigo")
            ok(pg.inner_text(".it .t") == xss and pg.locator(".it .t b").count() == 0, "titulo aparece como texto: %r" % pg.inner_text(".it .t"))
            pg.click(".it")
            ok(pg.input_value("#fnot") == "<svg onload=window.__xss=3>", "notas voltam como texto")
            pg.click("#fexc")
            pg.wait_for_selector(".vazio")
            sem_erros("xss")

            # ---- formulario por tipo
            pg.click("#novo")
            pg.select_option("#ftipo", "serie")
            ok(pg.is_visible("#ftemp") and pg.is_visible("#fh") and not pg.is_visible("#fpag") and pg.is_visible("#fpla") and pg.is_visible("#fano"), "campos de serie")
            ok(pg.inner_text("#fcrl") == "Criação", "criador de serie")
            pg.select_option("#ftipo", "jogo")
            ok(pg.is_visible("#fpla") and not pg.is_visible("#ftemp") and pg.inner_text("#fcrl") == "Estúdio", "campos de jogo")
            ok(pg.inner_text("#fst option[value=andamento]") == "Jogando", "status do jogo")
            pg.select_option("#ftipo", "album")
            ok(pg.inner_text("#fst option[value=andamento]") == "Ouvindo" and pg.inner_text("#fcrl") == "Artista", "album")
            pg.select_option("#ftipo", "livro")
            ok(pg.is_visible("#fpag") and pg.is_visible("#fkh") and not pg.is_visible("#fh") and pg.inner_text("#fst option[value=andamento]") == "Lendo", "campos de livro")
            pg.fill("#fpag", "900")
            ok(pg.input_value("#ftam") == "XG", "livro por paginas 900 = XG")
            pg.fill("#fkh", "1")
            pg.fill("#fkm", "0")
            ok(pg.input_value("#ftam") == "XP", "Kavita 1h manda sobre as paginas: %s" % pg.input_value("#ftam"))
            pg.select_option("#ftipo", "audiolivro")
            ok(pg.inner_text("#fst option[value=andamento]") == "Ouvindo" and pg.is_visible("#fh"), "audiolivro")
            pg.select_option("#ftipo", "podcast")
            ok("Podcast não tem régua" in pg.inner_text("#dica"), "podcast: %s" % pg.inner_text("#dica"))
            pg.fill("#fh", "3")
            ok(pg.input_value("#ftam") == "", "podcast nao sugere tamanho")
            pg.select_option("#ftam", "G")
            pg.fill("#ftit", "Podcast X")
            pg.click("#fsalvar")
            pg.wait_for_selector(".it")
            p = api(s, "GET", "/api/midias")[1]["itens"][-1]
            ok(p["tipo"] == "podcast" and p["tamanho"] == "G" and p["minutos"] == 180, "podcast salvo com tamanho manual: %s" % p)
            pg.click(".it")
            ok(pg.input_value("#ftam") == "G", "tamanho manual do podcast volta ao editar")
            pg.click("#fexc")
            pg.wait_for_selector(".vazio")
            sem_erros("tipos")

            # ---- regua da pagina conferida contra a tabela do Igor, ponto a ponto
            exp = {"filme": [60, 90, 120, 150, 180], "serie": [120, 300, 540, 840, 1320], "jogo": [120, 360, 900, 2400, 6000],
                   "album": [20, 35, 55, 90, 210], "audiolivro": [180, 360, 720, 1080, 1800]}
            for tipo, casos in T.ORACULO.items():
                for v, esp in casos:
                    got = pg.evaluate("calc(%s,%d,0,0)" % (json.dumps(tipo), v))
                    ok(got == esp, "calc de %s %d min na pagina: %s (esperava %s)" % (tipo, v, got, esp))
            for v, esp in T.KAVITA:
                ok(pg.evaluate("calc('livro',0,0,%d)" % v) == esp, "kavita %d na pagina" % v)
            for v, esp in T.PAGINAS:
                ok(pg.evaluate("calc('livro',0,%d,0)" % v) == esp, "paginas %d na pagina" % v)
            ok(pg.evaluate("calc('livro',0,900,60)") == "XP" and pg.evaluate("calc('podcast',500,0,0)") is None and pg.evaluate("calc('filme',0,0,0)") is None, "casos especiais do calc")

            # ---- dados de exemplo para filtros, resumo e calendario
            ids = semente(s)
            pg.reload()
            pg.wait_for_selector(".it")
            ok(pg.locator(".it").count() == 7 and "7 itens" in pg.inner_text("#cont"), "7 itens na lista: %s" % pg.inner_text("#cont"))
            titulos = pg.locator(".it .t").all_inner_texts()
            ok(titulos == ["Kind of Blue", "Duna", "Duna (áudio)", "Neuromancer", "Hades", "Hardcore History", "Dark · T2"], "ordem 'ultima atividade' (sem data vai para o fim): %s" % titulos)
            pg.click("#chips button:has-text('Jogos')")
            ok(pg.locator(".it").count() == 1 and "Hades" in pg.inner_text("#lista") and "PC" in pg.inner_text("#lista") and "Jogando" in pg.inner_text("#lista"), "filtro por tipo")
            pg.click("#chips button:has-text('Todos')")
            pg.select_option("#fs", "fila")
            ok(pg.locator(".it").count() == 1 and "Dark" in pg.inner_text("#lista") and "Na fila" in pg.inner_text("#lista"), "filtro por status")
            pg.select_option("#fs", "")
            pg.fill("#q", "DÚNA")
            ok(pg.locator(".it").count() == 2, "busca sem acento e sem maiuscula: %d" % pg.locator(".it").count())
            pg.fill("#q", "gibson")
            ok(pg.locator(".it").count() == 1 and "Neuromancer" in pg.inner_text("#lista"), "busca pelo criador")
            pg.fill("#q", "zzzz")
            ok("Nada com esse filtro" in pg.inner_text("#lista") and "0 itens" in pg.inner_text("#cont"), "busca sem resultado")
            pg.fill("#q", "")
            pg.select_option("#fo", "tit")
            titulos = pg.locator(".it .t").all_inner_texts()
            ok(titulos == sorted(titulos, key=lambda x: x.lower().replace("ú", "u")) or titulos[0] == "Dark · T2", "ordem por titulo: %s" % titulos)
            pg.select_option("#fo", "tam")
            ok("XXG" in pg.locator(".it").first.inner_text(), "ordem por tamanho: o maior primeiro")
            pg.select_option("#fo", "rec")
            ok("Dark · T2" in pg.inner_text(".it:last-child") and "480" not in pg.inner_text(".it:last-child"), "serie com temporada")
            livro = pg.locator(".it", has_text="Neuromancer").inner_text()
            ok("6h40 no Kavita" in livro and "300 págs" in livro and "G" in livro, "linha do livro: %r" % livro)
            sem_rolagem("registro com itens")
            cap("registro")

            # ---- resumo
            pg.click("#tb2")
            ok(pg.is_visible("#s2") and not pg.is_visible("#s1"), "abre o resumo")
            ok(pg.input_value("#de") == "2026-12-01" and pg.input_value("#ate") == "2026-12-31", "periodo padrao e este mes: %s %s" % (pg.input_value("#de"), pg.input_value("#ate")))
            ok((pg.inner_text("#n1"), pg.inner_text("#n2"), pg.inner_text("#n3")) == ("2", "0", "1"), "contadores de dezembro: %s %s %s" % (pg.inner_text("#n1"), pg.inner_text("#n2"), pg.inner_text("#n3")))
            pg.click("#pre button:has-text('Este ano')")
            ok((pg.inner_text("#n1"), pg.inner_text("#n2"), pg.inner_text("#n3")) == ("3", "1", "1"), "contadores de 2026: %s %s %s" % (pg.inner_text("#n1"), pg.inner_text("#n2"), pg.inner_text("#n3")))
            t1 = pg.inner_text("#t1")
            ok("2h35" in t1 and "46 min" in t1 and "6h40" in t1 and "10h01" in t1, "horas do ano: %r" % t1)
            pg.click("#pre button:has-text('Mês passado')")
            ok((pg.inner_text("#n1"), pg.inner_text("#n2")) == ("1", "0") and pg.input_value("#de") == "2026-11-01" and pg.input_value("#ate") == "2026-11-30", "mes passado")
            pg.click("#pre button:has-text('Tudo')")
            ok(pg.input_value("#de") == "" and (pg.inner_text("#n1"), pg.inner_text("#n2")) == ("3", "1"), "tudo")
            pg.fill("#de", "2026-12-07")
            pg.dispatch_event("#de", "change")
            pg.fill("#ate", "2026-12-07")
            pg.dispatch_event("#ate", "change")
            ok(pg.inner_text("#n1") == "2", "periodo de um dia so: %s" % pg.inner_text("#n1"))
            t2 = pg.locator("#t2 tbody tr", has_text="Álbuns").inner_text()
            ok(t2.split() [-7:] == ["Álbuns"] + [] or "1" in t2, "tabela de tamanhos")
            linha_album = pg.locator("#t2 tbody tr", has_text="Álbuns").locator("td").all_inner_texts()
            ok(linha_album[3] == "1" and linha_album.count("–") == 6, "album M=1, resto vazio: %s" % linha_album)
            pg.click("#pre button:has-text('Este mês')")
            # calendario de dezembro de 2026
            ok("dezembro de 2026" in pg.inner_text("#mn").lower(), "mes do calendario: %s" % pg.inner_text("#mn"))
            ok(pg.locator("#cal .dia:not(.fora)").count() == 31, "31 dias em dezembro")
            ok(pg.locator("#cal .dw").all_inner_texts() == ["D", "S", "T", "Q", "Q", "S", "S"], "letras dos dias da semana: %s" % pg.locator("#cal .dw").all_inner_texts())
            ok(pg.locator("#cal .dia.fora").count() == 2, "dezembro de 2026 comeca numa terca (2 vazios): %d" % pg.locator("#cal .dia.fora").count())
            d7 = pg.locator("#cal .dia[data-dia='2026-12-07']")
            ok("🎬" in d7.inner_text() and "💿" in d7.inner_text() and "hj" in d7.get_attribute("class") and "sel" in d7.get_attribute("class"), "dia 7: %r %s" % (d7.inner_text(), d7.get_attribute("class")))
            for d in range(1, 8):
                ok("at" in pg.locator("#cal .dia[data-dia='2026-12-%02d']" % d).get_attribute("class").split(), "dia %d deveria estar sombreado" % d)
            ok("at" not in pg.locator("#cal .dia[data-dia='2026-12-08']").get_attribute("class").split(), "dia 8 nao tem nada em andamento")
            ok(pg.locator("#cal .dia[data-dia='2026-12-05'] .p").count() == 1 and pg.locator("#cal .dia[data-dia='2026-12-06'] .p").count() == 0, "ponto de 'comecou' so no dia 5")
            det = pg.inner_text("#det")
            ok("07/12/2026" in det and "Terminou" in det and "Duna" in det and "Kind of Blue" in det and "Hades" in det and "Em andamento" in det, "detalhe do dia 7: %r" % det)
            pg.click("#cal .dia[data-dia='2026-12-05']")
            det = pg.inner_text("#det")
            ok("Começou" in det and "Duna" in det and "Terminou" not in det and "Hades" in det, "detalhe do dia 5: %r" % det)
            pg.click("#cal .dia[data-dia='2026-12-20']")
            ok("Nada registrado neste dia" in pg.inner_text("#det"), "dia vazio")
            pg.click("#det button") if pg.locator("#det button").count() else None
            pg.click("#mp")
            ok("novembro de 2026" in pg.inner_text("#mn").lower(), "voltar um mes")
            d25 = pg.locator("#cal .dia[data-dia='2026-11-25']")
            ok("📖" in d25.inner_text(), "livro terminado em 25/11")
            ok(pg.locator("#cal .dia[data-dia='2026-11-20'] .p").count() == 1 and "at" in pg.locator("#cal .dia[data-dia='2026-11-30']").get_attribute("class").split(), "jogo comecou dia 20 e segue em andamento")
            ok(pg.locator("#cal .dia.hj").count() == 0, "hoje nao aparece em novembro")
            pg.click("#mp")
            pg.click("#mp")
            ok("setembro de 2026" in pg.inner_text("#mn").lower() and "🎙" not in pg.inner_text("#cal"), "setembro vazio")
            pg.click("#mp")
            pg.click("#mx")
            pg.click("#mx")
            pg.click("#mx")
            pg.click("#mx")
            pg.click("#mx")
            pg.click("#mx")
            ok("fevereiro de 2027" in pg.inner_text("#mn").lower(), "virada de ano: %s" % pg.inner_text("#mn"))
            for _ in range(2):
                pg.click("#mp")
            sem_rolagem("resumo")
            cortadas = pg.evaluate("[...document.querySelectorAll('#s2 .tb')].map(e => e.scrollWidth - e.clientWidth)")
            ok(all(x <= 1 for x in cortadas), "tabela do resumo cortada no celular (sobra em px por tabela: %s)" % cortadas)
            cap("resumo")
            # clicar num item do detalhe abre a edicao
            pg.click("#cal .dia[data-dia='2026-12-07']") if "dezembro" in pg.inner_text("#mn") else None
            sem_erros("resumo")

            # ---- regua
            pg.click("#tb1")
            pg.click("#regua")
            r = pg.inner_text("#drt")
            ok("até 1h" in r and "1h–1h30" in r and "mais de 3h" in r and "até 80" in r and "80–180" in r and "mais de 900" in r and "mais de 13h" in r and "1h10–2h30" in r and "100h" in r and "3h30" in r, "tabela da regua: %r" % r)
            ok(pg.locator("#drt .rgc").count() == 7 and pg.locator("#drt .rgg > span").count() == 42, "7 blocos de 6 faixas na regua")
            ok(pg.locator("#drt .rgc").first.inner_text().split() == ["Filmes", "XP", "até", "1h", "P", "1h–1h30", "M", "1h30–2h", "G", "2h–2h30", "XG", "2h30–3h", "XXG", "mais", "de", "3h"], "bloco dos filmes: %r" % pg.locator("#drt .rgc").first.inner_text())
            sem_rolagem("regua")
            cap("regua")
            pg.click("#drx")

            # ---- editar a partir do calendario
            pg.click("#tb2")
            pg.click("#cal .dia[data-dia='2026-12-07']")
            pg.click("#det button:has-text('Kind of Blue')")
            ok(pg.is_visible("#dlg") and pg.input_value("#ftit") == "Kind of Blue", "clicar no detalhe abre a edicao")
            ok(pg.input_value("#ftam") == "M" and "Pela régua" in pg.inner_text("#dica"), "album de 46 min = M")
            pg.click("#fcanc")
            sem_erros("final")

            # ---- plataformas e ano
            pg.click("#tb1")
            pg.click("#chips button:has-text('Todos')")
            opcs = pg.eval_on_selector_all("#fp option", "els => els.map(e => e.textContent)")
            ok(opcs == ["Toda plataforma", "Sem plataforma", "PC (1)"], "opcoes do filtro: %s" % opcs)
            pg.select_option("#fp", "n:PC")
            ok(pg.locator(".it").count() == 1 and "Hades" in pg.inner_text("#lista") and "PC" in pg.inner_text(".it .s"), "filtrar por PC")
            ok("1 item (de 7)" in pg.inner_text("#cont"), "contador com filtro: %s" % pg.inner_text("#cont"))
            pg.select_option("#fp", "sem")
            ok(pg.locator(".it").count() == 6 and "Hades" not in pg.inner_text("#lista"), "sem plataforma")
            pg.select_option("#fp", "")
            ok(pg.locator(".it").count() == 7, "todas as plataformas")
            # cadastro pelo rodape
            pg.click("#plat")
            ok(pg.is_visible("#dp") and "PC" in pg.inner_text("#dpl") and "1 item" in pg.inner_text("#dpl"), "dialogo de plataformas: %r" % pg.inner_text("#dpl"))
            sem_rolagem("plataformas")
            cap("plataformas")
            pg.fill("#dpn", "Netflix")
            pg.click("#dpf button")
            espera(pg, "document.querySelector('#dpl').textContent.includes('Netflix')")
            ok(pg.input_value("#dpn") == "" and pg.inner_text("#dpe") == "", "campo limpo depois de cadastrar")
            erros_console.clear()
            pg.fill("#dpn", "netflix")
            pg.click("#dpf button")
            espera(pg, "document.querySelector('#dpe').textContent.length > 0")
            ok("existe" in pg.inner_text("#dpe") and pg.inner_text("#dpl").count("Netflix") == 1, "duplicada: %r" % pg.inner_text("#dpe"))
            erros_console.clear()
            pg.fill("#dpn", "Spotify")
            pg.press("#dpn", "Enter")
            espera(pg, "document.querySelector('#dpl').textContent.includes('Spotify')")
            ok(pg.inner_text("#dpe") == "", "erro some depois de acertar")
            pg.click("#dpx")
            ok(not pg.is_visible("#dp"), "fechar o dialogo")
            opcs = pg.eval_on_selector_all("#fp option", "els => els.map(e => e.textContent)")
            ok(opcs == ["Toda plataforma", "Sem plataforma", "Netflix (0)", "PC (1)", "Spotify (0)"], "filtro atualizado, em ordem alfabetica: %s" % opcs)
            # formulario: plataforma e ano em todos os tipos
            pg.click("#novo")
            for tp in ("filme", "serie", "jogo", "album", "livro", "audiolivro", "podcast"):
                pg.select_option("#ftipo", tp)
                ok(pg.is_visible("#fpla") and pg.is_visible("#fano") and pg.is_visible("#fnota") and pg.is_visible("#frev") and pg.input_value("#frev") == "0", "plataforma, ano, nota e primeira vez visiveis em %s" % tp)
            pg.select_option("#ftipo", "filme")
            opcs = pg.eval_on_selector_all("#fpla option", "els => els.map(e => e.textContent)")
            ok(opcs == ["Nenhuma", "Netflix", "PC", "Spotify"], "opcoes do formulario: %s" % opcs)
            larg = pg.evaluate("[document.querySelector('#fano').getBoundingClientRect().width, document.querySelector('#fpla').getBoundingClientRect().width, document.querySelector('#fplm').getBoundingClientRect().width]")
            ok(larg[0] >= 70 and larg[1] >= 100, "ano e plataforma cabem no celular (larguras %s)" % larg)
            sem_rolagem("form-novo")
            cap("form-plataforma")
            # o + abre o cadastro por cima do formulario e a nova plataforma ja vem escolhida
            pg.fill("#ftit", "Matrix")
            pg.click("#fplm")
            ok(pg.is_visible("#dp") and pg.is_visible("#dlg"), "cadastro abre por cima do formulario")
            pg.fill("#dpn", "Steam")
            pg.press("#dpn", "Enter")
            espera(pg, "document.querySelector('#dpl').textContent.includes('Steam')")
            ok(pg.input_value("#fpla") == "Steam", "plataforma nova ja escolhida: %s" % pg.input_value("#fpla"))
            pg.click("#dpx")
            ok(pg.is_visible("#dlg") and pg.input_value("#ftit") == "Matrix", "formulario continua com o que foi digitado")
            # ano fora da faixa: o navegador nao deixa enviar
            pg.fill("#fano", "999")
            pg.click("#fsalvar")
            ok(pg.is_visible("#dlg") and pg.evaluate("document.querySelector('#fano').validity.rangeUnderflow"), "ano 999 barrado")
            pg.fill("#fano", "1999")
            pg.select_option("#fpla", "Netflix")
            pg.fill("#fh", "2")
            pg.fill("#fm", "16")
            pg.click("#fsalvar")
            espera(pg, "!document.querySelector('#dlg').open")
            pg.wait_for_selector(".it:has-text('Matrix')")
            linha_matrix = pg.locator(".it:has-text('Matrix') .s").inner_text()
            ok("1999" in linha_matrix and "Netflix" in linha_matrix and "Filme" in linha_matrix, "ano e plataforma na lista: %r" % linha_matrix)
            pg.click(".it:has-text('Matrix')")
            ok(pg.input_value("#fano") == "1999" and pg.input_value("#fpla") == "Netflix", "editar mostra ano e plataforma: %s %s" % (pg.input_value("#fano"), pg.input_value("#fpla")))
            pg.click("#fcanc")
            # filtro por plataforma, busca por ano e ordenacao por ano
            pg.select_option("#fp", "n:Netflix")
            ok(pg.locator(".it").count() == 1 and "Matrix" in pg.inner_text("#lista"), "filtrar por Netflix")
            pg.click("#novo")
            ok(pg.input_value("#fpla") == "Netflix", "novo registro ja vem com a plataforma do filtro: %s" % pg.input_value("#fpla"))
            pg.click("#fcanc")
            pg.select_option("#fp", "")
            pg.fill("#q", "1999")
            ok(pg.locator(".it").count() == 1 and "Matrix" in pg.inner_text("#lista"), "buscar pelo ano")
            pg.fill("#q", "")
            pg.select_option("#fo", "ano")
            ok(pg.locator(".it .t").first.inner_text() == "Matrix", "ordenar por ano: o unico com ano vem primeiro: %s" % pg.locator(".it .t").first.inner_text())
            pg.select_option("#fo", "rec")
            # renomear (prompt) e apagar (confirm) pelo cadastro
            pg.click("#plat")
            DLG["texto"] = "Netflix BR"
            pg.click("#dpl .pr:has-text('Netflix') .ren")
            espera(pg, "document.querySelector('#dpl').textContent.includes('Netflix BR')")
            DLG["texto"] = None
            pg.click("#dpx")
            ok("Netflix BR" in pg.locator(".it:has-text('Matrix') .s").inner_text(), "o item acompanha o novo nome")
            pg.click("#plat")
            pg.click("#dpl .pr:has-text('PC') .del")
            espera(pg, "document.querySelector('#dpe').textContent.length > 0")
            ok("Ainda tem" in pg.inner_text("#dpe") and "PC" in pg.inner_text("#dpl"), "apagar plataforma em uso: %r" % pg.inner_text("#dpe"))
            erros_console.clear()
            pg.click("#dpl .pr:has-text('Spotify') .del")
            espera(pg, "!document.querySelector('#dpl').textContent.includes('Spotify')")
            ok(pg.inner_text("#dpe") == "", "apagar plataforma sem uso")
            pg.click("#dpx")
            pg.click(".it:has-text('Matrix')")
            pg.click("#fexc")
            espera(pg, "document.querySelectorAll('.it').length === 7")
            sem_erros("plataformas")

            # ---- nota de 1 a 10: guardar, tirar, ordenar
            pg.click("#novo")
            pg.fill("#ftit", "Zeta nota")
            pg.select_option("#fnota", "10")
            pg.click("#fsalvar")
            espera(pg, "!document.querySelector('#dlg').open")
            pg.click("#novo")
            pg.fill("#ftit", "Alfa nota")
            pg.select_option("#fnota", "4")
            pg.click("#fsalvar")
            espera(pg, "!document.querySelector('#dlg').open")
            pg.click("#novo")
            pg.fill("#ftit", "Beta sem nota")
            pg.click("#fsalvar")
            espera(pg, "!document.querySelector('#dlg').open")
            por_titulo = dict((i["titulo"], i["nota"]) for i in api(s, "GET", "/api/midias")[1]["itens"])
            ok(por_titulo["Zeta nota"] == 10 and por_titulo["Alfa nota"] == 4 and por_titulo["Beta sem nota"] is None, "notas no servidor: %s" % por_titulo)
            ok("★ 10" in pg.locator(".it:has-text('Zeta nota')").inner_text() and "★" not in pg.locator(".it:has-text('Beta sem nota')").inner_text(), "so quem tem nota mostra a estrela")
            pg.select_option("#fo", "nota")
            ordem = pg.locator(".it .t").all_inner_texts()
            notas_ordem = [por_titulo.get(t) or 0 for t in ordem]
            ok(notas_ordem == sorted(notas_ordem, reverse=True) and ordem[0] == "Zeta nota", "Nota (maior): do 10 para baixo, sem nota no fim: %s" % ordem)
            pg.select_option("#fo", "rec")
            # tirar a nota: Sem nota
            pg.click(".it:has-text('Zeta nota')")
            ok(pg.input_value("#fnota") == "10", "editar mostra a nota 10")
            pg.select_option("#fnota", "")
            pg.click("#fsalvar")
            espera(pg, "!document.querySelector('#dlg').open")
            ok(dict((i["titulo"], i["nota"]) for i in api(s, "GET", "/api/midias")[1]["itens"])["Zeta nota"] is None, "Sem nota tira a nota no servidor")
            ok("★" not in pg.locator(".it:has-text('Zeta nota')").inner_text(), "estrela some da lista")
            for t in ("Zeta nota", "Alfa nota", "Beta sem nota"):
                pg.click(".it:has-text('%s')" % t)
                pg.click("#fexc")
                espera(pg, "!document.querySelector('#dlg').open")
            espera(pg, "document.querySelectorAll('.it').length === 7")
            sem_erros("nota")

            # ---- ja consumi antes: guardar, mostrar, filtrar, editar
            def novo_item(titulo, tipo="filme", rev=None, nota=None):
                pg.click("#novo")
                pg.select_option("#ftipo", tipo)
                pg.fill("#ftit", titulo)
                if rev is not None:
                    pg.select_option("#frev", rev)
                if nota:
                    pg.select_option("#fnota", nota)
                pg.click("#fsalvar")
                espera(pg, "!document.querySelector('#dlg').open")
            novo_item("Refeito um", rev="1", nota="8")
            novo_item("Refeito dois", tipo="jogo", rev="1")
            novo_item("Inedito um")
            por_rev = dict((i["titulo"], i["revisto"]) for i in api(s, "GET", "/api/midias")[1]["itens"])
            ok(por_rev["Refeito um"] == 1 and por_rev["Refeito dois"] == 1 and por_rev["Inedito um"] == 0, "revisto no servidor: %s" % por_rev)
            ok("↻ De novo" in pg.locator(".it:has-text('Refeito um')").inner_text() and "★ 8" in pg.locator(".it:has-text('Refeito um')").inner_text(), "pill De novo junto da nota: %r" % pg.locator(".it:has-text('Refeito um')").inner_text())
            ok("De novo" in pg.locator(".it:has-text('Refeito dois')").inner_text() and "De novo" not in pg.locator(".it:has-text('Inedito um')").inner_text(), "so quem foi marcado mostra De novo")
            ok(pg.locator(".it:has-text('De novo')").count() == 2, "dois itens com De novo: %d" % pg.locator(".it:has-text('De novo')").count())
            opf = pg.eval_on_selector_all("#fr option", "els => els.map(e => [e.value, e.textContent])")
            ok(opf == [["", "Nova ou repetida"], ["n", "Experiência nova"], ["r", "Já consumi antes"]], "opcoes do filtro: %s" % opf)
            ok(pg.input_value("#fr") == "", "filtro comeca em todas")
            total = len(api(s, "GET", "/api/midias")[1]["itens"])
            pg.select_option("#fr", "r")
            tit = sorted(pg.locator(".it .t").all_inner_texts())
            ok(tit == ["Refeito dois", "Refeito um"], "filtro Ja consumi antes: %s" % tit)
            ok("2 itens" in pg.inner_text("#cont") and "de %d" % total in pg.inner_text("#cont"), "contador com filtro: %s" % pg.inner_text("#cont"))
            # novo item com o filtro em Ja consumi antes ja vem marcado
            pg.click("#novo")
            ok(pg.input_value("#frev") == "1", "novo item com o filtro ja consumi antes vem marcado: %s" % pg.input_value("#frev"))
            pg.click("#fcanc")
            pg.select_option("#fr", "n")
            tit = pg.locator(".it .t").all_inner_texts()
            ok(len(tit) == total - 2 and "Inedito um" in tit and "Refeito um" not in tit and "Refeito dois" not in tit and pg.locator(".it:has-text('De novo')").count() == 0, "filtro Experiencia nova: %s" % tit)
            pg.click("#novo")
            ok(pg.input_value("#frev") == "0", "novo item com o filtro experiencia nova vem como nova: %s" % pg.input_value("#frev"))
            pg.click("#fcanc")
            pg.select_option("#fr", "")
            ok(pg.locator(".it").count() == total, "filtro Todas mostra tudo")
            # junto de outro filtro (tipo) e da busca
            pg.select_option("#fr", "r")
            pg.click("#chips button:has-text('Jogos')")
            tit = pg.locator(".it .t").all_inner_texts()
            ok(tit == ["Refeito dois"], "ja consumi antes + tipo Jogos: %s" % tit)
            pg.click("#chips button:has-text('Todos')")
            pg.fill("#q", "um")
            tit = sorted(pg.locator(".it .t").all_inner_texts())
            ok(tit == ["Refeito um"], "ja consumi antes + busca: %s" % tit)
            pg.fill("#q", "")
            pg.select_option("#fr", "")
            # editar: mostra o valor, desmarcar tira o pill, marcar poe o pill
            pg.click(".it:has-text('Refeito um')")
            ok(pg.input_value("#frev") == "1" and pg.input_value("#fnota") == "8", "editar mostra o ja consumi antes marcado (%s)" % pg.input_value("#frev"))
            pg.select_option("#frev", "0")
            pg.click("#fsalvar")
            espera(pg, "!document.querySelector('#dlg').open")
            ok(dict((i["titulo"], i["revisto"]) for i in api(s, "GET", "/api/midias")[1]["itens"])["Refeito um"] == 0, "desmarcar grava 0")
            ok("De novo" not in pg.locator(".it:has-text('Refeito um')").inner_text() and "★ 8" in pg.locator(".it:has-text('Refeito um')").inner_text(), "pill some e a nota fica")
            pg.click(".it:has-text('Inedito um')")
            ok(pg.input_value("#frev") == "0", "editar mostra experiencia nova")
            pg.select_option("#frev", "1")
            pg.click("#fsalvar")
            espera(pg, "!document.querySelector('#dlg').open")
            ok(dict((i["titulo"], i["revisto"]) for i in api(s, "GET", "/api/midias")[1]["itens"])["Inedito um"] == 1 and "De novo" in pg.locator(".it:has-text('Inedito um')").inner_text(), "marcar grava 1 e mostra o pill")
            # cabe no celular
            pg.click("#novo")
            larg = pg.evaluate("document.querySelector('#frev').getBoundingClientRect().width")
            ok(larg >= 200, "o campo primeira vez cabe no celular (largura %s)" % larg)
            sem_rolagem("form com primeira vez")
            cap("form-primeira-vez")
            pg.click("#fcanc")
            sem_rolagem("lista com filtro de experiencia")
            cap("lista-revisto")
            for t in ("Refeito um", "Refeito dois", "Inedito um"):
                pg.click(".it:has-text('%s')" % t)
                pg.click("#fexc")
                espera(pg, "!document.querySelector('#dlg').open")
            espera(pg, "document.querySelectorAll('.it').length === 7")
            sem_erros("ja consumi antes")

            # ---- galeria (lista x galeria, tamanhos P/M/G lembrados)
            pg.click("#tb1")
            pg.evaluate("localStorage.clear()")
            pg.reload()
            pg.wait_for_selector(".it")
            ok(pg.locator(".it").count() == 7 and pg.locator(".gi").count() == 0, "comeca na lista")
            ok(pg.is_visible("#vl") and pg.is_visible("#vg") and not pg.is_visible("[data-gt=p]"), "botoes P/M/G escondidos na lista")
            notas_lista = pg.locator(".it .nota").count()
            pg.click("#vg")
            espera(pg, "document.querySelectorAll('.gi').length === 7")
            ok(pg.locator(".it").count() == 0 and "gal" in pg.get_attribute("#lista", "class"), "galeria troca a lista pelos cartoes")
            ok(pg.is_visible("[data-gt=p]") and pg.is_visible("[data-gt=m]") and pg.is_visible("[data-gt=g]"), "botoes P/M/G aparecem na galeria")
            ok(pg.get_attribute("[data-gt=m]", "class").endswith("on"), "tamanho M e o padrao")
            cols = lambda: len(pg.evaluate("getComputedStyle(document.querySelector('#lista')).gridTemplateColumns").split())
            tam = {}
            for t in ("p", "m", "g"):
                pg.click("[data-gt=%s]" % t)
                espera(pg, "document.querySelector('#lista').classList.contains('g%s')" % t)
                tam[t] = cols()
                sem_rolagem("galeria " + t)
                cap("galeria-" + t)
            ok(tam["p"] > tam["m"] > tam["g"] >= 1, "P tem mais colunas que M e M mais que G no celular: %s" % tam)
            # cartao: imagem em cima, infos embaixo (titulo, nota, status), clicar abre a edicao
            cartao = pg.locator(".gi:has-text('Duna')").first
            caixa_img = cartao.locator(".th").bounding_box()
            caixa_tx = cartao.locator(".t").bounding_box()
            ok(caixa_tx["y"] >= caixa_img["y"] + caixa_img["height"] - 1, "titulo fica embaixo da imagem")
            ok(caixa_img["height"] > caixa_img["width"] * 1.3, "capa em pe nos filmes (%s)" % caixa_img)
            qd = pg.locator(".gi:has-text('Kind of Blue') .th").bounding_box()
            ok(abs(qd["height"] - qd["width"]) < 2, "capa de album e quadrada (%s)" % qd)
            ok("Jogando" in pg.inner_text(".gi:has-text('Hades')") and "PC" in pg.inner_text(".gi:has-text('Hades')"), "cartao mostra status e plataforma")
            ok(pg.locator(".gi .nota").count() == notas_lista, "cartao mostra as mesmas notas da lista (%s)" % notas_lista)
            cartao.click()
            ok(pg.is_visible("#dlg") and pg.input_value("#ftit") != "", "clicar no cartao abre a edicao")
            pg.click("#fcanc")
            # filtros continuam valendo na galeria
            pg.fill("#q", "hades")
            espera(pg, "document.querySelectorAll('.gi').length === 1")
            pg.fill("#q", "")
            espera(pg, "document.querySelectorAll('.gi').length === 7")
            # escolha lembrada ao recarregar
            pg.click("[data-gt=g]")
            pg.reload()
            pg.wait_for_selector(".gi")
            ok(pg.locator(".gi").count() == 7 and "gg" in pg.get_attribute("#lista", "class").split() and pg.get_attribute("[data-gt=g]", "class").endswith("on"), "galeria grande lembrada depois de recarregar")
            # volta para a lista e tambem lembra
            pg.click("#vl")
            espera(pg, "document.querySelectorAll('.it').length === 7")
            ok(pg.locator(".gi").count() == 0 and not pg.is_visible("[data-gt=g]"), "voltar para a lista")
            pg.reload()
            pg.wait_for_selector(".it")
            ok(pg.locator(".gi").count() == 0, "lista lembrada depois de recarregar")
            # valor estranho guardado: volta ao padrao sem erro
            pg.evaluate("localStorage.setItem('midias.vista','x');localStorage.setItem('midias.gtam','z')")
            pg.reload()
            pg.wait_for_selector(".it")
            pg.click("#vg")
            espera(pg, "document.querySelectorAll('.gi').length === 7")
            ok("gm" in pg.get_attribute("#lista", "class").split(), "valor invalido volta ao padrao M")
            pg.click("#vl")
            espera(pg, "document.querySelectorAll('.it').length === 7")
            sem_erros("galeria")

            # ---- ordenar por data inicial e data final (conclusao), crescente e decrescente
            pg.click("#tb1")
            opts = pg.eval_on_selector_all("#fo option", "els => els.map(e => e.value)")
            ok(opts[-4:] == ["ini-d", "ini-a", "fim-d", "fim-a"], "opcoes de ordenar por data: %s" % opts)
            titulos = lambda: pg.eval_on_selector_all("#lista .t", "els => els.map(e => e.textContent)")
            esperado = {
                "ini-d": ["Kind of Blue", "Duna", "Duna (áudio)", "Hades", "Neuromancer", "Hardcore History", "Dark · T2"],
                "ini-a": ["Hardcore History", "Neuromancer", "Hades", "Duna (áudio)", "Duna", "Kind of Blue", "Dark · T2"],
                "fim-d": ["Duna", "Kind of Blue", "Neuromancer", "Hardcore History", "Dark · T2", "Duna (áudio)", "Hades"],
                "fim-a": ["Hardcore History", "Neuromancer", "Duna", "Kind of Blue", "Dark · T2", "Duna (áudio)", "Hades"],
            }
            for k, ex in esperado.items():
                pg.select_option("#fo", k)
                ok(titulos() == ex, "ordem %s: %s" % (k, titulos()))
            pg.click("#vg")
            pg.select_option("#fo", "fim-a")
            espera(pg, "document.querySelectorAll('.gi').length === 7")
            ok(pg.eval_on_selector_all("#lista .t", "els => els.map(e => e.textContent)") == esperado["fim-a"], "ordem tambem vale na galeria")
            pg.click("#vl")
            pg.select_option("#fo", "rec")
            sem_rolagem("ordenar")
            sem_erros("ordenar")

            # ---- filtro por nota e por ano, e a tabela de experiencia/nota no resumo
            mk = lambda **k: api(s, "POST", "/api/midias", k)[1]
            mk(tipo="filme", titulo="Fn nove", status="terminado", inicio="2026-12-02", fim="2026-12-03", ano=2020, nota=9, minutos=100)
            mk(tipo="jogo", titulo="Fn oito", status="terminado", inicio="2026-12-01", fim="2026-12-04", ano=2020, nota=8, revisto=1, minutos=300)
            mk(tipo="filme", titulo="Fn cinco", status="terminado", inicio="2026-12-03", fim="2026-12-04", ano=2019, nota=5, minutos=90)
            mk(tipo="album", titulo="Fn dez", status="andamento", inicio="2026-12-05", ano=2021, nota=10, minutos=40)
            pg.reload()
            pg.wait_for_selector(".it")
            espera(pg, "document.querySelectorAll('.it').length === 11")
            ok(pg.eval_on_selector_all("#fn option", "els => els.map(e => e.value)") == ["", "com", "sem", "10", "9", "8", "7", "6", "5-"], "opcoes do filtro de nota")
            ok(pg.inner_text("#fn option:checked") == "Qualquer nota" and pg.input_value("#fa") == "", "filtros de nota e ano comecam em qualquer")
            anos = pg.eval_on_selector_all("#fa option", "els => els.map(e => [e.value, e.textContent])")
            ok(anos == [["", "Qualquer ano"], ["2021", "2021 (1)"], ["2020", "2020 (2)"], ["2019", "2019 (1)"], ["sem", "Sem ano"]], "opcoes do filtro de ano: %s" % anos)
            sem = ["Dark · T2", "Duna", "Duna (áudio)", "Hades", "Hardcore History", "Kind of Blue", "Neuromancer"]
            def tits():
                return sorted(pg.eval_on_selector_all("#lista .t", "els => els.map(e => e.textContent)"))
            for v, ex in (("com", ["Fn cinco", "Fn dez", "Fn nove", "Fn oito"]), ("sem", sem), ("10", ["Fn dez"]), ("9", ["Fn dez", "Fn nove"]),
                          ("8", ["Fn dez", "Fn nove", "Fn oito"]), ("7", ["Fn dez", "Fn nove", "Fn oito"]), ("6", ["Fn dez", "Fn nove", "Fn oito"]), ("5-", ["Fn cinco"])):
                pg.select_option("#fn", v)
                ok(tits() == ex, "filtro de nota %s: %s" % (v, tits()))
            pg.select_option("#fn", "com")
            ok("4 itens (de 11)" in pg.inner_text("#cont"), "contador com o filtro de nota: %s" % pg.inner_text("#cont"))
            pg.select_option("#fn", "")
            ok(len(tits()) == 11, "qualquer nota mostra tudo")
            for v, ex in (("2020", ["Fn nove", "Fn oito"]), ("2019", ["Fn cinco"]), ("2021", ["Fn dez"]), ("sem", sem)):
                pg.select_option("#fa", v)
                ok(tits() == ex, "filtro de ano %s: %s" % (v, tits()))
            pg.select_option("#fa", "2020")
            pg.select_option("#fn", "9")
            ok(tits() == ["Fn nove"], "ano 2020 + nota 9 ou mais: %s" % tits())
            pg.select_option("#fn", "5-")
            ok("Nada com esse filtro" in pg.inner_text("#lista") and "0 itens" in pg.inner_text("#cont"), "ano 2020 + nota 5 ou menos: nada")
            pg.select_option("#fn", "")
            pg.click("#chips button:has-text('Jogos')")
            ok(tits() == ["Fn oito"], "ano 2020 + tipo Jogos: %s" % tits())
            pg.click("#chips button:has-text('Todos')")
            pg.fill("#q", "nove")
            ok(tits() == ["Fn nove"], "ano 2020 + busca: %s" % tits())
            pg.fill("#q", "")
            pg.select_option("#fa", "")
            sem_rolagem("filtros de nota e ano")
            cortados = pg.evaluate(JS_CORTADOS)
            ok(not cortados, "celular: rotulo de filtro cortado: %s" % cortados)
            # tabela de experiencia e nota no resumo (tudo)
            pg.click("#tb2")
            pg.click("#pre button:has-text('Tudo')")
            ok(pg.locator("#t3 th").all_inner_texts() == ["", "Novos", "De novo", "Nota média"], "cabecalho da tabela de experiencia: %s" % pg.locator("#t3 th").all_inner_texts())
            def lin3(nome):
                rs = pg.eval_on_selector_all("#t3 tbody tr", "rs => rs.map(r => [...r.children].map(c => c.textContent))")
                return [r for r in rs if r[0].endswith(nome)][0]
            ok(lin3("Filmes")[1:] == ["3", "–", "7,0"], "filmes: 3 novos, nota media 7,0 (9 e 5): %s" % lin3("Filmes"))
            ok(lin3("Jogos")[1:] == ["–", "1", "8,0"], "jogos: 1 de novo, nota 8,0: %s" % lin3("Jogos"))
            ok(lin3("Álbuns")[1:] == ["1", "–", "–"], "albuns: 1 novo, sem nota: %s" % lin3("Álbuns"))
            ok(lin3("Livros")[1:] == ["1", "–", "–"], "livros: 1 novo, sem nota: %s" % lin3("Livros"))
            ok(lin3("Total")[1:] == ["5", "1", "7,3"], "total: 5 novos, 1 de novo, nota media 7,3: %s" % lin3("Total"))
            ok(pg.locator("#t3 tbody tr").count() == 8, "uma linha por tipo mais o total: %d" % pg.locator("#t3 tbody tr").count())
            sem_rolagem("resumo com experiencia e nota")
            ok(pg.evaluate("(() => { const t = document.querySelector('#t3'); return t.scrollWidth <= t.clientWidth })()"), "tabela de experiencia nao corta no celular")
            # apagar o unico item de um ano: o filtro volta e a media do total muda
            pg.click("#tb1")
            pg.select_option("#fa", "2019")
            pg.click(".it:has-text('Fn cinco')")
            pg.click("#fexc")
            espera(pg, "!document.querySelector('#dlg').open && document.querySelectorAll('.it').length === 10")
            ok(pg.input_value("#fa") == "" and len(tits()) == 10, "apagar o ultimo item do ano: o filtro volta para qualquer ano (%s, %d itens)" % (pg.input_value("#fa"), len(tits())))
            ok("2019" not in pg.eval_on_selector_all("#fa option", "els => els.map(e => e.value)"), "o ano 2019 saiu da lista")
            pg.click("#tb2")
            ok(lin3("Total")[1:] == ["4", "1", "8,5"], "total depois de apagar: %s" % lin3("Total"))
            pg.click("#tb1")
            for t in ("Fn nove", "Fn oito", "Fn dez"):
                pg.click(".it:has-text('%s')" % t)
                pg.click("#fexc")
                espera(pg, "!document.querySelector('#dlg').open")
            espera(pg, "document.querySelectorAll('.it').length === 7")
            sem_erros("filtros de nota e ano")

            # ---- temas: cinza (padrao), branco e preto total
            pg.evaluate("localStorage.clear()")
            pg.reload()
            pg.wait_for_selector(".it")
            fundo = lambda: pg.evaluate("getComputedStyle(document.body).backgroundColor")
            meta = lambda: pg.get_attribute("meta[name=theme-color]", "content")
            ok(fundo() == "rgb(16, 20, 24)" and pg.input_value("#tema") == "" and pg.evaluate("document.documentElement.dataset.tema") is None, "tema padrao cinza")
            ok(pg.eval_on_selector_all("#tema option", "els => els.map(e => e.textContent)") == ["🎨 Cinza", "🎨 Branco", "🎨 Preto"], "opcoes de tema")
            verificados = {}
            def contrastes(tema):
                seletores = [".it .t", ".it .s", ".it .mu", ".it .pill.st-terminado", ".it .pill.st-andamento", ".it .pill.st-pausado", ".it .nota", "#novo", ".chips button.on", ".chips button:not(.on)",
                             "#vl", "#vg.on", "#q", "#fs", ".rod a", ".rod .lk", ".tabs button:not(.on)", ".tabs button.on", "#cont"]
                n = 0
                for sel in seletores:
                    r = pg.evaluate(JS_CONTRASTE, sel)
                    if r is None:
                        continue
                    n += 1
                    ok(r >= 4.5, "tema %s: contraste baixo em %s (%.2f)" % (tema, sel, r))
                verificados[tema] = n
            for t, bg, mt in (("", "rgb(16, 20, 24)", "#101418"), ("branco", "rgb(255, 255, 255)", "#ffffff"), ("preto", "rgb(0, 0, 0)", "#000000")):
                pg.select_option("#tema", t)
                ok(fundo() == bg and meta() == mt, "tema %r: fundo %s, theme-color %s" % (t, fundo(), meta()))
                contrastes(t or "cinza")
                pg.click("#tb2")
                for sel in ("#s2 h3", ".dia.at", ".dia:not(.fora):not(.at)", "#t1 th", "#t1 td", ".pre button", "#mn", ".leg"):
                    r = pg.evaluate(JS_CONTRASTE, sel)
                    if r is not None:
                        verificados[t or "cinza"] += 1
                        ok(r >= 4.5, "tema %s resumo: contraste baixo em %s (%.2f)" % (t or "cinza", sel, r))
                sem_rolagem("resumo tema %s" % t)
                cap("resumo-tema-" + (t or "cinza"))
                pg.click("#tb1")
                pg.click("#novo")
                for sel in ("#ftit", "#fst", "#fsalvar", "#fcanc", "#fexc", "#dlg h2", "#dlg label span"):
                    r = pg.evaluate(JS_CONTRASTE, sel)
                    if r is not None:
                        verificados[t or "cinza"] += 1
                        ok(r >= 4.5, "tema %s formulario: contraste baixo em %s (%.2f)" % (t or "cinza", sel, r))
                cap("form-tema-" + (t or "cinza"))
                pg.click("#fcanc")
                sem_rolagem("lista tema %s" % t)
                cap("lista-tema-" + (t or "cinza"))
            ok(all(v >= 20 for v in verificados.values()), "contrastes verificados em cada tema: %s" % verificados)
            # escolha lembrada, e aplicada antes da pagina carregar (sem piscar cinza)
            pg.select_option("#tema", "branco")
            pg.reload()
            pg.wait_for_selector(".it")
            ok(pg.evaluate("document.documentElement.dataset.tema") == "branco" and pg.input_value("#tema") == "branco" and fundo() == "rgb(255, 255, 255)", "tema branco lembrado")
            pg.select_option("#tema", "preto")
            pg.reload()
            pg.wait_for_selector(".it")
            ok(fundo() == "rgb(0, 0, 0)" and pg.input_value("#tema") == "preto", "tema preto lembrado")
            pg.select_option("#tema", "")
            pg.reload()
            pg.wait_for_selector(".it")
            ok(fundo() == "rgb(16, 20, 24)" and pg.evaluate("document.documentElement.dataset.tema") is None, "voltar ao cinza")
            pg.evaluate("localStorage.setItem('midias.tema','neon')")
            pg.reload()
            pg.wait_for_selector(".it")
            ok(fundo() == "rgb(16, 20, 24)", "tema invalido guardado cai no cinza")
            sem_erros("temas")

            # ---- servidor fora do ar: a pagina avisa
            s.stop()
            pg.click("#tb1")
            pg.evaluate("carrega()")
            pg.wait_for_selector("#msg:not([hidden])", timeout=10000)
            ok("servidor" in pg.inner_text("#msg"), "aviso de servidor fora do ar: %s" % pg.inner_text("#msg"))
            erros_console.clear()
            ctx.close()

            # ---- desktop: largura 1280
            s = T.Srv(data).start()
            ctx = nav.new_context(viewport={"width": 1280, "height": 800}, locale="pt-BR", timezone_id="America/Bahia")
            pg = ctx.new_page()
            pg.clock.set_fixed_time("2026-12-07T10:00:00-03:00")
            pg.goto(URL)
            pg.wait_for_selector(".it")
            ok(pg.locator(".it").count() == 7, "desktop lista os 7")
            pg.click("#novo")
            ok(pg.is_visible("#dlg"), "desktop abre o formulario")
            cap("desktop-form")
            pg.click("#fcanc")
            # aproveita o espaco lateral do 16:9 (1280 e 1920)
            larg = pg.evaluate("document.body.getBoundingClientRect().width")
            ok(larg > 1100, "1280: a pagina usa a largura (body %s)" % larg)
            ctx.close()
            for (w, h, minw, mincols) in ((1920, 1080, 1700, 3), (1366, 768, 1200, 2)):
                ctx = nav.new_context(viewport={"width": w, "height": h}, locale="pt-BR", timezone_id="America/Bahia")
                pg = ctx.new_page()
                pg.clock.set_fixed_time("2026-12-07T10:00:00-03:00")
                pg.goto(URL)
                pg.wait_for_selector(".it")
                larg = pg.evaluate("document.body.getBoundingClientRect().width")
                ok(larg >= minw, "%d: corpo da pagina usa a largura (%s)" % (w, larg))
                ok(pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "%d: sem rolagem lateral" % w)
                cols = len(pg.evaluate("getComputedStyle(document.querySelector('#lista')).gridTemplateColumns").split())
                ok(cols >= mincols, "%d: lista em %d colunas (esperava >= %d)" % (w, cols, mincols))
                caixa = pg.locator("#lista .it").first.bounding_box()
                ok(caixa["width"] < w / 2, "%d: cada linha nao estica a tela toda (%s)" % (w, caixa["width"]))
                lin = pg.evaluate("(() => { const r = [...document.querySelectorAll('#s1 .row > *')].map(e => e.getBoundingClientRect().top); return new Set(r.map(Math.round)).size })()")
                ok(lin == (1 if w >= 1700 else 2), "%d: busca e filtros em %d linha(s) (%d)" % (w, 1 if w >= 1700 else 2, lin))
                ok(not pg.evaluate(JS_CORTADOS), "%d: rotulo de filtro cortado: %s" % (w, pg.evaluate(JS_CORTADOS)))
                cap("largo-lista-%d" % w)
                pg.click("#vg")
                espera(pg, "document.querySelectorAll('.gi').length === 7")
                ccols = len(pg.evaluate("getComputedStyle(document.querySelector('#lista')).gridTemplateColumns").split())
                ok(ccols >= (7 if w == 1920 else 5), "%d: galeria M em %d colunas" % (w, ccols))
                pg.click("[data-gt=g]")
                gcols = len(pg.evaluate("getComputedStyle(document.querySelector('#lista')).gridTemplateColumns").split())
                ok(gcols >= 3 and gcols < ccols, "%d: galeria G em %d colunas" % (w, gcols))
                cap("largo-galeria-%d" % w)
                ok(pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "%d: galeria sem rolagem lateral" % w)
                pg.click("#tb2")
                dois = len(pg.evaluate("getComputedStyle(document.querySelector('.rs')).gridTemplateColumns").split())
                ok(dois == 2, "%d: resumo em duas colunas (%d)" % (w, dois))
                xt = pg.locator("#t1").bounding_box()["x"]
                xc = pg.locator("#cal").bounding_box()["x"]
                ok(xc > xt + w / 3, "%d: calendario ao lado das tabelas (x %s x %s)" % (w, xt, xc))
                ok(pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "%d: resumo sem rolagem lateral" % w)
                cap("largo-resumo-%d" % w)
                ctx.close()
            nav.close()
    finally:
        s.stop()
    print("OK interface" if not falhas else "FALHAS: %d" % len(falhas))
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
