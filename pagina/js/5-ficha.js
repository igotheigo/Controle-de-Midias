/* ---------- ficha: tudo de um item, pintada com a cor da capa */
let VENDO=null;
const fFicha=new Folha('#dv',{aoFechar:()=>{VENDO=null}});
const CAMPOS=['tipo','titulo','temporada','ano','criador','plataforma','status','inicio','fim','minutos','paginas','kavita','tamanho','nota','revisto','notas'];
const so=it=>Object.fromEntries(CAMPOS.map(k=>[k,it[k]]));
/* o proximo passo natural de cada status, com um toque */
const PASSO={fila:['Comecei hoje',h=>({status:'andamento',inicio:h})],andamento:['Terminei hoje',h=>({status:'terminado',fim:h})],pausado:['Voltei hoje',()=>({status:'andamento',fim:null})]};
function abreFicha(id,origem){VENDO=id;ficha();if(VENDO!=null)fFicha.abrir(origem)}
function ficha(){
  const it=ITENS.find(i=>i.id===VENDO);if(!it){if(fFicha.aberta)fFicha.fechar();VENDO=null;return}
  const f=fFicha.f,cp=capa(it),p=PASSO[it.status],h=hojeISO();$('#dv').setAttribute('aria-label',nomeIt(it));
  const fatos=[['Plataforma',it.plataforma],['Data',periodo(it.inicio,it.fim)],[it.tipo==='livro'?'Leitura':'Duração',dur(it)],['Tamanho',it.tamanho],['Experiência',it.revisto?'Já consumi antes':'Nova']].filter(x=>x[1]);
  $('#ficha').replaceChildren(cp,
    el('div',{class:'nome'},el('h2',{},nomeIt(it)),el('p',{class:'mu'},[T[it.tipo].s,it.ano,it.criador].filter(Boolean).join(' · ')),el('p',{class:'m'},selo(it),it.nota>0&&estrela(it.nota))),
    el('div',{class:'pilha'},
      p&&el('button',{type:'button',class:'bt forte',id:'passo',onclick:()=>muda(it,p[1](h),p[0]+': '+it.titulo)},p[0]),
      el('div',{class:'grupo'},fatos.map(([a,b])=>el('div',{class:'linha'},el('span',{},a),el('b',{},b)))),
      it.notas&&el('div',{class:'grupo'},el('p',{class:'obs'},it.notas)),
      el('div',{class:'grupo'},el('button',{type:'button',class:'linha perigo',id:'excluir',onclick:()=>exclui(it)},ic('lixeira'),el('span',{},'Mover para a lixeira')))));
  const src=it.foto?'/foto/'+it.foto:'';f.dataset.src=src;
  const pinta=c=>{if(f.dataset.src!==src)return;f.classList.toggle('pintado',!!c);if(c){f.style.setProperty('--h',c.h.toFixed(1));f.style.setProperty('--c',c.c.toFixed(4))}};
  if(src)corDaCapa(src).then(pinta);else pinta(null)}
$('#veditar').onclick=e=>{const it=ITENS.find(i=>i.id===VENDO);if(it)abreForm(it,e.currentTarget)};
const troca=(it,novo)=>{ITENS=ITENS.map(i=>i.id===it.id?novo:i)};
function tudo(anima){opcoes();chips();render(anima);resumo();if(VENDO!=null)ficha()}
/* muda na tela na hora; se o servidor recusar ou nao responder, volta como estava */
let MUDOU=0;
async function muda(it,dados,msg){
  if(performance.now()-MUDOU<700)return;MUDOU=performance.now();   // toque duplo: o segundo cairia no passo seguinte
  const antes=so(it);troca(it,{...it,...dados});tudo(true);treme(12);
  try{await env('/api/midias/'+it.id,'PUT',{...antes,...dados});await carrega();
    aviso(msg,'Desfazer',async()=>{try{await env('/api/midias/'+it.id,'PUT',antes);await carrega()}catch(e){aviso('Não consegui desfazer: '+e.message)}})}
  catch(e){treme([20,60,20]);troca(it,it);tudo(true);aviso('Não consegui salvar: '+e.message);carrega()}}
