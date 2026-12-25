"""Testa a pagina de verdade num Chrome sem tela (Playwright), contra o servidor real.
Uso: python3 test_ui.py [pasta-para-capturas]   Saida 0 = tudo passou."""
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import test_app as T  # noqa: E402  (reaproveita o Srv e as imagens)

T.PORTA = 18781
URL = "http://127.0.0.1:%d/" % T.PORTA
CAPT = sys.argv[1] if len(sys.argv) > 1 else None
HOJE = "2026-12-07T10:00:00-03:00"
falhas = []


def ok(cond, msg):
    if not cond:
        falhas.append(msg)
        print("   FALHOU:", msg, flush=True)


# contraste real: pinta cada camada num ponto de canvas (aceita rgb, color-mix, oklch) e soma as transparencias ate um fundo opaco
JS_CONTRASTE = """sel => {
  const el = [...document.querySelectorAll(sel)].find(e => e.offsetWidth || e.getClientRects().length); if (!el) return null;
  const x = Object.assign(document.createElement('canvas'), {width: 1, height: 1}).getContext('2d', {willReadFrequently: true});
  const fundos = []; for (let n = el; n; n = n.parentElement) fundos.push(getComputedStyle(n).backgroundColor);
  fundos.push(getComputedStyle(document.body).backgroundColor);
  const pinta = c => { x.fillStyle = c; x.fillRect(0, 0, 1, 1); };
  for (const f of fundos.reverse()) pinta(f);
  const lum = () => { const f = v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }, [r, g, b] = x.getImageData(0, 0, 1, 1).data; return .2126 * f(r) + .7152 * f(g) + .0722 * f(b); };
  const a = lum(); pinta(getComputedStyle(el).color); const b = lum();
  return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
}"""
# texto cortado dentro de botoes, escolhas e rotulos que tem de caber
JS_CORTADOS = """() => [...document.querySelectorAll('.seg button,.pil,.bt,.txt,.tipo,.numeros small,.cab h2,#barra a,th')].filter(e => e.offsetWidth && e.scrollWidth > e.clientWidth + 1).map(e => e.textContent)"""
JS_ALVOS = """() => [...document.querySelectorAll('button,a,select,input:not(.so-leitor)')].filter(e => e.offsetWidth && !e.closest('[inert]') && !e.disabled && e.offsetHeight < 34 && !e.closest('label') && !e.matches('.usar')).map(e => (e.id || e.className || e.textContent) + ' ' + e.offsetHeight)"""


class Pg:
    """A pagina com os atalhos que os testes usam."""

    def __init__(self, nav, s, w=390, h=844, tema=None, **kw):
        self.s, self.erros = s, []
        self.ctx = nav.new_context(viewport={"width": w, "height": h}, locale="pt-BR", timezone_id="America/Bahia", **kw)
        self.p = self.ctx.new_page()
        self.p.clock.install(time=HOJE)
        self.p.on("console", lambda m: self.erros.append(m.text) if m.type == "error" else None)
        self.p.on("pageerror", lambda e: self.erros.append("pageerror: %s" % e))
        self.p.on("dialog", lambda d: (self.erros.append("janela do navegador: " + d.message), d.dismiss()))
        if tema:
            self.p.add_init_script("localStorage.setItem('midias.tema','%s')" % tema)
        self.vai()

    def vai(self, url=URL):
        self.p.goto(url)
        self.espera("CARREGOU")

    def recarrega(self):
        self.p.reload()
        self.espera("CARREGOU")

    def espera(self, expr, t=10):
        fim = time.time() + t
        while time.time() < fim:
            if self.p.evaluate(expr):
                return
            time.sleep(0.03)
        raise AssertionError("tempo esgotado esperando: " + expr)

    def parada(self):
        """Espera as folhas pararem (nada animando)."""
        self.espera("[fFicha,fForm,fFiltro,fOrdem,fPlat,fNome,fRegua,fLixo,fConfirma].every(f => !f.m.raf) && !(VOO && VOO.raf)")

    def aberta(self, i):
        return self.p.evaluate("i => 'aberta' in document.querySelector(i).dataset", i)

    def fecha(self, i):
        self.p.click(i + " [data-fecha]")
        self.espera("!('aberta' in document.querySelector('%s').dataset)" % i)
        self.parada()

    def tits(self):
        return self.p.eval_on_selector_all("#lista .t", "els => els.map(e => e.textContent)")

    def filtra(self, sel, v):
        self.p.evaluate("([s, v]) => { const e = document.querySelector(s); e.value = v; e.dispatchEvent(new Event('change')) }", [sel, v])

    def ordena(self, o, d="1"):
        self.p.click("#ordem")
        self.p.click("#fo [data-v=%s]" % o)
        self.p.click('#fd [data-v="%s"]' % d)
        self.fecha("#do")

    def tipo(self, t):
        self.p.click("#ftipo [data-tipo=%s]" % t)

    def nota(self, n):
        self.p.evaluate("n => { const e = document.querySelector('#fnota'); e.value = n; e.dispatchEvent(new Event('input')) }", n)

    def ficha(self, titulo):
        self.p.click("#lista [data-id]:has-text('%s')" % titulo)
        self.parada()

    def edita(self, titulo):
        self.ficha(titulo)
        self.p.click("#veditar")
        self.parada()

    def salva(self):
        self.p.click("#fsalvar")
        self.espera("!('aberta' in document.querySelector('#dlg').dataset)")
        self.parada()
        if self.aberta("#dv"):
            self.fecha("#dv")

    def apaga(self, titulo):
        self.ficha(titulo)
        self.p.click("#excluir")
        self.espera("![...document.querySelectorAll('#lista .t')].some(e => e.textContent.includes(%s))" % json.dumps(titulo))
        self.espera("document.querySelector('.aviso.on') && document.querySelector('.aviso').textContent.includes('lixeira')")
        self.parada()

    def tela(self, t):
        self.p.click("#barra [data-tela=%s]" % t if t != "midias" or self.p.viewport_size["width"] < 900 else "#lado [data-tipo=tudo]")

    def itens(self):
        return self.s.req("GET", "/api/midias")[1]["itens"]

    def sem_erros(self, nome):
        self.erros[:] = [e for e in self.erros if "accounts.google" not in e]
        ok(not self.erros, "%s: erros no console: %s" % (nome, self.erros))
        self.erros.clear()

    def cabe(self, nome):
        w = self.p.evaluate("[document.documentElement.scrollWidth, innerWidth]")
        ok(w[0] <= w[1], "%s: rolagem horizontal na pagina (%s)" % (nome, w))
        c = self.p.evaluate(JS_CORTADOS)
        ok(not c, "%s: texto cortado: %s" % (nome, c))
        a = self.p.evaluate(JS_ALVOS)
        ok(not a, "%s: alvo de toque baixo demais: %s" % (nome, a))

    def cap(self, nome):
        if CAPT:
            self.p.screenshot(path=os.path.join(CAPT, nome + ".png"))


def semente(s):
    mk = lambda **k: s.req("POST", "/api/midias", k)[1]
    s.req("POST", "/api/plataformas", {"nome": "PC"})
    mk(tipo="filme", titulo="Duna", status="terminado", inicio="2026-12-05", fim="2026-12-07", minutos=155, criador="Villeneuve")
    mk(tipo="jogo", titulo="Hades", status="andamento", inicio="2026-11-20", minutos=600, plataforma="PC")
    mk(tipo="livro", titulo="Neuromancer", status="terminado", inicio="2026-11-02", fim="2026-11-25", kavita=400, paginas=300, criador="Gibson")
    mk(tipo="album", titulo="Kind of Blue", status="terminado", inicio="2026-12-07", fim="2026-12-07", minutos=46, criador="Miles Davis")
    mk(tipo="podcast", titulo="Hardcore History", status="abandonado", inicio="2026-10-10", fim="2026-10-30", tamanho="XXG")
    mk(tipo="serie", titulo="Dark", status="fila", temporada=2, minutos=480)
    mk(tipo="audiolivro", titulo="Duna (áudio)", status="pausado", inicio="2026-12-01", minutos=1200)


