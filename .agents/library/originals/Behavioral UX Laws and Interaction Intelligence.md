
# Behavioral UX Laws and Interaction Intelligence

Apply these principles to websites, web applications, dashboards, forms, navigation systems and interactive components.

## 1. Scroll Snap

- Use native CSS scroll snapping for horizontal galleries, product carousels and paginated content.
- Prefer `scroll-snap-type: x proximity` where users require flexible scrolling.
- Reserve mandatory snapping for genuinely discrete, appropriately sized items.
- Use `scroll-padding` and `scroll-margin` to account for container spacing and sticky navigation.
- Preserve native touch, trackpad and keyboard scrolling.
- Never hijack ordinary vertical page scrolling for decorative effects.
- Provide accessible navigation alternatives for gesture-driven carousels.

## 2. Jakob's Law

- Follow established interaction conventions that target users already understand.
- Preserve familiar behavior for navigation, search, filtering, dialogs, forms, tabs and menus.
- Differentiate the product through visual identity, information architecture and useful functionality rather than unfamiliar control behavior.
- Introduce unconventional interactions only when they produce measurable usability improvements.
- Maintain internal consistency across every product surface.

## 3. Object Constancy

- Preserve the perceived identity of elements across reordering, filtering, expansion and layout changes.
- Animate existing objects toward their new positions rather than destroying and recreating their visual representation.
- Use stable entity identifiers as component keys.
- Consider FLIP animations, layout transitions or shared-element transitions where appropriate.
- Preserve focus, selection and relevant local state during updates.
- Avoid animating constantly changing data when movement interferes with reading or tracking.

## 4. Operational Transparency

- Communicate meaningful background operations during unavoidable processing.
- Replace generic loading messages with accurate descriptions of actual work.
- Show real processing stages, completed units or available partial results.
- Never introduce artificial waiting periods to exaggerate perceived computational effort.
- Never fabricate progress percentages, processing stages or successful operations.
- Return immediately when the result is ready.

## 5. Poka-Yoke: Error-Proofing

- Design interfaces that prevent mistakes before they occur.
- Constrain invalid selections and incompatible configurations.
- Provide contextual validation and actionable error messages.
- Preserve entered data when submission fails.
- Prefer undo for low-risk, reversible actions.
- Require explicit confirmation for consequential, irreversible operations.
- Reserve typed confirmations for genuinely high-impact destructive actions.
- Enforce permissions, validation and business invariants on the server. Client-side restrictions alone are insufficient.

## 6. Intent-Aware Hover Behavior

- Distinguish deliberate hovering from incidental pointer movement.
- Consider initial delays of 200–400 ms for tooltips and hover-triggered menus.
- Keep direct interaction feedback immediate. Do not delay button highlights or pointer feedback.
- Shorten subsequent tooltip delays when the user moves between adjacent controls.
- For nested menus, consider pointer trajectory and submenu intent detection.
- Provide equivalent keyboard and touch interactions.
- Keep interactive hover content accessible, dismissible and persistent while users interact with it.

## 7. Goal-Gradient Effect

- Make meaningful progress toward a user-defined goal visible.
- Use accurate completion counts, progress indicators or remaining requirements where helpful.
- Divide complex workflows into understandable milestones.
- Preserve progress when users leave and return.
- Distinguish required steps from optional steps.
- Never fabricate completion percentages or pressure users into unnecessary actions.
- Avoid progress indicators for trivial tasks.

## 8. Spatial Navigation Model

- Establish a coherent spatial relationship between parent, child and sibling views.
- Make forward and backward transitions directionally consistent.
- Reflect document writing direction when designing directional motion.
- Use expansion for deeper inspection and contraction for returning to context where appropriate.
- Preserve scroll position when returning to a previous view.
- Synchronize navigation with URLs and browser history.
- Never sacrifice navigation speed or predictability for theatrical page transitions.

## 9. Tesler's Law: Conservation of Complexity

- Absorb avoidable complexity within the software instead of transferring it to the user.
- Use intelligent defaults, contextual suggestions, automatic formatting and reusable preferences.
- Remove redundant decisions and repeated data entry.
- Introduce progressive disclosure for advanced configuration.
- Preserve access to important controls, consequences and system limitations.
- Never hide critical information merely to make the interface appear simpler.

## 10. Context-Preserving Sticky Elements

- Use sticky headers for long tables, grouped lists, documentation and content-heavy interfaces when context would otherwise disappear.
- Preserve the current section, column headings or relevant controls during scrolling.
- Prefer native `position: sticky` over JavaScript scroll listeners.
- Account for sticky headers when navigating to anchors or focusing elements.
- Prevent sticky elements from obscuring focused controls.
- Disable or reduce sticky regions when available viewport height becomes insufficient.
- Avoid excessive stacked sticky bars.

