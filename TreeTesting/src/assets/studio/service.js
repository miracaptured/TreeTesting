// Loaded after the same editor and renderer as the offline Studio build.
;(() => {
 const send=(action,body)=>parent.postMessage({channel:'ia-studio',action,body},'*')
 const kinds=['desktop','phone','tablet']
 const bar=document.createElement('div')
 bar.className='flex'
 bar.style.cssText='max-width:1180px;margin:auto;padding:12px;flex-wrap:wrap'
 const css=document.createElement('style')
 css.textContent='nav,#sourceData{display:none!important} body{padding-top:0} @media print{body>div.flex,button{display:none!important}}'
 document.head.append(css)
 document.body.prepend(bar)
 const status=document.createElement('span')
 status.setAttribute('role','alert')
 function button(text,fn,id,primary=false){
   const b=document.createElement('button')
   b.id=id;b.className=primary?'btn':'btn light';b.textContent=text;b.onclick=fn
   bar.append(b);return b
 }
 function message(text){
   document.body.inert=false
   el('pages').innerHTML='<div class="small"><h1></h1></div>'
   el('pages').querySelector('h1').textContent=text
 }
 el('sourceData').value='mine'
 let role, pending=false, retry
 const originalShow=show
 show=n=>{
   originalShow(n)
   bar.hidden=n===3
   if(el('backEditor'))el('backEditor').hidden=n===2
   for(const id of ['draft','publish','exampleStudy'])if(el(id))el(id).hidden=n!==2
 }
 function edit(initial){
   const sample=structuredClone(groups)
   const doc=initial?.doc
   policy=doc?.rules||{}
   groups=doc?.groups||[newGroup('Раздел 1')]
   el('studyName').value=doc?.name||''
   el('studyDesc').value=doc?.description||''
   kinds.forEach((v,i)=>el('device'+i).checked=!doc||doc.devices.includes(v))
   for(const g of groups){
     for(const id of [g.sid,...g.tasks.map(b=>b.uid)])seq=Math.max(seq,+id.slice(1))
   }
   for(const b of authorItems()){openForm(b);stash()}
   renderStudy()
   button('К заданиям',()=>go(2),'backEditor')
   if(!doc)button('Пример магазина',()=>{
     if(authorItems().length&&!confirm('Заменить задания примером магазина?'))return
     groups=structuredClone(sample);policy={};el('studyName').value='Навигация магазина'
     renderStudy();send('dirty')
   },'exampleStudy')
   function save(published){
     stash()
     const name=clean(el('studyName').value)
     if(!name){el('studyName').focus();status.textContent='Укажите название исследования.';return}
     const devices=kinds.filter((v,i)=>checked('device'+i))
     if(!devices.length){status.textContent='Выберите устройство.';return}
     if(published){
       const items=listBlocks(),bad=items.find(b=>b.issue)
       if(!items.length){status.textContent='Добавьте хотя бы одно задание.';return}
       if(bad){renderStudy(bad.uid,true);el('notice').textContent=bad.issue;return}
       if(validation(items)>=0){logicOpen();status.textContent='Проверьте переходы.';return}
     }
     const snapshot=structuredClone(groups)
     for(const b of snapshot.flatMap(g=>g.tasks)){delete b.cfg;delete b.issue}
     document.body.inert=true
     send('save',{version:initial?.version,doc:{name,description:el('studyDesc').value,
       devices,published,groups:snapshot,rules:policy}})
   }
   if(!initial?.locked){
     button('Сохранить черновик',()=>save(false),'draft')
     button('Сохранить и открыть по коду',()=>save(true),'publish',true)
     for(const event of ['input','change','drop','click'])el('studyBuilder').addEventListener(event,e=>{
       if(event!=='click'||e.target.closest('button'))send('dirty')
     })
   }else{
     status.textContent='Уже есть ответы. Чтобы внести изменения, создайте копию в кабинете.'
     status.textContent+=' Здесь можно проверить сценарий без сохранения.'
   }
   show(2)
 }
 // Print a compact summary of the active route cohort. Avoid printing scroll containers.
 function printSummary(data){
   let sheet=el('printStudy')
   if(!sheet){
     sheet=document.createElement('article')
     sheet.id='printStudy'
     document.body.append(sheet)
     css.textContent+=`
       #printStudy{display:none}
       @page{size:A4;margin:16mm}
       @media print{
         body > :not(#printStudy){display:none!important}
         body{background:white!important;margin:0!important;padding:0!important}
         #printStudy{display:block!important;color:#17172a;font:11pt/1.35 Arial,sans-serif;overflow-wrap:anywhere}
         #printStudy h1{font-size:19pt} #printStudy h2{font-size:14pt;margin:16pt 0 6pt;break-after:avoid}
         #printStudy table{width:100%;table-layout:fixed;border-collapse:collapse;font:10pt/1.3 Arial,sans-serif}
         #printStudy th,#printStudy td{position:static;min-width:0;white-space:normal;text-align:left;padding:5pt;border-bottom:1px solid #ccc}
         #printStudy tr{break-inside:avoid} #printStudy thead{display:table-header-group}
         #printStudy .stat{display:grid;grid-template-columns:42% 1fr 52pt;gap:10pt;align-items:center;padding:5pt 0;break-inside:avoid}
         #printStudy .stat strong{text-align:right}
         #printStudy .stat svg{width:100%;height:10pt}
         #printStudy .dendro{display:grid;grid-template-columns:58% 42%;font:10pt Arial,sans-serif}
         #printStudy .dendro div div{height:17px;line-height:17px;white-space:nowrap}
         #printStudy .dendro svg{width:100%;display:block}
         #printStudy p{font-size:10pt;margin:6pt 0}
         #printStudy .newPage{break-before:page}
       }`
   }
   function table(labels,rows,width=50){
     return '<table><thead><tr>'+labels.map((x,i)=>'<th'+(!i?' style="width:'+width+'%"':'')+'>'+esc(x)+'</th>').join('')+
       '</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(String(v))+'</td>').join('')+'</tr>').join('')+'</tbody></table>'
   }
   const answers=sourceRows().filter(a=>!a.skip)
   const counts=data.plan.map((task,j)=>{
     const n=status=>byRule.filter(x=>x.log[j].status===status).length
     return [task.q,n('Ответили'),n('Пропустили'),n('Не показано')]
   })
   function bars(rows,total){
     return rows.map(([name,n])=>'<div class="stat"><span>'+esc(name)+'</span>'+
       '<svg viewBox="0 0 100 10" preserveAspectRatio="none"><rect width="100" height="10" fill="#e6edf8"/>'+
       '<rect width="'+(100*n/total)+'" height="10" fill="#315dbc"/></svg><strong>'+n+' из '+total+'</strong></div>').join('')
   }
   // Reuse Studio's clustering, including tie breaking, leaf order and branch heights.
   function dendrogram(task,list){
     const cols=[...new Set(list.flatMap(x=>x.cats))]
     const matrix=task.cards.map((_,i)=>[...cols,null].map(c=>list.filter(r=>r.answer[i]===c).length))
     if(task.cards.length>100)return ''
     const box=document.createElement('div')
     box.innerHTML=clustering(task.cards,matrix)
     const svg=box.querySelector('svg')
     if(!svg)return '<p>'+esc(box.textContent)+'</p>'
     const labels=Array.from(box.querySelectorAll('[title]'),x=>x.title)
     const canvas=document.createElement('canvas').getContext('2d')
     canvas.font='10pt Arial'
     let pages=''
     for(let offset=0;offset<labels.length;offset+=48){
       const part=labels.slice(offset,offset+48)
       svg.setAttribute('viewBox','0 '+(offset*32)+' 290 '+part.length*32)
       svg.setAttribute('preserveAspectRatio','none')
       svg.setAttribute('height',part.length*17)
       svg.setAttribute('stroke-width','2.2')
       const names=part.map(label=>{
         const id=task.cards.indexOf(label)+1
         let line=id+'. '+label
         if(canvas.measureText(line).width>365){
           while(line.length&&canvas.measureText(line+'…').width>365)line=line.slice(0,-1)
           line+='…'
         }
         return '<div>'+esc(line)+'</div>'
       }).join('')
       pages+='<div class="newPage"><h2>Дендрограмма · '+(offset+1)+'–'+(offset+part.length)+' из '+labels.length+'</h2>'+
         '<p>Чем левее соединяются линии, тем похожее распределение карточек по группам. Номера соответствуют таблице. Карточки, которые никто не разложил, скрыты.</p>'+
         '<div class="dendro"><div>'+names+'</div>'+svg.outerHTML+'</div></div>'
     }
     return pages
   }
   let appendix=''
   let html='<h1>'+esc(data.doc.name)+'</h1><p>'+esc(el('routeChoose')?.selectedOptions[0]?.textContent||'Пока нет завершённых прохождений')+'</p>'+
     table(['Задание','Ответили','Пропустили','Не показано'],counts,46)
   for(const t of data.plan){
     const list=answers.filter(x=>x.uid===t.uid&&x.step!=='follow')
     if(!list.length||t.i===3)continue
     const heading='<h2>'+esc(t.q)+'</h2>'
     if(t.i===0){
       html+=heading+'<p>Ожидаемый ответ выбрали '+list.filter(x=>x.matched).length+' из '+list.length+'</p>'+
         bars(freq(list.map(x=>rawAnswer(x))),list.length)
     }
     if(t.i===1){
       appendix+='<div class="newPage">'+heading+'<p>Карточка и число ответов по группам</p>'+
         table(['Карточка','Группы'],t.cards.map((c,i)=>[(i+1)+'. '+c,freq(list.map(x=>x.answer[i]??'Без группы')).map(([g,n])=>g+' — '+n).join(', ')]),48)+'</div>'+dendrogram(t,list)
     }
     if(t.i===2){
       const options=rows=>bars([...new Set(rows.flatMap(x=>x.opts))].map(o=>[o,rows.filter(x=>[x.answer].flat().includes(o)).length]),rows.length)
       html+=heading+(t.multi?'<p>Можно выбрать несколько вариантов. Доли считаются среди ответивших.</p>':'')+options(list)
       const extra=answers.filter(x=>x.uid===t.uid&&x.step==='follow')
       if(extra.length)html+='<h2>'+esc(t.follow)+'</h2>'+options(extra)
     }
   }
   sheet.innerHTML=html+appendix
   window.print()
 }
 function analytics(data){
   if(!data.submissions.length){
     const pages=el('pages')
     pages.querySelectorAll('section').forEach(s=>s.classList.remove('active'))
     const empty=document.createElement('h1')
     empty.className='small'
     empty.textContent='Пока нет завершённых прохождений'
     pages.prepend(empty)
     if(data.plan.length){
       button('Все задания выборки в Excel',()=>exportAll(),'emptyExcel')
       button('Сводка по маршруту · Печать / PDF',()=>printSummary(data),'printSummary')
     }
     return
   }
   const tasks=new Map(data.plan.map(t=>[t.uid,t]))
   data.submissions.forEach(({answers,log},i)=>{
     for(const a of answers)mine.push({...a.followTask||tasks.get(a.uid),...a,id:i+1})
     const details=log.map(row=>{
       const p=data.doc.rules[row.uid]
       const n=/^Правило (\d+)$/.exec(row.why)
       const rule=n?p?.rules[Number(n[1])-1]:row.why.includes('услови')?p?.gate:null
       return rule?{...row,why:row.why+' · '+reason(rule,data.plan)}:row
     })
     storeRun(i+1,data.plan,data.doc.rules,details,ledger)
   })
   reportType=data.plan[0].i
   go(4)
   if(data.plan.some(t=>t.i===1))button('Карточки по строкам · Excel',()=>{
     const matrix=[['№ прохождения','Задание','Карточка','Статус','Группа']]
     for(const r of sourceRows().filter(a=>a.i===1)){
       if(r.skip)matrix.push([r.id,r.q,'','Задание пропущено',''])
       else r.cards.forEach((card,i)=>matrix.push([r.id,r.q,card,
         r.answer[i]==null?'Без группы':'В группе',r.answer[i]??'']))
     }
     excel(matrix,'Карточки')
   },'cardsXlsx')
   button('Сводка по маршруту · Печать / PDF',()=>printSummary(data),'printSummary')
 }
 const attempt=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')
 let version
 const answers=[]
 function request(){
   pending=true;document.body.inert=true
   send('step',{attempt,version,answers})
 }
 function participant(){
   show(3)
   el('question').textContent='Загружаем задание…'
   record=data=>{
     if(pending)return
     const {uid,step,order,group}=current
     answers.push({uid,step,group,order,events,skip:!!data.skip,answer:data.answer,cats:data.cats,
       comment:data.comment,seconds:Math.round((performance.now()-began)/1000)})
     request()
   }
   request()
 }
 function next(result){
   pending=false;document.body.inert=false
   if(result.done)return message('Спасибо! Ваши ответы сохранены.')
   if(result.blocked)return message('Для прохождения подойдёт устройство из списка — '+
     devices.filter((v,i)=>result.blocked.includes(kinds[i])).join(', ').toLowerCase()+'.')
   version=result.version
   flowActive=true;runPlan=[];runPolicy={};queue=[result.task];batch=answers
   el('studyDesc').value=result.description
   play()
   el('exitPreview').hidden=true
   el('progress').textContent='Задание '+(answers.length+1)
   el('next').textContent='Далее'
   el('question').tabIndex=-1;el('question').focus()
 }
 window.addEventListener('message',e=>{
   if(e.source!==parent||e.data?.channel!=='ia-host')return
   const {mode,initial,result,failure}=e.data
   if(failure){
     document.body.inert=false;bar.hidden=false;status.textContent=failure
     if(role==='participant'){
       el('pages').inert=true
       retry??=button('Повторить',request,'retry')
     }
   }else if(result&&role==='participant'){
     bar.hidden=true;next(result)
     el('pages').inert=false
   }else if(mode&&!role){
     role=mode
     if(role!=='participant')button('В кабинет',()=>send('dashboard'),'dashboard')
     bar.append(status)
     if(role==='edit')edit(initial)
     if(role==='report')analytics(initial)
     if(role==='participant')participant()
   }
 })
 el('pages').style.visibility='hidden'
 window.addEventListener('message',e=>{
   if(e.source===parent&&e.data?.channel==='ia-host')el('pages').style.visibility=''
 })
 send('ready')
})()
