(()=>{'use strict';
const q=(tag,cls)=>{const e=document.createElement(tag);if(cls)e.className=cls;return e};
const dlg=q('dialog','hfzoom-dialog');dlg.setAttribute('aria-labelledby','hf14-zoom-title');
const heading=q('h2');heading.id='hf14-zoom-title';heading.textContent='Enlarged source evidence';
const close=q('button','hfzoom-button');close.type='button';close.textContent='Close enlargement';
const pan=q('div','hfzoom-pan');pan.tabIndex=0;pan.setAttribute('role','region');pan.setAttribute('aria-label','Enlarged source. Swipe or use arrow keys to pan if needed.');
dlg.append(heading,close,pan);document.body.append(dlg);
let opener=null;
close.addEventListener('click',()=>dlg.close());
dlg.addEventListener('close',()=>{pan.replaceChildren();opener?.focus({preventScroll:true});opener=null});
dlg.addEventListener('click',ev=>{if(ev.target===dlg){const r=dlg.getBoundingClientRect();if(ev.clientX<r.left||ev.clientX>r.right||ev.clientY<r.top||ev.clientY>r.bottom)dlg.close()}});
const native=(el)=>{const p=q('p','hfzoom-native');const v=q('mark');v.textContent=el.textContent.trim();p.append(v);return p};
function clone(el,visual){if(!visual)return native(el);const node=el.cloneNode(true);for(const n of [node,...node.querySelectorAll('[id]')])n.removeAttribute('id');let w=el.getBoundingClientRect().width||190;node.style.setProperty('--hfzoom-width',Math.min(1100,Math.max(420,w*1.8))+'px');return node}
const targets=[...document.querySelectorAll('img[src^="data:image"],svg[role="img"]')].filter(el=>el.tagName==='IMG'||el.querySelector('image[href^="data:image"]')).map(el=>[el,true]);
for(const el of document.querySelectorAll('.proof > .evidence,.trace .source mark,.trace div > mark'))if(!targets.some(([n])=>n.contains(el)))targets.push([el,false]);
let active=null;
function hide(){if(active){active.hidden=true;active.firstElementChild.replaceChildren();active=null}}
document.addEventListener('keydown',ev=>{if(ev.key==='Escape'&&active&&!dlg.open){hide();ev.preventDefault()}});
for(const [el,visual] of targets){
 if(el.closest('button,details'))continue;
 const anchor=el.closest('a')||el;const host=q('div','hfzoom-group');
 const button=q('button','hfzoom-button');button.type='button';button.textContent='Enlarge evidence';button.setAttribute('aria-haspopup','dialog');
 const name=(el.getAttribute('alt')||el.getAttribute('aria-label')||el.textContent.trim()).trim();button.setAttribute('aria-label','Enlarge evidence: '+name);
 const peek=q('div','hfzoom-peek');peek.hidden=true;peek.setAttribute('aria-hidden','true');const scroll=q('div','hfzoom-pan');peek.append(scroll);
 host.append(button,peek);anchor.after(host);
 const preview=(ev)=>{if(ev.pointerType!=='mouse'||dlg.open)return;if(active===peek)return;hide();scroll.replaceChildren(clone(el,visual));peek.hidden=false;active=peek};
 const unpreview=(ev)=>{const at=ev.relatedTarget;if(active===peek&&!(at instanceof Node&&(host.contains(at)||anchor.contains(at))))hide()};
 anchor.addEventListener('pointerenter',preview);anchor.addEventListener('pointerleave',unpreview);
 host.addEventListener('pointerenter',preview);host.addEventListener('pointerleave',unpreview);
 button.addEventListener('click',()=>{hide();opener=button;heading.textContent=visual?'Enlarged source crop':'Enlarged marked source field';pan.replaceChildren(clone(el,visual));dlg.showModal();close.focus()});
}
})();