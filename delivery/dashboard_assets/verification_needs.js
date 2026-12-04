"use strict";
function buildVerificationNeeds() {
  const panel = section("Missing evidence"); panel.classList.add("verification-needs"); panel.hidden = true;
  const summary = node("p", "task-current"); summary.setAttribute("role", "status");
  const checks = node("p", "body-text"); const gaps = node("ol", "criteria verification-gaps");
  const next = node("p", "body-text");
  const actions = node("div", "handoff-actions"); const review = node("button", "button", "Set up verification"); review.type = "button";
  const configured = node("button", "button button-quiet", "Open verification controls"); configured.type = "button";
  actions.append(review, configured);
  const setup = node("details", "verification-setup"); setup.append(node("summary", "", "How to set up verification"));
  const explanation = node("p", "body-text");
  const requirements = node("ul", "check-list"); const constraint = node("p", "body-text");
  const prerequisites = node("details"); prerequisites.append(node("summary", "", "Approved prerequisites"));
  const prerequisiteList = node("ul", "check-list"); prerequisites.append(prerequisiteList);
  const identity = node("details", "handoff-identities"); identity.append(node("summary", "", "IDs and CLI reference"));
  const candidate = node("code", "identifier"); const reference = node("pre"); reference.tabIndex = 0;
  identity.append(candidate, reference);
  const download = node("button", "button button-quiet", "Download setup request"); download.type = "button";
  const note = node("p", "small muted", "Read-only request. Downloading creates no verifier, evidence, approval or model call.");
  setup.append(explanation, requirements, prerequisites, constraint, identity, download, note);
  panel.append(summary, checks, gaps, next, actions, setup);
  const refs = { panel, summary, checks, gaps, next, review, configured, setup, explanation, requirements, prerequisiteList, constraint, candidate, reference, download, value: null, run: null, signature: null };
  review.addEventListener("click", () => {
    if (refs.value?.verification?.configured) { revealSection(state.refs?.hostCheck?.panel); return; }
    setup.open = true; revealSection(setup);
  });
  configured.addEventListener("click", () => { if (!refs.run?.verification_task?.configured) return; revealSection(state.refs?.hostCheck?.panel); });
  download.addEventListener("click", async () => {
    if (download.disabled || !refs.value) return;
    const project = state.project; const id = refs.run.id; const revision = state.viewRevision; const expected = refs.value.candidate;
    download.disabled = true;
    try {
      const response = await api(runPath(id, project) + "/verification-setup");
      if (project !== state.project || revision !== state.viewRevision) return;
      if (response.request.candidate !== expected) throw new Error("The saved candidate changed. Refresh and review the current verification request.");
      const url = URL.createObjectURL(new Blob([JSON.stringify(response.request, null, 2) + "\n"], { type: "application/json" }));
      const anchor = node("a"); anchor.href = url; anchor.download = `verification-setup-${id}.json`; document.body.append(anchor); anchor.click(); anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice("connection-notice", "Setup request downloaded. A suitable verifier still needs operator review and setup.");
    } catch (error) { if (revision === state.viewRevision) setNotice("connection-notice", error.message, "error"); }
    finally { if (revision === state.viewRevision) download.disabled = false; }
  });
  return refs;
}
function renderVerificationNeeds(refs, run) {
  if (!refs) return;
  const value = run.verification_needs; refs.panel.hidden = !value; if (!value) return;
  refs.value = value; refs.run = run;
  const ready = value.status === "ready_for_review";
  setText(refs.summary, ready ? "Evidence ready for review" : `${value.missing.length} ${value.missing.length === 1 ? "criterion needs" : "criteria need"} observed evidence`);
  const checkStatus = run.verification?.checks?.status;
  setText(refs.checks, `${value.passing.length} passed · ${value.missing.length} unverified${checkStatus === "passed" ? " · checks passed" : ""}`); refs.checks.classList.add("small", "muted");
  setText(refs.next, ready ? "" : "More AI calls can't produce this evidence."); refs.next.hidden = ready;
  const signature = JSON.stringify([value.candidate, value.missing, value.setup_request]);
  if (signature !== refs.signature) {
    refs.signature = signature; refs.gaps.replaceChildren();
    for (const item of value.missing) { const row = node("li"); row.append(node("p", "body-text", item.criterion)); const evidence = node("details"); evidence.append(node("summary", "", "Why"), node("p", "body-text", item.evidence)); row.append(evidence); refs.gaps.append(row); }
    refs.requirements.replaceChildren(...value.setup_request.requirements.map((text) => node("li", "body-text", text)));
    refs.requirements.append(node("li", "body-text", "A criterion may refer to a specific test fixture. A different live PID or browser clipboard simulation must not be presented as that exact native observation."));
    const approvedPrerequisites = value.setup_request.approved_context?.execution_prerequisites;
    const prerequisiteText = Array.isArray(approvedPrerequisites) ? approvedPrerequisites.length ? approvedPrerequisites : ["No additional prerequisites were recorded in this saved scope."] : ["Approved prerequisite context is unavailable. Inspect the saved scope before preparing verification."];
    refs.prerequisiteList.replaceChildren(...prerequisiteText.map((text) => node("li", "body-text", text)));
    setText(refs.candidate, value.candidate);
    setText(refs.reference, value.setup_request.registration_reference.argv_template.join(" ") + "\n\n" + value.setup_request.registration_reference.instruction);
  }
  setText(refs.explanation, value.verification.configured ? "A verifier is configured. Its candidate and checks must match." : "No verifier is registered. An operator must prepare and review one.");
  setText(refs.constraint, value.eligibility_constraint || "Existing verification and approval gates remain in force.");
  setText(refs.review, value.verification.configured ? "Open verification" : "Set up verification");
  refs.review.hidden = ready;
  refs.configured.hidden = !value.verification.configured || !ready;
}
