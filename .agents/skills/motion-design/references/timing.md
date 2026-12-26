# Timing, easing and frequency

Starting values for speed, curves and how often something may move. Part of the [motion-design skill](../SKILL.md).

## Easing

- Choose easing according to motion purpose rather than applying one curve globally.
- Prefer ease-out for elements entering or settling into view.
- Consider ease-in for elements leaving the interface.
- Use ease-in-out for movement between stable positions.
- Use linear timing for genuinely continuous or uniformly progressing motion.
- Avoid abrupt stops, unnecessary overshoot and excessive spring oscillation.
- Match physical response to the perceived mass and role of the component.
- Dragged elements must follow user input directly.

Use critically damped or moderately damped springs where interruptibility, velocity continuity, or physical settling matters.

## Duration

The two notes give slightly different ranges, and both are kept. Use the shorter value for small or frequent elements, and the longer one for large surfaces or long travel. A compact tooltip can start at 100 ms and a standard menu at 120 ms. A small dialog fits 150-250 ms, a large dialog or drawer 180-300 ms, and a substantial layout change up to 350 ms. Use 250-450 ms only when people must follow a large spatial change.

- Match animation duration to travel distance, component size and interaction significance.
- Use shorter timing for small controls and frequent interactions.
- Allow moderately longer transitions when users need to understand a substantial spatial change.

Suggested initial timing ranges:

- Press feedback: 60–120 ms.
- Hover transitions: 100–160 ms.
- Toggles and selection indicators: 100–200 ms.
- Menus and tooltips: 120–200 ms.
- Popovers and dialogs: 150–250 ms.
- Drawers and substantial layout changes: 200–350 ms.
- Expressive transitions: longer only when justified.

Use starting timing ranges rather than rigid universal durations.

- Immediate interaction acknowledgment: next available paint.
- Small hover and selection changes: 80-160ms.
- Tooltips and compact menus: 100-200ms.
- Popovers and small panels: 150-250ms.
- Dialogs and drawers: 180-300ms.
- Meaningful spatial transformations: 250-450ms when justified.

Separate animation duration from network latency and processing time.

Never make users wait for an animation to finish before interacting again unless the underlying operation genuinely requires it.

## Response time

- Treat 400 ms as a historical interaction-response heuristic, not an acceptable universal latency target.
- Target immediate visible acknowledgment within approximately 100 ms.
- Target a field-measured Interaction to Next Paint of 200 ms or less at the 75th percentile.
- Keep visual feedback independent from asynchronous operation completion.
- Execute necessary network requests and animations concurrently.
- Prevent expensive computation from blocking the initial visual response.
- Never introduce artificial waiting to make an interaction appear more elaborate.

The interface should acknowledge user input immediately.

Distinguish:

1. Input acknowledgment.
2. Visible processing.
3. Actual operation completion.

Apply optimistic updates only when the operation is safely reversible and failure recovery is implemented.

Never report an irreversible payment, transaction, or submission as successful before authoritative confirmation.

Performance targets:

- No artificial animation delays before beginning application work.
- No unnecessary main-thread blocking.

- Use loaders only when meaningful.
- Never simulate progress or completion dishonestly.

## Frequency

- Scale animation complexity and intensity inversely with interaction frequency.
- Make repeated actions such as typing, archiving, filtering and keyboard navigation nearly instantaneous.
- Reserve expressive transitions for infrequent, meaningful operations.
- Remove unnecessary motion from expert workflows.
- Avoid replaying introductory animations when users revisit previously viewed screens.
- Consider whether an animation remains pleasant after hundreds of repetitions.

High-frequency interactions:

- Command palette navigation.
- Typing.
- Table filtering.
- Checkbox selection.
- Repetitive toolbar operations.

Use minimal feedback and little or no positional animation.

Medium-frequency interactions:

- Opening menus.
- Switching views.
- Expanding details.

Use short, purposeful transitions.

Low-frequency interactions:

- Completing onboarding.
- Achieving milestones.
- Creating important objects.

Permit richer animation when it communicates meaningful outcomes.

Never confuse an infrequent interaction with permission to introduce unnecessary delays.
