"use strict";
const boardPreferences = new Map(), boardDrafts = new Map();
function simpleBoardMode() { if (boardPreferences.has('mode')) return boardPreferences.get('mode'); try { return localStorage.getItem('delivery.projectView') || 'board'; } catch { return 'board'; } }
function setSimpleBoardMode(mode) {
  try { localStorage.setItem('delivery.projectView', mode); } catch {}
  boardPreferences.set('mode', mode); state.simpleBoardRefs = null;
  if (mode === 'board') renderSimpleBoard(); else { renderLegacyProjectOverview(); mountBoardSwitcher($('detail')); }
}
function mountBoardSwitcher(container) {
  let control = container.querySelector('.board-view-switch'); if (control) return;
  control = node('div', 'board-view-switch'); control.setAttribute('role','group'); control.setAttribute('aria-label','Project view');
  for (const [mode, label] of [['board','Board'],['overview','Overview']]) {
    const button = node('button','button button-quiet',label); button.type='button'; button.setAttribute('aria-pressed',String((boardPreferences.get('mode') || simpleBoardMode())===mode));
    button.addEventListener('click',()=>setSimpleBoardMode(mode)); control.append(button);
  }
  container.prepend(control);
}
function boardWorking() { return Boolean(state.busy || state.taskRequest || state.job?.status === 'running'); }
function boardSaveDraft(refs) { boardDrafts.set(refs.project,{title:refs.title.value,notes:refs.notes.value,priority:refs.priority.value}); }
function buildSimpleBoard() {
  const project=state.project, panel=node('div','project-board'); panel.setAttribute('aria-label','Project task board');
  const heading=node('div','board-heading'); heading.append(node('h2','','Your work, at a glance'),node('p','','Capture an idea. Follow the work. Step in when you’re needed.')); panel.append(heading);
  const controls=node('div','board-controls'), filters=node('div','board-filters'); filters.setAttribute('role','group');filters.setAttribute('aria-label','Filter tasks');
  const all=node('button','button button-quiet','All tasks'), attention=node('button','button button-quiet','Needs you');all.type=attention.type='button';filters.append(all,attention);
  const searchLabel=node('label','board-search','Find a task'),search=node('input');search.type='search';search.placeholder='Search tasks…';searchLabel.append(search);controls.append(filters,searchLabel);panel.append(controls);
  const profile=node('div','board-profile'); const profileText=node('p','', 'Project checks need review before you start planning. You can still add ideas.');const profileAction=node('button','button button-quiet','Review project checks');profileAction.type='button';profileAction.addEventListener('click',openProfile);profile.append(profileText,profileAction);panel.append(profile);
  const form=node('form','board-capture');form.setAttribute('aria-label','Add an idea to the backlog');
  const titleLabel=node('label','board-title-label','Quick task title'),title=node('input');title.name='title';title.required=true;title.maxLength=120;title.placeholder='What would you like to improve?';title.autocomplete='off';titleLabel.append(title);
  const add=node('button','button','Add to backlog');add.type='submit';
  const extra=node('details','board-capture-extra');extra.append(node('summary','','Add notes or priority'));
  const notesLabel=node('label','field','Notes (optional)'),notes=node('textarea');notes.name='notes';notes.maxLength=4000;notes.rows=3;notesLabel.append(notes);
  const priorityLabel=node('label','field','Priority'),priority=node('select');priority.name='priority';for(const value of ['normal','high','low']){const option=node('option','',value[0].toUpperCase()+value.slice(1));option.value=value;priority.append(option);}priorityLabel.append(priority);extra.append(notesLabel,priorityLabel);
  const help=node('p','board-capture-help','Saved ideas stay in the backlog. Adding one starts no AI work.'),notice=node('p','board-notice');notice.setAttribute('role','status');notice.setAttribute('aria-live','polite');
  form.append(titleLabel,add,extra,help,notice);panel.append(form);
  const lanes=node('div','board-lanes');panel.append(lanes);
  const closed=node('details','board-closed');closed.append(node('summary','','Closed without acceptance'));const closedItems=node('div','board-closed-items');closed.append(closedItems);panel.append(closed);
  const refs={project,panel,controls,all,attention,search,title,notes,priority,form,add,profile,lanes,closed,closedItems,notice,pending:false,signature:null,filter:'all'};
  const preference=boardPreferences.get(project)||{};refs.filter=preference.filter||'all';search.value=preference.search||'';
  const draft=boardDrafts.get(project);if(draft){title.value=draft.title;notes.value=draft.notes;priority.value=draft.priority;}
  for(const field of [title,notes,priority])field.addEventListener('input',()=>boardSaveDraft(refs));
  function filter(value){refs.filter=value;boardPreferences.set(project,{filter:value,search:search.value});refs.signature=null;updateSimpleBoard(refs);}
  all.addEventListener('click',()=>filter('all'));attention.addEventListener('click',()=>filter('attention'));
  search.addEventListener('input',()=>filter(refs.filter));
  form.addEventListener('submit',async event=>{
    event.preventDefault();if(refs.pending || state.busy || !form.reportValidity())return;
    if(!title.value.trim()){title.setCustomValidity('Give this idea a title.');title.reportValidity();title.addEventListener('input',()=>title.setCustomValidity(''),{once:true});return;}
    notice.classList.remove('form-error');
    const body={action:'capture',title:title.value.trim(),notes:notes.value,priority:priority.value};reserveActionButton(add);refs.pending=true;add.disabled=true;add.dataset.working='true';add.textContent='Saving idea…';form.setAttribute('aria-busy','true');setText(notice,'Saving this idea to your backlog…');
    try { await api(`/api/projects/${project}/tasks`,body,{button:add});title.value='';notes.value='';priority.value='normal';boardSaveDraft(refs);setText(notice,'Added to backlog. No AI work started.');refs.filter='all';refs.signature=null;
      if(state.project===project){await poll();if(state.selection==='project')title.focus({preventScroll:true});}
    } catch(error){setText(notice,error.message);notice.classList.add('form-error');}
    finally{refs.pending=false;refreshActionFeedback();delete add.dataset.working;add.removeAttribute('aria-busy');add.textContent='Add to backlog';form.setAttribute('aria-busy','false');updateBoardCaptureState(refs);}
  });
  return refs;
}
function makeBoardCard(item,refs){
  const card=node('article','board-task');card.dataset.stage=item.stage;card.dataset.task=item.kind==='task'?item.id:'';card.dataset.run=item.run_id||'';
  if(item.needs_attention)card.dataset.attention='true';
  const meta=node('div','board-task-meta');if(item.needs_attention)meta.append(node('span','board-attention','Needs you'));else meta.append(node('span','board-owner',item.stage==='accepted'?'Accepted locally':item.owner==='Factory'?'Factory is working':'Saved idea'));
  if(item.priority!=='normal')meta.append(node('span','board-priority',`${item.priority==='high'?'High':'Low'} priority`));card.append(meta);
  const title=node('h3','board-task-title',item.title),activity=node('p','board-task-activity',item.activity);card.append(title,activity);
  const action=node('button','board-task-open',item.action||'Open task');action.type='button';action.setAttribute('aria-label',`${item.action||'Open task'}: ${item.title}`);action.addEventListener('click',()=>openBoardItem(item));card.append(action);
  if(item.can_prioritize){const label=node('label','board-priority-control','Priority'),select=node('select');select.setAttribute('aria-label',`Priority for ${item.title}`);
    for(const value of ['normal','high','low']){const option=node('option','',value[0].toUpperCase()+value.slice(1));option.value=value;select.append(option);}select.value=item.priority;
    select.addEventListener('blur',()=>updateSimpleBoard(refs));
    select.addEventListener('change',async()=>{if(refs.pending||refs.priorityPending)return;select.disabled=true;refs.priorityPending=true;try{await api(`/api/projects/${refs.project}/tasks/${item.id}/actions`,{action:'prioritize',revision:item.revision,priority:select.value});refs.signature=null;if(state.project===refs.project)await poll();}catch(error){setText(refs.notice,error.message);select.value=item.priority;}finally{refs.priorityPending=false;select.disabled=false;updateBoardCaptureState(refs);}});label.append(select);card.append(label);
  }
  return card;
}
function updateBoardCaptureState(refs){
  const busy=Boolean(refs.pending || state.busy || state.pendingMutations.size);refs.add.disabled=busy;
  if(refs.pending){refs.add.dataset.working='true';refs.add.setAttribute('aria-busy','true');setText(refs.add,'Saving idea…');}
  else{delete refs.add.dataset.working;refs.add.removeAttribute('aria-busy');setText(refs.add,'Add to backlog');}
}
function updateSimpleBoard(refs){
  updateBoardCaptureState(refs);
  const board=state.overview?.board;if(!board){setText(refs.notice,'Loading the saved project board…');return;}
  refs.panel.dataset.filter=refs.filter;refs.all.setAttribute('aria-pressed',String(refs.filter==='all'));refs.attention.setAttribute('aria-pressed',String(refs.filter==='attention'));setText(refs.attention,`Needs you · ${board.attention_count}`);
  refs.profile.hidden=!board.profile_needed;const search=refs.search.value.trim().toLocaleLowerCase();
  const signature=JSON.stringify([board,refs.filter,search]);if(signature===refs.signature)return;
  if(refs.lanes.contains(document.activeElement)&&document.activeElement.tagName==='SELECT')return;
  const focusKey=document.activeElement?.closest('.board-task')?.dataset.task||document.activeElement?.closest('.board-task')?.dataset.run;
  const columns=board.columns||[],lanes=[];for(const column of columns){const lane=node('section','board-column');lane.dataset.stage=column.id;lane.setAttribute('aria-label',column.label);
    const matches=column.items.filter(item=>(refs.filter!=='attention'||item.needs_attention)&&(!search||`${item.title} ${item.activity}`.toLocaleLowerCase().includes(search)));
    lane.dataset.empty=String(!matches.length);const heading=node('h3','board-column-title',column.label);heading.append(node('span','board-count',String(matches.length)));lane.append(heading);
    if(!matches.length)lane.append(node('p','board-empty',refs.filter==='attention'?'Nothing needs your attention here.':search?'No matching tasks.':({backlog:'Your next ideas start here.',planning:'Ideas become a reviewed plan.',building:'Approved work takes shape.',verification:'Checks and QA happen here.',accepted:'Work you’ve accepted locally.'}[column.id]||'No tasks here.')));
    for(const item of matches)lane.append(makeBoardCard(item,refs));lanes.push(lane);
  }
  refs.lanes.replaceChildren(...lanes);refs.closed.hidden=!(board.closed||[]).length;
  refs.closedItems.replaceChildren(...(board.closed||[]).map(item=>makeBoardCard(item,refs)));refs.signature=signature;
  if(focusKey){const card=[...refs.lanes.querySelectorAll('.board-task')].find(item=>(item.dataset.task||item.dataset.run)===focusKey);card?.querySelector('button')?.focus({preventScroll:true});}
}
function renderSimpleBoard(){
  if(state.selection!=='project')return;const detail=$('detail');let refs=state.simpleBoardRefs;
  if(!refs||refs.project!==state.project||!refs.panel.isConnected){refs=buildSimpleBoard();state.simpleBoardRefs=refs;detail.replaceChildren(refs.panel);mountBoardSwitcher(detail);}
  updateSimpleBoard(refs);
}