def t_formulario(g, s, data, img, pasta):
    p = g.p
    ok("Nada por aqui ainda" in p.inner_text("#lista") and p.is_visible("#lista .bt"), "lista vazia convida a registrar")
    g.sem_erros("vazio")
    # novo filme
    p.click("#novo")
    g.parada()
    ok(g.aberta("#dlg") and p.get_attribute("#ftipo [data-tipo=filme]", "aria-checked") == "true" and p.inner_text("#fhd") == "Novo registro", "abre o formulario em filme")
    ok(p.is_disabled("#fsalvar"), "Salvar desligado sem titulo")
    ok(not p.is_visible("#ftemp") and p.is_visible("#fpla") and p.is_visible("#fano") and not p.is_visible("#fpag") and p.is_visible("#fh"), "campos de filme")
    ok(p.inner_text("#fcrl") == "Direção", "rotulo do criador em filme")
    p.fill("#ftit", "Dúna")
    ok(p.is_enabled("#fsalvar"), "Salvar liga com titulo")
    p.fill("#fcri", "Denis Villeneuve")
    p.fill("#fh", "2")
    p.fill("#fm", "35")
    tam = lambda: p.evaluate("TAM")
    ok(tam() == "XG" and p.get_attribute("#ftam [data-v=XG]", "aria-checked") == "true" and "Pela régua" in p.inner_text("#dica"), "tamanho automatico XG (2h35): %s" % tam())
    p.select_option("#fst", "andamento")
    ok(p.input_value("#fini") == "2026-12-07" and p.input_value("#ffim") == "", "andamento preenche o inicio com hoje")
    ok(p.eval_on_selector("#fst", "e => e.selectedOptions[0].textContent") == "Assistindo", "rotulo de status em filme")
    p.select_option("#fst", "terminado")
    ok(p.input_value("#ffim") == "2026-12-07", "terminado preenche o fim com hoje")
    # confere enquanto preenche
    p.fill("#ffim", "2026-12-01")
    ok("antes do início" in p.inner_text("#ferr") and p.is_disabled("#fsalvar"), "fim antes do inicio avisa na hora")
    p.fill("#ffim", "2026-12-07")
    ok(p.inner_text("#ferr") == "" and p.is_enabled("#fsalvar"), "aviso some ao acertar")
    for ruim in ("999", "20a1", "3000"):
        p.fill("#fano", ruim)
        ok("ano" in p.inner_text("#ferr") and p.is_disabled("#fsalvar"), "ano %s barrado na hora" % ruim)
    p.fill("#fano", "2021")
    p.fill("#fini", "2026-12-05")
    ok(p.inner_text("#fnotav") == "Sem nota" and p.input_value("#fnota") == "0", "nota comeca vazia")
    # nota: arrasta de verdade
    b = p.locator("#fnota").bounding_box()
    p.mouse.move(b["x"] + 14, b["y"] + b["height"] / 2)
    p.mouse.down()
    vistos = set()
    for i in range(1, 21):
        p.mouse.move(b["x"] + 14 + (b["width"] - 28) * i / 20 * .9, b["y"] + b["height"] / 2)
        vistos.add(p.inner_text("#fnotav"))
    p.mouse.up()
    ok(p.inner_text("#fnotav") == "9 de 10" and len(vistos) >= 8, "a nota acompanha o dedo: %s, %d valores" % (p.inner_text("#fnotav"), len(vistos)))
    ok(not p.is_checked("#frev") and "Já consumi antes" in p.inner_text("#dlg") and "Observações" in p.inner_text("#dlg"), "comeca como experiencia nova")
    p.set_input_files("#ffoto", os.path.join(pasta, "foto.jpg"))
    p.wait_for_selector("#fprev")
    ok(p.is_visible("#frem"), "botao de tirar foto aparece")
    g.cabe("formulario")
    g.cap("form-novo")
    g.salva()
    it = p.locator(".it").first
    tx = it.inner_text()
    ok(all(x in tx for x in ("Dúna", "XG", "Terminado", "5 a 7 dez", "2h35", "Denis Villeneuve", "2021", "9")), "linha do item: %r" % tx)
    ok(p.evaluate("[...document.querySelectorAll('.it .m')].every(m => [...m.childNodes].every(n => n.nodeType === 1))"), "a linha nao tem texto solto")
    g.espera("document.querySelector('.it img') && document.querySelector('.it img').naturalWidth > 0")
    l = g.itens()
    ok(len(l) == 1 and l[0]["foto"] and l[0]["tamanho"] == "XG" and l[0]["minutos"] == 155 and l[0]["nota"] == 9 and l[0]["revisto"] == 0 and l[0]["ano"] == 2021, "gravou no servidor: %s" % l)
    g.sem_erros("criar filme")
    # ficha e edicao
    g.ficha("Dúna")
    f = p.inner_text("#ficha")
    ok(g.aberta("#dv") and all(x in f for x in ("Dúna", "Filme · 2021 · Denis Villeneuve", "Terminado", "5 a 7 dez", "2h35", "XG", "Nova")) and p.locator("#passo").count() == 0, "ficha mostra tudo: %r" % f)
    g.espera("document.querySelector('#dv .folha').classList.contains('pintado')")
    g.cabe("ficha")
    p.click("#veditar")
    g.parada()
    ok(p.input_value("#ftit") == "Dúna" and p.input_value("#fh") == "2" and p.input_value("#fm") == "35" and p.input_value("#fst") == "terminado" and p.inner_text("#fhd") == "Editar" and p.input_value("#fnota") == "9" and p.is_visible("#fprev"), "formulario preenchido para editar")
    p.click("#ftam [data-v=P]")
    ok("A régua diz XG" in p.inner_text("#dica"), "dica quando o tamanho difere: %s" % p.inner_text("#dica"))
    p.fill("#fm", "40")
    ok(tam() == "P", "tamanho escolhido a mao nao muda sozinho")
    p.click("#dica .usar")
    ok(tam() == "XG" and "Pela régua" in p.inner_text("#dica"), "Usar XG volta para a regua")
    p.click("#ftam [data-v=G]")
    p.click("#ftam [data-v=G]")
    ok(tam() == "XG", "tocar de novo no escolhido volta para a regua: %s" % tam())
    p.click("#fsalvar")
    g.espera("!('aberta' in document.querySelector('#dlg').dataset)")
    g.parada()
    ok(g.aberta("#dv") and "2h40" in p.inner_text("#ficha"), "salvar volta para a ficha ja atualizada")
    g.fecha("#dv")
    n = g.itens()[0]
    ok(n["minutos"] == 160 and n["nota"] == 9 and n["revisto"] == 0 and n["foto"] == l[0]["foto"], "editar mantem o que nao mudou: %s" % n)
    g.edita("Dúna")
    p.click("#frem")
    ok(p.locator("#fprev").count() == 0, "tirar foto esconde a previa")
    g.salva()
    ok(g.itens()[0]["foto"] is None and os.listdir(os.path.join(data, "fotos")) == [], "foto removida no servidor")
    g.sem_erros("editar")
    # sair sem salvar: pergunta so se mexeu
    g.edita("Dúna")
    p.click("#fcanc")
    g.parada()
    ok(not g.aberta("#dlg") and not g.aberta("#dc"), "cancelar sem mexer fecha direto")
    p.click("#veditar")
    p.fill("#ftit", "Outro nome")
    p.click("#fcanc")
    g.parada()
    ok(g.aberta("#dc") and g.aberta("#dlg") and "Descartar" in p.inner_text("#dc"), "cancelar com mudanca pergunta antes")
    p.click("#dcn")
    g.parada()
    ok(g.aberta("#dlg") and p.input_value("#ftit") == "Outro nome", "continuar editando mantem o que foi digitado")
    p.keyboard.press("Escape")
    g.parada()
    ok(g.aberta("#dc"), "Esc tambem pergunta")
    p.click("#dcs")
    g.parada()
    ok(not g.aberta("#dlg") and g.itens()[0]["titulo"] == "Dúna", "descartar nao grava")
    g.fecha("#dv")
    # erro do servidor aparece no formulario e nao fecha
    g.edita("Dúna")
    p.route("**/api/midias/*", lambda r: r.fulfill(status=400, content_type="application/json", body='{"erro": "Recusei de proposito."}') if r.request.method == "PUT" else r.continue_())
    p.fill("#ftit", "Dúna 2")
    p.click("#fsalvar")
    g.espera("document.querySelector('#ferr').textContent.length > 0")
    ok("Recusei de proposito" in p.inner_text("#ferr") and g.aberta("#dlg") and p.is_enabled("#fsalvar"), "erro do servidor na tela, sem fechar")
    p.unroute("**/api/midias/*")
    g.erros.clear()
    p.click("#fcanc")
    p.click("#dcs")
    g.parada()
    g.fecha("#dv")
    # foto grande e reduzida antes de enviar
    g.edita("Dúna")
    p.set_input_files("#ffoto", os.path.join(pasta, "grande.png"))
    p.wait_for_selector("#fprev")
    g.salva()
    f = g.itens()[0]["foto"]
    b = s.req("GET", "/foto/" + f, bruto=True)[1]
    dim = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", "-"], input=b, capture_output=True).stdout.decode().strip()
    ok(f.endswith(".jpg") and len(b) < 400000 and dim == "480x720", "foto grande reduzida: %s %d bytes %s" % (f, len(b), dim))
    g.edita("Dúna")
    p.set_input_files("#ffoto", os.path.join(pasta, "nao-e-imagem.txt"))
    g.espera("document.querySelector('#ferr').textContent.length > 0")
    ok("imagem" in p.inner_text("#ferr"), "recusa arquivo que nao e imagem")
    p.click("#fcanc")
    g.parada()
    g.fecha("#dv")
    g.sem_erros("fotos")
    # campos por tipo
    p.click("#novo")
    p.fill("#ftit", "X")
    anda = lambda: p.eval_on_selector("#fst option[value=andamento]", "e => e.textContent")
    for t, cri, st, vis, inv in (("serie", "Criação", "Assistindo", ["#ftemp", "#fh"], ["#fpag"]), ("jogo", "Estúdio", "Jogando", ["#fh"], ["#ftemp"]), ("album", "Artista", "Ouvindo", ["#fh"], ["#fpag"]),
                                 ("livro", "Autor(a)", "Lendo", ["#fpag", "#fkh"], ["#fh"]), ("audiolivro", "Autor(a)", "Ouvindo", ["#fh"], ["#fkh"]), ("podcast", "Apresentação", "Ouvindo", ["#fh"], ["#ftemp"])):
        g.tipo(t)
        ok(p.inner_text("#fcrl") == cri and anda() == st and all(p.is_visible(x) for x in vis + ["#fpla", "#fano"]) and not any(p.is_visible(x) for x in inv), "campos de %s" % t)
    g.tipo("livro")
    p.fill("#fpag", "900")
    ok(tam() == "XG", "livro por paginas 900 = XG")
    p.fill("#fkh", "1")
    ok(tam() == "XP", "Kavita 1h manda sobre as paginas")
    g.tipo("podcast")
    ok("Podcast não tem régua" in p.inner_text("#dica"), "podcast sem regua")
    p.fill("#fh", "3")
    ok(tam() == "", "podcast nao sugere tamanho")
    p.click("#ftam [data-v=G]")
    p.click("#ftam [data-v=G]")
    ok(tam() == "", "sem regua, tocar de novo tira o tamanho")
    p.click("#ftam [data-v=G]")
    p.fill("#ftit", "Podcast X")
    g.salva()
    x = [i for i in g.itens() if i["tipo"] == "podcast"][0]
    ok(x["tamanho"] == "G" and x["minutos"] == 180, "podcast salvo com tamanho manual")
    g.edita("Podcast X")
    ok(tam() == "G", "tamanho manual volta ao editar")
    p.click("#fcanc")
    g.parada()
    g.fecha("#dv")
    # texto com HTML continua texto
    xss = "<img src=x onerror=window.__xss=1><b>negrito</b>"
    p.click("#novo")
    p.fill("#ftit", xss)
    p.fill("#fcri", "<script>window.__xss=2</script>")
    p.fill("#fnot", "<svg onload=window.__xss=3>")
    g.salva()
    ok(xss in g.tits(), "titulo aparece como texto")
    g.ficha("negrito")
    ok(p.inner_text("#ficha h2") == xss and "<svg onload" in p.inner_text(".obs") and p.evaluate("window.__xss") is None, "HTML nao executa na ficha")
    g.fecha("#dv")
    g.apaga("negrito")
    ok(xss in p.inner_text(".aviso") and p.evaluate("window.__xss") is None, "HTML nao executa no aviso")
    for t in ("Podcast X", "Dúna"):
        g.apaga(t)
    s.req("DELETE", "/api/lixeira")
    g.sem_erros("formulario")
    # regua da pagina conferida contra a tabela do Igor
    for tipo, casos in T.ORACULO.items():
        for v, esp in casos:
            ok(p.evaluate("calc(%s,%d,0,0)" % (json.dumps(tipo), v)) == esp, "calc de %s %d min" % (tipo, v))
    for v, esp in T.KAVITA:
        ok(p.evaluate("calc('livro',0,0,%d)" % v) == esp, "kavita %d" % v)
    for v, esp in T.PAGINAS:
        ok(p.evaluate("calc('livro',0,%d,0)" % v) == esp, "paginas %d" % v)
    ok(p.evaluate("calc('livro',0,900,60)") == "XP" and p.evaluate("calc('podcast',500,0,0)") is None, "casos especiais da regua")
    ok([p.evaluate("periodo(%s,%s)" % (json.dumps(a), json.dumps(b))) for a, b in (("2026-12-05", "2026-12-07"), ("2026-11-25", "2026-12-07"), ("2025-12-28", "2026-01-03"), ("2025-03-01", "2025-03-09"), ("2026-12-07", "2026-12-07"), ("2026-11-20", None), (None, "2025-02-01"), (None, None))]
       == ["5 a 7 dez", "25 nov a 7 dez", "28 dez 2025 a 3 jan 2026", "1 a 9 mar 2025", "7 dez", "desde 20 nov", "até 1 fev 2025", ""], "datas escritas curtas")


