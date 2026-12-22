# Use the project board

Open a project to see **Board**, the default view. Use **Overview** beside it for the existing recommendation and grouped work list. This choice is remembered in the browser. The board is a view of saved task and coordinator records; a card's position does not itself approve or execute anything.

## Capture ideas first

1. Enter a **Quick task title** and choose **Add to backlog**.
2. Optionally open **Add notes or priority**. Notes are saved as the draft problem description; the desired outcome stays blank until you write it. Choose Normal, High or Low priority.
3. Add more ideas as needed. Saving an idea starts no AI work, engineering, checks or planning.

Saved ideas belong to the selected project and survive a page reload. Opening a captured idea shows **Add task details** and its editable brief. Fill in the actual problem and desired outcome, then save the task before choosing **Plan task**. A title alone does not invent requirements or become a plan. The project's current check profile must also have been reviewed and adopted before planning can begin.

An unplanned backlog card has a **Priority** selector. Changing it saves against the version of the task you saw. If another operation has changed that version, the server refuses the stale edit rather than overwriting newer work. Refresh and review the current task before trying again. Planning freezes the task's inputs; changing a planned task is not a priority-only backlog edit.

## Read the work at a glance

| Lane | What it means |
| --- | --- |
| Backlog | An idea is saved; planning has not begun. A captured title may still need a problem and desired outcome. |
| Planning | Planning or its review is in progress. Scope and dependency decisions remain explicit. |
| Building | The engineer is implementing approved work. |
| Verification | Project checks, required observations or independent QA are in progress or need review. Candidate acceptance can still be waiting here. |
| Accepted | The coordinator recorded local acceptance. This does not imply a commit, pull request, merge or deployment. |

A **Needs you** badge can appear in Planning, Building or Verification. It identifies who must act next without moving the task out of its actual stage. Select **Needs you** above the board to see attention across stages, or return to **All tasks**. The count describes task/run attention; a required project-check review is shown separately above the backlog entry.

**Find a task** filters titles and activity text. Each card gives its title, a short activity or pause explanation and one action opening the task. **Factory is working** means confirmed active work. A saved running record without a confirmed worker needs inspection; the board does not silently restart it.

Closed attempts appear under **Closed without acceptance**. Their history and evidence remain accessible, and they are never presented as successful acceptance.

## Open a task when you need detail

Choose the card's action to open its task or coordinator run. The task workspace keeps the current state and next action above the detailed sections. Use the existing **Overview**, **Activity** and **Changes & verification** views to inspect approvals, live work and evidence. **Attempts and history** and the existing technical disclosures retain older records without filling the board.

Navigation starts no planning, verification, approval or model request. The actual decision stays in its reviewed form. Scope approval, dependency installation, verification, QA continuation, local acceptance and GitHub delivery keep their own effects and safeguards.

Routine polling preserves a typed quick-add draft, selected filter/search and keyboard focus rather than repeatedly rebuilding the page. A focused priority selector is left usable while new board data arrives. At narrow widths the lanes stack, keeping the stage names and attention text readable; use the same keyboard-operable controls and visible focus.

For optional execution across already approved steps, see the automatic-continuation review in the selected run. The board never starts the next backlog task automatically. The precise implementation boundary and acceptance conditions are in [the approved scope](simple-board-automation-scope.md).
