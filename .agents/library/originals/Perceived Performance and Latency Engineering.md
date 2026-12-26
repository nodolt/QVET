
# Perceived Performance and Latency Engineering

Build interfaces that feel instantaneous while maintaining actual performance, data integrity, accessibility and predictable behavior.

## 1. Optimistic UI

- Update local interface state immediately for predictable, reversible operations such as favorites, toggles, bookmarking and simple edits.
- Execute server requests asynchronously without unnecessarily blocking interaction.
- Reconcile optimistic state with the authoritative server response.
- Implement rollback, error recovery and retry mechanisms.
- Protect newer mutations from stale responses and concurrent rollback operations.
- Prevent duplicate submissions through appropriate concurrency controls and idempotency.
- Never optimistically display confirmed payments, blockchain transactions, permission changes or other consequential operations before authoritative confirmation.

## 2. Immediate Interaction Acknowledgment

- Target visible acknowledgment within 100 ms of user interaction.
- Separate acknowledgment latency from operation completion latency.
- Respond through pressed states, selection changes, pending indicators or immediate local updates.
- Never block visual feedback on network requests.
- Keep expensive computations outside the critical interaction path.
- Prioritize the next visible frame before performing nonessential work.

## 3. Press-State Responsiveness

- Show pressed-state feedback immediately when the user touches or presses a control.
- Prefer native CSS `:active` behavior where sufficient.
- Use subtle background, opacity or transform changes.
- Avoid excessive scaling, bouncing and layout-changing feedback.
- Separate visual press feedback from committed action execution.
- Commit ordinary actions through native click or activation events rather than pointerdown.
- Preserve pointer cancellation, keyboard activation and accessibility semantics.

## 4. Flicker-Free Loading States

- Start operations immediately.
- Delay prominent loading indicators by approximately 150–300 ms for fast operations where appropriate.
- Cancel pending indicator timers when operations finish.
- Never delay completed results to satisfy loading animations.
- Maintain stable button dimensions when switching between pending and normal states.
- Prevent duplicate activity indicators for the same operation.
- Prefer component-level loading states over full-page blocking overlays.

## 5. Geometry-Matched Skeleton Loading

- Use skeletons when the general structure of incoming content is known.
- Match skeleton dimensions, spacing and hierarchy to the actual component.
- Reserve content space before loading to prevent cumulative layout shift.
- Avoid generic placeholder cards that misrepresent the final layout.
- Keep skeleton animations restrained and inexpensive.
- Respect reduced-motion preferences.
- Hide decorative skeleton elements from assistive technologies while providing appropriate loading status.
- Prefer existing cached content during background refreshes.
- Use an indeterminate indicator instead when the incoming content structure is genuinely unknown.

## 6. Predictive Prefetching

- Anticipate high-probability navigation destinations.
- Prefetch likely route code and cacheable data using router-native mechanisms where available.
- Consider pointer intent, keyboard focus and workflow progression as useful signals.
- Use browser-native prefetching, preloading and speculation rules when appropriate.
- Distinguish preloading critical current-page resources from prefetching future resources.
- Prevent speculative requests from competing with critical page assets.
- Limit speculative requests on slow connections and when data-saving preferences are active, where detectable.
- Cancel or deprioritize obsolete speculative work.
- Never perform mutations, purchases or other side effects through prefetching.
- Avoid unnecessary requests for sensitive or expensive personalized resources.

## 7. Progressive Image Loading

- Reserve image dimensions using intrinsic width, height or aspect ratio.
- Use lightweight placeholders such as dominant colors, BlurHash, ThumbHash or low-resolution image previews where worthwhile.
- Transition from the placeholder after the final image is available and decoded.
- Keep the transition subtle and short.
- Serve responsive image sizes through `srcset` and `sizes`.
- Prefer appropriately compressed modern formats.
- Lazy-load noncritical offscreen images.
- Never lazy-load the primary Largest Contentful Paint image.
- Avoid delaying the visibility of critical hero images behind JavaScript-controlled reveal animations.
- Provide meaningful fallback behavior when image loading fails.

## 8. Honest Progress Indicators

- Prefer determinate progress when reliable completion measurements exist.
- Base progress on completed work, transferred bytes or meaningful processing stages.
- Smooth visual transitions between measured progress updates.
- Never fabricate acceleration, completion percentages or time estimates.
- Avoid artificially pausing progress at 99%.
- Never display 100% before the operation has genuinely completed.
- Use indeterminate progress when completion cannot be reliably measured.
- Distinguish uploading, processing, verification and completion where relevant.

