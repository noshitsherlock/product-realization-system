function buildGitHubSetup() {
  const panel = section("Connect your project to GitHub"); panel.classList.add("github-setup"); panel.hidden = true;
  const intro = node("p", "body-text", "Create a repository or connect one with matching history. Review its visibility and exactly what will be published before confirming.");
  const status = node("p", "handoff-state"); status.setAttribute("role", "status");
  const progress = buildHandoffProgress(); const reason = node("p", "handoff-reason"); reason.setAttribute("role", "alert");
  const draft = node("form", "handoff-draft");
  const modeLabel = node("label", "field", "Repository setup"); const mode = node("select"); mode.name = "mode"; mode.setAttribute("aria-label", "Repository setup");
  for (const [value,label] of [["create","Create a new personal repository"],["connect","Connect an existing repository"]]) { const option = node("option", "", label); option.value = value; mode.append(option); } modeLabel.append(mode);
  const nameLabel = node("label", "field", "Repository (owner/name)"); const repository = node("input"); repository.name = "repository"; repository.required = true; repository.maxLength = 140; repository.placeholder = "your-account/your-project"; nameLabel.append(repository);
  const visibilityLabel = node("label", "field", "Who can see the repository?"); const visibility = node("select"); visibility.name = "visibility"; visibility.setAttribute("aria-label", "Who can see the repository?");
  for (const [value,label] of [["private","Private — only people with access"],["public","Public — anyone can read its history"]]) { const option = node("option", "", label); option.value = value; visibility.append(option); } visibilityLabel.append(visibility);
  const existingHelp = node("p", "small muted", "Existing visibility is read from GitHub. Connecting never changes it or replaces an existing remote."); existingHelp.hidden = true;
  const prepare = node("button", "button button-quiet", "Review repository setup"); prepare.type = "submit"; draft.append(modeLabel,nameLabel,visibilityLabel,existingHelp,prepare);
  const reviewed = node("div", "setup-review"); reviewed.hidden = true;
  const receipt = node("div", "handoff-committed"); receipt.hidden = true;
  const confirm = node("form", "handoff-confirm");
  const actorLabel = node("label", "field", "Your name for this setup"); const actor = node("input"); actor.name = "actor"; actor.required = true; actor.maxLength = 200; actorLabel.append(actor);
  const consentLabel = node("label", "setup-confirmation"); const consent = node("input"); consent.type = "checkbox"; consent.required = true; const consentText = node("span"); consentLabel.append(consent,consentText);
  const execute = node("button", "button", "Confirm repository setup"); execute.type = "submit"; confirm.append(actorLabel,consentLabel,execute);
  const recovery = node("form", "handoff-confirm"); recovery.hidden = true; const inspectionLabel = node("label", "field", "Your name for setup inspection"); const inspectionActor = node("input"); inspectionActor.name = "actor"; inspectionActor.required = true; inspectionActor.maxLength = 200; inspectionLabel.append(inspectionActor); const inspect = node("button", "button button-quiet", "Inspect setup outcome"); inspect.type = "submit"; recovery.append(inspectionLabel,inspect);
  const closeForm = node("form", "handoff-confirm"); closeForm.hidden = true;
  const closeActorLabel = node("label", "field", "Your name for closing this attempt"); const closeActor = node("input"); closeActor.name="actor"; closeActor.required=true; closeActor.maxLength=200; closeActorLabel.append(closeActor);
  const closeLabel = node("label", "setup-confirmation"); const closeConsent = node("input"); closeConsent.type="checkbox"; closeConsent.required=true; closeLabel.append(closeConsent,node("span","","Close this attempt locally. Any repository or history already published remains on GitHub. Another action requires a fresh exact review."));
  const close = node("button", "button button-quiet", "Start a new setup review"); close.type="submit"; closeForm.append(closeActorLabel,closeLabel,close);
  const next = node("button", "button button-quiet", "Back to project"); next.type = "button"; next.hidden = true; next.addEventListener("click", () => refs.value?.receipt?.baseline ? openDiscussion() : showProjectOverview());
  panel.append(intro,status,progress.panel,reason,draft,reviewed,confirm,recovery,closeForm,receipt,next);
  const refs = {panel,status,progress,reason,draft,mode,repository,visibility,visibilityLabel,existingHelp,prepare,reviewed,confirm,actor,consent,consentText,execute,recovery,inspectionActor,inspect,closeForm,closeActor,closeConsent,close,receipt,next,key:null,value:null,run:null,pendingAction:null,error:null};
  mode.addEventListener("change",()=>updateGitHubSetupButtons(refs));
  for (const input of [mode,repository,visibility]) input.addEventListener("input",()=>{consent.checked=false;updateGitHubSetupButtons(refs);});
  draft.addEventListener("submit",event=>{event.preventDefault();if(!prepare.disabled&&draft.reportValidity()) githubSetupAction(refs,{action:"review-github-setup",mode:mode.value,repository:repository.value,visibility:visibility.value});});
  confirm.addEventListener("submit",event=>{event.preventDefault();if(!execute.disabled&&confirm.reportValidity()) githubSetupAction(refs,{action:"execute-github-setup",review_hash:refs.value.review.review_hash,actor:actor.value});});
  recovery.addEventListener("submit",event=>{event.preventDefault();if(!inspect.disabled&&recovery.reportValidity()) githubSetupAction(refs,{action:"reconcile-github-setup",actor:inspectionActor.value});});
  closeForm.addEventListener("submit",event=>{event.preventDefault();if(!close.disabled&&closeForm.reportValidity())githubSetupAction(refs,{action:"close-github-setup",review_hash:refs.value.review.review_hash,actor:closeActor.value});});
  return refs;
}
function updateGitHubSetupButtons(refs) {
  if (!refs?.value) return;
  const operation = updateHandoffProgress(refs,["review-github-setup","execute-github-setup","reconcile-github-setup","close-github-setup"]);
  const busy = Boolean(operation||state.busy||state.job?.status==="running"); const value = refs.value; const review = value.review;
  const matches = review && refs.mode.value===review.mode && refs.repository.value.trim().toLowerCase()===review.repository && (review.mode==="connect"||refs.visibility.value===review.visibility);
  refs.visibilityLabel.hidden = refs.mode.value==="connect"; refs.existingHelp.hidden = !refs.visibilityLabel.hidden;
  refs.prepare.disabled = busy||!value.can_review;
  for (const field of [refs.mode,refs.repository,refs.visibility,refs.actor,refs.inspectionActor,refs.consent,refs.closeActor,refs.closeConsent]) field.disabled=busy;
  refs.execute.disabled = busy||!value.can_execute||!matches; refs.inspect.disabled = busy||!value.can_reconcile; refs.close.disabled=busy||!value.can_close; refs.closeForm.hidden=!value.can_close;
  refs.confirm.hidden = !review||Boolean(value.receipt)||(!value.can_execute&&!value.can_review);
  refs.recovery.hidden = !value.can_reconcile;
  refs.status.hidden = Boolean(operation);
  setText(refs.reason,refs.error||value.reason||(review&&!matches?"Your repository choices changed. Review setup again before confirming.":"")); refs.reason.hidden=Boolean(operation)||!refs.reason.textContent;
}
function renderGitHubSetup(refs,run) {
  const value = run.github_setup; refs.run=run; refs.value=value;
  refs.panel.hidden = !value||Boolean(run.accepted_handoff?.github?.receipt)||run.accepted_handoff?.status==="historical"||value.status==="configured"||(!run.accepted_handoff?.commit&&run.accepted_handoff?.status!=="matches_head");
  if(refs.panel.hidden)return;
  const key=`${state.project}/${run.id}`;
  if(refs.key!==key){refs.key=key;refs.error=null;const draft=value.review||value.defaults;refs.mode.value=draft.mode||"create";refs.repository.value=draft.repository||"";refs.visibility.value=draft.visibility||"private";refs.actor.value="";refs.inspectionActor.value="";refs.consent.checked=false;refs.closeConsent.checked=false;refs.closeActor.value="";refs.reviewed.dataset.signature="";}
  const review=value.review;
  setText(refs.consentText,review?.visibility==="public" ? `Confirm ${review.repository} is PUBLIC. ${review.seed ? "Publish all reviewed history and attribution where anyone can read it. " : ""}Connect it as origin without replacing another remote.` : "Confirm this exact private repository and reviewed history. Connect it as origin without replacing another remote.");
  if(refs.reviewed.dataset.signature!==review?.review_hash){
    refs.reviewed.replaceChildren();refs.consent.checked=false;refs.closeConsent.checked=false;
    if(review){
      const facts=node("dl","setup-facts");
      for(const[label,text]of[["Repository",review.repository],["Visibility",review.visibility],["Signed-in account",review.account.login],["Baseline branch",review.branch],["Accepted local commit",review.local.commit],["Review",review.review_hash]])facts.append(node("dt","",label),node("dd","wrap-anywhere",text));
      const effects=node("ul","check-list");for(const effect of review.effects)effects.append(node("li","",effect));
      refs.reviewed.append(node("h4","","Review what will happen"),facts,effects);
      if(review.seed){
        refs.reviewed.append(node("p","body-text","This publishes the starting baseline. It does not open a PR. Plan and accept your next change to create a feature PR."));
        const history=node("details");history.append(node("summary","",`Published history · ${review.history.commits.length} commits · ${review.history.files.length} file versions · ${review.history.bytes} bytes`));
        history.append(node("p","small muted","All reachable history and these author/committer addresses will be visible to anyone who can access the repository. Review the committed content for secrets; path checks cannot detect secrets inside ordinary files."));
        for(const commit of review.history.commits)history.append(node("p","small wrap-anywhere",`${commit.sha} · ${commit.subject} · Author: ${commit.author} <${commit.email}> · Committer: ${commit.committer} <${commit.committer_email}>`));
        const files=node("ul","check-list");for(const file of review.history.files)files.append(node("li","small wrap-anywhere",`${file.path} · ${file.bytes} bytes · ${file.object}`));history.append(files);refs.reviewed.append(history);
      }
      refs.reviewed.dataset.signature=review.review_hash;
    }
  }
  refs.reviewed.hidden=!review||Boolean(value.receipt); refs.draft.hidden=Boolean(value.receipt);
  refs.receipt.hidden=!value.receipt; refs.next.hidden=!value.receipt;
  setText(refs.status,value.receipt?"Repository connected":value.can_reconcile?"Setup needs inspection":review?"Review repository setup before confirming":"Set up GitHub for this project");
  if(value.receipt){setText(refs.receipt,`${value.receipt.repository} · ${value.receipt.visibility}. ${value.receipt.baseline?"The initial baseline is published. Plan the next change to create a PR.":"The matching repository is connected. Review your accepted changes for publication."}`);setText(refs.next,value.receipt.baseline?"Plan the next change":"Back to project");}
  updateGitHubSetupButtons(refs);
}
async function githubSetupAction(refs,body){
  const project=state.project,run=refs.run.id,revision=state.viewRevision;
  refs.pendingAction=body.action;refs.error=null;state.busy=true;refreshHandoffButtons();updateGitHubSetupButtons(refs);
  try{const response=await api(runPath(run,project)+"/actions",body);state.job=response.job;renderJob();await poll();}
  catch(error){if(state.project===project&&state.viewRevision===revision)refs.error=error.message;}
  finally{refs.pendingAction=null;state.busy=false;refreshHandoffButtons();if(state.viewRevision===revision)updateGitHubSetupButtons(refs);}
}
