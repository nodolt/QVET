---
name: qvet-visual-qa
description: Verify a QVET page in a real browser across widths, motion settings and media fallbacks.
metadata:
  group: qa
---

# QVET visual QA

1. Run the production build and server with the pinned Node version.
2. Capture the target route at 1440, 1280, 1024, 768, 430, 390, 360, and 320 pixel widths.
3. Check heading hierarchy, section rhythm, content density, wrapping, clipping, horizontal overflow, and fixed navigation.
4. Test every link and control with keyboard input. Confirm visible focus and practical touch targets.
5. Emulate reduced motion and data saver. Verify posters, static model fallbacks, and readable content without animation.
6. Check the browser console and failed network requests.
7. Compare the result with the existing QVET palette, typography, square edges, fine rules, and restrained motion.
8. Record exact failures and rerun the same checks after fixes.
