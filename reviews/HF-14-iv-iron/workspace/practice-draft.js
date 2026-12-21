/* Practice only: opt-in draft for a single tab and exact reviewed source version. */
(()=>{
  'use strict';
  const form=document.querySelector('[data-practice-scope]'), panel=document.querySelector('#practice-draft-panel');
  if(!form||!panel)return;
  const check=panel.querySelector('input'),clear=panel.querySelector('button'),msg=panel.querySelector('[role="status"]');
  const fields=[...form.querySelectorAll('select[data-decision][id],textarea[id$="-note"],[data-field] input[type="radio"],[data-field] input[type="text"][name$="-note"]')];
  const key='hf14-practice-draft/'+form.dataset.practiceScope;
  const valid=x=> x&&x.scope===form.dataset.practiceScope&&x.fields&&typeof x.fields==='object';
  const id=f=>f.id||f.name;
  let failed=false;
  const tell=t=>{msg.textContent=t;};
  const fail=()=>{failed=true;check.checked=false;check.disabled=true;tell('Draft recovery is unavailable in this tab. Export before leaving.');};
  function persist(){
    if(!check.checked||failed)return;
    try{
      const data=Object.create(null);
      for(const f of fields){
        if(f.type==='radio'){ if(f.checked)data[id(f)]=f.value; }
        else if(f.value)data[id(f)]=f.value.slice(0,350);
      }
      sessionStorage.setItem(key,JSON.stringify({scope:form.dataset.practiceScope,fields:data}));
      tell('Draft kept in this tab. Export for a durable copy.');
    }catch{fail();}
  }
  try{
    const raw=sessionStorage.getItem(key);
    if(raw){
      const d=JSON.parse(raw);
      if(valid(d)){
        for(const f of fields){
          const v=d.fields[id(f)];
          if(typeof v!=='string')continue;
          if(f.type==='radio')f.checked=f.value===v;
          else if(f.tagName==='SELECT'){ if([...f.options].some(o=>o.value===v))f.value=v; }
          else f.value=v.slice(0,350);
        }
        check.checked=true;
        tell('Recovered a practice draft from this tab. No checks have been submitted.');
      }else sessionStorage.removeItem(key);
    }
  }catch{fail();}
  check.addEventListener('change',()=>{
    if(check.checked){persist();return;}
    try{sessionStorage.removeItem(key);tell('Draft recovery is off. Export before closing or reloading.');}catch{fail();}
  });
  fieldEvents();
  function fieldEvents(){
    for(const f of fields){f.addEventListener('input',persist);f.addEventListener('change',persist);}
  }
  clear.addEventListener('click',()=>{
    for(const f of fields){if(f.type==='radio')f.checked=false;else f.value='';}
    if(!failed){try{sessionStorage.removeItem(key);}catch{fail();return;}}
    tell('Practice answers cleared from this tab.');
  });
  form.addEventListener('reset',()=>{
    try{sessionStorage.removeItem(key);tell('Practice answers cleared from this tab.');}catch{fail();}
  });
})();