async function exclui(it){
  const lugar=ITENS.findIndex(i=>i.id===it.id);
  fFicha.fechar();ITENS=ITENS.filter(i=>i.id!==it.id);tudo(true);treme(12);
  try{await api('/api/midias/'+it.id,{method:'DELETE'});await carrega();aviso('“'+it.titulo+'” foi para a lixeira','Desfazer',()=>restaura(it.id))}
  catch(e){if(!ITENS.some(i=>i.id===it.id))ITENS=ITENS.toSpliced(Math.max(0,lugar),0,it);tudo(true);aviso('Não consegui apagar: '+e.message);carrega()}}
async function restaura(id){try{const it=await env('/api/lixeira/'+id+'/restaurar','POST',{});await carrega();return it}catch(e){aviso('Não consegui restaurar: '+e.message)}}

/* ---------- formulario */
let EDIT=null,MANUAL=false,FOTO=null,PREPARO=null,TIRAR=false,INICIAL='',TIPO='filme';
const hs=(a,b)=>{const h=Math.max(0,parseInt($(a).value)||0),m=Math.max(0,parseInt($(b).value)||0);return h*60+m||null};
const nm=a=>{const n=parseInt($(a).value);return n>0?n:null};
function setHM(a,b,m){$(a).value=m?Math.floor(m/60):'';$(b).value=m?m%60:''}
function faixa(lim,v){for(let i=0;i<lim.length;i++)if(v<=lim[i])return TAMS[i];return TAMS[TAMS.length-1]}
function calc(tipo,min,pag,kav){
  if(!REGUA)return null;
  if(tipo==='livro'){if(kav>0)return faixa(REGUA.livro_kavita,kav);if(pag>0)return faixa(REGUA.livro_pag,pag);return null}
  const l=REGUA[tipo];return l&&min>0?faixa(l,min):null}
const sug=()=>calc(TIPO,hs('#fh','#fm'),nm('#fpag'),hs('#fkh','#fkm'));
function lido(){
  const b={tipo:TIPO,titulo:$('#ftit').value,status:$('#fst').value,inicio:$('#fini').value||null,fim:$('#ffim').value||null,criador:$('#fcri').value,ano:nm('#fano'),nota:nm('#fnota'),revisto:+$('#frev').checked,plataforma:$('#fpla').value||null,notas:$('#fnot').value,tamanho:TAM||null};
  if(TIPO==='serie')b.temporada=nm('#ftemp');
  if(TIPO==='livro'){b.paginas=nm('#fpag');b.kavita=hs('#fkh','#fkm')}else b.minutos=hs('#fh','#fm');
  return b}
const mexeu=()=>!!FOTO||!!PREPARO||TIRAR||JSON.stringify(lido())!==INICIAL;
let SALVANDO=false;
const fForm=new Folha('#dlg',{podeFechar:()=>{
  if(SALVANDO)return false;if(!mexeu())return true;
  confirma({titulo:'Descartar o que você mudou?',texto:EDIT?'As mudanças deste registro ainda não foram salvas.':'Este registro ainda não foi salvo.',acao:'Descartar',nao:'Continuar editando'}).then(s=>{if(s)fForm.fechar(undefined,true)});
  return false}});
let TAM='',sTam=null;
function campos(){
  for(const b of $$('#ftipo button')){const s=b.dataset.tipo===TIPO;b.setAttribute('aria-checked',s);b.tabIndex=s?0:-1}
  for(const e of $$('#f [data-so]'))e.hidden=e.dataset.so!==TIPO;
  for(const e of $$('#f [data-no]'))e.hidden=e.dataset.no===TIPO;
  $('#fcrl').textContent=T[TIPO].c;
  const s=$('#fst'),v=s.value||'fila';s.replaceChildren(...ST.map(x=>el('option',{value:x},rst(TIPO,x))));s.value=v;
  mostraFoto();tamanho();confere()}