def t_lista(g, s):
    p = g.p
    semente(s)
    g.recarrega()
    ok(len(g.tits()) == 7 and p.inner_text("#cont") == "7 itens", "7 itens na lista: %s" % p.inner_text("#cont"))
    ok(g.tits() == ["Kind of Blue", "Duna", "Duna (áudio)", "Neuromancer", "Hades", "Hardcore History", "Dark · T2"], "ordem 'ultima atividade': %s" % g.tits())
    p.click("#chips [data-tipo=jogo]")
    tx = p.inner_text("#lista")
    ok(g.tits() == ["Hades"] and "PC" in tx and "Jogando" in tx and p.inner_text("#cont") == "1 de 7 itens", "filtro por tipo: %r" % tx)
    p.click("#chips [data-tipo=tudo]")
    for q, ex in (("DÚNA", 2), ("gibson", 1), ("pc", 1), ("zzzz", 0)):
        p.fill("#q", q)
        ok(len(g.tits()) == ex, "busca %s: %s" % (q, g.tits()))
    ok("Nada com esse filtro" in p.inner_text("#lista"), "busca sem resultado")
    p.click("#lista .bt")
    ok(len(g.tits()) == 7 and p.input_value("#q") == "", "Limpar tudo limpa a busca")
    livro = p.locator(".it", has_text="Neuromancer").inner_text()
    ok("6h40 no Kavita" in livro and "300 págs" in livro, "linha do livro: %r" % livro)
    # filtros na folha
    p.click("#filtrar")
    g.parada()
    ok(g.aberta("#df") and p.is_disabled("#limpar"), "folha de filtros abre")
    p.select_option("#fs", "fila")
    ok(g.tits() == ["Dark · T2"] and "1 item combina" in p.inner_text("#dfn") and p.inner_text("#nfil") == "1", "filtro por status, com a conta na folha")
    p.select_option("#fp", "n:PC")
    ok(g.tits() == [] and "Nenhum item" in p.inner_text("#dfn") and p.inner_text("#nfil") == "2", "dois filtros juntos")
    g.cabe("filtros")
    g.cap("filtros")
    p.click("#limpar")
    ok(len(g.tits()) == 7 and not p.is_visible("#nfil"), "Limpar tira os filtros")
    p.select_option("#fs", "fila")
    g.fecha("#df")
    ok(p.locator("#ativos .pil").all_inner_texts() == ["Na fila"], "filtro ligado aparece como etiqueta")
    p.click("#ativos .pil")
    ok(len(g.tits()) == 7 and p.input_value("#fs") == "" and p.locator("#ativos .pil").count() == 0, "tocar na etiqueta tira o filtro")
    ops = lambda i: p.eval_on_selector_all(i + " option", "els => els.map(e => [e.value, e.textContent])")
    ok(ops("#fp") == [["", "Toda plataforma"], ["sem", "Sem plataforma"], ["n:PC", "PC (1)"]], "opcoes de plataforma: %s" % ops("#fp"))
    ok(ops("#fr") == [["", "Nova ou repetida"], ["n", "Experiência nova"], ["r", "Já consumi antes"]], "opcoes de experiencia")
    # ordem, nos dois sentidos; sem valor sempre no fim
    esperado = {
        ("ini", "1"): ["Kind of Blue", "Duna", "Duna (áudio)", "Hades", "Neuromancer", "Hardcore History", "Dark · T2"],
        ("ini", "-1"): ["Hardcore History", "Neuromancer", "Hades", "Duna (áudio)", "Duna", "Kind of Blue", "Dark · T2"],
        ("fim", "1"): ["Duna", "Kind of Blue", "Neuromancer", "Hardcore History", "Dark · T2", "Duna (áudio)", "Hades"],
        ("fim", "-1"): ["Hardcore History", "Neuromancer", "Duna", "Kind of Blue", "Dark · T2", "Duna (áudio)", "Hades"],
        ("tit", "1"): ["Dark · T2", "Duna", "Duna (áudio)", "Hades", "Hardcore History", "Kind of Blue", "Neuromancer"],
        ("tit", "-1"): ["Neuromancer", "Kind of Blue", "Hardcore History", "Hades", "Duna (áudio)", "Duna", "Dark · T2"],
    }
    for (o, d), ex in esperado.items():
        g.ordena(o, d)
        ok(g.tits() == ex, "ordem %s %s: %s" % (o, d, g.tits()))
    g.ordena("tam")
    ok(g.tits()[0] == "Hardcore History", "tamanho: o maior primeiro")
    g.recarrega()
    ok(g.tits()[0] == "Hardcore History" and p.inner_text("#ordem-nome") == "Tamanho", "a ordem fica lembrada")
    p.click("#ordem")
    g.parada()
    g.cabe("ordem")
    g.cap("ordem")
    ok(p.locator("#fd button").all_inner_texts() == ["Maior", "Menor"], "o sentido fala a lingua da ordem")
    g.fecha("#do")
    g.ordena("rec")
    # nota, ano, experiencia
    mk = lambda **k: s.req("POST", "/api/midias", k)[1]
    mk(tipo="filme", titulo="Fn nove", status="terminado", inicio="2026-12-02", fim="2026-12-03", ano=2020, nota=9, minutos=100)
    mk(tipo="jogo", titulo="Fn oito", status="terminado", inicio="2026-12-01", fim="2026-12-04", ano=2020, nota=8, revisto=1, minutos=300)
    mk(tipo="filme", titulo="Fn cinco", status="terminado", inicio="2026-12-03", fim="2026-12-04", ano=2019, nota=5, minutos=90)
    mk(tipo="album", titulo="Fn dez", status="andamento", inicio="2026-12-05", ano=2021, nota=10, minutos=40)
    g.recarrega()
    sem = ["Dark · T2", "Duna", "Duna (áudio)", "Hades", "Hardcore History", "Kind of Blue", "Neuromancer"]
    for v, ex in (("com", ["Fn cinco", "Fn dez", "Fn nove", "Fn oito"]), ("sem", sem), ("10", ["Fn dez"]), ("9", ["Fn dez", "Fn nove"]), ("8", ["Fn dez", "Fn nove", "Fn oito"]),
                  ("7", ["Fn dez", "Fn nove", "Fn oito"]), ("6", ["Fn dez", "Fn nove", "Fn oito"]), ("5-", ["Fn cinco"])):
        g.filtra("#fn", v)
        ok(sorted(g.tits()) == ex, "filtro de nota %s: %s" % (v, g.tits()))
    ok(p.locator("#ativos .pil").all_inner_texts() == ["Nota 5 ou menos"], "etiqueta da nota diz que e nota")
    g.filtra("#fn", "")
    ok(ops("#fa") == [["", "Qualquer ano"], ["2021", "2021 (1)"], ["2020", "2020 (2)"], ["2019", "2019 (1)"], ["sem", "Sem ano"]], "opcoes de ano: %s" % ops("#fa"))
    for v, ex in (("2020", ["Fn nove", "Fn oito"]), ("2019", ["Fn cinco"]), ("sem", sem)):
        g.filtra("#fa", v)
        ok(sorted(g.tits()) == ex, "filtro de ano %s" % v)
    g.filtra("#fa", "2020")
    g.filtra("#fr", "r")
    ok(g.tits() == ["Fn oito"], "ano + ja consumi antes")
    g.filtra("#fr", "n")
    ok(g.tits() == ["Fn nove"], "ano + experiencia nova")
    g.filtra("#fa", "")
    g.filtra("#fr", "r")
    p.click("#novo")
    ok(p.is_checked("#frev"), "novo registro herda o filtro ja consumi antes")
    p.click("#fcanc")
    g.parada()
    g.filtra("#fr", "")
    g.ordena("nota")
    ok(g.tits()[:4] == ["Fn dez", "Fn nove", "Fn oito", "Fn cinco"], "nota maior primeiro")
    g.ordena("nota", "-1")
    ok(g.tits()[:4] == ["Fn cinco", "Fn oito", "Fn nove", "Fn dez"], "nota menor primeiro, sem nota no fim")
    g.ordena("ano")
    ok(g.tits()[0] == "Fn dez", "ano mais novo primeiro")
    g.ordena("rec")
    ok(p.locator(".it .rep").count() == 1, "so quem foi repetido leva a marca")
    # apagar o ultimo item do ano solta o filtro
    g.filtra("#fa", "2019")
    g.apaga("Fn cinco")
    ok(p.input_value("#fa") == "" and len(g.tits()) == 10, "apagar o ultimo item do ano solta o filtro")
    # filtro esconde o que acabou de ser salvo: avisa
    g.filtra("#fs", "fila")
    p.click("#novo")
    p.fill("#ftit", "Escondido")
    p.select_option("#fst", "terminado")
    g.salva()
    g.espera("document.querySelector('.aviso') && document.querySelector('.aviso').textContent.includes('escondem')")
    p.click(".aviso button")
    ok("Escondido" in g.tits() and p.input_value("#fs") == "", "Mostrar tira os filtros")
    g.apaga("Escondido")
    g.cabe("lista")
    g.cap("lista")
    g.sem_erros("lista")


