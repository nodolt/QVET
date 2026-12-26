# Interaction and motion

Sections 6, 7 and 10 to 16 of the [interaction precision skill](../SKILL.md).

## 6. Optimistic updates and perceived responsiveness

Use optimistic updates for predictable, reversible, low-risk operations where waiting for network confirmation would unnecessarily interrupt interaction.

Suitable examples:

- Likes.
- Bookmarks.
- Favorites.
- Editable task states.
- Reversible preference changes.
- Reordering.
- Draft interface updates.

Required lifecycle:

1. Receive the user's action.
2. Record sufficient authoritative state for recovery.
3. Display the optimistic state immediately.
4. Submit the mutation to the server.
5. Reconcile the result with authoritative server data.
6. Roll back or correct the optimistic state on failure.
7. Communicate the failure and offer recovery where appropriate.

Engineering requirements:

- Separate confirmed server data from temporary optimistic state.
- Prevent stale requests or background refetches from overwriting newer intended state.
- Handle concurrent mutations and out-of-order responses.
- Avoid restoring an entire outdated cache snapshot if that would discard later successful changes.
- Serialize conflicting operations or track individual pending mutations when necessary.
- Use server-side idempotency where duplicate operations have consequences.
- Reconcile temporary identifiers with server-generated identifiers.
- Preserve recoverable user input.
- Distinguish pending, confirmed and failed operations.
- Test poor connectivity, timeouts and rejected mutations.

When supported by the existing stack, consider React `useOptimistic` or the project's established data-mutation library.

Do not introduce a new state-management dependency solely for a minor optimistic interaction.

Never display an unconfirmed payment, security-sensitive change, irreversible operation or consequential transaction as successfully completed.

Immediate feedback is always desirable. False confirmation is never acceptable.

## 7. Origin-aware animation

Make interface transitions respect their spatial origin.

Examples:

- A popover opens from its triggering button.
- A dropdown expands from its associated field.
- A card expands into its detail view.
- A contextual menu emerges near its activation point.
- A selected image expands into a gallery viewer.

Implementation requirements:

- Determine animation origin from the actual trigger and final component placement.
- Use CSS `transform-origin` or the positioning system's computed origin.
- Account for placement changes caused by viewport collision handling.
- Avoid scaling every overlay from its geometric center.
- Preserve spatial continuity when opening and closing.
- Avoid moving distant elements without a meaningful connection to the interaction.
- Respect reduced-motion preferences.

Animation direction should help users understand where an element originated and how it relates to the previous state.

## 10. Controlled staggered animations

Use staggered timing to communicate relationships or sequence between related elements.

- Keep stagger delays short enough to preserve responsiveness.
- Treat approximately 20-60ms between nearby items as an initial tuning range.
- Cap the total cumulative delay.
- Avoid making long lists wait for sequential animations.
- Never delay essential content or controls for a decorative entrance sequence.
- Avoid replaying stagger animations on every rerender or minor state change.
- Keep motion direction and timing consistent within a group.
- Avoid automatically animating every section as it enters the viewport.
- Remove nonessential entrance delays under reduced-motion preferences.

Staggered motion should clarify grouping or sequence rather than manufacture spectacle.

## 11. Affordances and interaction signifiers

Users should recognize what an interface element does before interacting with it.

Distinguish:

- Affordance: the action an interface supports.
- Signifier: the visible or accessible cue communicating that action.

Implementation rules:

- Make clickable elements recognizable.
- Distinguish buttons from passive labels.
- Make links identifiable.
- Indicate whether an element is expandable, draggable, editable or selectable.
- Show meaningful selected, disabled, loading and focused states.
- Never rely exclusively on cursor changes or hover effects.
- Avoid styling noninteractive cards as buttons.
- Avoid fake controls and decorative interactive-looking elements.
- Preserve accessible names and semantic HTML.
- Provide clear feedback when an attempted interaction is unavailable.

Minimalism must not remove the cues users need to operate an interface.

## 12. Accessible combobox engineering

Use a combobox when users need to select an option from an associated popup, particularly when searching or filtering a substantial list.

