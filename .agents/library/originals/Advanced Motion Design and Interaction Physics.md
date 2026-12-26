
# Advanced Motion Design and Interaction Physics

Treat motion as an integral part of interaction design. Every animation should communicate meaning, preserve continuity, reinforce feedback or contribute intentional brand expression.

## 1. Functional Exaggeration

- Amplify important feedback sufficiently to make it immediately perceptible.
- Use restrained shakes, pulses or changes in scale for meaningful state changes.
- Keep error animations brief and localized.
- Pair visual error feedback with clear, accessible explanations.
- Avoid exaggerated motion for ordinary interactions.
- Never rely exclusively on animation to communicate an error or success.

## 2. Origin-Aware Motion

- Anchor transitions to the element or location that initiated the interaction.
- Make menus, popovers and contextual panels appear from their triggering controls.
- Set `transform-origin` according to the actual placement of the component.
- Account for collision detection when overlays change placement near viewport boundaries.
- Preserve spatial relationships during expansion and contraction.
- Avoid center-origin scaling when another origin communicates the interaction more clearly.

## 3. Coordinated Staggering

- Use small incremental delays when revealing related groups of elements.
- Prefer stagger intervals around 20–50 ms as an initial design reference.
- Cap total sequence delay to prevent long lists from producing increasingly slow entrances.
- Animate only the relevant visible elements.
- Never delay usability or access to content behind a stagger sequence.
- Avoid replaying entry animations during routine data updates or repeated navigation.

## 4. Squash and Stretch

- Use subtle deformation for interactions that benefit from physical expressiveness.
- Consider elastic selection indicators, drag handles and tactile button feedback.
- Preserve perceived mass when creating stretch and compression effects.
- Animate decorative wrappers or backgrounds rather than distorting readable text.
- Keep actual interaction target dimensions stable.
- Avoid elastic deformation in dense tables, precise controls and professional data-entry workflows.

## 5. Rubber-Band Physics

- Communicate interaction boundaries through controlled resistance where appropriate.
- Prefer native browser overscroll and touch behavior.
- For custom draggable components, apply increasing resistance as movement exceeds the permitted boundary.
- Return components smoothly to valid positions after release.
- Avoid replacing ordinary browser scrolling with custom physics.
- Use `overscroll-behavior` selectively to manage unwanted scroll chaining.
- Preserve browser navigation, touch gestures and keyboard accessibility.

## 6. Doherty Threshold and Responsiveness

- Treat 400 ms as a historical interaction-response heuristic, not an acceptable universal latency target.
- Target immediate visible acknowledgment within approximately 100 ms.
- Target good Interaction to Next Paint of 200 ms or less at the 75th percentile.
- Keep visual feedback independent from asynchronous operation completion.
- Execute necessary network requests and animations concurrently.
- Prevent expensive computation from blocking the initial visual response.
- Never introduce artificial waiting to make an interaction appear more elaborate.

## 7. Anticipation

- Use brief anticipatory movement when it improves comprehension of an impending action.
- Consider a subtle compression before expansion or a small directional preparation before larger movement.
- Keep anticipation proportionate to the consequence and scale of the interaction.
- Never create unnecessary backward movement before routine navigation.
- Avoid delaying direct manipulation or high-frequency actions.
- Ensure the user receives immediate acknowledgment even when an anticipatory sequence exists.

## 8. Fitts's Law

- Reduce the distance between frequent actions and their relevant interaction context.
- Increase effective hit areas for important controls.
- Distinguish icon dimensions from clickable target dimensions.
- Follow WCAG 2.2 AA target-size requirements, including permitted exceptions.
- Prefer touch targets around 44–48 CSS pixels where space and context allow.
- Provide adequate spacing between neighboring targets.
- Preserve keyboard accessibility and visible focus states.
- Keep effective hit areas stable during animation.

## 9. Natural Acceleration and Deceleration

- Choose easing according to motion purpose rather than applying one curve globally.
- Prefer ease-out for elements entering or settling into view.
- Consider ease-in for elements leaving the interface.
- Use ease-in-out for movement between stable positions.
- Use linear timing for genuinely continuous or uniformly progressing motion.
- Avoid abrupt stops, unnecessary overshoot and excessive spring oscillation.
- Match physical response to the perceived mass and role of the component.

## 10. Hick's Law

- Reduce unnecessary decision complexity.
- Organize choices into meaningful categories.
- Prioritize relevant and frequently used options.
- Use search, filtering and progressive disclosure for large option sets.
- Preserve access to important alternatives.
- Do not reduce functionality merely to achieve visual simplicity.
- Avoid enforcing arbitrary limits on the number of choices.

## 11. Follow-Through and Overlapping Action

- Allow secondary visual details to settle naturally after the primary movement when appropriate.
- Use small differences in timing to communicate the relationship between connected elements.
- Keep follow-through subordinate to the main interaction.
- Avoid excessive movement after the interface has reached its functional destination.
- Never delay input handling until decorative secondary motion finishes.

## 12. Arc-Based Motion

- Consider curved trajectories when an object moves between distinct spatial locations.
- Use arcs for expressive object movement, drag-and-drop transitions and selected shared-element transitions.
- Prefer straight trajectories for switches, sliders, drawers and axis-dependent controls.
- Use CSS motion paths or existing animation infrastructure when beneficial.
- Avoid curved paths that obscure relationships or introduce unnecessary travel distance.