function tamanho(){
  const s=sug(),box=$('#dica');if(!MANUAL)TAM=s||'';
  sTam.por(TAM);box.replaceChildren();
  if(s&&TAM!==s)box.append('A régua diz '+s+'. ',el('button',{type:'button',class:'usar',onclick:()=>{MANUAL=false;tamanho()}},'Usar '+s));
  else if(s)box.append('Pela régua.');
  else box.append(TIPO==='podcast'?'Podcast não tem régua: escolha o tamanho.':TIPO==='livro'?'Informe o tempo no Kavita ou as páginas e eu sugiro o tamanho.':'Informe a duração e eu sugiro o tamanho.')}
let PREVIA=null;
function poePrevia(u){if(PREVIA&&PREVIA.startsWith('blob:'))URL.revokeObjectURL(PREVIA);PREVIA=u}
function mostraFoto(){const c=$('#fcapa');c.className='capa'+(quadrada(TIPO)?' sq':'');
  c.replaceChildren(...(PREVIA?[el('img',{id:'fprev',src:PREVIA,alt:'Capa'})]:[ic('camera'),el('span',{},'Pôr foto')]));$('#frem').hidden=!PREVIA}
/* confere enquanto a pessoa preenche, sem esperar o Salvar */
function confere(){
  const a=$('#fini').value,b=$('#ffim').value,ano=$('#fano').value.trim();
  const e=a&&b&&b<a?'O fim está antes do início.':ano&&!(/^\d{4}$/.test(ano)&&+ano>=1000&&+ano<=2100)?'O ano precisa ter 4 números, como 1999.':'';
  $('#ferr').textContent=e;$('#fsalvar').disabled=SALVANDO||!!e||!$('#ftit').value.trim();return!e}
function poeNota(n){const r=$('#fnota'),o=$('#fnotav');r.value=n||0;r.style.setProperty('--p',(n||0)/10);o.textContent=n?n+' de 10':'Sem nota';o.className=n?'':'mu';r.setAttribute('aria-valuetext',o.textContent)}
function abreForm(it,origem){
  EDIT=it||null;FOTO=PREPARO=null;TIRAR=false;SALVANDO=false;
  $('#fhd').textContent=it?'Editar':'Novo registro';$('#fsalvar').textContent='Salvar';
  TIPO=it?it.tipo:F.tipo||'filme';
  $('#ftit').value=it?it.titulo:'';$('#ftemp').value=it&&it.temporada||'';$('#fcri').value=it&&it.criador||'';$('#fano').value=it&&it.ano||'';$('#fpla').value=it?it.plataforma||'':F.pl.startsWith('n:')?F.pl.slice(2):'';
  $('#fini').value=it&&it.inicio||'';$('#ffim').value=it&&it.fim||'';
  setHM('#fh','#fm',it&&it.minutos);$('#fpag').value=it&&it.paginas||'';setHM('#fkh','#fkm',it&&it.kavita);
  $('#fnot').value=it&&it.notas||'';poeNota(it&&it.nota);$('#frev').checked=it?it.revisto>0:F.r==='r';$('#ffoto').value='';
  poePrevia(it&&it.foto?'/foto/'+it.foto:null);
  MANUAL=!!(it&&it.tamanho&&it.tamanho!==it.sugerido);TAM=it&&it.tamanho||'';
  $('#fst').value='';campos();$('#fst').value=it?it.status:'fila';
  INICIAL=JSON.stringify(lido());
  fForm.abrir(origem);
  const t=$('#ftipo [aria-checked=true]');$('#ftipo').scrollLeft=t.offsetLeft-($('#ftipo').clientWidth-t.offsetWidth)/2;
  if(!it&&matchMedia('(pointer:fine)').matches)$('#ftit').focus()}
