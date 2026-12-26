
# Functional Website Polish and UX Completeness

## Core principle

Implement small usability improvements according to genuine user needs.

Do not introduce features solely because they appear on a generic website checklist. Preserve visual clarity, accessibility, performance and the existing product identity.

## 1. Theme management

- Support light, dark and system preferences where appropriate.
- Respect prefers-color-scheme.
- Persist explicit user preferences.
- Prevent theme flashing during initial rendering and hydration.
- Configure the native CSS color-scheme property.
- Verify contrast, images, charts, icons, form controls and overlays in every supported theme.
- Never implement dark mode through indiscriminate color inversion.

## 2. Consent management

- Determine applicable consent requirements from actual tracking behavior and target jurisdictions.
- Avoid unnecessary cookie banners on websites that do not require them.
- Prevent consent-dependent scripts from executing prematurely.
- Make acceptance and rejection equally straightforward.
- Preserve user choices and provide a way to change them.
- Do not repeatedly display a dismissed consent interface without a valid reason.
- Never claim compliance based on the banner's visual appearance.

## 3. Site search

- Introduce search when information volume warrants it.
- Search meaningful content, titles, categories and relevant metadata.
- Support keyboard navigation, useful ranking and appropriate typo tolerance.
- Provide loading, empty, error and results states.
- Preserve search queries in the URL where useful.
- Cancel obsolete requests to prevent stale results.
- Enforce authorization on private search results.

## 4. Back-to-top navigation

- Introduce a back-to-top control only on sufficiently long pages.
- Reveal it after meaningful scrolling rather than immediately.
- Avoid covering content or competing with primary actions.
- Respect reduced-motion preferences.
- Preserve logical keyboard focus when navigating back to the beginning.

## 5. Responsive mobile navigation

- Preserve access to essential destinations at every supported viewport.
- Use appropriate disclosure or modal navigation patterns.
- Provide accessible names and expanded-state indicators.
- Support keyboard navigation and Escape dismissal where appropriate.
- Close navigation following successful route transitions.
- Restore focus after dismissing modal navigation.
- Account for safe areas, virtual keyboards and viewport changes.
- Prevent unintended background scrolling while modal navigation is active.

## 6. Loading feedback

- Choose loading indicators according to operation duration and content structure.
- Use structural skeletons for meaningful content regions.
- Avoid flashing loaders during near-instant operations.
- Preserve layout geometry while content loads.
- Avoid replacing established page content with full-screen loading states during minor refreshes.
- Provide timeout and recovery states.
- Never simulate loading to make an operation appear sophisticated.

## 7. Interactive states

- Define default, hover, focus-visible, active, disabled and loading states.
- Do not make essential functionality dependent on hover.
- Use hover interactions only where input devices support them.
- Preserve equivalent touch and keyboard interaction.
- Avoid movement that changes surrounding layout or obscures content.

## 8. Scroll progress indicators

- Reserve reading progress indicators for content where progress is meaningful.
- Calculate progress relative to the intended reading region.
- Handle viewport changes and dynamically loaded content.
- Avoid unnecessary scroll listeners and layout calculations.
- Do not represent scroll position as completed reading or task completion.

## 9. Clipboard interactions

- Provide copy controls for code, links, identifiers and other frequently reused values.
- Use the browser Clipboard API in supported secure contexts.
- Display success only after the copy operation resolves successfully.
- Handle permission and browser failures.
- Preserve button dimensions when switching between Copy and Copied.
- Avoid copying sensitive information without explicit user interaction.
- Never read clipboard contents unnecessarily.

## 10. Print stylesheets

- Provide print-specific layouts for relevant documents, articles, receipts, invoices and reports.
- Hide navigation, interactive controls and unrelated decorative elements.
- Preserve necessary titles, dates, values, units and attribution.
- Prevent clipped tables and awkward page breaks.
- Ensure sufficient contrast when printed without background colors.
- Test actual browser print previews and PDF output.

## 11. Sticky navigation and headers

- Use sticky navigation only when continued access improves task efficiency.
- Keep persistent navigation compact.
- Account for scroll-padding and scroll-margin when navigating to anchors.
- Prevent sticky elements from obscuring keyboard-focused controls.
- Avoid unnecessarily stacking multiple persistent interface bars.
- Test at narrow viewports, landscape orientation and increased browser zoom.

## 12. Skip navigation

- Provide a keyboard-accessible skip-to-main-content link for repeated navigation structures.
- Reveal it clearly when focused.
- Ensure its destination receives appropriate focus.
- Use semantic landmarks and meaningful document structure.
- Preserve logical reading and navigation order.

