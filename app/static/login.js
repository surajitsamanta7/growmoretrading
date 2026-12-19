document.addEventListener('DOMContentLoaded',()=>{
 const {$,api,submit,formMessage}=GMT;const form=$('#login-form');
 form.addEventListener('submit',e=>{e.preventDefault();submit(form,async()=>{const result=await api('/api/auth/login',{method:'POST',body:Object.fromEntries(new FormData(form))});location.href=result.user.role==='admin'?'/admin':'/app';});});
 const reset=$('#reset-request-form');reset.addEventListener('submit',e=>{e.preventDefault();submit(reset,async()=>{const result=await api('/api/auth/password-reset/request',{method:'POST',body:Object.fromEntries(new FormData(reset))});formMessage(reset,result.message,true);});});
});
