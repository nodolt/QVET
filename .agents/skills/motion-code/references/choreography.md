# Choreography

Timing for several linked states and elements. Part of the [motion-code skill](../SKILL.md).

## Entrance easing

Use decelerating easing for elements entering the interface.

A suitable starting curve:

```css
cubic-bezier(0.16, 1, 0.3, 1)
```

The movement should acknowledge the interaction immediately and settle smoothly into its final position.

Avoid slow acceleration for routine menus, tooltips, and popovers.

## Movement easing

For an existing object moving between positions, use smooth acceleration followed by deceleration.

Starting curve:

```css
cubic-bezier(0.4, 0, 0.2, 1)
```

Select the motion model according to the interaction:

Entering object: Deceleration toward its destination.

Exiting object: Acceleration away or a concise fade.

Persistent object changing position: Acceleration followed by deceleration.

Actively dragged object: Direct pointer tracking.

Released object: Appropriate spring, snap, or velocity-based settling.

Do not apply one global easing curve to every type of movement.

## Staggered lists

When a short list benefits from an entrance sequence, apply approximately 20-30ms between neighboring items.

Calculate the start delay using a capped index:

```text
delay = min(index * 30ms, 120ms)
```

Avoid unbounded cumulative delays.

Do not stagger:

- Search results during typing.
- Frequently opened command menus.
- Large data tables.
- Virtualized collections.
- Essential information users need immediately.

The animation must not delay logical availability or focus.

## Transform origins

Anchor overlay entrances to their associated triggers.

Examples:

- Dropdown below a button: origin near its upper edge.
- Menu aligned to the right: origin near its upper-right corner.
- Popover above a trigger: origin near its lower edge.

Calculate origins from the final rendered placement.

Never assume a menu remains below its trigger when viewport constraints force it above or beside the trigger.

For Radix UI:

```css
.popover-content {
  transform-origin: var(--radix-popover-content-transform-origin);
}
```

Use the equivalent positioning information from the project's existing overlay library.

## Exits

When an overlay closes, return it visually toward the same origin from which it opened.

This preserves the relationship between trigger and overlay.

If the original anchor no longer exists or is no longer visible, use an appropriate short fade instead of animating toward an invalid position.

Closing animation must not obstruct focus restoration, navigation, or subsequent interaction.

## Entry and exit durations

Routine exit animations should generally be faster than entrances.

Suggested starting relationship:

```text
exitDuration = entranceDuration * 0.8
```

Examples:

- 200ms entrance / 160ms exit
- 250ms entrance / 200ms exit

This is a visual heuristic, not a universal law.

Use different timing when object identity, spatial comprehension, or meaningful transitions require it.

Do not shorten an important exit so aggressively that the user loses context.

## Overlapping states

When replacing one visual state with another, avoid unnecessary blank intervals between the outgoing and incoming representations.

Weak sequence:

old state exits -> empty pause -> new state enters

Preferred sequence:

old state exits while new state enters

Overlap approximately 20-50ms as an initial experiment.

Adjust based on content type and visual clarity.

For rapidly changing text, consider a masked transition or direct state replacement instead of overlapping unreadable text.

When two visual layers temporarily coexist:

- Only one logical interactive state should be active.
- Prevent duplicate accessible announcements.
- Prevent ghost controls from receiving pointer or keyboard input.
- Preserve stable container geometry.
- Remove obsolete visual layers after completion.

## Secondary settling

Allow a secondary detail to finish slightly after its primary object.

Examples:

- A notification badge settling after its container.
- A small icon settling after a panel.
- A decorative handle reacting to a released object.

Use approximately 30-60ms of secondary delay as a starting range.

Do not delay the actual content, interaction availability, or status announcement.

Avoid choreographing every child element independently.

## Curved movement

Use curved paths when an object visibly transfers between meaningful locations.

Examples:

- A product moving toward a shopping cart.
- A file transferring into a folder.
- A card returning to its source collection.

Choose arc height relative to travel distance and surrounding content.

For compact object transfers, an arc around 16-32px often provides a useful starting point.

Keep the destination recognizable.

Avoid curved paths for sliders, direct manipulation, precise controls, and ordinary directional navigation.

## Elastic deformation

For appropriate moving switches, knobs, and handles, introduce a subtle stretch along the direction of travel.

Suggested maximum horizontal scale:

```text
scaleX = 1.12
```

Approximate corresponding vertical compression:

```text
scaleY = 1 / 1.12
scaleY = 0.893
```

This approximately preserves the object's two-dimensional area.

Apply deformation according to motion intensity or velocity.

Restore the original proportions when the object settles.

Animate the inner visual shape independently of the hit area.

Do not distort labels or essential numeric information.