## 13. Password visibility controls

- Provide an accessible password visibility toggle where appropriate.
- Clearly distinguish Show password and Hide password states.
- Preserve the current value and input focus during toggling.
- Prevent accidental form submission.
- Maintain password-manager compatibility.
- Never log, transmit or persist passwords through visibility state logic.

## 14. Marketing attribution

- Collect only necessary attribution parameters.
- Preserve attribution across relevant navigation and external checkout transitions where permitted.
- Define first-touch and last-touch attribution separately.
- Prevent personally identifying information from entering UTM parameters.
- Avoid adding campaign parameters to ordinary internal navigation.
- Never overwrite valid acquisition attribution with accidental internal referrals.
- Respect consent and applicable privacy requirements.

## 15. Form success states

- Confirm submission only after the authoritative operation succeeds.
- Explain what succeeded and what happens next.
- Use an inline confirmation when users need continued context.
- Use appropriately announced status messages.
- Prevent accidental duplicate submissions.
- Preserve reference identifiers where relevant.
- Never discard entered information before successful submission.

## 16. Form error states

- Distinguish field validation, network failure, authorization failure and server failure.
- Associate field errors programmatically with their inputs.
- Preserve valid user-entered data following failures.
- Provide specific corrective instructions.
- Focus an appropriate error summary or invalid field after failed submissions.
- Avoid premature validation before the user meaningfully interacts with a field.
- Never communicate error states through color alone.

## 17. Confirmation and undo

- Reserve confirmation dialogs for meaningful consequences.
- Prefer undo for inexpensive, reversible operations.
- Describe the affected resource and actual consequences.
- Use specific action labels instead of generic Yes and No.
- Provide accessible modal focus management and dismissal behavior.
- Require stronger confirmation for especially sensitive irreversible operations.
- Avoid repeated confirmation dialogs for routine, low-risk actions.

## 18. Content freshness indicators

- Display last-updated dates when freshness affects user decisions.
- Derive dates from actual content revisions.
- Distinguish original publication from subsequent modification.
- Use machine-readable time elements.
- Never generate artificial update dates on every deployment.
- Avoid displaying timestamps without informational value.

## 19. Expandable supporting content

- Use accessible disclosure controls for genuinely secondary information.
- Prefer native details and summary elements where appropriate.
- Preserve keyboard operation and expanded-state semantics.
- Keep important pricing, restrictions and decision-critical information visible.
- Do not hide primary product information inside FAQ sections.
- Avoid unnecessary accordion animations.

## 20. Floating support controls

- Introduce floating contact buttons only when immediate support provides meaningful value.
- Ensure every control reaches a real, maintained communication channel.
- Prevent interference with navigation, forms and existing chat interfaces.
- Respect mobile safe areas and virtual keyboards.
- Reserve sufficient space near important bottom-aligned controls.
- Avoid competing floating contact, chat, feedback and promotional widgets.

# Advanced UX completeness requirements

## 21. Overlay collision management

Coordinate all sticky and floating elements through a consistent layout strategy.

Account for:
- Navigation headers.
- Cookie banners.
- Toast notifications.
- Bottom action bars.
- Support widgets.
- Open dialogs.
- Virtual keyboards.
- Device safe areas.

Verify that independently implemented components do not jointly obstruct the user interface.

## 22. State persistence

Persist appropriate user context:
- Search queries.
- Filters.
- Sorting.
- Selected tabs.
- Draft form values.
- Page position where useful.

Choose URL state, session state or persistent preferences according to the data's purpose and sensitivity.

Avoid unexpected resets during navigation, refreshes and recovery from network errors.

## 23. Truthful interface state

Never display visual success before the associated operation succeeds.

For every asynchronous action, explicitly define:
- Idle.
- Pending.
- Success.
- Recoverable failure.
- Unrecoverable failure.
- Cancellation where supported.

Do not leave the user trapped in an indefinite pending state.

## 24. Accessibility beyond desktop interaction

Test primary workflows with:
- Keyboard-only navigation.
- Touch input.
- Reduced-motion preferences.
- Increased browser zoom.
- Screen-reader announcements.
- Narrow mobile viewports.
- Light and dark themes where supported.

Prefer native semantic HTML before recreating browser behavior with custom JavaScript.

# Acceptance criteria

Every introduced feature must:
- Solve an identifiable user problem.
- Operate with the appropriate input methods.
- Handle relevant failure states.
- Remain responsive and accessible.
- Avoid unnecessary performance costs.
- Integrate with the existing design system.

If a feature lacks a defensible use case, omit it.
