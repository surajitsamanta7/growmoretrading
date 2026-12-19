document.addEventListener('DOMContentLoaded',async()=>{
 const {$,api,submit,tokenFromFragment}=GMT;const token=tokenFromFragment(),form=$('#activate-form'),state=$('#link-status');
 if(!token){state.textContent='Open your complete activation link from the approval email.';return;}
 try{const context=await api('/api/auth/activation/context',{method:'POST',body:{token}});form.elements.login_id.value=context.login_id;form.hidden=false;state.textContent='Your one-time link is valid. Enter the temporary password from the same email.';}catch(error){state.textContent=error.message;return;}
 form.addEventListener('submit',e=>{e.preventDefault();submit(form,async()=>{const data=Object.fromEntries(new FormData(form));if(data.new_password!==data.confirm_password)throw Error('The new passwords do not match.');delete data.confirm_password;data.token=token;const result=await api('/api/auth/activate',{method:'POST',body:data});form.hidden=true;state.textContent=result.message;$('#login-after-activate').hidden=false;});});
});