def t_galeria(g):
    p = g.p
    n = len(g.tits())
    ok(p.locator(".it").count() == n and not p.is_visible("#gtam"), "comeca na lista, sem os tamanhos")
    p.click("#vista [data-v=g]")
    g.parada()
    ok(p.locator(".gi").count() >= n and p.locator(".it").count() == 0 and p.is_visible("#gtam") and p.get_attribute("#gtam [data-v=m]", "aria-checked") == "true", "galeria no tamanho medio")
    cols = lambda: len(p.evaluate("getComputedStyle(document.querySelector('#lista')).gridTemplateColumns").split())
    tam = {}
    for t in "pmg":
        p.click("#gtam [data-v=%s]" % t)
        g.parada()
        tam[t] = cols()
        g.cabe("galeria " + t)
        g.cap("galeria-" + t)
    ok((tam["p"], tam["m"], tam["g"]) == (3, 2, 1), "colunas por tamanho no celular: %s" % tam)
    c = p.locator(".gi:has-text('Fn nove')").first
    a, b = c.locator(".capa").bounding_box(), c.locator(".t").bounding_box()
    ok(b["y"] >= a["y"] + a["height"] - 1 and a["height"] > a["width"] * 1.4, "capa em pe com as informacoes embaixo")
    q = p.locator(".gi:has-text('Kind of Blue') .capa").bounding_box()
    ok(abs(q["height"] - q["width"]) < 2, "capa de album e quadrada")
    p.click("#chips [data-tipo=album]")
    ok("so-quadradas" in p.get_attribute("#lista", "class"), "so com albuns, nao sobra espaco em cima")
    p.click("#chips [data-tipo=tudo]")
    p.fill("#q", "hades")
    ok(g.tits() == ["Hades"], "busca na galeria")
    p.fill("#q", "")
    g.recarrega()
    ok(p.get_attribute("#lista", "class").split()[:2] == ["gal", "gg"], "galeria grande lembrada")
    p.evaluate("localStorage.setItem('midias.vista','x');localStorage.setItem('midias.gtam','z');localStorage.setItem('midias.ordem','q')")
    g.recarrega()
    ok(p.locator(".it").count() == n and p.evaluate("GT") == "m" and p.evaluate("F.o") == "rec", "valor estranho guardado volta ao padrao")
    # os itens saem de onde estavam: sem pulo ao mudar no meio do movimento
    p.click("#vista [data-v=g]")
    g.parada()
    salto = p.evaluate("""async () => {
      const e = () => document.querySelector('.gi:nth-child(3)').getBoundingClientRect(), quadro = () => new Promise(r => requestAnimationFrame(r));
      const de = e(); document.querySelector('#gtam [data-v=p]').click(); const logo = e(); for (let i = 0; i < 6; i++) await quadro();
      const meio = e(); document.querySelector('#gtam [data-v=g]').click(); const troca = e();
      return [Math.hypot(logo.x - de.x, logo.y - de.y), Math.hypot(troca.x - meio.x, troca.y - meio.y), Math.hypot(meio.x - de.x, meio.y - de.y)] }""")
    ok(salto[0] < 3 and salto[1] < 3 and salto[2] > 3, "capas partem de onde estao, mesmo interrompidas: %s" % salto)
    g.parada()
    p.click("#vista [data-v=l]")
    g.parada()
    g.sem_erros("galeria")


