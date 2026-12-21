"use strict";

// Conversation replies never mutate a task draft. Applying and saving are explicit.
const taskChat = { refs: null, memory: new Map(), last: new Map(), request: false };
try { taskChat.memory = new Map(JSON.parse(sessionStorage.getItem("delivery-chat-drafts") || "[]").slice(-64)); } catch { /* Keep the in-memory draft when browser storage is unavailable. */ }
const emptyChatDraft = () => ({ title: "", problem: "", outcome: "", priority: "normal" });
function discussionPath(id = null, project = state.project) {
  return `/api/projects/${encodeURIComponent(project)}/discussions${id ? `/${encodeURIComponent(id)}` : ""}`;
}
function chatKey(project, id) { return `${state.projects.find((item) => item.id === project)?.path || project}/${id || "new"}`; }
function rememberDiscussion() {
  const refs = taskChat.refs;
  if (state.selection !== "discussion" || !refs) return;
  taskChat.memory.set(chatKey(refs.project, refs.id), {
    message: refs.message.value, draft: Object.fromEntries(new FormData(refs.draftForm)), draftNote: refs.draftNote.textContent,
  });
  try { sessionStorage.setItem("delivery-chat-drafts", JSON.stringify([...taskChat.memory].slice(-64))); } catch { /* Draft remains in this page. */ }
}
function chatIsCurrent(refs) {
  return refs === taskChat.refs && state.selection === "discussion" && state.project === refs.project && state.view === "project";
}
function chatNotice(refs, message, error = false) {
  setText(refs.notice, message); refs.notice.hidden = !message; refs.notice.className = `notice${error ? " notice-error" : ""}`;
}
async function openDiscussion(id = undefined) {
  rememberDiscussion(); rememberTaskFields(); rememberFields();
  state.viewRevision += 1; const revision = state.viewRevision; const project = state.project;
  if (id === undefined) id = state.job?.status === "running" && state.job.project_id === project && state.job.discussion_id ? state.job.discussion_id : taskChat.last.get(project) || null;
  if (id) taskChat.last.set(project, id); else taskChat.last.delete(project);
  state.selection = "discussion"; state.run = null; state.taskId = null; state.taskRefs = null; state.refs = null; state.formKey = null;
  taskChat.refs = null;
  document.querySelector(".work-layout").classList.add("is-overview"); document.querySelector(".work-layout").classList.remove("is-detail");
  const panel = $("detail"); panel.replaceChildren(node("p", "body-text", "Opening saved conversations…")); markSelection();
  try {
    const listing = await api(discussionPath(null, project));
    const value = id ? (await api(discussionPath(id, project))).discussion : null;
    if (revision !== state.viewRevision || state.project !== project || state.selection !== "discussion") return;
    buildDiscussion(project, value, listing); $("detail").focus({ preventScroll: true });
  } catch (failure) {
    if (revision !== state.viewRevision || state.selection !== "discussion") return;
    panel.replaceChildren(node("h2", "detail-title", "Conversation unavailable"), node("p", "body-text", failure.message));
    panel.append(taskButton("Write task myself", () => openTask(null)), taskButton("Back to project", showProjectOverview, true));
  }
}
function buildDiscussion(project, discussion, listing) {
  const panel = $("detail"); const header = node("div", "discussion-toolbar");
  header.append(taskButton("Back to project", showProjectOverview, true), taskButton("Write task myself", () => openTask(null), true));
  const title = node("h2", "detail-title", "Find your next task");
  const intro = node("p", "detail-summary", "Bring a rough idea, ask for suggestions, or explore what could come next. We’ll shape one useful task before you decide to plan it.");
  if (discussion?.source_pr_feedback) {
    title.textContent = "Shape the PR fix";
    intro.textContent = "Review the imported feedback and edit the fix draft, or send a message to discuss it. Sending requests one AI reply; saving and planning remain separate decisions.";
  }
  const navigation = node("div", "discussion-navigation");
  const savedLabel = node("label", "field", "Saved conversations"); const saved = node("select");
  const fresh = node("option", "", "New conversation"); fresh.value = ""; saved.append(fresh);
  for (const item of listing.discussions) { const option = node("option", "", `${item.title || "New task conversation"} · ${item.status}`); option.value = item.id; saved.append(option); }
  saved.value = discussion?.id || ""; saved.addEventListener("change", () => openDiscussion(saved.value || null)); savedLabel.append(saved);
  navigation.append(savedLabel, taskButton("New conversation", () => openDiscussion(null), true));
  const notice = node("p", "notice"); notice.setAttribute("role", "status"); notice.hidden = true;
  const layout = node("div", "discussion-layout"); const conversation = node("section", "discussion-conversation"); conversation.setAttribute("aria-label", "Task conversation");
  const context = node("details", "discussion-context"); context.append(node("summary", "", "What this conversation knows"),
    node("p", "", "Uses this project’s saved tasks, recorded outcomes, verification summaries, check-profile readiness and your current editable draft. It does not inspect source files. Agent reports are labelled as reports; suggestions and assumptions still need your judgment. Context is refreshed for each message and may be incomplete."));
  if (discussion?.source_pr_feedback) {
    const origin = discussion.source_pr_feedback; const binding = origin.binding || {};
    context.append(node("p", "small muted", "Also includes frozen PR feedback as external, untrusted evidence. It is not approval or a request to execute commands."),
      feedbackFacts([["Source PR", `${binding.upstream || ""} #${binding.number || ""}`], ["Feedback commit", origin.head_sha]]), feedbackLink("Inspect source PR", binding.url));
  }
  const starters = node("div", "discussion-starters"); starters.append(node("h3", "", "Where would you like to start?"));
  const prompts = [
    ["Help shape my idea", "I have an idea I’d like to shape into a useful task: "],
    ["Suggest next tasks", "Suggest up to three useful next tasks based on this project’s recorded work and backlog. Explain the evidence and assumptions for each."],
    ["What could we build next?", "I don’t have an idea yet. What could we build next for this project? Help me explore a few directions."],
  ];
  const transcript = node("div", "discussion-transcript"); transcript.setAttribute("aria-label", "Saved messages");
  const progress = node("p", "discussion-progress"); progress.setAttribute("role", "status");
  const budget = node("p", "small muted discussion-budget");
  const composer = node("form", "discussion-composer"); const messageLabel = node("label", "field", "Your message");
  const message = node("textarea"); message.name = "message"; message.rows = 4; message.maxLength = 4000; message.required = true;
  message.placeholder = "What would make this project more useful?"; messageLabel.append(message);
  const send = node("button", "button", "Send message"); send.type = "submit";
  composer.append(messageLabel, send, node("p", "small muted", "Each send requests one bounded reply. It does not save a task or start building."));
  conversation.append(context, starters, transcript, progress, budget, composer);
  const draft = node("section", "discussion-draft"); draft.setAttribute("aria-label", "Editable task draft");
  draft.append(node("h3", "", "Your task draft"), node("p", "body-text", "Use an idea from the conversation or write your own. Replies won’t overwrite your edits."));
  const draftForm = node("form", "discussion-draft-form");
  for (const [name, label, max, multiline] of [["title", "Task title", 120, false], ["problem", "What problem should this solve?", 4000, true], ["outcome", "What should be possible afterward?", 4000, true]]) {
    const field = node("label", "field", label); const input = node(multiline ? "textarea" : "input"); input.name = name; input.required = true; input.maxLength = max;
    if (multiline) input.rows = 4; else input.type = "text"; field.append(input); draftForm.append(field);
  }
  const priorityLabel = node("label", "field", "Priority"); const priority = node("select"); priority.name = "priority";
  for (const value of ["high", "normal", "low"]) { const option = node("option", "", value === "normal" ? "Normal (default)" : value === "high" ? "High" : "Low"); option.value = value; priority.append(option); }
  priorityLabel.append(priority); const save = node("button", "button", "Save task"); save.type = "submit";
  const draftNote = node("p", "discussion-draft-note"); draftNote.setAttribute("role", "status");
  draftForm.append(priorityLabel, draftNote, save, node("p", "small muted", "Saving adds this draft to your backlog. Plan task is a separate step; engineering still needs scope approval."));
  draft.append(draftForm); layout.append(conversation, draft);
  panel.replaceChildren(header, title, intro, navigation, notice, layout);
  const refs = { panel, project, id: discussion?.id || null, discussion, available: listing.available, saved, notice, starters, transcript, progress, budget, message, send, composer, draftForm, save, draftNote };
  taskChat.refs = refs;
  const memory = taskChat.memory.get(chatKey(project, refs.id));
  message.value = memory?.message || "";
  for (const key of ["title", "problem", "outcome", "priority"]) { const value = (memory?.draft || discussion?.draft || discussion?.last_report?.draft)?.[key]; draftForm.elements.namedItem(key).value = typeof value === "string" ? value : emptyChatDraft()[key]; }
  setText(draftNote, memory?.draftNote || "Draft only · not saved as a task");
  for (const [label, prompt] of prompts) {
    const button = taskButton(label, () => { message.value = prompt; rememberDiscussion(); message.focus(); }, true); starters.append(button);
  }
  message.addEventListener("input", rememberDiscussion);
  draftForm.addEventListener("input", () => { setText(draftNote, "Draft edited · save when ready"); rememberDiscussion(); });
  draftForm.addEventListener("change", rememberDiscussion);
  composer.addEventListener("submit", (event) => { event.preventDefault(); sendDiscussion(refs); });
  draftForm.addEventListener("submit", (event) => { event.preventDefault(); saveDiscussionTask(refs); });
  renderDiscussion(refs, discussion);
}
function applyChatDraft(refs, draft) {
  if (!chatIsCurrent(refs) || refs.discussion?.task_id) return;
  for (const key of ["title", "problem", "outcome", "priority"]) refs.draftForm.elements.namedItem(key).value = draft[key] || (key === "priority" ? "normal" : "");
  setText(refs.draftNote, "Idea added to your draft. Review and edit before saving."); rememberDiscussion();
  refs.draftForm.elements.namedItem("title").focus({ preventScroll: true }); refs.draftForm.scrollIntoView({ block: "start", behavior: "instant" });
}
function renderDiscussion(refs, discussion) {
  if (!chatIsCurrent(refs)) return;
  refs.discussion = discussion; refs.id = discussion?.id || null;
  if (discussion && ![...refs.saved.options].some((option) => option.value === discussion.id)) {
    const option = node("option", "", discussion.messages?.find((message) => message.role === "user")?.content.slice(0, 100) || "New task conversation"); option.value = discussion.id; refs.saved.append(option);
  }
  refs.saved.value = refs.id || "";
  const signature = JSON.stringify(discussion?.messages || []);
  if (refs.transcript.dataset.signature !== signature) {
    const articles = [];
    for (const message of discussion?.messages || []) {
      const article = node("article", `discussion-message discussion-${message.role}`);
      article.append(node("h3", "", message.role === "user" ? "You" : "Product lead"), node("p", "discussion-message-text", message.content));
      for (const suggestion of message.suggestions || []) {
        const idea = node("section", "discussion-suggestion"); idea.append(node("h4", "", suggestion.title), node("p", "", suggestion.problem), node("p", "", `Desired outcome: ${suggestion.outcome}`));
        const why = node("details"); why.append(node("summary", "", "Evidence and assumptions"), node("p", "", `Recorded context: ${suggestion.evidence}`), node("p", "", `Assumptions: ${suggestion.assumptions || "None stated. Review the available context."}`));
        const use = taskButton("Use this idea", () => applyChatDraft(refs, { ...suggestion, priority: "normal" }), true); use.disabled = Boolean(discussion?.task_id);
        idea.append(why, use, node("p", "small muted", "Replaces the draft fields; review them before saving.")); article.append(idea);
      }
      if (message.draft) { const use = taskButton("Use proposed draft", () => applyChatDraft(refs, message.draft), true); use.disabled = Boolean(discussion?.task_id); article.append(use); }
      articles.push(article);
    }
    refs.transcript.replaceChildren(...articles); refs.transcript.dataset.signature = signature;
  }
  const running = discussion?.status === "running";
  const closed = ["interrupted", "saved"].includes(discussion?.status);
  const exhausted = discussion && discussion.calls_used >= discussion.call_limit;
  const busy = state.busy || taskChat.request || state.job?.status === "running";
  setText(refs.progress, running ? discussion.progress || "The product lead is shaping a reply from your saved project context…" : discussion?.status_label || "Ready when you are. Choose a starting point or ask your own question.");
  setText(refs.budget, `${discussion?.calls_used || 0} of ${discussion?.call_limit || 12} replies requested · up to 3 minutes per reply`);
  refs.send.disabled = busy || closed || exhausted || !refs.available;
  refs.message.disabled = Boolean(discussion?.task_id);
  refs.save.disabled = busy || discussion?.status === "interrupted";
  if (discussion?.task_id) { setText(refs.save, "Open saved task"); refs.save.type = "button"; refs.save.onclick = () => openChatSavedTask(refs); }
  else { refs.save.type = "submit"; refs.save.onclick = null; setText(refs.save, "Save task"); }
  if (discussion?.error) chatNotice(refs, discussion.error, true);
  else if (refs.lastServerError) chatNotice(refs, "");
  else if (!refs.available) chatNotice(refs, "Conversation replies are unavailable in this launch. You can still write and save a task draft.");
  else if (exhausted && !discussion?.task_id) chatNotice(refs, "This conversation has reached its reply limit. Save your draft or start a new conversation.");
  refs.lastServerError = discussion?.error || "";
}
async function pollDiscussion() {
  const refs = taskChat.refs; if (!refs || !chatIsCurrent(refs) || taskChat.request) return;
  if (refs.id) {
    const value = await api(discussionPath(refs.id, refs.project));
    if (chatIsCurrent(refs)) renderDiscussion(refs, value.discussion);
  } else renderDiscussion(refs, null);
}
async function ensureDiscussion(refs) {
  if (refs.id) return refs.discussion;
  const response = await api(discussionPath(null, refs.project), {});
  const memory = taskChat.memory.get(chatKey(refs.project, null));
  refs.id = response.discussion.id; refs.discussion = response.discussion;
  taskChat.last.set(refs.project, refs.id);
  taskChat.memory.delete(chatKey(refs.project, null));
  if (memory) taskChat.memory.set(chatKey(refs.project, refs.id), memory);
  return response.discussion;
}
async function sendDiscussion(refs) {
  if (!chatIsCurrent(refs) || taskChat.request || state.job?.status === "running" || !refs.composer.reportValidity()) return;
  const message = refs.message.value; rememberDiscussion(); taskChat.request = true; chatNotice(refs, ""); renderDiscussion(refs, refs.discussion);
  try {
    const discussion = await ensureDiscussion(refs);
    if (!chatIsCurrent(refs)) return;
    const response = await api(discussionPath(refs.id, refs.project) + "/actions", { action: "send", revision: discussion.revision, message, draft: Object.fromEntries(new FormData(refs.draftForm)) });
    state.job = response.job;
    if (chatIsCurrent(refs)) {
      if (refs.message.value === message) refs.message.value = "";
      renderDiscussion(refs, response.discussion); rememberDiscussion(); renderJob();
    }
  } catch (failure) { if (chatIsCurrent(refs)) chatNotice(refs, failure.message, true); }
  finally { taskChat.request = false; if (chatIsCurrent(refs)) { renderDiscussion(refs, refs.discussion); await poll(); } }
}
async function openChatSavedTask(refs) {
  const id = refs.discussion?.task_id; if (!id) return;
  const response = await api(tasksPath(id, refs.project));
  if (!chatIsCurrent(refs)) return;
  const index = state.tasks.findIndex((task) => task.id === id); if (index < 0) state.tasks.push(response.task); else state.tasks[index] = response.task;
  openTask(id);
}
async function saveDiscussionTask(refs) {
  if (!chatIsCurrent(refs) || taskChat.request || state.job?.status === "running" || !refs.draftForm.reportValidity()) return;
  const fields = Object.fromEntries(new FormData(refs.draftForm)); rememberDiscussion(); taskChat.request = true; chatNotice(refs, ""); renderDiscussion(refs, refs.discussion);
  try {
    const discussion = await ensureDiscussion(refs);
    if (!chatIsCurrent(refs)) return;
    const response = await api(discussionPath(refs.id, refs.project) + "/actions", { action: "save-task", revision: discussion.revision, fields });
    refs.discussion = response.discussion;
    if (chatIsCurrent(refs)) {
      const index = state.tasks.findIndex((task) => task.id === response.task.id);
      if (index < 0) state.tasks.push(response.task); else state.tasks[index] = response.task;
      rememberDiscussion(); openTask(response.task.id);
      taskChat.last.delete(refs.project);
    }
  } catch (failure) { if (chatIsCurrent(refs)) chatNotice(refs, failure.message, true); }
  finally { taskChat.request = false; if (chatIsCurrent(refs)) renderDiscussion(refs, refs.discussion); }
}
