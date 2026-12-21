/* Performance por dia dos consultores (painel do mês e Acompanhamento Diário).
   Nota do dia = o mesmo score da coluna Performance, calculado com os dados de cada dia:
   percentil no grupo (cluster da loja; QDB com QDB; digitais entre si) de IPB (peso 4), %B1 (3, menor é melhor) e
   preço médio (1), BT+BP (2) pela distância da meta, com a penalidade de BT/BP baixo. Pleno = 10 boletos no dia
   (com menos, o indicador é puxado para a média do grupo). Só entra no dia quem vendeu; grupo com 3+ consultores.
   Uso: PerfTemporal.mount(el, {dias:[{lab}], cons:[{id,nome,grupo,loja:{id,nome,praca,gvo},v:[{real,bol,it,b1,bt,bp,bpe}|null]}],
                               init:{praca,gvo,loja}, metaBT, metaBP}) */
(function(){
 const PLENO=10,PESO={ipb:4,b1:3,btbp:2,pm:1};
 const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
 const f0=v=>v==null?'—':Math.round(v).toLocaleString('pt-BR');
 const pctil=(arr,x)=>{let lo=0,eq=0;for(const v of arr){if(v<x)lo++;else if(v===x)eq++}return arr.length?(lo+eq/2)/arr.length*100:50};
 const notaFaixa=x=>x<=0?0:x<.15?x/.15*35:x<.20?35+(x-.15)/.05*20:x<.25?55+(x-.20)/.05*20:Math.min(100,75+(x-.25)/.07*25);
 const penal=n=>n>=55?1:.6+.4*n/55;
 const nivel=v=>v<25?'Crítica':v<50?'Abaixo':v<75?'Boa':'Ótima';
 const quart=(a,q)=>{if(!a.length)return null;const s=[...a].sort((x,y)=>x-y),p=(s.length-1)*q,i=Math.floor(p);return s[i]+(s[Math.min(i+1,s.length-1)]-s[i])*(p-i)};
 const PAL={light:['#257de0','#f47230','#00b894','#f2a600','#ee7fac','#008a17','#6a4ce2','#ec4647'],dark:['#338ced','#e76624','#00a888','#d28e05','#e24d8b','#0aac23','#9887ef','#eb6263']};

 // nota de cada consultor em cada dia: {id: [nota|null por dia]}
 function notas(cons,nd,mBT,mBP,det){
  const out={};cons.forEach(c=>out[c.id]=Array(nd).fill(null));
  const btbp=x=>(Math.min(1.5,x.bol?(x.bt/x.bol)/mBT:0)+Math.min(1.5,x.bpe?(x.bp/x.bpe)/mBP:0))/2;
  for(let k=0;k<nd;k++){
   const G={};cons.forEach(c=>{const x=c.v[k];if(x&&x.bol>0)(G[c.grupo]=G[c.grupo]||[]).push([c,x])});
   for(const g in G){const cs=G[g];if(cs.length<3)continue;
    const T={rec:0,bol:0,it:0,b1:0,bt:0,bp:0,bpe:0};cs.forEach(([,x])=>{for(const q in T)T[q]+=(q==='rec'?x.real:x[q])||0});
    const ref={ipb:T.it/T.bol,pm:T.it?T.rec/T.it:0,b1:T.b1/T.bol,btbp:btbp(T)};
    const A=cs.map(([c,x])=>{const w=Math.min(1,x.bol/PLENO),aj=(q,v)=>w*v+(1-w)*ref[q];
     return{c,x,a:{ipb:aj('ipb',x.it/x.bol),pm:aj('pm',x.it?x.real/x.it:0),b1:aj('b1',(x.b1||0)/x.bol)}}});
    const V={};for(const q of ['ipb','pm','b1'])V[q]=A.map(o=>o.a[q]).sort((a,b)=>a-b);
    A.forEach(({c,x,a})=>{const nb=x.bpe?(notaFaixa((x.bt||0)/x.bol)+notaFaixa((x.bp||0)/x.bpe))/2:notaFaixa((x.bt||0)/x.bol);
     const P={ipb:pctil(V.ipb,a.ipb),b1:100-pctil(V.b1,a.b1),pm:pctil(V.pm,a.pm),btbp:nb};
     if(det)(det[c.id]=det[c.id]||[])[k]=P;
     out[c.id][k]=(P.ipb*PESO.ipb+P.b1*PESO.b1+P.btbp*PESO.btbp+P.pm*PESO.pm)/10*penal(nb)})}
  }
  return out;
 }

 function mount(el,o){
  if(!el)return;
  const nd=o.dias.length,DET={},N=notas(o.cons,nd,o.metaBT||.32,o.metaBP||.30,DET);
  const st=el._pt||(el._pt={praca:'',gvo:'',loja:''});
  if(o.init&&!el._ptInit){Object.assign(st,o.init);el._ptInit=1}
  const dark=(()=>{const m=getComputedStyle(document.body).backgroundColor.match(/\d+/g);return m?(+m[0]*.3+ +m[1]*.59+ +m[2]*.11)<110:false})();
  const pal=PAL[dark?'dark':'light'];
  // ===== Mapa de constância: consultor × dia, cor pela faixa da nota, com média, dias bons, oscilação, tendência e perfil =====
  const COR=dark?{c:'#e5484d',a:'#d9901b',b:'#3f8f5a',o:'#3ecf7a',s:'rgba(160,160,160,.30)'}:{c:'#e5484d',a:'#f5a524',b:'#93d3a2',o:'#1f9d55',s:'rgba(127,127,127,.13)'};
  const corN=v=>v==null?COR.s:v<25?COR.c:v<50?COR.a:v<75?COR.b:COR.o;
  const PERF={ruim:{n:'Constante ruim',o:0,c:'p-ruim',d:'média abaixo de 35 todo dia: é método, não sorte — 1:1 e treino'},
   osc:{n:'Oscila',o:1,c:'p-osc',d:'bons e ruins se alternam (variação média de 25+ pontos de um dia para o outro): ver o que muda nos dias ruins'},
   reg:{n:'Regular',o:2,c:'p-reg',d:'média entre 35 e 50, sem grandes saltos'},
   boa:{n:'Constante boa',o:3,c:'p-boa',d:'média 50+ sem grandes saltos: reconhecer'},
   poucos:{n:'Poucos dias',o:4,c:'p-pou',d:'menos de 5 dias com venda no período'}};
  const OSC_ALTA=25,OSC_BAIXA=15;
  const COMP={ipb:'IPB',b1:'%B1',pm:'Preço médio',btbp:'BT/BP'};
  function resumo(c){
   const v=N[c.id],ks=v.map((x,k)=>x!=null?k:-1).filter(k=>k>=0),ds=ks.map(k=>v[k]),n=ds.length;if(!n)return null;
   const media=ds.reduce((a,b)=>a+b,0)/n,bons=ds.filter(x=>x>=50).length/n;
   let osc=null;if(n>=2){let s=0;for(let i=1;i<n;i++)s+=Math.abs(ds[i]-ds[i-1]);osc=s/(n-1)}
   let tend=0,dt=null;if(n>=8){const u=ds.slice(-5),a=ds.slice(0,-5);dt=u.reduce((x,y)=>x+y,0)/u.length-a.reduce((x,y)=>x+y,0)/a.length;tend=dt>=10?1:dt<=-10?-1:0}
   const pf=n<5?'poucos':osc>=OSC_ALTA?'osc':media>=50?'boa':media<35?'ruim':'reg';
   return{c,media,bons,osc,tend,dt,pf,n}
  }
  function mapa(sel,aside){
   const rs=sel.map(resumo).filter(Boolean),cnt={};rs.forEach(r=>cnt[r.pf]=(cnt[r.pf]||0)+1);
   if(st.pf&&!cnt[st.pf])st.pf='';
   const ord=st.ord||['pf',1],K={nome:r=>r.c.nome,media:r=>r.media,bons:r=>r.bons,osc:r=>r.osc??-1,tend:r=>r.dt??0,pf:r=>PERF[r.pf].o*1000+r.media};
   const rows=rs.filter(r=>!st.pf||r.pf===st.pf).sort((a,b)=>{const x=K[ord[0]](a),y=K[ord[0]](b);return(typeof x==='string'?x.localeCompare(y,'pt-BR'):x-y)*ord[1]});
   const th=(k,t,cls='')=>`<th class="pt-sort ${cls}" data-ord="${k}">${t}${ord[0]===k?(ord[1]>0?' ↑':' ↓'):''}</th>`;
   const oscTxt=o=>o==null?'—':`${f0(o)} <small>${o>=OSC_ALTA?'alta':o>=OSC_BAIXA?'média':'baixa'}</small>`;
   const tendTxt=r=>r.dt==null?'<span class="pt-mu">—</span>':r.tend>0?`<b class="pt-up">↑ melhorando</b>`:r.tend<0?`<b class="pt-dn">↓ piorando</b>`:'<span class="pt-mu">estável</span>';
   const chips=Object.entries(PERF).filter(([k])=>cnt[k]).map(([k,P])=>`<button class="pt-chip ${P.c} ${st.pf===k?'on':''}" data-pf="${k}" title="${esc(P.d)}">${P.n} <b>${cnt[k]}</b></button>`).join('');
   el.innerHTML=`<div class="pt-card"><div class="pt-hd"><h2>Constância da performance</h2><p>Cada quadrado é a nota de um dia (mesma conta da coluna Performance, com os números do dia; pleno com 10 boletos) · ordenado por perfil: quem precisa de ação primeiro · passe o mouse no quadrado para ver a nota e o ponto fraco do dia</p></div>
    <div class="pt-body"><div class="pt-ch">
     <div class="pt-chips"><button class="pt-chip ${!st.pf?'on':''}" data-pf="">Todos <b>${rs.length}</b></button>${chips}</div>
     <div class="pt-legs"><span class="pt-lg"><i class="pt-sq" style="background:${COR.c}"></i>Crítica (&lt;25)</span><span class="pt-lg"><i class="pt-sq" style="background:${COR.a}"></i>Abaixo (25–49)</span><span class="pt-lg"><i class="pt-sq" style="background:${COR.b}"></i>Boa (50–74)</span><span class="pt-lg"><i class="pt-sq" style="background:${COR.o}"></i>Ótima (75+)</span><span class="pt-lg"><i class="pt-sq" style="background:${COR.s}"></i>sem venda</span></div>
     ${rows.length?`<div class="pt-mw"><table class="pt-map"><thead><tr>${th('nome','Consultor','pt-nm')}${o.dias.map(d=>`<th class="pt-dd">${esc(d.lab.slice(0,2))}</th>`).join('')}${th('media','Média','pt-r')}${th('bons','Dias bons','pt-r')}${th('osc','Oscilação','pt-r')}${th('tend','Tendência','pt-r')}${th('pf','Perfil','pt-r')}</tr></thead><tbody>
     ${rows.map((r,i)=>`<tr><td class="pt-nm"><p>${esc(r.c.nome)}</p><small>${esc(r.c.loja.nome)}${st.gvo||st.loja?'':' · '+esc(r.c.loja.gvo||'')}</small></td>${N[r.c.id].map((v,k)=>`<td class="pt-c" data-r="${i}" data-k="${k}"><i style="background:${corN(v)}"></i></td>`).join('')}
      <td class="pt-r"><b>${f0(r.media)}</b></td><td class="pt-r">${Math.round(r.bons*100)}%</td><td class="pt-r">${oscTxt(r.osc)}</td><td class="pt-r">${tendTxt(r)}</td><td class="pt-r"><span class="pt-pf ${PERF[r.pf].c}" title="${esc(PERF[r.pf].d)}">${PERF[r.pf].n}</span></td></tr>`).join('')}
     </tbody></table><div class="pt-tip" hidden></div></div>`:'<p class="pt-vazio">Sem consultores com venda neste filtro.</p>'}
     <p class="pt-nota">Média = nota média dos dias com venda · Dias bons = % dos dias com nota 50+ · Oscilação = quanto a nota muda, em média, de um dia com venda para o seguinte (baixa até 15, alta 25+) · Tendência = média dos últimos 5 dias com venda contra os anteriores (±10 pontos) · Perfil: Constante ruim (média &lt;35), Regular (35–49), Constante boa (50+), Oscila (oscilação alta, qualquer média), Poucos dias (&lt;5 dias com venda).</p>
    </div><aside class="pt-fs">${aside}</aside></div></div>`;
   el.querySelectorAll('[data-pf]').forEach(b=>b.addEventListener('click',()=>{st.pf=b.dataset.pf;draw()}));
   el.querySelectorAll('[data-ord]').forEach(h=>h.addEventListener('click',()=>{const k=h.dataset.ord;st.ord=[k,ord[0]===k?-ord[1]:(k==='nome'||k==='pf'?1:-1)];draw()}));
   const tb=el.querySelector('.pt-map'),tip=el.querySelector('.pt-mw .pt-tip');if(!tb)return;
   tb.addEventListener('mouseover',e=>{const td=e.target.closest('td.pt-c');if(!td){tip.hidden=true;return}
    const r=rows[+td.dataset.r],k=+td.dataset.k,v=N[r.c.id][k],P=(DET[r.c.id]||[])[k];
    let fr='';if(P){const w=Object.entries(P).sort((a,b)=>a[1]-b[1])[0];fr=`<div class="pt-mf">ponto fraco do dia: <b>${COMP[w[0]]}</b> (${f0(w[1])} de 100)</div>`}
    const x=r.c.v[k];
    tip.innerHTML=`<b>${esc(r.c.nome)} · ${esc(o.dias[k].lab)}</b>`+(v==null?`<div>${x&&x.bol?'grupo pequeno no dia, sem nota':'sem venda'}</div>`:`<div><i style="background:${corN(v)}"></i>nota<span>${f0(v)} · ${nivel(v)}</span></div>${x?`<div class="pt-mf">${f0(x.bol)} boletos · IPB ${(x.it/x.bol).toFixed(2).replace('.',',')} · %B1 ${Math.round((x.b1||0)/x.bol*100)}% · BT ${Math.round((x.bt||0)/x.bol*100)}%</div>`:''}${fr}`);
    tip.hidden=false;const w=el.querySelector('.pt-mw'),R0=w.getBoundingClientRect(),c=td.getBoundingClientRect();
    let lx=c.left-R0.left+w.scrollLeft+16;if(lx+tip.offsetWidth>w.scrollLeft+w.clientWidth)lx=c.left-R0.left+w.scrollLeft-tip.offsetWidth-8;
    tip.style.left=lx+'px';tip.style.top=(c.top-R0.top+w.scrollTop+16)+'px'});
   tb.addEventListener('mouseleave',()=>tip.hidden=true);
  }
  const draw=()=>{
   const lj=o.cons.map(c=>c.loja).filter(Boolean);
   const uniq=a=>[...new Set(a.filter(Boolean))].sort((x,y)=>String(x).localeCompare(String(y),'pt-BR'));
   if(st.praca&&!lj.some(l=>l.praca===st.praca))st.praca='';
   const l1=lj.filter(l=>!st.praca||l.praca===st.praca);if(st.gvo&&!l1.some(l=>l.gvo===st.gvo))st.gvo='';
   const l2=l1.filter(l=>!st.gvo||l.gvo===st.gvo);if(st.loja&&!l2.some(l=>l.id===st.loja))st.loja='';
   const lojasOpt=[...new Map(l2.map(l=>[l.id,l])).values()].sort((a,b)=>a.nome.localeCompare(b.nome,'pt-BR'));
   const sel=o.cons.filter(c=>c.loja&&(!st.praca||c.loja.praca===st.praca)&&(!st.gvo||c.loja.gvo===st.gvo)&&(!st.loja||c.loja.id===st.loja));
   const filtrado=st.praca||st.gvo||st.loja;
   if(!st.modo)st.modo='mapa';
   const segModo=`<div class="pt-f"><span>Visão</span><div class="pt-seg"><button data-modo="mapa" class="${st.modo==='mapa'?'on':''}">Constância</button><button data-modo="linhas" class="${st.modo==='linhas'?'on':''}">Linhas</button></div></div>`;
   const slF=(k,t,vals,cur,fmt=v=>v)=>`<label class="pt-f"><span>${t}</span><select data-pt="${k}"><option value="">Todos</option>${vals.map(v=>`<option value="${esc(v.id??v)}" ${String(v.id??v)===cur?'selected':''}>${esc(fmt(v))}</option>`).join('')}</select></label>`;
   const filtrosHTML=slF('praca','Praça',uniq(lj.map(l=>l.praca)),st.praca)+slF('gvo','Gerente',uniq(l1.map(l=>l.gvo)),st.gvo)+slF('loja','Loja',lojasOpt,st.loja,l=>l.nome);
   const ligar=()=>{el.querySelectorAll('[data-modo]').forEach(b=>b.addEventListener('click',()=>{st.modo=b.dataset.modo;draw()}));
    el.querySelectorAll('[data-pt]').forEach(s=>s.addEventListener('change',e=>{const k=e.target.dataset.pt;st[k]=e.target.value;if(k==='praca'){st.gvo='';st.loja=''}if(k==='gvo')st.loja='';draw()}))};
   if(st.modo==='mapa'){mapa(sel,segModo+filtrosHTML);ligar();return}
   // séries: com loja escolhida, um consultor por linha (até 8, os de mais boletos); sem loja, média do filtro + faixa do meio (p25–p75)
   let series=[],band=null;
   const media=cs=>N&&Array.from({length:nd},(_,k)=>{const v=cs.map(c=>N[c.id][k]).filter(x=>x!=null);return v.length?v.reduce((a,b)=>a+b,0)/v.length:null});
   if(st.loja){
    const bol=c=>c.v.reduce((t,x)=>t+(x?x.bol||0:0),0);
    const top=sel.filter(c=>N[c.id].some(x=>x!=null)).sort((a,b)=>bol(b)-bol(a)).slice(0,8).sort((a,b)=>a.nome.localeCompare(b.nome,'pt-BR'));
    series=top.map((c,i)=>({n:c.nome,cor:pal[i],v:N[c.id]}));
    var fora=sel.filter(c=>N[c.id].some(x=>x!=null)).length-top.length;
   }else{
    const cnt=Array.from({length:nd},(_,k)=>sel.filter(c=>N[c.id][k]!=null).length);
    band=Array.from({length:nd},(_,k)=>{const v=sel.map(c=>N[c.id][k]).filter(x=>x!=null);return v.length>=4?[quart(v,.25),quart(v,.75)]:null});
    series=[{n:filtrado?'Média do filtro':'Média da rede',cor:pal[0],v:media(sel),cnt}];
    if(filtrado)series.push({n:'Média da rede',cor:dark?'#9c9c9c':'#898989',v:media(o.cons),dash:1});
   }
   if(st.mm==null)st.mm=true;
   const mm3=v=>v.map((p,k)=>{if(p==null)return null;const w=[v[k],v[k-1],v[k-2]].filter(z=>z!=null);return w.reduce((a,b)=>a+b,0)/w.length});
   series.forEach(s=>{s.d=s.v;if(st.mm)s.v=mm3(s.v)});
   if(band&&st.mm){const b0=mm3(band.map(a=>a&&a[0])),b1=mm3(band.map(a=>a&&a[1]));band=band.map((a,k)=>a&&[b0[k],b1[k]])}
   const W=760,H=300,L=40,R=78,T=14,B=30,iw=W-L-R,ih=H-T-B;
   const x=k=>L+(nd>1?k/(nd-1)*iw:iw/2),y=v=>T+ih-(v/100)*ih;
   const curva=v=>{const P=v.map((p,k)=>p==null?null:[k,x(k),y(p)]).filter(Boolean),n=P.length,cheio=[],ponte=[];
    if(n===1)return{cheio:`M${P[0][1]-.01} ${P[0][2]}L${P[0][1]+.01} ${P[0][2]}`,ponte:''};
    const dl=[],m=[];for(let i=0;i<n-1;i++)dl.push((P[i+1][2]-P[i][2])/(P[i+1][1]-P[i][1]));
    for(let i=0;i<n;i++)m.push(i===0?dl[0]:i===n-1?dl[n-2]:dl[i-1]*dl[i]<=0?0:(dl[i-1]+dl[i])/2);
    for(let i=0;i<n-1;i++){if(dl[i]===0){m[i]=m[i+1]=0;continue}const a=m[i]/dl[i],b=m[i+1]/dl[i],h=a*a+b*b;if(h>9){const t=3/Math.sqrt(h);m[i]=t*a*dl[i];m[i+1]=t*b*dl[i]}}
    for(let i=0;i<n-1;i++){const[k0,x0,y0]=P[i],[k1,x1,y1]=P[i+1],h=(x1-x0)/3;
     (k1-k0>1?ponte:cheio).push(`M${x0.toFixed(1)} ${y0.toFixed(1)}C${(x0+h).toFixed(1)} ${(y0+m[i]*h).toFixed(1)} ${(x1-h).toFixed(1)} ${(y1-m[i+1]*h).toFixed(1)} ${x1.toFixed(1)} ${y1.toFixed(1)}`)}
    return{cheio:cheio.join(''),ponte:ponte.join('')}};
   let temPonte=false;
   let g='';
   [[75,'Ótima'],[50,'Boa'],[25,'Abaixo'],[0,'Crítica']].forEach(([v,t],i)=>{const yy=y(v);
    g+=`<line x1="${L}" x2="${L+iw}" y1="${yy}" y2="${yy}" stroke="currentColor" stroke-opacity="${v===50?.28:.12}" ${v===50?'stroke-dasharray="4 4"':''}/>`;
    g+=`<text x="${L-6}" y="${yy+4}" text-anchor="end" font-size="11" fill="currentColor" fill-opacity=".6">${v}</text>`;
    g+=`<text x="${L+iw+8}" y="${y(Math.min(100,v+12.5))+4}" font-size="11" fill="currentColor" fill-opacity=".6">${t}</text>`});
   const passo=Math.max(1,Math.ceil(nd/16));
   o.dias.forEach((d,k)=>{if(k%passo===0||k===nd-1)g+=`<text x="${x(k)}" y="${H-10}" text-anchor="middle" font-size="11" fill="currentColor" fill-opacity=".6">${esc(d.lab.slice(0,5))}</text>`});
   if(band){const ps=band.map((a,k)=>a&&[k,a]).filter(Boolean);
    if(ps.length>1)g+=`<path d="M${ps.map(([k,a])=>x(k).toFixed(1)+' '+y(a[1]).toFixed(1)).join('L')}L${[...ps].reverse().map(([k,a])=>x(k).toFixed(1)+' '+y(a[0]).toFixed(1)).join('L')}Z" fill="${pal[0]}" fill-opacity=".14" stroke-linejoin="round"/>`}
   if(st.hl&&!series.some(s=>s.n===st.hl))st.hl='';
   series.forEach((s,i)=>{const c=curva(s.v);if(c.ponte)temPonte=true;
    g+=`<g class="pt-s" data-s="${i}"><path d="${c.cheio}" fill="none" stroke="${s.cor}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" ${s.dash?'stroke-dasharray="5 4"':''}/>`+
     (c.ponte?`<path d="${c.ponte}" fill="none" stroke="${s.cor}" stroke-width="1.5" stroke-opacity=".55" stroke-dasharray="1 5" stroke-linecap="round"/>`:'')+'</g>'});
   g+=`<line class="pt-x" x1="0" x2="0" y1="${T}" y2="${T+ih}" stroke="currentColor" stroke-opacity=".35" visibility="hidden"/><g class="pt-dots"></g>`;
   g+=`<rect x="${L}" y="${T}" width="${iw}" height="${ih}" fill="transparent" class="pt-hit"/>`;
   const leg=series.map((s,i)=>`<span class="pt-lg${series.length>1&&!s.dash?' pt-click':''}${st.hl===s.n?' on':''}" data-i="${i}"><i style="background:${s.dash?'transparent':s.cor};border-top:${s.dash?`2px dashed ${s.cor}`:'0'}"></i>${esc(s.n)}</span>`).join('')+(band?`<span class="pt-lg"><i style="background:${pal[0]};opacity:.25;height:10px"></i>metade do meio dos consultores (25% a 75%)</span>`:'')+(temPonte?`<span class="pt-lg pt-mf2"><i style="border-top:2px dotted currentColor;opacity:.6"></i>pontilhado = dias sem venda (linha só ligada)</span>`:'');
   const sl=(k,t,vals,cur,fmt=v=>v)=>`<label class="pt-f"><span>${t}</span><select data-pt="${k}"><option value="">Todos</option>${vals.map(v=>`<option value="${esc(v.id??v)}" ${String(v.id??v)===cur?'selected':''}>${esc(fmt(v))}</option>`).join('')}</select></label>`;
   const ult=series.map(s=>{const k=s.d.map((v,i)=>v!=null?i:-1).filter(i=>i>=0).pop();return k==null?null:{s,k,v:s.d[k]}}).filter(Boolean);
   const tab=`<details class="pt-tab"><summary>Ver em tabela</summary><div class="pt-tw"><table><thead><tr><th>Dia</th>${series.map(s=>`<th>${esc(s.n)}</th>`).join('')}</tr></thead><tbody>${o.dias.map((d,k)=>`<tr><td>${esc(d.lab)}</td>${series.map(s=>`<td>${f0(s.d[k])}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`;
   el.innerHTML=`<div class="pt-card"><div class="pt-hd"><h2>Performance por dia</h2><p>Nota de 0 a 100 de cada dia (mesma conta da coluna Performance, com os números do dia; pleno com 10 boletos)${st.mm?' · linha = média dos últimos 3 dias com venda':''} · ${st.loja?'um consultor por linha'+(fora>0?` (os 8 com mais boletos; ${fora} fora)`:'')+' · clique no nome para destacar':`média dos consultores ${filtrado?'do filtro':'da rede'} que venderam no dia`}${ult.length&&ult.length<=2?' · último dia: '+ult.map(u=>`${esc(u.s.n)} ${f0(u.v)} (${nivel(u.v)})`).join(' · '):''}</p></div>
    <div class="pt-body"><div class="pt-ch"><div class="pt-legs">${leg}</div><div class="pt-svgw"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Performance por dia dos consultores">${g}</svg><div class="pt-tip" hidden></div></div>${series.length&&series.every(s=>s.d.every(v=>v==null))?'<p class="pt-vazio">Sem consultores com venda neste filtro.</p>':''}</div>
    <aside class="pt-fs">${segModo}<div class="pt-f"><span>Linha</span><div class="pt-seg"><button data-mm="1" class="${st.mm?'on':''}">Média 3 dias</button><button data-mm="0" class="${st.mm?'':'on'}">Dia a dia</button></div></div>${filtrosHTML}</aside></div>${tab}</div>`;
   el.querySelectorAll('[data-mm]').forEach(b=>b.addEventListener('click',()=>{st.mm=b.dataset.mm==='1';draw()}));
   ligar();
   // destaque: clicar no nome da legenda fixa um consultor (os outros ficam apagados); passar o mouse destaca por um instante
   const hl=n=>{const i=series.findIndex(s=>s.n===n);el.querySelectorAll('.pt-s').forEach(gg=>{const on=i<0||+gg.dataset.s===i;gg.style.opacity=on?1:.15;gg.querySelector('path').setAttribute('stroke-width',i>=0&&on?3:2)})};
   hl(st.hl);
   el.querySelectorAll('.pt-click').forEach(sp=>{const n=series[+sp.dataset.i].n;
    sp.addEventListener('mouseenter',()=>hl(n));sp.addEventListener('mouseleave',()=>hl(st.hl));
    sp.addEventListener('click',()=>{st.hl=st.hl===n?'':n;draw()})});
   // hover: linha vertical no dia mais próximo + valores de cada série
   const svg=el.querySelector('svg'),tip=el.querySelector('.pt-tip'),xl=el.querySelector('.pt-x'),dots=el.querySelector('.pt-dots');
   const mv=ev=>{const r=svg.getBoundingClientRect(),px=(ev.clientX-r.left)/r.width*W,k=Math.max(0,Math.min(nd-1,Math.round((px-L)/(iw||1)*(nd-1))));
    xl.setAttribute('x1',x(k));xl.setAttribute('x2',x(k));xl.setAttribute('visibility','visible');
    dots.innerHTML=series.filter(s=>!st.hl||s.n===st.hl||s.dash).map(s=>s.v[k]==null?'':`<circle cx="${x(k)}" cy="${y(s.v[k])}" r="4.5" fill="${s.cor}" stroke="var(--card,#fff)" stroke-width="2"/>`).join('');
    const ls=series.map(s=>({s,v:s.d[k],m:s.v[k]})).filter(o=>!st.hl||o.s.n===st.hl||o.s.dash).sort((a,b)=>(b.v??-1)-(a.v??-1));
    tip.innerHTML=`<b>${esc(o.dias[k].lab)}</b>`+ls.map(({s,v,m})=>`<div><i style="background:${s.cor}"></i>${esc(s.n)}<span>${v==null?'sem venda':f0(v)+' · '+nivel(v)+(st.mm&&m!=null&&Math.round(m)!==Math.round(v)?` <small style="opacity:.65;font-weight:500">(3 dias ${f0(m)})</small>`:'')}</span></div>`).join('')+(band&&band[k]?`<div class="pt-mf">metade do meio: ${f0(band[k][0])} a ${f0(band[k][1])}${series[0].cnt?` · ${series[0].cnt[k]} consultores`:''}</div>`:series[0]&&series[0].cnt?`<div class="pt-mf">${series[0].cnt[k]} consultores com venda</div>`:'');
    tip.hidden=false;const tx=x(k)/W*r.width;tip.style.left=(tx>r.width*.6?tx-tip.offsetWidth-12:tx+12)+'px'};
   svg.addEventListener('mousemove',mv);svg.addEventListener('mouseleave',()=>{tip.hidden=true;xl.setAttribute('visibility','hidden');dots.innerHTML=''});
  };
  draw();
 }
 if(!document.getElementById('pt-css')){const s=document.createElement('style');s.id='pt-css';s.textContent=`
.pt-card{background:var(--card,#fff);border:1px solid var(--border,#e5e7eb);border-radius:16px;padding:18px 20px;margin-top:16px}
.pt-hd h2{font-size:18px;margin:0}.pt-hd p{margin:4px 0 0;font-size:12.5px;opacity:.75}
.pt-body{display:flex;gap:18px;margin-top:12px;align-items:flex-start}.pt-ch{flex:1;min-width:0}
.pt-svgw{position:relative}.pt-svgw svg{width:100%;height:auto;display:block;overflow:visible}
.pt-fs{width:190px;flex:none;display:flex;flex-direction:column;gap:10px}
.pt-f{display:flex;flex-direction:column;gap:4px;font-size:12px;font-weight:600}.pt-f span{opacity:.7}
.pt-f select{width:100%;padding:8px 10px;border-radius:10px;border:1px solid var(--border,#d1d5db);background:var(--card,#fff);color:inherit;font:inherit;font-weight:500}
.pt-legs{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;margin-bottom:6px}.pt-lg{display:inline-flex;align-items:center;gap:6px}
.pt-click{cursor:pointer;padding:2px 6px;margin:-2px -6px;border-radius:8px}.pt-click:hover,.pt-click.on{background:rgba(127,127,127,.16)}.pt-click.on{font-weight:700}
.pt-lg i{display:inline-block;width:16px;height:2px;border-radius:2px}
.pt-tip{position:absolute;top:8px;min-width:190px;max-width:280px;background:var(--card,#fff);border:1px solid var(--border,#d1d5db);border-radius:10px;padding:8px 10px;font-size:12px;box-shadow:0 6px 18px rgba(0,0,0,.18);pointer-events:none;z-index:5}
.pt-tip div{display:flex;align-items:center;gap:6px;margin-top:3px}.pt-tip div span{margin-left:auto;padding-left:10px;font-variant-numeric:tabular-nums;font-weight:600}
.pt-tip i{width:8px;height:8px;border-radius:50%;flex:none}.pt-tip .pt-mf{opacity:.7;font-size:11px;margin-top:6px}
.pt-seg{display:flex;border:1px solid var(--border,#d1d5db);border-radius:10px;overflow:hidden}.pt-seg button{flex:1;border:0;background:transparent;color:inherit;font:inherit;font-size:12px;font-weight:600;padding:7px 4px;cursor:pointer;opacity:.7}.pt-seg button.on{background:rgba(127,127,127,.18);opacity:1}
.pt-chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
.pt-chip{border:1px solid var(--border,#d1d5db);background:transparent;color:inherit;font:inherit;font-size:12px;font-weight:600;padding:5px 10px;border-radius:999px;cursor:pointer}.pt-chip b{margin-left:4px;font-variant-numeric:tabular-nums}.pt-chip.on{background:rgba(127,127,127,.2)}
.pt-chip.p-ruim,.pt-pf.p-ruim{border-color:#e5484d;color:#e5484d}.pt-chip.p-osc,.pt-pf.p-osc{border-color:#d9901b;color:#c47f10}.pt-chip.p-boa,.pt-pf.p-boa{border-color:#1f9d55;color:#1f9d55}.pt-chip.p-reg,.pt-pf.p-reg,.pt-chip.p-pou,.pt-pf.p-pou{opacity:.85}
.pt-chip.p-ruim.on{background:rgba(229,72,77,.14)}.pt-chip.p-osc.on{background:rgba(217,144,27,.16)}.pt-chip.p-boa.on{background:rgba(31,157,85,.14)}
.pt-lg i.pt-sq{width:11px;height:11px;border-radius:3px}
.pt-mw{position:relative;overflow:auto;max-height:560px;border:1px solid var(--border,#e5e7eb);border-radius:12px}
.pt-map{border-collapse:separate;border-spacing:0;width:100%;font-size:12px}
.pt-map th{position:sticky;top:0;background:var(--card,#fff);z-index:2;font-size:10.5px;font-weight:600;opacity:1;padding:6px 4px;border-bottom:1px solid var(--border,#e5e7eb);white-space:nowrap}
.pt-map th.pt-dd{width:15px;min-width:13px;padding:6px 0;text-align:center;font-weight:500;color:inherit}
.pt-map th.pt-r,.pt-map td.pt-r{text-align:right;padding:4px 8px;white-space:nowrap}
.pt-map th.pt-nm,.pt-map td.pt-nm{position:sticky;left:0;background:var(--card,#fff);z-index:1;text-align:left;padding:4px 10px;min-width:150px;max-width:190px}
.pt-map th.pt-nm{z-index:3}.pt-map td.pt-nm p{margin:0;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pt-map td.pt-nm small{opacity:.6;font-size:10.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block}
.pt-map td{border-bottom:1px solid rgba(127,127,127,.12)}
.pt-map td.pt-c{padding:2px 1px;width:15px}.pt-map td.pt-c i{display:block;height:20px;border-radius:3px}.pt-map td.pt-c:hover i{outline:2px solid currentColor;outline-offset:-1px}
.pt-map td.pt-r small{opacity:.6}.pt-sort{cursor:pointer;user-select:none}
.pt-pf{display:inline-block;border:1px solid var(--border,#d1d5db);border-radius:999px;padding:2px 8px;font-size:11px;font-weight:700}
.pt-up{color:#1f9d55}.pt-dn{color:#e5484d}.pt-mu{opacity:.55}
.pt-nota{font-size:11.5px;opacity:.65;margin:8px 0 0;line-height:1.45}
.pt-vazio{font-size:13px;opacity:.7;text-align:center;margin:8px 0 0}
.pt-tab{margin-top:10px;font-size:12.5px}.pt-tab summary{cursor:pointer;opacity:.75}.pt-tw{overflow:auto;max-height:320px;margin-top:6px}
.pt-tab table{border-collapse:collapse;width:100%}.pt-tab th,.pt-tab td{padding:4px 8px;text-align:right;border-bottom:1px solid var(--border,#e5e7eb);white-space:nowrap}.pt-tab th:first-child,.pt-tab td:first-child{text-align:left}
@media (max-width:760px){.pt-body{flex-direction:column-reverse}.pt-fs{width:100%}}`;document.head.appendChild(s)}
 window.PerfTemporal={mount,notas};
})();