Examples:

- Selecting countries or cities.
- Searching products.
- Finding team members.
- Selecting datasets.
- Choosing technical integrations.

Requirements:

- Provide a persistent accessible label.
- Support keyboard navigation.
- Support appropriate Arrow, Enter and Escape behavior.
- Communicate expanded and selected states.
- Implement the appropriate combobox and popup accessibility semantics.
- Preserve standard text-editing keyboard shortcuts.
- Provide visible loading, empty and error states.
- Distinguish the search query from the committed selection.
- Prevent outdated asynchronous search results from replacing newer results.
- Cancel obsolete requests where practical.
- Support input-method composition for international text entry.
- Maintain usable focus behavior during filtering.
- Keep selected or active options visible.

If using virtualization for large result sets, preserve accessible option references and keyboard navigation.

Prefer native selection controls or established accessible components when a custom combobox provides insufficient additional value.

## 13. Interruptible animations

All interactive animations must respond to the latest user intent.

- Do not lock controls until animations finish.
- Allow transitions to reverse when the user changes direction.
- Start new transitions from the currently rendered visual state.
- Cancel obsolete animations and timers.
- Prevent queued animation accumulation.
- Ensure completion callbacks do not apply outdated state.
- Separate visual transitions from authoritative application state.
- Use stable component identities across state changes.
- Avoid unnecessary unmounting and remounting.
- Clean up running animations when components are removed.

Test rapid successive clicks, repeated toggling, overlapping transitions and interrupted gestures.

The final interface state must always reflect the latest valid user intent.

## 14. Progressive disclosure

Expose primary functionality immediately and reveal secondary complexity when context requires it.

- Prioritize frequent actions and essential information.
- Group advanced settings separately.
- Use inline expansion, accordions, contextual panels or detail views when suitable.
- Preserve the discoverability of hidden functionality.
- Indicate when filters or advanced settings are active.
- Do not hide essential information solely to achieve a cleaner appearance.
- Avoid forcing experienced users through unnecessary intermediate steps.
- Preserve relevant data when disclosures expand or collapse.
- Ensure expanded and collapsed states have accessible semantics.

Progressive disclosure should reduce unnecessary cognitive load without reducing capability.

## 15. Shared element transitions

Preserve the visual identity of an element as it moves between related interface states or views.

Suitable examples:

- Product thumbnail to product detail.
- Image thumbnail to gallery viewer.
- Summary card to expanded content.
- Task item to task detail.
- Selected dashboard item to its dedicated view.

Implementation requirements:

- Preserve stable element identity across views.
- Animate position, dimensions and visual appearance coherently.
- Consider the browser View Transition API where supported.
- Use `document.startViewTransition()` for suitable same-document transitions.
- Assign unique `view-transition-name` values to participating rendered elements.
- Avoid duplicate transition names within the same rendered state.
- Use existing framework-compatible layout animation primitives when appropriate.
- Consider FLIP-based transitions only when simpler approaches are insufficient.
- Avoid repeated forced layout calculations during animation frames.
- Preserve navigation history, keyboard focus and scroll restoration.
- Handle missing destination elements and interrupted navigation.
- Never delay navigation to load nonessential animation assets.
- Provide immediate state changes when shared transitions are unsupported or reduced motion is requested.

Shared element transitions must communicate continuity, not obscure the actual navigation.

## 16. Verification protocol

Before completing frontend changes, verify:

- Optical alignment at actual rendered sizes.
- Text wrapping and readable line lengths.
- Font fallback and loading behavior.
- Numeric alignment during changing values.
- Layout stability during asynchronous operations.
- Optimistic updates under server failures and concurrent requests.
- Correct animation origins after responsive repositioning.
- Interruptible motion during rapid interactions.
- Accessible interaction signifiers.
- Combobox keyboard behavior and international text input.
- Mobile safe areas and virtual keyboard behavior.
- Reduced-motion behavior.
- Functional fallbacks for unsupported browser features.

Do not add techniques simply to satisfy a checklist.

Apply them where they solve demonstrable design, interaction or engineering problems.
