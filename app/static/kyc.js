document.addEventListener('DOMContentLoaded',async()=>{
 const {$,api,submit,formMessage,tokenFromFragment}=GMT;const token=tokenFromFragment(),form=$('#kyc-form'),state=$('#link-status');
 if(!token){state.textContent='Open the full invitation link from your email. It must contain a one-use token.';return;}
 try{const context=await api('/api/onboarding/kyc/context',{method:'POST',body:{token}});state.textContent=`Invited email: ${context.email}. Use fictional profile information below.`;form.hidden=false;}catch(error){state.textContent=error.message;return;}
 $('#sample-profile').addEventListener('click',()=>{form.elements.full_name.value='Demo Applicant';form.elements.date_of_birth.value='1995-01-01';form.elements.address.value='123 Example Street, Demo City, Fictional State, 000000';});
 form.addEventListener('submit',e=>{e.preventDefault();submit(form,async()=>{const data=Object.fromEntries(new FormData(form));data.token=token;data.consent=form.elements.consent.checked;const result=await api('/api/onboarding/kyc',{method:'POST',body:data});form.hidden=true;state.textContent=result.message;});});
});
