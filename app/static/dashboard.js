'use strict';
document.addEventListener('DOMContentLoaded',async()=>{
 const {$,esc,api,submit,formMessage,toast,money,number,dateTime,status,requireRole}=GMT;
 if(!await requireRole('user'))return;
 let state=null, selected='RELIANCE', socket=null, stopped=false, pendingKey=null, pendingPayload=null, reconnectTimer=null;
 const samples=new Map(), form=$('#order-form');
 const empty=(cols,text)=>`<tr><td colspan="${cols}" class="empty">${esc(text)}</td></tr>`;
 const sign=value=>Number(value)<0?'negative':'positive';
 const instrument=symbol=>state?.instruments.find(x=>x.symbol===symbol);
 if(document.body.dataset.marketProvider==='http')$('#market-notice').textContent='External quote gateway enabled. Quote source, freshness, and delay flags are shown. All orders are still paper-only. INR equities only for execution.';
 $('#ai-mode').textContent=document.body.dataset.aiProvider==='openai'?'Optional AI is enabled. Clicking Explain sends only this predefined educational topic to OpenAI, not your identity or portfolio.':'Offline guide enabled. No model calls or API charges.';
 function renderMarket(){
   if(!state)return;const filter=$('#segment-filter').value;
   const rows=state.instruments.filter(x=>filter==='ALL'||x.segment===filter);
   $('#market-rows').innerHTML=rows.map(x=>{const q=x.quote;return `<tr class="${x.symbol===selected?'selected-row':''}"><td><button class="symbol-button" data-symbol="${esc(x.symbol)}">${esc(x.symbol)}<small>${esc(x.name)}</small></button></td><td><strong>${q?number(q.last):'Unavailable'}</strong><small>${esc(x.currency)} ${q?.stale?' / STALE':q?.is_delayed?' / DELAYED':''}</small></td><td class="${q?sign(q.change_pct):''}">${q?number(q.change_pct)+'%':'--'}</td><td>${q?number(q.bid)+' / '+number(q.ask):'--'}</td><td><span class="badge ${x.paper_tradable?'green':''}">${x.paper_tradable?'PAPER':'REFERENCE'}</span></td></tr>`;}).join('')||empty(5,'No matching instruments.');
 }
 function renderOrders(){
   if(!state)return;const filter=$('#order-filter').value;
   $('#order-count').textContent=state.orders.length;
   $('#order-rows').innerHTML=state.orders.filter(x=>filter==='ALL'||x.status===filter).map(x=>`<tr><td>${esc(dateTime(x.created_at))}</td><td><strong>${esc(x.symbol)}</strong><small>${esc(x.id.slice(0,8))}</small></td><td class="${x.side==='BUY'?'positive':'negative'}">${esc(x.side)}</td><td>${esc(x.order_type)}</td><td>${x.quantity}</td><td>${number(x.limit_price)}</td><td>${number(x.fill_price)}</td><td>${status(x.status)}</td><td><div class="row-actions">${x.status==='BOOKED'?`<button class="row-action" data-action="activate" data-id="${esc(x.id)}">Activate</button>`:''}${['OPEN','BOOKED'].includes(x.status)?`<button class="row-action" data-action="cancel" data-id="${esc(x.id)}">Cancel</button>`:'--'}</div></td></tr>`).join('')||empty(9,'No orders here yet. Place a paper order using the ticket.');
 }
 function renderChart(){
   const item=instrument(selected);if(!item)return;const q=item.quote;
   $('#chart-title').textContent=item.symbol;$('#chart-price').textContent=q?money(q.last,item.currency):'--';$('#chart-source').textContent=q?(q.source+(q.stale?' / STALE':q.is_delayed?' / DELAYED':'')):'FEED UNAVAILABLE';
   $('#contract-detail').textContent=item.paper_tradable?'Paper equity execution. Session quote samples only.':`REFERENCE ONLY | ${item.segment} | Maturity: ${item.maturity_date||'Not applicable'} | ${item.description}`;
   drawChart();
 }
 function drawChart(){
   const canvas=$('#price-chart'),ctx=canvas.getContext('2d');if(!ctx)return;
   const width=canvas.clientWidth,height=175,dpr=window.devicePixelRatio||1;canvas.width=width*dpr;canvas.height=height*dpr;ctx.scale(dpr,dpr);ctx.clearRect(0,0,width,height);
   const data=samples.get(selected)||[];ctx.font='10px Arial';ctx.fillStyle='#85958a';
   if(data.length<2){ctx.fillText('Waiting for session price samples...',14,80);return;}
   const values=data.map(x=>x.price),low=Math.min(...values),high=Math.max(...values),pad=Math.max((high-low)*.25,high*.0002),min=low-pad,max=high+pad;
   const left=12,right=width-65,top=15,bottom=145,px=i=>left+(right-left)*i/(data.length-1),py=v=>bottom-(v-min)/(max-min)*(bottom-top);
   ctx.strokeStyle='#edf1eb';ctx.lineWidth=1;
   for(let i=0;i<4;i++){const y=top+(bottom-top)*i/3;ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(right,y);ctx.stroke();ctx.fillStyle='#8c9b91';ctx.fillText(number(max-(max-min)*i/3),right+9,y+3);}
   const gradient=ctx.createLinearGradient(0,top,0,bottom);gradient.addColorStop(0,'rgba(111,170,99,0.22)');gradient.addColorStop(1,'rgba(111,170,99,0)');
   ctx.beginPath();ctx.moveTo(px(0),bottom);data.forEach((x,i)=>ctx.lineTo(px(i),py(x.price)));ctx.lineTo(px(data.length-1),bottom);ctx.closePath();ctx.fillStyle=gradient;ctx.fill();
   ctx.beginPath();data.forEach((x,i)=>i?ctx.lineTo(px(i),py(x.price)):ctx.moveTo(px(i),py(x.price)));ctx.strokeStyle='#4d9568';ctx.lineWidth=2;ctx.stroke();
   ctx.fillStyle='#84988a';ctx.fillText(new Date(data[0].time).toLocaleTimeString(),left,168);ctx.fillText(new Date(data.at(-1).time).toLocaleTimeString(),Math.max(left,right-60),168);
 }
 function estimate(){
   const type=form.elements.order_type.value,field=form.elements.limit_price;
   $('#limit-price-label').hidden=type==='MARKET';field.required=type==='LIMIT';
   $('#order-help').textContent=type==='MARKET'?'Fills at the available simulated ask for buys, or bid for sells.':type==='LIMIT'?'Fills only at your limit price or better. Open orders reserve cash or holdings.':'BOOK is a parked draft. Nothing is reserved or executed until you activate it. Add a limit to activate as LIMIT, or leave blank for MARKET.';
   const item=instrument(form.elements.symbol.value),q=item?.quote,side=form.elements.side.value;
   const price=type!=='MARKET'&&field.value?Number(field.value):q?Number(side==='BUY'?q.ask:q.bid):null;
   $('#order-estimate').textContent=price===null?'--':money(price*Number(form.elements.quantity.value||0));
   $('#place-order').textContent=type==='BOOK'?'Save booked draft':'Place paper order';
 }
 function render(data){
   state=data;const a=data.account;
   $('#metric-equity').textContent=money(a.equity);$('#metric-cash').textContent=money(a.available_cash);$('#metric-reserved').textContent='Reserved: '+money(a.reserved_cash);
   for(const [id,value] of [['unrealized',a.unrealized_pnl],['realized',a.realized_pnl]]){const node=$('#metric-'+id);node.textContent=money(value);node.classList.toggle('negative',Number(value)<0);node.classList.toggle('positive',Number(value)>=0);}
   $('#server-time').textContent=new Date(data.server_time).toLocaleTimeString();
   if(!form.elements.symbol.options.length){form.elements.symbol.innerHTML='<option value="">Choose a paper equity</option>'+data.instruments.filter(x=>x.paper_tradable).map(x=>`<option value="${esc(x.symbol)}">${esc(x.symbol)}</option>`).join('');form.elements.symbol.value=selected;}
   for(const item of data.instruments){if(!item.quote||item.quote.stale)continue;const points=samples.get(item.symbol)||[];if(points.at(-1)?.time!==item.quote.as_of){points.push({time:item.quote.as_of,price:Number(item.quote.last)});if(points.length>80)points.shift();samples.set(item.symbol,points);}}
   renderMarket();renderChart();renderOrders();estimate();
   $('#holdings-rows').innerHTML=data.holdings.map(x=>`<tr><td><strong>${esc(x.symbol)}</strong></td><td>${x.quantity} / ${x.available_quantity}</td><td>${money(x.average_cost)}</td><td>${money(x.market_value)}</td><td class="${sign(x.unrealized_pnl)}">${money(x.unrealized_pnl)}</td></tr>`).join('')||empty(5,'Your holdings will appear after a paper buy order fills.');
   $('#settlement-rows').innerHTML=data.settlements.map(x=>`<tr><td>${esc(x.order_id.slice(0,8))}</td><td>${esc(x.due_date)}</td><td>${money(x.amount)}</td><td>${status(x.status)}</td></tr>`).join('')||empty(4,'Filled orders create illustrative settlement entries.');
   $('#contract-rows').innerHTML=data.instruments.filter(x=>!x.paper_tradable).map(x=>`<tr><td>${esc(x.symbol)}</td><td>${esc(x.segment)}</td><td>${esc(x.maturity_date||'--')}</td><td>${x.strike?number(x.strike)+' / '+esc(x.option_right||''):'--'}</td><td>${esc(x.currency)}</td></tr>`).join('');
 }
 async function refresh(){try{render(await api('/api/trading/snapshot'));}catch(error){if(error.status===401){stopped=true;socket?.close();location.replace('/login');}else toast(error.message,true);}}
 function connect(){
   if(stopped)return;socket=new WebSocket(`${location.protocol==='https:'?'wss':'ws'}://${location.host}/ws/trading`);
   socket.onopen=()=>{$('#connection-status').textContent='Streaming';$('#connection-dot').classList.remove('negative');};
   socket.onmessage=event=>{try{render(JSON.parse(event.data));}catch(error){toast('Unable to display a market update.',true);}};
   socket.onclose=()=>{if(stopped)return;$('#connection-status').textContent='Reconnecting';refresh();clearTimeout(reconnectTimer);reconnectTimer=setTimeout(connect,10000);};
   socket.onerror=()=>{$('#connection-status').textContent='Connection interrupted';};
 }
 $('#segment-filter').addEventListener('change',renderMarket);$('#order-filter').addEventListener('change',renderOrders);
 $('#market-rows').addEventListener('click',e=>{const button=e.target.closest('[data-symbol]');if(!button)return;selected=button.dataset.symbol;const item=instrument(selected);form.elements.symbol.value=item?.paper_tradable?selected:'';renderMarket();renderChart();estimate();});
 form.elements.symbol.addEventListener('change',()=>{if(form.elements.symbol.value){selected=form.elements.symbol.value;renderMarket();renderChart();}estimate();});
 form.addEventListener('input',estimate);form.addEventListener('change',estimate);
 form.addEventListener('submit',e=>{e.preventDefault();submit(form,async()=>{
   const data={symbol:form.elements.symbol.value,side:form.elements.side.value,order_type:form.elements.order_type.value,quantity:Number(form.elements.quantity.value),limit_price:null};
   if(data.order_type!=='MARKET'&&form.elements.limit_price.value)data.limit_price=form.elements.limit_price.value;
   const payload=JSON.stringify(data);if(payload!==pendingPayload||!pendingKey){pendingPayload=payload;pendingKey=crypto.randomUUID();}
   const result=await api('/api/orders',{method:'POST',headers:{'Idempotency-Key':pendingKey},body:data});pendingKey=null;pendingPayload=null;
   formMessage(form,`Order ${result.order.id.slice(0,8)}: ${result.order.status}${result.replayed?' (previous result recovered)':''}.`,true);await refresh();
 });});
 $('#order-rows').addEventListener('click',async e=>{const button=e.target.closest('[data-action]');if(!button)return;const action=button.dataset.action;if(action==='activate'&&!confirm('Activate this booked paper order now? Cash and holdings will be checked again.'))return;button.disabled=true;try{await api(`/api/orders/${encodeURIComponent(button.dataset.id)}/${action}`,{method:'POST',body:{}});toast(action==='cancel'?'Paper order cancelled.':'Booked draft activated.');await refresh();}catch(error){toast(error.message,true);}finally{button.disabled=false;}});
 document.querySelectorAll('[data-tab]').forEach(button=>button.addEventListener('click',()=>{document.querySelectorAll('[data-tab]').forEach(b=>{b.setAttribute('aria-selected',b===button?'true':'false');$('#'+b.dataset.tab+'-panel').hidden=b!==button;});}));
 $('#ask-ai').addEventListener('click',async()=>{const button=$('#ask-ai'),answer=$('#ai-answer');button.disabled=true;answer.hidden=false;answer.textContent='Preparing explanation...';try{const result=await api('/api/ai/explain',{method:'POST',body:{topic:$('#ai-topic').value}});answer.textContent=result.label+'\n\n'+result.text;}catch(error){answer.textContent=error.message;}finally{button.disabled=false;}});
 window.addEventListener('resize',drawChart);window.addEventListener('beforeunload',()=>{stopped=true;clearTimeout(reconnectTimer);socket?.close();});
 await refresh();connect();
});
