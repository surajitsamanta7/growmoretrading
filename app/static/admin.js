'use strict';
document.addEventListener('DOMContentLoaded',async()=>{
 const {$,esc,api,toast,status,dateTime,requireRole}=GMT;if(!await requireRole('admin'))return;
 let selected=null;
 const empty=(cols,message)=>`<tr><td colspan="${cols}" class="empty">${esc(message)}</td></tr>`;
 async function details(id){
   const item=await api('/api/admin/applications/'+encodeURIComponent(id));selected=id;
   $('#review-empty').hidden=true;$('#review-content').hidden=false;
   $('#review-name').textContent=item.full_name;$('#review-contact').textContent=item.email+' / '+item.phone;$('#review-status').textContent=item.status;$('#review-message').textContent=item.message||'No additional message.';$('#review-note').value=item.review_note||'';
   const profile=item.demo_profile;
   $('#review-profile').innerHTML=profile?Object.entries(profile).map(([key,value])=>`<dt>${esc(key.replaceAll('_',' '))}</dt><dd>${esc(value)}</dd>`).join(''):'<dd>No demo profile submitted yet.</dd>';
   const actions=[];
   if(['REQUESTED','INVITED'].includes(item.status))actions.push(['invite',item.status==='INVITED'?'Reissue invitation':'Send invitation','']);
   if(item.status==='SUBMITTED')actions.push(['approve','Approve demo profile','']);
   if(['REQUESTED','INVITED','SUBMITTED'].includes(item.status))actions.push(['reject','Reject','danger']);
   if(item.activation_pending)actions.push(['reissue-activation','Reissue activation','secondary']);
   $('#review-actions').innerHTML=actions.map(([action,label,klass])=>`<button class="button ${klass}" data-action="${action}">${label}</button>`).join('')||'<p class="muted">No pending actions.</p>';
 }
 async function refresh(){
   const [summary,applications,mail,activity]=await Promise.all([api('/api/admin/summary'),api('/api/admin/applications?status='+encodeURIComponent($('#application-filter').value)),api('/api/admin/mail'),api('/api/admin/activity')]);
   $('#stat-requested').textContent=summary.applications.REQUESTED||0;$('#stat-submitted').textContent=summary.applications.SUBMITTED||0;$('#stat-approved').textContent=summary.applications.APPROVED||0;$('#stat-bus').textContent=summary.event_bus;$('#stat-pending').textContent=summary.pending_events+' event(s) awaiting publication';$('#mail-failed').textContent=summary.failed_mail+' FAILED';
   $('#application-rows').innerHTML=applications.items.map(x=>`<tr><td><strong>${esc(x.full_name)}</strong><small>${esc(x.email)}</small></td><td>${esc(dateTime(x.created_at))}</td><td>${status(x.status)}</td><td><button class="row-action" data-review="${esc(x.id)}">Review &rarr;</button></td></tr>`).join('')||empty(4,'No matching requests. Submit the request form on the public site.');
   $('#mail-rows').innerHTML=mail.items.map(x=>`<tr><td>${esc(x.recipient)}<small>${esc(x.subject)}</small></td><td>${status(x.status)}${x.last_error?'<small>'+esc(x.last_error)+'</small>':''}</td><td>${x.attempts}</td><td>${x.status==='FAILED'?`<button class="row-action" data-retry="${esc(x.id)}">Retry</button>`:'--'}</td></tr>`).join('')||empty(4,'No email jobs yet.');
   $('#activity-list').innerHTML=activity.items.map(x=>`<div class="activity-item"><strong>${esc(x.type)}</strong><small>${esc(dateTime(x.created_at))}</small></div>`).join('')||'<p class="empty">Events appear after the worker publishes them and the consumer processes them.</p>';
 }
 $('#application-rows').addEventListener('click',async e=>{const button=e.target.closest('[data-review]');if(button)try{await details(button.dataset.review);}catch(error){toast(error.message,true);}});
 $('#review-actions').addEventListener('click',async e=>{const button=e.target.closest('[data-action]');if(!button||!selected)return;const action=button.dataset.action;if(['approve','reject','reissue-activation'].includes(action)&&!confirm('Confirm this administrator action? It will queue an email.'))return;
   document.querySelectorAll('#review-actions button').forEach(b=>b.disabled=true);
   try{const body=['approve','reject'].includes(action)?{note:$('#review-note').value}:{};const result=await api(`/api/admin/applications/${encodeURIComponent(selected)}/${action}`,{method:'POST',body});toast(result.message);await details(selected);await refresh();}catch(error){toast(error.message,true);document.querySelectorAll('#review-actions button').forEach(b=>b.disabled=false);}
 });
 $('#mail-rows').addEventListener('click',async e=>{const button=e.target.closest('[data-retry]');if(!button)return;button.disabled=true;try{const result=await api(`/api/admin/mail/${encodeURIComponent(button.dataset.retry)}/retry`,{method:'POST',body:{}});toast(result.message);await refresh();}catch(error){toast(error.message,true);button.disabled=false;}});
 $('#refresh-admin').addEventListener('click',()=>refresh().catch(error=>toast(error.message,true)));$('#application-filter').addEventListener('change',()=>refresh().catch(error=>toast(error.message,true)));
 await refresh().catch(error=>toast(error.message,true));
 const timer=setInterval(()=>{if(!document.hidden)refresh().catch(error=>{if(error.status===401){clearInterval(timer);location.href='/login';}});},15000);
});
