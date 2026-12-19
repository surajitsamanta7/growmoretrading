document.addEventListener('DOMContentLoaded',()=>{
  const { $,api,submit,formMessage }=GMT; const form=$('#request-form');
  form.addEventListener('submit',event=>{event.preventDefault();submit(form,async()=>{
    const data=Object.fromEntries(new FormData(form));data.consent=form.elements.consent.checked;
    const result=await api('/api/onboarding/requests',{method:'POST',body:data});form.reset();formMessage(form,result.message,true);
  });});
});
