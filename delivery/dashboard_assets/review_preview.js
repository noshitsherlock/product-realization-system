"use strict";

function buildReviewPreview() {
  const panel = section("Test the app"); panel.classList.add("review-preview"); panel.hidden = true;
  const intro = node("p", "body-text", "Open this version before QA. Start on your Mac, then enable phone access when you’re ready to test on the same network.");
  const status = node("p", "preview-state"); status.setAttribute("role", "status"); status.tabIndex = -1;
  const error = node("p", "form-error"); error.setAttribute("role", "alert"); error.hidden = true;
  const controls = node("div", "preview-controls");
  const start = node("button", "button", "Start app"); start.type = "button";
  const host = node("a", "button", "Open host screen");
  const participant = node("a", "button button-quiet", "Open participant page");
  for (const link of [host, participant]) { link.target = "_blank"; link.rel = "noopener noreferrer"; link.hidden = true; }
  const stop = node("button", "button button-quiet", "Stop app"); stop.type = "button";
  const restart = node("button", "button button-quiet", "Restart app"); restart.type = "button";
  controls.append(start, host, participant, stop, restart);
  const help = node("p", "preview-help");
  const temporary = node("p", "preview-help", "This is a temporary test copy. Stopping or restarting discards its test answers and participants. Your project files and saved event data stay intact. No AI step is used.");

  const phone = node("details", "preview-phone"); phone.append(node("summary", "", "Test on a phone"));
  const phoneHelp = node("p", "body-text", "Keep this Mac and your phone on the same Wi-Fi. Only participant pages will be shared; the factory and host controls stay on this Mac.");
  const networkHelp=node("section","preview-network-help");networkHelp.hidden=true;networkHelp.append(node("h4","","Allow Python through the macOS firewall"));const networkReason=node("p","body-text");const networkPath=node("code","wrap-anywhere");const networkSteps=node("ol","preview-instructions");networkHelp.append(networkReason,networkPath,networkSteps,node("p","preview-help","This check is read-only. Keep the firewall enabled, allow this Python app, then return here. The check updates automatically."));
  const phoneStatus = node("p", "preview-phone-state"); phoneStatus.setAttribute("role", "status"); phoneStatus.tabIndex = -1;
  const addressLabel = node("label", "field", "Your Mac’s network address"); const address = node("select"); addressLabel.append(address);
  const prepare = node("button", "button button-quiet", "Review phone access"); prepare.type = "button";
  const preparation = node("div", "preview-network-choice"); preparation.append(addressLabel, prepare);
  const review = node("form", "preview-network-review"); review.hidden = true;
  review.append(node("h4", "", "Review phone access"));
  const facts = node("dl", "preview-facts");
  const effectList = node("ul", "preview-effects");
  const reset = node("p", "body-text", "Enabling phone access restarts this test copy with the new QR address. Any test answers and participants are cleared. Your project data is unchanged.");
  const actorLabel = node("label", "field", "Your name for this network decision"); const actor = node("input"); actor.type = "text"; actor.required = true; actor.maxLength = 120; actor.autocomplete = "name"; actorLabel.append(actor);
  const consentLabel = node("label", "setup-confirmation"); const consent = node("input"); consent.type = "checkbox"; consent.required = true;
  consentLabel.append(consent, node("span", "", "Enable this exact participant address on my local network. I understand the test copy restarts."));
  const enable = node("button", "button", "Enable phone testing"); enable.type = "submit";
  review.append(facts, effectList, reset, actorLabel, consentLabel, enable);
  const live = node("div", "preview-phone-live"); live.hidden = true;
  const joinLabel = node("label", "field", "Phone join address"); const join = node("input"); join.type = "text"; join.readOnly = true; joinLabel.append(join);
  const instructions = node("ol", "preview-instructions");
  for (const text of ["Open the host screen on this Mac and choose Öppna som värd.", "On your phone, scan the QR shown on the host screen, or open the phone join address above.", "Confirm that the Swedish name-entry page opens, then join and try the participant flow.", "Return here, write your notes under Your event checks, then stop the test app to save those observations."]) instructions.append(node("li", "", text));
  const disable = node("button", "button button-quiet", "Stop phone access and app"); disable.type = "button";
  live.append(joinLabel, instructions, disable);
  const troubleshooting = node("details", "preview-troubleshooting"); troubleshooting.append(node("summary", "", "Phone can’t connect?"), node("p", "body-text", "Check that both devices use the same local network. Guest Wi-Fi can block devices from reaching each other. A VPN, macOS firewall or local-network permission can also block access. Use the exact address shown here; localhost on your phone points to the phone itself. A running preview does not prove that the phone can reach it."));
  phone.append(phoneHelp, networkHelp, phoneStatus, preparation, review, live, troubleshooting);
  const activity = node("details", "preview-activity"); activity.append(node("summary", "", "App activity")); const logs = node("pre"); logs.tabIndex = 0; activity.append(logs);
  panel.append(intro, status, error, controls, help, temporary, phone, activity);
  const refs = {panel, status, error, start, host, participant, stop, restart, help, phone, phoneStatus, networkHelp, networkReason, networkPath, networkSteps, preparation, address, prepare, review, facts, effectList, actor, consent, enable, live, join, disable, activity, logs, run: null, key: null, pending: null, failure: null, reviewHash: null};
  for (const [button, action] of [[start, "review-preview-start"], [stop, "review-preview-stop"], [restart, "review-preview-restart"], [disable, "disable-phone-preview"]]) button.addEventListener("click", () => reviewPreviewAction(refs, {action, candidate: ["review-preview-stop", "disable-phone-preview"].includes(action) ? (refs.run.review_preview?.owned_candidate || refs.run.candidate) : refs.run.candidate}));
  prepare.addEventListener("click", () => {
    address.required = true; if (!address.reportValidity()) return;
    reviewPreviewAction(refs, {action: "prepare-phone-preview", candidate: refs.run.candidate, address: address.value});
  });
  review.addEventListener("submit", event => {
    event.preventDefault(); if (!review.reportValidity()) return;
    reviewPreviewAction(refs, {action: "enable-phone-preview", candidate: refs.run.candidate, review_hash: refs.reviewHash, actor: actor.value.trim(), confirmed: consent.checked});
  });
  return refs;
}