## 9. Explain Meaningful Waits

- Consider contextual status feedback for operations taking longer than approximately one second.
- Explain what the system is currently doing using accurate terminology.
- Display available partial results without waiting for unrelated operations.
- For long-running tasks, offer cancellation, background execution or completion notifications where appropriate.
- Provide actionable recovery when operations timeout or fail.
- Preserve user-entered data and relevant workflow context.
- Announce significant status changes accessibly without overwhelming users with continuous updates.

## 10. Parallel Interaction and Loading

- Begin required network requests immediately after valid user activation.
- Execute navigation transitions and asynchronous loading concurrently.
- Never postpone requests until an animation finishes.
- Render available destination content as soon as possible.
- Avoid unnecessary route-loading waterfalls.
- Start independent requests concurrently.
- Use progressive rendering or streaming where supported and beneficial.
- Do not block an entire page because one secondary component is still loading.

## 11. Stale-While-Revalidate Experience

- Preserve previously loaded content during background refreshes when displaying stale information is safe.
- Distinguish initial loading from background revalidation.
- Avoid destroying the entire page when refreshing one data source.
- Maintain scroll position, selection, filters and expanded elements.
- Show contextual freshness indicators when data age matters.
- Define appropriate cache lifetimes according to data volatility.
- Never present stale security, financial or transaction information as current.
- Invalidate and reconcile relevant caches after successful mutations.
- Partition authenticated caches by user and tenant, and clear sensitive state when authentication changes.

## 12. Main-Thread Responsiveness

- Identify and minimize long-running JavaScript tasks.
- Break expensive work into smaller chunks where appropriate.
- Yield to the browser after critical interface updates so rendering occurs sooner.
- Consider `scheduler.yield()` with a compatible fallback.
- Move suitable CPU-intensive operations into Web Workers.
- Avoid synchronous layout measurements interleaved with repeated DOM mutations.
- Prevent unnecessary component re-renders and remounting.
- Virtualize genuinely large datasets when measurement demonstrates a benefit.
- Defer nonessential analytics, third-party scripts and expensive below-the-fold functionality.
- Prefer efficient implementations over indiscriminate memoization.

## 13. Request Lifecycle Engineering

- Deduplicate identical in-flight requests.
- Cancel obsolete read requests using AbortController or framework-native mechanisms.
- Prevent stale search responses from replacing newer results.
- Debounce expensive remote searches without delaying input feedback.
- Preserve immediate local typing and selection behavior.
- Retry failed requests selectively with appropriate backoff.
- Distinguish safe read retries from mutations that risk duplicate execution.
- Preserve useful cached results when temporary network failures occur.
- Represent offline, pending, success, partial-success and failure states explicitly.

## 14. Navigation Continuity

- Preserve persistent application shells, navigation and unaffected content between route changes.
- Avoid unnecessary full-page reloads.
- Preserve useful browser back and forward behavior.
- Keep URLs synchronized with meaningful navigational state.
- Restore scroll position and relevant filters when returning to previous views.
- Preserve eligibility for browser back-forward cache where practical.
- Avoid delaying navigation with elaborate exit animations.

## 15. Measurable Performance Standards

Target good Core Web Vitals at the 75th percentile of real-user experiences:

- INP: 200 ms or less.
- LCP: 2.5 seconds or less.
- CLS: 0.1 or less.

Additionally:

- Target initial visual interaction acknowledgment within 100 ms.
- Measure performance on realistic mobile hardware and network conditions.
- Test cold-cache and warm-cache visits separately.
- Inspect network waterfalls, long tasks, rendering costs and interaction latency.
- Compare results before and after optimization.
- Use real-user monitoring where available.
- Treat synthetic performance scores as diagnostic tools, not proof of real-world responsiveness.

## 16. Anti-Slop Performance Guardrails

- Never simulate speed while ignoring actual performance bottlenecks.
- Never add artificial delays for aesthetic reasons.
- Never introduce animation before fixing interaction latency.
- Never reset an entire interface because a single component is updating.
- Never use decorative loading states to conceal architectural problems.
- Never prefetch indiscriminately.
- Never sacrifice correctness, security or accessibility for perceived speed.
- Reuse the project's existing router, cache and state-management infrastructure before introducing new dependencies.
- Reject optimizations that increase resource consumption or implementation complexity without a measurable or meaningful user benefit.
