# Memory, progress and choice

How people keep context, finish tasks and accept defaults. Part of the [ux-laws skill](../SKILL.md).

## Progressive disclosure

- Present essential information and frequently used functionality first.
- Reveal advanced or specialized options in response to relevant user intent.
- Use expandable settings, contextual panels, details sections and secondary menus.
- Indicate clearly that additional functionality exists.
- Avoid hiding critical information, required fields or frequently used controls.
- Ensure expanded content remains keyboard-accessible and semantically structured.

Use:

- Expandable sections.
- Advanced settings.
- Contextual controls.
- Details panels.
- Optional configuration.
- Searchable commands.

Keep the disclosure trigger recognizable and accurately labeled.

Never hide safety information, important consequences, necessary prices, permissions, or contractual conditions under unnecessary disclosures.

Do not force experienced users through additional interactions for frequently repeated operations.

## Recognition over recall

- Keep relevant context and available actions visible or easily retrievable.
- Show recognizable names, previews and previously selected values.
- Provide autocomplete, search suggestions and recent items when useful.
- Avoid forcing users to remember identifiers, settings or information from previous screens.
- Preserve labels after form fields contain values.
- Use familiar terminology instead of internal technical language.

Make information and actions identifiable without requiring memorization.

Use:

- Clear labels.
- Recognizable icons with text where necessary.
- Recent items.
- Relevant previews.
- Search suggestions.
- Breadcrumbs.
- Saved selections.
- Contextual instructions.

Preserve important information across multi-step workflows.

Avoid interfaces that rely on undocumented gestures or remembered keyboard shortcuts.

Offer accelerators for experienced users without removing visible interaction methods for new users.

## Unfinished tasks

- Support resumption of incomplete user tasks rather than exploiting psychological tension.
- Preserve drafts, partially completed forms and unfinished workflows.
- Show meaningful remaining requirements and clearly distinguish completed tasks.
- Provide a direct "Resume" action that restores the appropriate workflow context.
- Allow users to dismiss optional completion reminders.
- Never manufacture incomplete tasks to increase engagement.
- Do not assume that unfinished tasks have a universal memory advantage.

## Goal gradient

- Show honest progress toward meaningful user-defined goals.
- Communicate completed and remaining requirements clearly.
- Preserve progress across sessions where appropriate.
- Break complex workflows into understandable milestones.
- Never use fabricated or artificially inflated progress, completion percentages, arbitrary completion scores or manipulative streak mechanics.
- Omit progress indicators when the task does not benefit from them.

Use:

- Completed milestones.
- Remaining tasks.
- Accurate progress indicators.
- Clearly identified current steps.
- Resume functionality.
- Relevant confirmation of completed work.

Avoid progress indicators when the total amount of work is unknown.

Do not pressure users to complete optional or unnecessary tasks.

## Peak-end rule

- Identify the most consequential and emotionally significant moments in user journeys.
- Prioritize reliable first-value moments, meaningful task completion and effective error recovery.
- Make completion states informative and reassuring.
- Offer relevant next actions, receipts, exports or recovery options.
- Avoid unnecessary confetti and celebratory animation for repetitive operations.

Give particular attention to meaningful moments and the final state of a user journey.

Potential important moments:

- First successful use.
- Completing onboarding.
- Receiving a desired result.
- Completing a purchase.
- Recovering from an error.
- Exporting completed work.

Ensure the final state communicates:

- What happened.
- Whether it succeeded.
- What changed.
- What remains pending.
- What the user should do next.

A polished ending must not compensate for a frustrating core workflow.

Optimize the complete journey.

## Defaults and ethical choices

- Use sensible defaults for low-risk, reversible decisions.
- Choose defaults according to user interests rather than business convenience alone.
- Prefer conservative privacy settings and least-privilege permissions.
- Clearly identify preselected options and their consequences.
- Provide straightforward ways to change defaults.
- Remember explicitly selected preferences where appropriate.
- Require meaningful user choice for consequential, costly or sensitive decisions.
- Never preselect optional purchases, hidden fees or unnecessary consent.

## Feedback loops

Every meaningful action should have an understandable feedback loop.

Define:

1. User intention.
2. Available action.
3. Expected consequence.
4. Immediate acknowledgment.
5. Processing state, if needed.
6. Actual result.
7. Recovery or next available action.

Examples:

Saving: Save -> saving -> saved or failed -> retry if appropriate.

Uploading: Selected -> uploading -> processing -> completed or failed.

Submitting an application: Review -> submit -> processing -> received -> next required step.

Never leave significant actions without feedback.

Do not report completion before authoritative confirmation is available.

Preserve meaningful status information until the user has enough context to understand the result.