function reviewPreviewURL(value, localOnly = false) {
  try {
    const url = new URL(value); const ip = url.hostname.split(".").map(Number);
    const loopback = url.hostname === "127.0.0.1";
    const privateIP = ip.length === 4 && ip.every(n => Number.isInteger(n) && n >= 0 && n <= 255) && (ip[0] === 10 || (ip[0] === 172 && ip[1] >= 16 && ip[1] <= 31) || (ip[0] === 192 && ip[1] === 168));
    return url.protocol === "http:" && !url.username && !url.password && (loopback || (!localOnly && privateIP)) ? url.href : null;
  } catch { return null; }
}

function renderReviewPreview(refs, run) {
  const view = run.review_preview; refs.panel.hidden = !view; if (!view) return;
  refs.run = run; const key = `${state.project}/${run.id}/${run.candidate}`;
  if (refs.key !== key) { refs.key = key; refs.failure = null; refs.pending = null; refs.reviewHash = null; refs.consent.checked = false; refs.phone.open = false; try { refs.actor.value = localStorage.getItem("delivery.actor") || ""; } catch {} }
  const active = ["preparing", "starting", "ready", "stopping"].includes(view.status);
  const transitioning = ["preparing", "starting", "stopping"].includes(view.status);
  const busy = Boolean(refs.pending || state.busy || state.job?.status === "running" || transitioning);
  const labels = {not_started: "Ready to start on your Mac", preparing: "Preparing an isolated test copy…", starting: "Starting the app and checking its address…", ready: "App is running", stopping: "Stopping the owned app…", stopped: "App stopped", failed: "The app needs attention", interrupted: "The previous preview stopped with the dashboard", unsupported: "Preview is not available for this project"};
  setText(refs.status, refs.pending || labels[view.status] || "Preview is not available yet");
  refs.status.classList.toggle("is-working", busy);
  setText(refs.error, refs.failure || view.error || ""); refs.error.hidden = !refs.error.textContent;
  setText(refs.help, view.reason || (view.status === "ready" ? "Open the host on this Mac. Use separate browser profiles for local participants, or enable phone access below." : "Start the app here to test this candidate. This does not accept the version or continue QA."));
  const needsTechnical=Boolean(run.qa_recovery?.available&&run.event_observations?.enabled&&!run.event_observations.can_record&&!run.event_observations.ready);
  refs.start.hidden = active; refs.start.disabled = busy || needsTechnical || !view.can_start;
  if(needsTechnical)setText(refs.help,active?"Stop this test copy so the updated technical checks can run. Start app becomes available after they pass.":"Run the updated technical checks in this task first. Start app becomes available after they pass.");
  refs.stop.hidden = !active; refs.stop.disabled = Boolean(refs.pending || !view.can_stop);
  refs.restart.hidden = !active; refs.restart.disabled = busy || needsTechnical || !view.can_restart;
  for (const [link, value] of [[refs.host, view.host_url], [refs.participant, view.participant_url || view.url]]) {
    const url = view.status === "ready" ? reviewPreviewURL(value, true) : null;
    link.hidden = !url; if (url) link.href = url; else link.removeAttribute("href");
  }
  const lan = view.lan || {}; const network=lan.network_check||{};const networkBlocked=network.status==="blocked";refs.networkHelp.hidden=!networkBlocked;setText(refs.networkReason,network.reason||"");setText(refs.networkPath,network.application_path||"");const networkSignature=JSON.stringify(network.steps||[]);if(refs.networkSteps.dataset.signature!==networkSignature){refs.networkSteps.replaceChildren(...(network.steps||[]).map(step=>node("li","",step)));refs.networkSteps.dataset.signature=networkSignature;}
  const ready = ["ready", "enabled"].includes(lan.status) && view.status === "ready";
  setText(refs.phoneStatus, lan.reason || (ready ? "Phone access is on for this test copy. A real phone check is still required." : "Phone access is off. Review the exact address before sharing participant pages."));
  refs.phone.hidden = !lan.supported && !lan.reason;
  refs.preparation.hidden = ready || !lan.supported || networkBlocked;
  const addresses = lan.addresses || []; const signature = JSON.stringify(addresses);
  if (refs.address.dataset.signature !== signature) {
    const current = refs.address.value || lan.review?.address || ""; refs.address.replaceChildren(); const placeholder = node("option", "", "Choose Wi-Fi or Ethernet"); placeholder.value = ""; refs.address.append(placeholder);
    for (const item of addresses) { const address = typeof item === "string" ? item : item.address; const option = node("option", "", typeof item === "string" ? item : item.label || address); option.value = address; refs.address.append(option); }
    refs.address.value = [...refs.address.options].some(option => option.value === current) ? current : "";
    if (!refs.address.value && addresses.length === 1) refs.address.selectedIndex = 1;
    refs.address.dataset.signature = signature;
  }
  refs.address.disabled = busy || needsTechnical || !lan.can_prepare; refs.prepare.disabled = busy || needsTechnical || !lan.can_prepare;
  const review = lan.review; const reviewHash = review?.review_hash || null;
  refs.review.hidden = !review || ready || networkBlocked;
  if (refs.reviewHash !== reviewHash) {
    refs.reviewHash = reviewHash; refs.consent.checked = false; refs.facts.replaceChildren(); refs.effectList.replaceChildren();
    if (review) {
      for (const [label, value] of [["Interface address", review.address], ["Port", review.port], ["Participant URL", review.participant_url]]) refs.facts.append(node("dt", "", label), node("dd", "", String(value || "")));
      for (const effect of review.effects || []) refs.effectList.append(node("li", "", effect));
    }
  }
  for (const field of [refs.actor, refs.consent, refs.enable]) field.disabled = busy || needsTechnical || !lan.can_enable;
  refs.live.hidden = !ready;
  const phoneURL = ready ? reviewPreviewURL(lan.participant_url) : null; if (refs.join.value !== (phoneURL || "")) refs.join.value = phoneURL || "";
  refs.disable.disabled = Boolean(refs.pending || !lan.can_disable);
  const logs = view.logs || {}; setText(refs.logs, [logs.stdout, logs.stderr, logs.truncated ? "Earlier output was truncated." : ""].filter(Boolean).join("\n") || "No app output recorded yet.");
}

