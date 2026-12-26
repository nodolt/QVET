# QVET brand and public content

## Company statement

QVET provides environmental and behavioural intelligence for autonomous machines. Traffic was QVET's first application. It is discontinued and no longer in active development.

## Public routes

- `/`: company overview, verified proof, shared technology, product status, and contact.
- `/autonomy`: commercial explanation for autonomous-mobility, mapping, and robotics teams.
- `/autonomy/demo`: responsive deterministic technical demonstration with explicit fixture and settlement provenance. Small screens use a stacked workflow with touch-sized controls.

## Information architecture

- The homepage uses six primary sections: company position, applications, system, operating loops, product status, and traffic evidence. Commercial models sit with the contact footer instead of repeating the system story in another standalone section.
- The autonomy page has one primary desktop-demo path in the hero and one persistent navigation link. Marketing copy explains customer outputs in plain language; engineering formats remain in technical documentation and the demo.
- The desktop autonomy demo presents the deterministic workflow as coverage funding, capture replay, WorldGraph publication, and settlement. Secondary viewport controls remain available through progressive disclosure.

## Visual system

- Near-black surfaces, off-white type, muted grey, restrained green, amber, and rust.
- Instrument Sans for editorial copy and IBM Plex Mono for technical labels.
- Square edges, fine rules, strong alignment, generous negative space, and restrained reveal motion.
- `app/globals.css` opens with the marketing system: one page container, nine type sizes, one spacing scale, and four layout breakpoints (480, 768, 1024 and 1280 pixels). Two-column sections share one split with the hero. Use those tokens instead of new values.
- From 1024 pixels wide, the homepage container is 1120 pixels and every `.screen` holds one idea that fits below the menu at 1280x650, 1440x780, 1536x730 and 1920x950. Give each screen one focal point and at most one filled button. Separate groups with space before lines, and never nest bordered boxes.
- Show clips at about 75 percent of their real pixel width or less on desktop, in a frame that matches their own ratio. Never scale them above their real size, sharpen them or re-encode them.
- Hardware, maps, simulation output, and system diagrams must explain a real part of the product.
- Marketing media stays compact and poster-first. Motion loads only when its evidence is visible, and reduced-motion or data-saving preferences keep the static frame.
- Avoid gradients, neon crypto decoration, glass effects, generic card grids, stock icon walls, and decorative motion.

## Product language

Use:

- radar-powered environment intelligence
- physical intelligence
- WorldGraph
- autonomous mobility
- mobile radar sensing
- customer-funded mapping missions
- USDC campaign escrow and contributor settlement

Keep these boundaries visible:

- WorldGraph is a versioned spatial model, not a photorealistic mesh.
- Traffic is discontinued. Describe it in the past tense, as QVET's first application.
- Radar captures and derived environment data stay off-chain.
- The autonomy public demo uses deterministic fixture data unless a source is explicitly labelled otherwise.
- The 34% result comes from traffic simulation on identical inputs.
- QVET has a working hardware prototype. Label its power, temperature and enclosure figures as specifications.
- Rail and critical-infrastructure applications are exploratory.

## Editorial standard

Lead with the product and the physical problem. Use short paragraphs and concrete nouns. Prefer a useful visual, table, or technical boundary over another block of explanatory copy. Do not use inflated category claims, vague superlatives, or language that implies deployments or validation that have not occurred.

## Contact

- Email: `contact@qvet.ai`
- LinkedIn: `https://www.linkedin.com/company/qvetai`