## 11. Feedforward

- Communicate the expected outcome of an interaction before the user performs it.
- Use specific action labels that describe the result.
- Replace ambiguous labels such as "Continue" with contextual wording such as "Review payment" when appropriate.
- Preview affected items, configuration changes, costs and destructive consequences.
- Explain unavailable actions and how to resolve their prerequisites.
- Distinguish previews from committed changes.
- Use feedback after the operation to confirm what occurred.

## 12. Fling and Momentum Physics

- Prefer native browser scrolling and momentum behavior.
- Where custom drag interactions are necessary, derive motion from gesture velocity and direction.
- Use natural deceleration, sensible velocity limits and predictable stopping positions.
- Allow users to interrupt ongoing momentum immediately.
- Avoid exaggerated spring effects and overshooting.
- Respect native page scrolling through appropriate pointer-event and `touch-action` handling.
- Provide keyboard and non-drag pointer alternatives.
- Respect reduced-motion preferences.

## 13. Loading Indicator Delay

- Start requests immediately.
- Provide immediate interaction acknowledgment.
- Delay prominent loading indicators by approximately 150–300 ms when appropriate to avoid flicker during fast operations.
- Cancel the indicator timer when the operation finishes before the threshold.
- Use determinate progress when reliable progress measurements exist.
- Preserve existing content during background revalidation when appropriate.
- Avoid replacing usable interfaces with full-screen loading states.
- Provide accessible loading announcements, error recovery and cancellation where relevant.
- Never delay a completed result to satisfy an animation.

## 14. Law of Common Region

- Visually group functionally related elements.
- Use restrained background treatments, boundaries or spacing to communicate grouping.
- Prefer a shared container when several elements belong to one conceptual unit.
- Avoid placing every individual element inside a separate card.
- Avoid unnecessary card nesting and excessive borders.
- Use containment to clarify information architecture rather than decorate empty space.

## 15. Recognition Over Recall

- Reduce the information users must remember between screens.
- Keep relevant actions, labels, selected values and contextual information available.
- Provide recent selections, search history, suggestions and recognizable previews where useful.
- Avoid forcing users to memorize identifiers or navigation sequences.
- Preserve workflow context between steps.
- Use consistent terminology throughout the interface.

## 16. Interaction Signifiers

- Make interactive elements visibly distinguishable from static content.
- Use appropriate indicators for expansion, navigation, dragging, editing and selection.
- Display contextual controls before users require them.
- Maintain distinct hover, focus, pressed, selected and disabled states.
- Avoid icon-only controls when their meaning is ambiguous.
- Never make essential functionality dependent on invisible gestures or hidden hover states.

## 17. Law of Proximity

- Use spatial relationships to communicate information hierarchy.
- Place labels, descriptions, validation messages and associated controls close together.
- Increase spacing between unrelated groups.
- Maintain smaller gaps within groups and larger gaps between groups.
- Avoid applying identical spacing indiscriminately throughout a page.
- Evaluate grouping before adding borders, backgrounds or separators.

## 18. Postel's Law: Forgiving Input, Strict Data

- Accept reasonable variations in human input where the intended value remains unambiguous.
- Handle harmless whitespace, pasted formatting and supported locale conventions.
- Normalize input according to explicit domain rules.
- Preserve user intent and meaningful characters.
- Reject ambiguous or unsafe values rather than silently guessing.
- Produce consistent, canonical data representations.
- Maintain strict API contracts, server-side validation and authorization.
- Never interpret forgiving interface behavior as permission to accept malformed or unauthorized requests.

## 19. Aesthetic-Usability Effect

- Treat visual quality as a contributor to perceived usability and product credibility.
- Maintain coherent typography, spacing, alignment, color, contrast and interaction states.
- Remove cosmetic inconsistencies that undermine confidence.
- Prioritize readability and task completion over visual novelty.
- Never use attractive presentation to conceal broken functionality, unclear navigation or poor accessibility.
- Validate usability independently of visual appeal.

## 20. Contextual Application Policy

- Treat these principles as conditional engineering tools, not mandatory decorative features.
- Select techniques according to user intent, task frequency, complexity and interaction risk.
- Prioritize correctness, accessibility, responsiveness, clarity and user control before aesthetic polish.
- Test interactions under rapid input, slow networks, failed requests, keyboard navigation, touch input and reduced-motion settings.
- Reject any technique that increases user effort without producing a meaningful benefit.