async function reviewPreviewAction(refs, body) {
  if (refs.pending || !refs.run) return;
  const project = state.project, id = refs.run.id;
  refs.failure = null;
  const feedback = ["prepare-phone-preview", "enable-phone-preview", "disable-phone-preview"].includes(body.action) ? refs.phoneStatus : refs.status;
  feedback.focus({preventScroll:true});
  refs.pending = {"review-preview-start": "Starting this candidate…", "review-preview-stop": "Stopping the app…", "review-preview-restart": "Restarting with empty test data…", "prepare-phone-preview": "Preparing the exact phone-access review…", "enable-phone-preview": "Applying the reviewed phone address…", "disable-phone-preview": "Stopping phone access and the app…"}[body.action];
  renderReviewPreview(refs, refs.run);
  try {
    const response = await api(runPath(id, project) + "/actions", body);
    if (response.job) { state.job = response.job; renderJob(); }
    if (body.actor) { try { localStorage.setItem("delivery.actor", body.actor); } catch {} if(state.project===project&&state.run===id&&state.refs?.qaRecovery&&!state.refs.qaRecovery.actor.value)state.refs.qaRecovery.actor.value=body.actor; }
  } catch (error) { refs.failure = error.message; }
  finally { refs.pending = null; if (state.project === project && state.run === id) { renderReviewPreview(refs, refs.run); await poll(); } }
}
