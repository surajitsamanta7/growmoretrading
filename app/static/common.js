'use strict';
window.GMT = (() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const cookie = name => document.cookie.split('; ').find(x => x.startsWith(name + '='))?.split('=').slice(1).join('=') || '';
  let csrfPromise;
  async function ensureCSRF() {
    if (cookie('gmt_csrf')) return;
    csrfPromise ||= fetch('/api/auth/csrf', {credentials:'same-origin', cache:'no-store'}).then(r => {if(!r.ok) throw Error('Unable to initialize a secure session.'); return r.json();}).finally(() => {csrfPromise = null;});
    await csrfPromise;
  }
  async function api(url, options = {}) {
    const method = options.method || 'GET';
    const headers = {...options.headers};
    if (!['GET','HEAD'].includes(method)) {
      await ensureCSRF();
      headers['X-CSRF-Token'] = cookie('gmt_csrf');
      headers['Content-Type'] = 'application/json';
    }
    const response = await fetch(url, {...options, headers, method, credentials:'same-origin', cache:'no-store',
       body:options.body === undefined ? undefined : JSON.stringify(options.body)});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = Array.isArray(data.detail) ? data.detail.map(x => `${x.loc?.slice(1).join('.') || 'Request'}: ${x.msg}`).join('\n') : data.detail;
      const error = Error(detail || `Request failed (${response.status}).`); error.status = response.status; throw error;
    }
    return data;
  }
  function formMessage(form, text, success = false) {const node = $('.form-message',form); node.textContent = text; node.classList.toggle('success',success); node.hidden = false;}
  async function submit(form, action) {
    const button = $('[type=submit]',form); const message = $('.form-message',form);
    if (message) message.hidden = true; if(button) button.disabled = true;
    try {await action();} catch(error) {formMessage(form,error.message);} finally {if(button) button.disabled = false;}
  }
  let toastTimer;
  function toast(text,error=false) {const node=$('#toast'); node.textContent=text; node.classList.toggle('error',error); node.hidden=false; clearTimeout(toastTimer); toastTimer=setTimeout(()=>node.hidden=true,6000);}
  function tokenFromFragment() {const token=new URLSearchParams(location.hash.slice(1)).get('token') || ''; if(location.hash) history.replaceState(null,'',location.pathname); return token;}
  function money(value, currency='INR') {return value === null || value === undefined ? '--' : new Intl.NumberFormat('en-IN',{style:'currency',currency,maximumFractionDigits:2}).format(Number(value));}
  function number(value, places=2) {return value === null || value === undefined ? '--' : Number(value).toLocaleString('en-IN',{minimumFractionDigits:places,maximumFractionDigits:places});}
  function dateTime(value) {return value ? new Date(value).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}) : '--';}
  const status = value => `<span class="status ${esc(value)}">${esc(value.replaceAll('_',' '))}</span>`;
  async function me() {try{return await api('/api/auth/me');}catch(error){if(error.status!==401)toast(error.message,true);return null;}}
  async function requireRole(role) {const user=await me(); if(!user){location.replace('/login');return null;} if(user.role!==role){location.replace(user.role==='admin'?'/admin':'/app');return null;} return user;}
  document.addEventListener('DOMContentLoaded',async()=>{
    $('#logout')?.addEventListener('click',async()=>{try{await api('/api/auth/logout',{method:'POST',body:{}});location.href='/login';}catch(error){toast(error.message,true);}});
    if(['dashboard','admin'].includes(document.body.dataset.page)) {
      const user=await me(); if(user){document.querySelectorAll('.public-link').forEach(n=>n.hidden=true);document.querySelectorAll('.private-link').forEach(n=>n.hidden=false);document.querySelectorAll('.admin-link').forEach(n=>n.hidden=user.role!=='admin');const nav=$('#nav-user');nav.textContent=user.login_id;nav.hidden=false;}
    }
  });
  return {$,esc,api,formMessage,submit,toast,tokenFromFragment,money,number,dateTime,status,me,requireRole};
})();