def t_ficha_lixeira(g, s):
    p = g.p
    antes = [i for i in g.itens() if i["titulo"] == "Dark"][0]
    g.ficha("Dark")
    ok(p.inner_text("#passo") == "Comecei hoje", "na fila, o passo e comecar")
    p.click("#passo")
    ok("Assistindo" in p.inner_text("#ficha"), "muda na hora, sem esperar o servidor")
    g.espera("document.querySelector('.aviso.on')")
    d = [i for i in g.itens() if i["titulo"] == "Dark"][0]
    ok(d["status"] == "andamento" and d["inicio"] == "2026-12-07" and p.inner_text("#passo") == "Terminei hoje", "gravou o comeco")
    time.sleep(.75)
    p.click("#passo")
    g.espera("document.querySelector('.aviso.on') && document.querySelector('.aviso').textContent.includes('Terminei')")
    d = [i for i in g.itens() if i["titulo"] == "Dark"][0]
    ok(d["status"] == "terminado" and d["fim"] == "2026-12-07", "gravou o fim")
    p.click(".aviso button")
    g.espera("ITENS.find(i => i.titulo === 'Dark').status === 'andamento'")
    d = [i for i in g.itens() if i["titulo"] == "Dark"][0]
    ok(d["fim"] is None and d["inicio"] == "2026-12-07", "Desfazer volta o passo (o aviso aparece por cima da folha)")
    s.req("PUT", "/api/midias/%d" % d["id"], {k: v for k, v in antes.items() if k not in ("id", "foto", "criado", "atualizado", "sugerido")})
    g.fecha("#dv")
    # servidor recusou: volta como estava
    p.route("**/api/midias/*", lambda r: r.fulfill(status=500, content_type="application/json", body='{"erro": "nao deu"}') if r.request.method in ("PUT", "DELETE") else r.continue_())
    p.evaluate("carrega()")
    g.ficha("Hades")
    p.click("#passo")
    g.espera("document.querySelector('.aviso.on') && document.querySelector('.aviso').textContent.includes('Não consegui')")
    ok("Jogando" in p.inner_text("#ficha"), "se o servidor recusa, a tela volta como estava")
    p.click("#excluir")
    g.espera("document.querySelector('.aviso') && document.querySelector('.aviso').textContent.includes('apagar')")
    ok("Hades" in g.tits(), "se nao apagou, continua na lista")
    p.unroute("**/api/midias/*")
    g.erros.clear()
    # apagar, desfazer, lixeira
    n = len(g.tits())
    g.apaga("Hades")
    ok(len(g.itens()) == n - 1, "foi para a lixeira")
    p.click(".aviso button")
    g.espera("ITENS.length === %d" % n)
    ok("Hades" in g.tits(), "Desfazer traz de volta")
    g.apaga("Hades")
    g.apaga("Duna (áudio)")
    g.tela("ajustes")
    g.espera("document.querySelector('#nlixo').textContent === '%d'" % len(s.req("GET", "/api/lixeira")[1]["itens"]))
    p.click("#lixeira")
    g.espera("fLixo.aberta")
    g.parada()
    tx = p.inner_text("#dxl")
    ok("Hades" in tx and "Duna (áudio)" in tx and "sai em" in tx and "30 dias" in p.inner_text("#dxd"), "lixeira mostra o que foi apagado: %r" % tx)
    g.cabe("lixeira")
    g.cap("lixeira")
    for t in ("Hades", "Duna (áudio)"):
        p.click("#dxl .lx:has-text('%s') .volta" % t)
        g.espera("![...document.querySelectorAll('#dxl .lx')].some(e => e.textContent.includes(%s))" % json.dumps(t))
    ok(len(g.itens()) == n, "restaurados pela lixeira")
    p.click("#esvaziar")
    g.parada()
    ok("não tem volta" in p.inner_text("#dct"), "esvaziar pergunta antes")
    p.click("#dcn")
    g.parada()
    ok(len(s.req("GET", "/api/lixeira")[1]["itens"]) > 0, "cancelar nao esvazia")
    p.click("#esvaziar")
    g.parada()
    p.click("#dcs")
    g.espera("document.querySelector('#dxd').textContent.includes('vazia')")
    ok(s.req("GET", "/api/lixeira")[1]["itens"] == [] and p.is_disabled("#esvaziar"), "esvaziou")
    g.fecha("#dx")
    g.sem_erros("lixeira")


def t_folhas(g):
    """O jeito de mexer do APPLE.md: segue o dedo, resiste, solta com impulso, da para agarrar no meio, nunca trava a pagina."""
    p = g.p
    g.tela("midias")
    y = lambda: p.evaluate("document.querySelector('#dv .folha').getBoundingClientRect().top")
    topo = lambda: p.locator("#dv .pega").bounding_box()

    def pega():
        b = topo()
        p.mouse.move(195, b["y"] + 8)
        p.mouse.down()
        return b["y"] + 8
    g.ficha("Fn nove")
    y0 = y()
    m = pega()
    for d in (30, 60, 90):
        p.mouse.move(195, m + d)
        ok(abs(y() - y0 - d) < 1.5, "a folha segue o dedo 1 para 1 (%d: %.1f)" % (d, y() - y0))
    p.mouse.move(195, m - 60)
    sobe = y0 - y()
    ok(0 < sobe < 45, "para cima resiste (%.1f px para 60 do dedo)" % sobe)
    p.mouse.move(195, m + 40)
    time.sleep(.15)
    p.mouse.up()
    g.parada()
    ok(g.aberta("#dv") and abs(y() - y0) < 1, "soltar perto do lugar volta")
    # impulso curto e rapido para baixo fecha, mesmo andando pouco
    m = pega()
    for i in range(1, 7):
        p.mouse.move(195, m + i * 16)
        time.sleep(.012)
    p.mouse.up()
    ok(not g.aberta("#dv"), "impulso para baixo fecha")
    ok(p.evaluate("!document.querySelector('dialog:modal')"), "a pagina responde ja enquanto a folha desce")
    g.parada()
    ok(p.evaluate("!document.querySelector('#dv').hasAttribute('open')"), "folha some no fim")
    # fechar e abrir no meio do caminho: sem pulo
    salto = p.evaluate("""async () => {
      const f = document.querySelector('#dv .folha'), topo = () => f.getBoundingClientRect().top, quadro = () => new Promise(r => requestAnimationFrame(r));
      abreFicha(ITENS[0].id); const v = []; for (let i = 0; i < 7; i++) { await quadro(); v.push(topo()) }
      fFicha.fechar(); v.push(topo()); for (let i = 0; i < 5; i++) { await quadro(); v.push(topo()) }
      fFicha.abrir(); v.push(topo()); for (let i = 0; i < 90; i++) { await quadro(); v.push(topo()) }
      return [Math.max(...v.slice(1).map((x, i) => Math.abs(x - v[i]))), f.offsetHeight, 'aberta' in document.querySelector('#dv').dataset, document.querySelector('#dv').matches(':modal')] }""")
    ok(salto[0] < salto[1] * .3 and salto[2] and salto[3], "abrir, fechar e abrir no meio e continuo: %s" % salto)
    g.parada()
    # agarrar enquanto desce
    p.evaluate("fFicha.fechar()")
    for _ in range(40):
        b = topo()
        if b and b["y"] > y0 + 40:
            break
    p.mouse.move(195, b["y"] + 14)
    p.mouse.down()
    pegou = p.evaluate("!fFicha.m.raf")
    if pegou and y() < 800:
        a = y()
        time.sleep(.1)
        ok(abs(y() - a) < .5, "agarrada no meio, a folha para na mao")
        p.mouse.move(195, 200)
        time.sleep(.12)
        p.mouse.up()
        g.parada()
        ok(g.aberta("#dv") and p.evaluate("document.querySelector('#dv').matches(':modal')"), "levar de volta reabre")
    else:
        p.mouse.up()
    if g.aberta("#dv"):
        p.keyboard.press("Escape")
        g.parada()
    ok(not g.aberta("#dv"), "Esc fecha")
    g.ficha("Fn nove")
    p.mouse.click(195, 20)
    g.parada()
    ok(not g.aberta("#dv"), "tocar fora fecha")
    # resposta no toque, antes de soltar
    b = p.locator("#novo").bounding_box()
    p.mouse.move(b["x"] + 20, b["y"] + 20)
    p.mouse.down()
    time.sleep(.16)
    ok(p.evaluate("new DOMMatrix(getComputedStyle(document.querySelector('#novo')).transform).a") < .97, "o botao responde ao apertar, nao ao soltar")
    p.mouse.move(10, 300)
    p.mouse.up()
    ok(not g.aberta("#dlg"), "arrastar para fora cancela o toque")
    g.sem_erros("folhas")