## 13. Von Restorff Effect

- Make the most important information or action distinctive within its immediate context.
- Consider differences in contrast, scale, weight, position or restrained motion.
- Do not make every element compete for visual attention.
- Never rely exclusively on animation or color to indicate importance.
- Ensure emphasis reflects user value rather than manipulative commercial prioritization.

## 14. Duration and Distance Relationships

- Match animation duration to travel distance, component size and interaction significance.
- Use shorter timing for small controls and frequent interactions.
- Allow moderately longer transitions when users need to understand a substantial spatial change.
- Avoid applying fixed durations indiscriminately to every element.

Suggested initial timing ranges:

- Press feedback: 60–120 ms.
- Hover transitions: 100–160 ms.
- Toggles and selection indicators: 100–200 ms.
- Menus and tooltips: 120–200 ms.
- Popovers and dialogs: 150–250 ms.
- Drawers and substantial layout changes: 200–350 ms.
- Expressive transitions: longer only when justified.

Treat these ranges as tuning references, not universal requirements.

## 15. Interruptible and Reversible Motion

- Allow users to reverse, redirect or cancel animations immediately.
- Retarget ongoing animations from their current visual state.
- Preserve velocity continuity where supported and appropriate.
- Never queue obsolete animations behind newer user input.
- Do not require animation completion before accepting another interaction.
- Use CSS transitions for simple reversible state changes.
- Use Web Animations API or existing motion libraries for more complex playback control.
- Prevent stale completion callbacks from overwriting newer application state.

## 16. Secondary Action

- Reinforce primary interactions through subtle supporting motion.
- Consider a brief icon response, selection indicator or localized confirmation effect.
- Maintain a clear relationship between the primary action and its secondary feedback.
- Avoid introducing unrelated motion elsewhere on the page.
- Ensure supporting animation remains optional rather than necessary for comprehension.

## 17. Spatial Depth and Solid Drawing

- Maintain consistent perspective, elevation and visual layering.
- Use subtle perspective transforms for selected interactive visuals when appropriate.
- Avoid arbitrary 3D tilting of ordinary cards, navigation controls and data-heavy components.
- Preserve text readability during transformations.
- Keep interaction targets predictable and stable.
- Restrict pointer-dependent effects to suitable pointing devices.
- Provide an equivalent static experience for touch, keyboard and reduced-motion users.

## 18. Frequency-Aware Animation

- Scale animation complexity inversely with interaction frequency.
- Make repeated actions such as typing, archiving, filtering and keyboard navigation nearly instantaneous.
- Reserve expressive transitions for infrequent, meaningful operations.
- Remove unnecessary motion from expert workflows.
- Avoid replaying introductory animations when users revisit previously viewed screens.
- Consider whether an animation remains pleasant after hundreds of repetitions.

## 19. Peak-End Rule

- Prioritize motion quality at consequential milestones and meaningful workflow endings.
- Provide clear confirmation when an operation genuinely succeeds.
- Preserve appropriate success, failure and pending distinctions.
- Make error recovery smooth and understandable.
- Avoid celebrating routine or incomplete operations.
- Never use polished completion animation to compensate for poor workflow usability.

## 20. Separate Semantic State From Visual State

- Treat application state as the authoritative source of truth.
- Treat animation as a visual representation of state transitions.
- Update semantic state at the appropriate interaction or operation boundary.
- Never use animation completion as the sole trigger for business logic.
- Allow elements to finish visual exit transitions without remaining incorrectly interactive or focusable.
- Coordinate focus management, accessibility state and component mounting.
- Prevent rapid interactions from leaving components visually or logically inconsistent.

## 21. Motion Tokens and Shared Language

- Define reusable duration, easing, distance and spring tokens.
- Establish distinct motion roles for feedback, entrance, exit, spatial movement and celebration.
- Reuse transition patterns across related components.
- Avoid indiscriminate `transition: all`.
- Explicitly select animatable properties.
- Preserve intentional deviations when interaction context requires them.
- Use the project's existing motion infrastructure before introducing new dependencies.

## 22. Rendering Performance

- Prefer `transform` and `opacity` for appropriate high-frequency animations.
- Measure the rendering cost of properties that trigger layout or paint.
- Avoid continuous animation of expensive blur, shadow and filter effects.
- Avoid applying permanent `will-change` declarations across many elements.
- Batch layout measurements and DOM mutations.
- Use frame-aligned pointer updates for interactive movement.
- Test motion on realistic mobile hardware rather than only powerful desktop devices.
- Remove animations that introduce measurable interaction latency or dropped frames.

## 23. Motion Accessibility

- Respect `prefers-reduced-motion` in CSS and JavaScript-driven motion.
- Replace unnecessary spatial movement with immediate transitions or restrained alternatives.
- Preserve all functionality when motion is disabled.
- Avoid flashing, excessive zooming and unnecessary parallax.
- Provide appropriate controls for persistent automatically moving content.
- Never make information dependent solely on understanding an animation sequence.

## 24. Motion Quality Assurance

For every significant animation, test:

- Rapid repeated activation.
- Reversal halfway through playback.
- Navigation or unmounting during playback.
- Asynchronous requests finishing during playback.
- Keyboard activation and focus movement.
- Touch interaction.
- Reduced-motion mode.
- Low-powered devices.
- Responsive layout changes.

Reject animations that reduce task speed, break interaction continuity, obscure information or compromise accessibility.
