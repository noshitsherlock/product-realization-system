# Simple board design brief

Mode: **Operate**. Direction: refine the existing **Review desk** identity. The user approved a simpler default board with a backlog and more automation, while retaining the current detailed interface. Emil Design Engineering and Impeccable guide the work.

## Usage scene and hierarchy

The operator opens a project between other development work and should answer in seconds: what is running, what needs me, and what can wait? The board is an overview, not a second monitoring console. Keep project identity and board/list controls above five quiet stage lanes. Give the backlog a compact title-first entry point. Let an attention filter expose required decisions without moving cards to an invented stage.

A card has a title, optional priority, concise activity/pause line and next actor. One action opens its current task review. Its stage is given by the lane, so do not repeat a miniature stage tracker inside every card. Accepted work stays quiet and distinguishes local acceptance from delivery status. Empty lanes explain their purpose in one sentence. A project-wide required setup appears once above the board.

Selecting a card enters a focused task workspace with the existing next-action authority. Keep one clear primary action, a back-to-board path, and stable tabs/disclosures for Activity and technical details. Do not rebuild existing review controls into a less complete custom modal.

## Before / after design decisions

| Before | After | Why |
| --- | --- | --- |
| Attention groups mix lifecycle and next actor | Lifecycle lanes plus independent Needs you filter | Shows where a task is and who must act without losing either fact |
| Long recommendation, queue and detail compete | Scan-sized board and an explicitly opened task workspace | Reduces reading before the operator chooses work |
| A new idea needs a complete problem/outcome | Title-first quick add; details completed before planning | Captures backlog ideas without inventing requirements or starting AI |
| Technical state dominates the first view | One observed activity and one next action per card | Keeps exact evidence available without requiring it for navigation |
| Several approved steps need separate unexplained clicks | Reviewed bounded continuation with explicit stop reasons | Removes routine dispatch while preserving meaningful decisions |
| Status changes can look like new failures | Immediate request feedback, then observed running/paused/completed labels | Distinguishes intent from actual execution and completion |

## Craft decisions

Keep the warm neutral canvas, reading surfaces, evergreen selection/primary accent and restrained amber attention. Use existing system fonts, border vocabulary and visible focus. Meaning never depends on color alone. Cards are simple task containers rather than decorative metric tiles. Keep labels short and place exact hashes, model routes and consumed limits inside the relevant review rather than on every card.

Use the existing pointer press response and short named-property transitions. Routine polling, keyboard actions and stage/count updates are immediate. Reduced motion retains text feedback and removes positional motion. Do not animate cards across the board on every poll or add estimated completion percentages. The user should never have to wait for decoration before acting.

At narrow widths, preserve the same stage/attention information in stacked lanes or a stage-filtered list. Controls wrap, long titles break naturally, and there is no horizontal page overflow. Preserve the quick-add draft, selected filter, keyboard focus and expanded technical disclosures across polling.

## Rendered review

Check an empty project, several backlog ideas, scope approval, active engineering/checks/QA, blocked and interrupted work, passed verification awaiting QA, accepted work and closed without acceptance. Include long titles and network refusal. Inspect desktop and 320px with keyboard and reduced motion. Batch concrete fixes from the first rendered review, then confirm the changed behaviors. Test real project views read-only and use disposable fixtures for mutations.