async function prepara(file){
  if(!/^image\//.test(file.type))throw new Error('Escolha uma imagem.');
  try{const b=await createImageBitmap(file),e=Math.min(1,720/Math.max(b.width,b.height)),w=Math.max(1,Math.round(b.width*e)),h=Math.max(1,Math.round(b.height*e));
    const c=document.createElement('canvas');c.width=w;c.height=h;const x=c.getContext('2d');x.fillStyle='#fff';x.fillRect(0,0,w,h);x.imageSmoothingQuality='high';x.drawImage(b,0,0,w,h);b.close();
    const blob=await new Promise(r=>c.toBlob(r,'image/jpeg',.86));if(blob)return blob}catch(e){}
  if(file.size<=4*1024*1024&&/^image\/(jpeg|png|webp)$/.test(file.type))return file;
  throw new Error('Não consegui ler essa imagem. Use JPG, PNG ou WebP.')}
async function salvar(){
  if(SALVANDO||!confere()||!$('#ftit').value.trim())return;
  SALVANDO=true;$('#fsalvar').disabled=true;const demora=setTimeout(()=>{$('#fsalvar').textContent='Salvando…'},300);let falha='',it=null,novo=!EDIT;
  try{
    if(PREPARO)await PREPARO;                                    // foto escolhida agora ha pouco ainda esta sendo reduzida
    const b=lido();it=EDIT?await env('/api/midias/'+EDIT.id,'PUT',b):await env('/api/midias','POST',b);
    try{
      if(FOTO)await api('/api/midias/'+it.id+'/foto',{method:'POST',headers:{'Content-Type':FOTO.type},body:FOTO},60000);
      else if(TIRAR&&EDIT&&EDIT.foto)await api('/api/midias/'+it.id+'/foto',{method:'DELETE'})}
    catch(e){falha='Salvei o registro, mas a foto falhou: '+e.message}
    fForm.fechar(undefined,true);treme(12)}
  catch(e){$('#ferr').textContent=e.message;$('#f .corpo').scrollTo({top:0,behavior:reduz()?'auto':'smooth'});treme([20,60,20])}
  finally{clearTimeout(demora);SALVANDO=false;$('#fsalvar').textContent='Salvar';$('#fsalvar').disabled=false}
  if(!it)return;await carrega();
  if(falha)aviso(falha);else if(novo&&!filtrados().some(i=>i.id===it.id))aviso('Salvo. Os filtros ligados escondem este item','Mostrar',limpaFiltros)}

$('#ftipo').replaceChildren(...TIPOS.map(t=>el('button',{type:'button',class:'tipo',role:'radio','data-tipo':t[0],onclick:()=>{TIPO=t[0];campos()}},ic(t[0]),t[1])));
$('#ftipo').onkeydown=e=>{const d={ArrowRight:1,ArrowLeft:-1}[e.key];if(!d)return;e.preventDefault();const b=$$('#ftipo button'),i=b.findIndex(x=>x.dataset.tipo===TIPO),n=b[(i+d+b.length)%b.length];n.click();n.focus()};
sTam=seg($('#ftam'),TAMS.map(t=>[t,t]),'',(v,novo)=>{MANUAL=novo||!MANUAL;TAM=novo||MANUAL?v:'';if(!novo&&!sug()){TAM='';MANUAL=false}tamanho()});
for(const id of['#fh','#fm','#fpag','#fkh','#fkm'])$(id).addEventListener('input',tamanho);
for(const id of['#ftit','#fini','#ffim','#fano'])$(id).addEventListener('input',confere);
$('#fst').onchange=()=>{const s=$('#fst').value,h=hojeISO();if(s==='andamento'&&!$('#fini').value)$('#fini').value=h;if((s==='terminado'||s==='abandonado')&&!$('#ffim').value)$('#ffim').value=h;confere()};
$('#fnota').oninput=e=>poeNota(+e.target.value);
$('#fpla').onchange=e=>{if(e.target.value==='+'){e.target.value='';abrePlat(e.target)}};
/* a foto so entra se este ainda for o mesmo formulario e a ultima escolha */
$('#ffoto').onchange=e=>{const campo=e.target,f=campo.files[0];$('#ferr').textContent='';if(!f)return;
  const vez=PREPARO=prepara(f).then(b=>{if(PREPARO!==vez)return;FOTO=b;TIRAR=false;poePrevia(URL.createObjectURL(b));mostraFoto()},x=>{if(PREPARO===vez){$('#ferr').textContent=x.message;campo.value='';throw x}}).finally(()=>{if(PREPARO===vez)PREPARO=null});
  vez.catch(()=>{})};
$('#frem').onclick=()=>{FOTO=PREPARO=null;TIRAR=true;poePrevia(null);$('#ffoto').value='';mostraFoto()};
$('#f').onsubmit=e=>{e.preventDefault();salvar()};
$('#novo').onclick=e=>abreForm(null,e.currentTarget);