def t_plataformas(g, s):
    p = g.p
    g.tela("ajustes")
    p.click("#plat")
    g.parada()
    ok("PC" in p.inner_text("#dpl") and "1 registro" in p.inner_text("#dpl") and p.locator("#dpl .del").count() == 0 and p.is_disabled("#dpa"), "plataformas: em uso nao mostra apagar")
    p.fill("#dpn", "Netflix")
    p.click("#dpa")
    g.espera("document.querySelector('#dpl').textContent.includes('Netflix')")
    ok(p.input_value("#dpn") == "" and p.is_disabled("#dpa"), "campo limpo depois de cadastrar")
    p.fill("#dpn", "netflix")
    p.keyboard.press("Enter")
    g.espera("document.querySelector('#dpe').textContent.length > 0")
    ok("existe" in p.inner_text("#dpe"), "duplicada avisa")
    g.erros.clear()
    p.click("#dpl .pr:has-text('Netflix') .ren")
    g.parada()
    ok(p.input_value("#dnn") == "Netflix", "renomear abre com o nome atual")
    p.fill("#dnn", "pc")
    p.click("#dnf button:not([data-fecha])")
    g.espera("document.querySelector('#dne').textContent.length > 0")
    g.erros.clear()
    p.fill("#dnn", "Netflix BR")
    p.keyboard.press("Enter")
    g.espera("document.querySelector('#dpl').textContent.includes('Netflix BR')")
    g.parada()
    g.cabe("plataformas")
    g.cap("plataformas")
    p.click("#dpl .pr:has-text('Netflix BR') .del")
    g.espera("!document.querySelector('#dpl').textContent.includes('Netflix')")
    p.click(".aviso button")
    g.espera("document.querySelector('#dpl').textContent.includes('Netflix BR')")
    ok(True, "apagar plataforma tem desfazer")
    g.fecha("#dp")
    # nova plataforma de dentro do formulario
    g.tela("midias")
    g.filtra("#fp", "n:Netflix BR")
    p.click("#novo")
    ok(p.input_value("#fpla") == "Netflix BR", "novo registro herda a plataforma do filtro")
    p.fill("#ftit", "Matrix")
    p.fill("#fano", "1999")
    p.select_option("#fpla", "+")
    g.parada()
    ok(g.aberta("#dp") and g.aberta("#dlg"), "cadastro abre por cima do formulario")
    p.fill("#dpn", "Steam")
    p.keyboard.press("Enter")
    g.espera("document.querySelector('#dpl').textContent.includes('Steam')")
    ok(p.input_value("#fpla") == "Steam", "plataforma nova ja escolhida")
    g.fecha("#dp")
    ok(p.input_value("#ftit") == "Matrix", "o formulario continua com o que foi digitado")
    p.click("#fsalvar")
    g.espera("!('aberta' in document.querySelector('#dlg').dataset)")
    g.parada()
    g.espera("ITENS.some(i => i.titulo === 'Matrix')")
    g.filtra("#fp", "")
    p.fill("#q", "1999")
    tx = p.text_content("#lista")   # inner_text vem vazio enquanto o Chrome nao desenhou a linha (content-visibility)
    ok(g.tits() == ["Matrix"] and "Steam" in tx and "1999" in tx, "ano e plataforma na lista: %r" % tx)
    p.fill("#q", "")
    g.apaga("Matrix")
    s.req("DELETE", "/api/lixeira")
    # regua
    g.tela("ajustes")
    p.click("#regua")
    g.parada()
    r = p.inner_text("#drt")
    ok(all(x in r for x in ("até 1h", "1h a 1h30", "mais de 3h", "até 80", "80 a 180", "mais de 900", "1h10 a 2h30")) and p.locator("#drt .rgc").count() == 7 and p.locator("#drt dt").count() == 42, "regua completa: %r" % r[:200])
    g.cabe("regua")
    g.cap("regua")
    g.fecha("#dr")
    g.sem_erros("plataformas")


def t_resumo(g):
    p = g.p
    g.tela("resumo")
    ns = lambda: tuple(p.inner_text(i) for i in ("#n1", "#n2", "#n3"))
    ok(p.is_visible("#s-resumo") and not p.is_visible("#s-midias") and p.inner_text("#per-nome") == "Dezembro de 2026" and ns() == ("4", "0", "2"), "resumo de dezembro: %s %s" % (p.inner_text("#per-nome"), ns()))
    ok(p.locator("#estante .gi").count() == 4, "capas do que terminou no mes")
    linhas = lambda t: {r[0]: r[1:] for r in p.eval_on_selector_all(t + " tr", "rs => rs.map(r => [...r.children].map(c => c.textContent))")}
    p.click("#periodo [data-v=ano]")
    t1 = linhas("#t1")
    ok(p.inner_text("#per-nome") == "2026" and ns()[:2] == ("5", "1") and t1["Filmes"] == ["2", "–", "4h15"] and t1["Livros"] == ["1", "–", "6h40"] and t1["Podcasts"] == ["–", "1", "–"] and t1["Total"] == ["5", "1", "16h41"] and "Séries" not in t1, "tabela por tipo: %s" % t1)
    p.click("#periodo [data-v=ant]")
    ok(p.inner_text("#per-nome") == "Novembro de 2026" and ns()[:2] == ("1", "0"), "mes passado")
    p.click("#periodo [data-v=tudo]")
    t2, t3 = linhas("#t2"), linhas("#t3")
    ok(t2["Álbuns"] == ["–", "–", "1", "–", "–", "–", "–"], "album M: %s" % t2)
    ok(t3["Filmes"] == ["2", "–", "9,0"] and t3["Jogos"] == ["–", "1", "8,0"] and t3["Total"] == ["4", "1", "8,5"], "experiencia e nota: %s" % t3)
    ok(not p.is_visible("#datas"), "datas escondidas")
    p.click("#periodo [data-v=datas]")
    p.fill("#de", "2026-12-07")
    p.fill("#ate", "2026-12-07")
    p.dispatch_event("#ate", "change")
    ok(ns()[0] == "2" and p.inner_text("#per-nome") == "7 dez", "periodo de um dia so: %s" % p.inner_text("#per-nome"))
    p.fill("#ate", "2026-12-01")
    p.dispatch_event("#ate", "change")
    ok("antes" in p.inner_text("#per-nome"), "periodo ao contrario avisa")
    p.click("#periodo [data-v=mes]")
    g.cabe("resumo")
    ok(all(x <= 1 for x in p.evaluate("[...document.querySelectorAll('#s-resumo .tb')].map(e => e.scrollWidth - e.clientWidth)")), "tabelas cabem no celular")
    g.cap("resumo")
    # calendario
    dia = lambda d: p.locator(".mes.atual [data-dia='%s']" % d)
    cl = lambda d: dia(d).get_attribute("class").split()
    ok(p.inner_text("#mn").lower() == "dezembro de 2026" and p.locator(".mes.atual .dia:not(.fora)").count() == 31 and p.evaluate("[...document.querySelectorAll('.mes.atual .dia')].findIndex(e => !e.disabled)") == 2, "dezembro de 2026 tem 31 dias e comeca na terca")
    ok({"hj", "escolhido", "at"} <= set(cl("2026-12-07")) and dia("2026-12-07").locator("b").inner_text() == "2", "dia 7: hoje, escolhido, dois terminados")
    ok("at" in cl("2026-12-01") and "at" not in cl("2026-12-08"), "sombra so ate hoje")
    ok(dia("2026-12-05").locator("i").count() == 1 and dia("2026-12-06").locator("i").count() == 0, "ponto de comeco so no dia 5")
    ok(len({round(b["width"]) for b in [dia("2026-12-07").bounding_box(), dia("2026-12-16").bounding_box()]}) == 1, "o dia escolhido tem o tamanho dos outros")
    det = p.inner_text("#det")
    ok(all(x in det for x in ("7 dez", "Terminou", "Duna", "Kind of Blue", "Hades", "Em andamento")), "detalhe do dia 7: %r" % det)
    dia("2026-12-20").click()
    ok("Nada registrado" in p.inner_text("#det"), "dia vazio")
    dia("2026-12-07").click()
    p.click("#det button:has-text('Kind of Blue')")
    g.parada()
    ok(g.aberta("#dv") and "46 min" in p.inner_text("#ficha"), "o detalhe abre a ficha")
    g.fecha("#dv")
    p.click("#mp")
    p.click("#mp")
    ok(p.inner_text("#mn").lower() == "novembro de 2026", "toques seguidos nao esperam a animacao: %s" % p.inner_text("#mn"))
    g.espera("!MESX.raf")
    ok(p.inner_text("#mn").lower() == "outubro de 2026", "voltou dois meses")
    for _ in range(4):
        p.click("#mx")
    g.espera("!MESX.raf")
    ok(p.inner_text("#mn").lower() == "fevereiro de 2027", "virada de ano")
    # arrastar o mes com o dedo
    p.evaluate("document.querySelector('.janela').scrollIntoView({block:'center'})")
    b = p.locator(".janela").bounding_box()
    x, yy = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    p.mouse.move(x, yy)
    p.mouse.down()
    p.mouse.move(x + 12, yy)
    p0 = p.evaluate("MESX.x")
    p.mouse.move(x + 72, yy)
    ok(abs(p.evaluate("MESX.x") - p0 - 60) < 1, "o mes segue o dedo 1 para 1")
    p.mouse.move(x + 150, yy)
    p.mouse.up()
    g.espera("!MESX.raf")
    ok(p.inner_text("#mn").lower() == "janeiro de 2027", "arrastar para a direita volta um mes: %s" % p.inner_text("#mn"))
    sel = p.evaluate("CAL.sel")
    p.mouse.move(x, yy)
    p.mouse.down()
    p.mouse.move(x + 25, yy)
    time.sleep(.15)
    p.mouse.up()
    g.espera("!MESX.raf")
    ok(p.inner_text("#mn").lower() == "janeiro de 2027" and p.evaluate("CAL.sel") == sel, "arrasto curto volta e nao escolhe dia")
    g.sem_erros("resumo")


