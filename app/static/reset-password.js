document.addEventListener('DOMContentLoaded',()=>{
 const {$,api,submit,tokenFromFragment}=GMT;const token=tokenFromFragment(),form=$('#reset-form'),state=$('#link-status');
 if(!token){form.hidden=true;state.hidden=false;state.textContent='Open the complete password-reset link from your email.';return;}
 form.addEventListener('submit',e=>{e.preventDefault();submit(form,async()=>{const data=Object.fromEntries(new FormData(form));if(data.new_password!==data.confirm_password)throw Error('The passwords do not match.');delete data.confirm_password;data.token=token;const result=await api('/api/auth/password-reset/complete',{method:'POST',body:data});form.hidden=true;state.hidden=false;state.textContent=result.message;$('#login-after-reset').hidden=false;});});
});