def t_robusto(nav, s, pasta):
    """Rede caindo, pressa e uso prolongado: a tela nunca pode dizer uma coisa e o servidor outra."""
    from PIL import Image
    Image.effect_noise((4000, 6000), 30).convert("RGB").save(os.path.join(pasta, "camera.jpg"), quality=85)
    g = Pg(nav, s, service_workers="block")
    p = g.p
    a = s.req("POST", "/api/midias", {"tipo": "filme", "titulo": "Robusto", "status": "pausado", "inicio": "2026-12-01"})[1]
    g.recarrega()
    st = lambda: [i["status"] for i in g.itens() if i["id"] == a["id"]]
    # sem rede: o que apareceu na hora volta atras
    g.ficha("Robusto")
    p.route("**/api/**", lambda r: r.abort())
    p.click("#passo")
    g.espera("document.querySelector('.aviso.on') && document.querySelector('.aviso').textContent.includes('Não consegui salvar')")
    ok("Pausado" in p.inner_text("#ficha") and st() == ["pausado"], "sem rede, o passo volta atras na tela")
    p.click("#excluir")
    g.espera("document.querySelector('.aviso') && document.querySelector('.aviso').textContent.includes('Não consegui apagar')")
    ok("Robusto" in g.tits() and g.tits().count("Robusto") == 1, "sem rede, o item apagado volta para a lista")
    p.unroute("**/api/**")
    g.erros.clear()
    g.recarrega()
    # toque duplo nao pula dois passos
    g.ficha("Robusto")
    p.evaluate("() => { document.querySelector('#passo').click(); document.querySelector('#passo').click() }")
    g.espera("document.querySelector('.aviso.on')")
    ok(st() == ["andamento"], "toque duplo anda um passo so: %s" % st())
    g.fecha("#dv")
    # salvar enquanto a foto ainda esta sendo reduzida
    p.click("#novo")
    p.fill("#ftit", "Foto na pressa")
    p.set_input_files("#ffoto", os.path.join(pasta, "camera.jpg"))
    ok(p.evaluate("!!PREPARO"), "a foto ainda estava sendo reduzida")
    g.salva()
    g.espera("ITENS.some(i => i.titulo === 'Foto na pressa')")
    ok(all(i["foto"] for i in g.itens() if i["titulo"] == "Foto na pressa"), "a foto escolhida na pressa foi junto")
    # foto escolhida num formulario descartado nao cai no proximo
    p.click("#novo")
    p.set_input_files("#ffoto", os.path.join(pasta, "camera.jpg"))
    p.evaluate("fForm.fechar(0, true); abreForm(ITENS.find(i => i.titulo === 'Robusto'))")
    time.sleep(2.5)
    ok(p.evaluate("!FOTO && !PREVIA") and p.locator("#fprev").count() == 0, "foto do formulario descartado nao vaza")
    p.click("#fcanc")
    g.parada()
    # virou o mes com o app aberto
    g.tela("resumo")
    p.clock.set_system_time("2027-01-01T08:00:00-03:00")
    p.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    ok(p.inner_text("#per-nome") == "Janeiro de 2027" and p.inner_text("#mn").lower() == "janeiro de 2027", "app aberto desde ontem acompanha o mes: %s" % p.inner_text("#per-nome"))
    g.ctx.close()
    # colecao grande: desenha aos poucos, e a conta continua certa
    ids = [s.req("POST", "/api/midias", {"tipo": "jogo", "titulo": "Lote %03d" % i, "status": "fila"})[1]["id"] for i in range(200)]
    g = Pg(nav, s, service_workers="block")
    p = g.p
    p.click("#chips [data-tipo=jogo]")
    g.parada()
    total = sum(i["tipo"] == "jogo" for i in g.itens())
    ok(len(g.tits()) == 90 and p.inner_text("#cont").startswith("%d de" % total), "comeca com 90 e conta todos: %d, %s" % (len(g.tits()), p.inner_text("#cont")))
    for _ in range(12):
        p.evaluate("scrollTo(0, document.body.scrollHeight)")
        time.sleep(.12)
    ok(len(g.tits()) == total and len(set(g.tits())) == total and not p.is_visible("#resto"), "rolar completa a lista sem repetir: %d de %d" % (len(g.tits()), total))
    p.fill("#q", "lote 19")
    ok(sorted(g.tits()) == ["Lote %03d" % i for i in range(190, 200)], "a busca acha o que nao estava desenhado")
    p.fill("#q", "")
    ok(len(g.tits()) == 90, "limpar a busca volta ao primeiro lote")
    g.sem_erros("robusto")
    g.ctx.close()
    for i in ids + [i["id"] for i in g.itens() if i["titulo"] in ("Robusto", "Foto na pressa")]:
        s.req("DELETE", "/api/midias/%d?definitivo=1" % i)


def t_temas(nav, s):
    n = 0
    for tema, fundo in (("branco", "rgb(255, 255, 255)"), ("preto", "rgb(0, 0, 0)")):
        g = Pg(nav, s, tema=tema)
        p = g.p
        ok(p.evaluate("getComputedStyle(document.body).backgroundColor") == fundo and p.get_attribute("meta[name=theme-color]", "content") == {"branco": "#ffffff", "preto": "#000000"}[tema], "tema %s: fundo" % tema)

        def contraste(onde, *sels):
            nonlocal n
            for sel in sels:
                r = p.evaluate(JS_CONTRASTE, sel)
                if r is None:
                    ok(False, "tema %s %s: nao achei %s" % (tema, onde, sel))
                    continue
                n += 1
                ok(r >= 4.5, "tema %s %s: contraste baixo em %s (%.2f)" % (tema, onde, sel, r))
        time.sleep(.4)
        contraste("lista", "h1", "#cont", ".it .t", ".it .s", ".it .det", ".st-terminado", ".st-andamento", ".st-pausado", ".st-abandonado", ".st-fila", ".nota", ".tam", "#chips [aria-pressed=true]", "#chips [aria-pressed=false]", "#ordem", ".busca", "#vista [aria-checked=true]", "#novo", "#barra [aria-current]", "#barra a:not([aria-current])")
        for cor in ("#d62246", "#f2b134", "#2a9d3f", "#1463ff", "#8b2fc9", "#101010", "#fefefe", "#00c2c7"):
            f = io.BytesIO()
            from PIL import Image
            Image.new("RGB", (60, 90), cor).save(f, "PNG")
            it = [i for i in g.itens() if i["titulo"] == "Fn nove"][0]
            s.req("PUT", "/api/midias/%d" % it["id"], dict({k: v for k, v in it.items() if k not in ("id", "foto", "criado", "atualizado", "sugerido")}, status="abandonado" if cor > "#8" else "pausado"))
            s.req("POST", "/api/midias/%d/foto" % it["id"], f.getvalue(), ctype="image/png")
            p.evaluate("carrega()")
            g.espera("document.querySelector('.it[data-id=\"%d\"] img')" % it["id"])
            time.sleep(.1)
            g.ficha("Fn nove")
            g.espera("document.querySelector('#dv .folha').classList.contains('pintado')")
            time.sleep(.45)
            contraste("ficha " + cor, "#ficha h2", "#ficha .nome .mu", "#ficha .nota", "#ficha .st", "#ficha .linha b", "#excluir span", "#veditar")
            if cor in ("#d62246", "#1463ff"):
                g.cap("ficha-%s-%s" % (tema, cor[1:]))
            g.fecha("#dv")
        s.req("PUT", "/api/midias/%d" % it["id"], dict({k: v for k, v in it.items() if k not in ("id", "foto", "criado", "atualizado", "sugerido")}, status="terminado"))
        g.edita("Fn nove")
        contraste("formulario", "#fhd", "#fcanc", "#fsalvar", "#ftipo [aria-checked=true]", "#ftipo [aria-checked=false]", ".solto span", "#ftit", "#fst", "#fnotav", "#dica", ".un", "#ftam [aria-checked=true]", "#ftam [aria-checked=false]", ".chave small")
        g.cap("form-" + tema)
        p.fill("#ftit", "x")
        p.click("#fcanc")
        g.parada()
        contraste("pergunta", "#dch", "#dct", "#dcn", "#dcs")
        p.click("#dcs")
        g.parada()
        g.fecha("#dv")
        g.tela("resumo")
        contraste("resumo", "#per-nome", "#n1", ".numeros small", "th", "td", "tr.total td", ".semana", ".dia.at span", ".dia.hj span", "#det small", "#s-resumo .dica")
        g.cap("resumo-" + tema)
        g.tela("ajustes")
        contraste("ajustes", "#s-ajustes h3", "#s-ajustes .linha span", "#s-ajustes .linha small", "#app-dica")
        g.cap("ajustes-" + tema)
        g.sem_erros("tema " + tema)
        g.ctx.close()
    ok(n > 180, "contrastes medidos: %d" % n)
    # automatico segue o aparelho; escolha lembrada; tema antigo (cinza) vira automatico
    g = Pg(nav, s, color_scheme="dark")
    p = g.p
    r = lambda: p.evaluate("document.documentElement.dataset.tema")
    ok(r() == "preto", "automatico: aparelho escuro, tema preto")
    p.emulate_media(color_scheme="light")
    g.espera("document.documentElement.dataset.tema === 'branco'")
    g.tela("ajustes")
    p.click("#tema [data-v=preto]")
    ok(r() == "preto", "escolher Preto")
    g.recarrega()
    ok(r() == "preto" and p.get_attribute("#tema [data-v=preto]", "aria-checked") == "true", "tema lembrado")
    p.evaluate("localStorage.setItem('midias.tema','')")
    g.recarrega()
    ok(r() == "branco", "o antigo cinza vira automatico")
    # reduzir transparencia e movimento, pelos ajustes e pelo aparelho
    vidro = lambda: p.evaluate("getComputedStyle(document.querySelector('.abas')).backdropFilter")
    ok("blur" in vidro(), "a barra e de vidro")
    p.check("#semvidro")
    ok(vidro() == "none", "reduzir transparencia tira o vidro")
    p.check("#calmo")
    g.recarrega()
    ok(p.is_checked("#semvidro") and p.is_checked("#calmo") and vidro() == "none", "os dois ficam lembrados")
    g.tela("midias")
    p.evaluate("abreFicha(ITENS[0].id)")
    v = p.evaluate("""async () => { const f = document.querySelector('#dv .folha'), v = []; for (let i = 0; i < 12; i++) { await new Promise(r => requestAnimationFrame(r)); v.push([f.style.transform, +f.style.opacity]) } return v }""")
    ok(all(not x[0] for x in v) and any(0 < x[1] < 1 for x in v), "movimento reduzido: so aparece, sem deslizar: %s" % v[:3])
    g.ctx.close()
    for pref, js, ex in (({"reduced_motion": "reduce"}, "reduz() && document.documentElement.classList.contains('calmo')", "movimento"), ({"contrast": "more"}, "getComputedStyle(document.querySelector('.abas')).outlineStyle === 'solid'", "contraste")):
        g = Pg(nav, s, **pref)
        ok(g.p.evaluate(js), "respeita o pedido do aparelho: " + ex)
        g.ctx.close()


def t_telas(nav, s):
    # letra grande do aparelho: nada estoura
    g = Pg(nav, s, 390, 844)
    g.p.evaluate("document.documentElement.style.fontSize = '125%'")
    for t in ("midias", "resumo", "ajustes"):
        g.tela(t)
        w = g.p.evaluate("[document.documentElement.scrollWidth, innerWidth]")
        ok(w[0] <= w[1], "letra 125%% em %s: rolagem lateral %s %s" % (t, w, g.p.evaluate("[...document.querySelectorAll('main *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1 && !e.closest('.fila,.prateleira,.janela,.tb')).slice(0, 4).map(e => e.id || e.className || e.tagName)")))
    g.cap("letra-grande")
    g.ctx.close()
    g = Pg(nav, s, 340, 700)
    for t in ("midias", "resumo", "ajustes"):
        g.tela(t)
        g.cabe("celular estreito " + t)
    g.ctx.close()
    for w, h, lst, gal in ((1280, 800, 2, 5), (1366, 768, 2, 5), (1920, 1080, 3, 7)):
        g = Pg(nav, s, w, h)
        p = g.p
        cols = lambda: len(p.evaluate("getComputedStyle(document.querySelector('#lista')).gridTemplateColumns").split())
        ok(cols() >= lst, "%d: lista em %d colunas" % (w, cols()))
        b = p.locator("#barra").bounding_box()
        ok(b["x"] == 0 and b["height"] == h and not p.is_visible("#chips") and p.is_visible("#lado"), "%d: barra vira coluna" % w)
        p.click("#lado [data-tipo=filme]")
        ok(p.get_attribute("#lado [data-tipo=filme]", "aria-current") == "true" and p.inner_text("#cont").startswith("2 de"), "%d: tipos na coluna" % w)
        p.click("#lado [data-tipo=tudo]")
        p.click("#vista [data-v=g]")
        g.parada()
        ok(cols() >= gal, "%d: galeria em %d colunas" % (w, cols()))
        g.cabe("%d galeria" % w)
        g.cap("largo-%d" % w)
        p.click("#filtrar")
        g.parada()
        f, b = p.locator("#df .folha").bounding_box(), p.locator("#filtrar").bounding_box()
        ok(0 <= f["y"] - b["y"] - b["height"] <= 24 and f["x"] <= b["x"] <= f["x"] + f["width"], "%d: filtros abrem ao lado do botao: %s %s" % (w, f, b))
        g.fecha("#df")
        g.ficha("Fn nove")
        f = p.locator("#dv .folha").bounding_box()
        ok(abs(f["x"] + f["width"] / 2 - w / 2) < 9 and abs(f["y"] + f["height"] / 2 - h / 2) < 9, "%d: ficha no meio" % w)
        g.fecha("#dv")
        g.tela("resumo")
        ok(p.locator(".cartao").bounding_box()["x"] > p.locator("#t1").bounding_box()["x"] + 200, "%d: calendario ao lado das tabelas" % w)
        g.cabe("%d resumo" % w)
        g.cap("largo-resumo-%d" % w)
        p.click("#lado [data-tipo=jogo]")
        g.espera("TELA === 'midias'")
        ok(p.is_visible("#s-midias") and all(x in ("Fn oito", "Hades") for x in g.tits()), "%d: tipo na coluna volta para as midias" % w)
        g.sem_erros(str(w))
        g.ctx.close()


def t_app(nav, s):
    g = Pg(nav, s, service_workers="allow")
    p = g.p
    p.evaluate("navigator.serviceWorker.ready.then(() => 1)")
    guardado = p.evaluate("caches.open('midias-casca-1').then(c => c.keys()).then(k => k.map(r => new URL(r.url).pathname).sort())")
    ok(guardado == ["/", "/icones/icone-192.png", "/icones/icone.svg", "/manifest.webmanifest"], "so a casca fica guardada: %s" % guardado)
    p.goto(URL + "#novo")
    p.reload()
    g.espera("CARREGOU")
    ok(p.evaluate("location.hash") == "#midias", "atalho Novo registro")
    p.goto(URL + "#resumo")
    ok(p.is_visible("#s-resumo") and p.title() == "Resumo · Mídias", "endereco do resumo")
    p.click("#barra [data-tela=ajustes]")
    p.go_back()
    g.espera("!document.querySelector('#s-resumo').hidden")
    ok(True, "voltar do aparelho volta de tela")
    g.sem_erros("app")
    s.stop()
    p.evaluate("carrega()")
    p.wait_for_selector("#msg:not([hidden])")
    ok("servidor" in p.inner_text("#msg") and p.is_visible("#denovo"), "servidor fora do ar avisa e oferece tentar de novo")
    p.goto(URL)
    p.wait_for_selector("#msg:not([hidden])", timeout=15000)
    ok(p.is_visible("h1"), "sem rede, a casca abre mesmo assim")
    # Tailscale desligado: o pedido nao falha, fica pendurado
    k = socket.socket()
    k.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    k.bind(("127.0.0.1", T.PORTA))
    k.listen(50)
    t0 = time.time()
    p.goto(URL, wait_until="commit")
    ok(p.is_visible("h1") and time.time() - t0 < 6, "rede pendurada: abre pela copia (%.1f s)" % (time.time() - t0))
    p.wait_for_selector("#msg:not([hidden])", timeout=20000)
    ok("Tailscale" in p.inner_text("#msg"), "rede pendurada: avisa")
    k.close()
    s.start()
    p.click("#denovo")
    g.espera("CARREGOU")
    ok(not p.is_visible("#msg") and len(g.tits()) > 5, "tentar de novo carrega")
    g.ctx.close()


def main():
    pasta = tempfile.mkdtemp()
    img = T.imagens()
    for ext, b in img.items():
        open(os.path.join(pasta, "foto." + ext), "wb").write(b)
    open(os.path.join(pasta, "nao-e-imagem.txt"), "w").write("oi")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=3000x4500", "-frames:v", "1", os.path.join(pasta, "grande.png")], check=True)
    data = tempfile.mkdtemp(prefix="midias-ui-")
    s = T.Srv(data).start()
    try:
        with sync_playwright() as pw:
            nav = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            g = Pg(nav, s, service_workers="block")
            for nome, fn in (("formulario", lambda: t_formulario(g, s, data, img, pasta)), ("lista", lambda: t_lista(g, s)), ("galeria", lambda: t_galeria(g)), ("ficha-lixeira", lambda: t_ficha_lixeira(g, s)),
                             ("folhas", lambda: t_folhas(g)), ("plataformas", lambda: t_plataformas(g, s)), ("resumo", lambda: t_resumo(g)), ("robusto", lambda: t_robusto(nav, s, pasta)), ("temas", lambda: t_temas(nav, s)),
                             ("telas", lambda: t_telas(nav, s)), ("app", lambda: t_app(nav, s))):
                antes, t0 = len(falhas), time.time()
                fn()
                print("%-14s %s (%.0f s)" % (nome, "ok" if len(falhas) == antes else "FALHOU", time.time() - t0), flush=True)
            nav.close()
    finally:
        s.stop()
    print("OK interface" if not falhas else "FALHAS: %d" % len(falhas))
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
