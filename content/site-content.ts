export type ProofPoint = {
  value: string;
  label: string;
};

export type ApplicationPoint = {
  label: string;
  detail: string;
  status: string;
  route?: string;
  action?: string;
};

export type SystemStep = {
  label: string;
  detail: string;
};

export type NodeSpec = {
  id: string;
  label: string;
  value?: string;
};

export type TrlLevel = {
  level: number;
  phase: "research" | "development" | "demonstration" | "deployment";
  title: string;
  summary: string;
  qvetContext: string;
  status: "complete" | "current" | "next" | "target" | "upcoming";
};

export type PartnerLogo = {
  src: string;
  name: string;
  role: string;
  width: number;
  height: number;
};

export type PartnerGroup = {
  label: string;
  logos: readonly PartnerLogo[];
};

export type DeploymentStage = {
  label: string;
  scale: string;
  detail: string;
};

export type ContactCard = {
  audience: string;
  title: string;
  detail: string;
};

export const siteContent = {
  metadata: {
    title: "QVET | Environmental intelligence for the physical world",
    description:
      "QVET is an environmental-intelligence network that turns physical-world change into usable state for critical infrastructure and autonomous machines.",
    keywords: [
      "physical AI",
      "environment intelligence",
      "environmental intelligence",
      "WorldGraph",
      "edge intelligence",
      "autonomous systems",
      "autonomous machine perception",
      "intelligent infrastructure",
      "critical infrastructure intelligence",
      "traffic intelligence",
      "Solana DePIN",
    ],
  },
  navigation: [
    { label: "Platform", href: "#system-overview" },
    { label: "Applications", href: "#applications" },
    { label: "Autonomy", href: "/autonomy" },
    { label: "Status", href: "#product-status" },
    { label: "Traffic", href: "#benchmark" },
    { label: "Contact", href: "#contact" },
  ],
  hero: {
    headline:
      "Environmental-intelligence network for critical infrastructure and autonomous machines",
    headlineLines: [
      "Environmental-intelligence network",
      "for critical infrastructure and",
      "autonomous machines",
    ] as const,
    supporting:
      "QVET observes change in the physical world and turns it into usable state for machines, infrastructure, and operators.",
    networkLines: [
      "Solana provides shared verification,",
      "programmable funding, and settlement",
      "where distributed participation matters.",
    ] as const,
    actions: [
      { label: "Traffic", href: "#benchmark" },
      { label: "Autonomy", href: "/autonomy" },
      { label: "Corridors", href: "#corridor-direction" },
    ],
    partnerGroups: [
      {
        label: "Backed by",
        logos: [
          {
            src: "/media/partners/plug-and-play.png",
            name: "Plug and Play",
            role: "Backer",
            width: 3602,
            height: 680,
          },
          {
            src: "/media/partners/Astana-Hub.png",
            name: "Astana Hub",
            role: "CEME program backer",
            width: 1680,
            height: 447,
          },
          {
            src: "/media/partners/superteam-georgia.webp",
            name: "Superteam Georgia",
            role: "Selected program backer",
            width: 400,
            height: 400,
          },
        ],
      },
      {
        label: "Powered by",
        logos: [
          {
            src: "/media/partners/rashi.svg",
            name: "Rashi",
            role: "Technology partner",
            width: 622,
            height: 311,
          },
        ],
      },
    ] satisfies PartnerGroup[],
  },
  commercialProof: {
    eyebrow: "Commercial work",
    headline: "A platform grounded in real operations.",
    body: "QVET's first commercial program is in municipal transport. The same sensing and intelligence foundation supports further applications as they validate.",
    metrics: [
      { value: "$140,000", label: "Paid municipal contract value" },
      { value: "6", label: "Signed LOIs" },
      { value: "$4.6M", label: "Potential value represented by signed LOIs" },
    ] satisfies ProofPoint[],
    groups: [
      {
        label: "Paying customer",
        logos: [
          {
            src: "/Tbilisi-city-hall.png",
            name: "Tbilisi City Hall",
            role: "Municipal government, Georgia",
            width: 200,
            height: 200,
          },
        ],
      },
      {
        label: "Implementation partners",
        logos: [
          {
            src: "/Delta.png",
            name: "Delta",
            role: "State scientific-technical center, Georgia",
            width: 633,
            height: 634,
          },
          {
            src: "/AzRy.png",
            name: "AzRy",
            role: "Tbilisi transit technology modernization",
            width: 600,
            height: 300,
          },
        ],
      },
    ] satisfies PartnerGroup[],
  },
  editorial: {
    eyebrow: "The problem",
    statement:
      "Digital systems lose value when their view of the physical world goes stale.",
    primary:
      "Geometry changes. Movement shifts. Hazards appear. QVET creates current, machine-readable state for systems that need to understand and respond to those changes.",
    imageAlt:
      "An urban intersection at night with vehicles and pedestrians moving through several approaches.",
    applications: [
      {
        label: "Moving machines",
        detail:
          "Fresh spatial features, change signals, and movement patterns for autonomous vehicles, mapping systems, and field robotics.",
        status: "Autonomy application",
        route: "/autonomy",
        action: "Explore autonomy",
      },
      {
        label: "Managed infrastructure",
        detail:
          "Local awareness, decision support, and coordination for transport networks and other distributed physical assets.",
        status: "Operational application",
      },
      {
        label: "Monitored corridors",
        detail:
          "Onboard sensing and wayside units can extend awareness at curves, tunnels, crossings, and other limited-sight-line environments.",
        status: "Exploratory application",
      },
    ] satisfies ApplicationPoint[],
    conditionExplorer: {
      eyebrow: "Condition sequences",
      introduction:
        "Compare what remains usable as optical visibility changes.",
      conditions: [
        {
          id: "visible",
          label: "Camera visible",
          media: [
            {
              label: "Road view",
              alt: "Road traffic moving through clear daytime conditions with visible vehicles and lane context.",
              motionSrc: "/media/environment/camera-visible-wide.webp",
              posterSrc: "/media/environment/camera-visible-wide-poster.webp",
            },
            {
              label: "Multi-sensor view",
              alt: "Multi-sensor road sequence in clear conditions with visible scene context and radar returns.",
              motionSrc: "/media/environment/camera-visible-multisensor.webp",
              posterSrc:
                "/media/environment/camera-visible-multisensor-poster.webp",
            },
          ],
        },
        {
          id: "degraded",
          label: "Partially degraded",
          media: [
            {
              label: "Mixed visibility",
              alt: "Road sequence with partially degraded optical visibility and persistent spatial returns.",
              motionSrc: "/media/environment/weather-degraded.webp",
              posterSrc: "/media/environment/weather-degraded-poster.webp",
            },
          ],
        },
        {
          id: "obscured",
          label: "Camera obscured",
          media: [
            {
              label: "Road view",
              alt: "Road sequence where weather obscures the optical scene while detected movement remains represented.",
              motionSrc: "/media/environment/camera-obscured-wide.webp",
              posterSrc: "/media/environment/camera-obscured-wide-poster.webp",
            },
            {
              label: "Multi-sensor view",
              alt: "Multi-sensor sequence where camera visibility is obscured and radar returns remain available.",
              motionSrc: "/media/environment/camera-obscured-multisensor.webp",
              posterSrc:
                "/media/environment/camera-obscured-multisensor-poster.webp",
            },
          ],
        },
      ] as const,
    },
  },
  systemOverview: {
    eyebrow: "The QVET system",
    headline: "One intelligence layer across changing environments.",
    body: "Fixed and mobile nodes observe change. Edge and cloud systems turn it into local decisions or versioned environment data.",
    platforms: [
      {
        label: "Observe",
        detail: "Fixed and mobile nodes capture movement and physical change.",
      },
      {
        label: "Understand",
        detail:
          "Quantum Verse resolves local state, persistent features, and coordinated decisions.",
      },
      {
        label: "Use",
        detail:
          "Outputs reach controllers, machine APIs, WorldGraph products, and network workflows.",
      },
    ] satisfies SystemStep[],
    model: {
      caption: "QVET fixed-node hardware concept",
      action: "Explore the 3D model",
      interactionHint: "Drag to rotate. Use controls to zoom.",
      loading: "Preparing product model",
      unavailable:
        "The interactive model is unavailable on this device. This static view shows one QVET fixed-node hardware concept.",
    },
  },
  productStatus: {
    eyebrow: "Product status",
    headline: "Working software. Hardware validation in progress.",
    readinessKicker: "Roadside program readiness",
    readinessIntro:
      "The TRL marker below tracks the roadside traffic program. Mobile environment intelligence has a separate capture, replay, and field-validation path.",
    currentTrl: 5,
    targetTrl: 9,
    evidence: [
      {
        label: "Built",
        detail:
          "Deterministic simulation, sensor capture and replay, WorldGraph generation, edge coordination, and Solana marketplace code.",
      },
      {
        label: "Validating",
        detail:
          "The roadside traffic program is at TRL 5. Hardware and field interfaces are moving through representative testing.",
      },
      {
        label: "Next",
        detail:
          "Representative corridor hardware trials and repeatable mobile sensing validation with measured field data.",
      },
    ],
    trlLevels: [
      {
        level: 1,
        phase: "research",
        title: "Basic principles observed",
        summary:
          "Scientific research begins and initial findings are translated into future development.",
        qvetContext:
          "Foundational research into coordinated signal control and privacy-preserving intersection sensing.",
        status: "complete",
      },
      {
        level: 2,
        phase: "research",
        title: "Technology concept formulated",
        summary:
          "Basic principles are studied and practical applications are identified.",
        qvetContext:
          "QVET architecture defined for retrofit city signal networks with decentralized edge decisioning.",
        status: "complete",
      },
      {
        level: 3,
        phase: "research",
        title: "Proof of concept",
        summary:
          "Analytical and experimental studies validate whether the technology is viable.",
        qvetContext:
          "Early models validated queue-pressure logic, corridor coordination, and sensing approach.",
        status: "complete",
      },
      {
        level: 4,
        phase: "development",
        title: "Laboratory validation",
        summary:
          "Component technologies are tested together in a laboratory or controlled environment.",
        qvetContext:
          "Perception, Quantum Verse, and simulation components integrated in offline environments.",
        status: "complete",
      },
      {
        level: 5,
        phase: "development",
        title: "Relevant environment validation",
        summary:
          "Breadboard technology undergoes rigorous testing in environments as realistic as possible.",
        qvetContext:
          "Quantum Verse validated in relevant traffic simulation; multi-radar QVET Node prototype in development.",
        status: "current",
      },
      {
        level: 6,
        phase: "demonstration",
        title: "Representative prototype",
        summary:
          "A fully functional prototype is demonstrated in a representative environment.",
        qvetContext:
          "End-to-end corridor prototype with field hardware, controller interface, and live KPI measurement.",
        status: "next",
      },
      {
        level: 7,
        phase: "demonstration",
        title: "Operational demonstration",
        summary:
          "A working system is demonstrated in an operational environment.",
        qvetContext:
          "Pilot corridor deployment with municipal partners under real traffic and controller constraints.",
        status: "upcoming",
      },
      {
        level: 8,
        phase: "deployment",
        title: "Field qualified",
        summary:
          "The system is tested and qualified for implementation into existing city infrastructure.",
        qvetContext:
          "Hardware, integration, and operations qualified for broader municipal rollout.",
        status: "upcoming",
      },
      {
        level: 9,
        phase: "deployment",
        title: "Proven in operations",
        summary:
          "Technology is proven through successful mission-scale operational deployment.",
        qvetContext:
          "Target: recurring operational deployment across connected city traffic networks.",
        status: "target",
      },
    ] satisfies TrlLevel[],
    targetsLabel: "Platform design principles",
    specs: [
      { id: "coverage", label: "Distributed physical sensing" },
      { id: "range", label: "Local response where timing matters" },
      { id: "accuracy", label: "Versioned environment state" },
      { id: "altitude", label: "Edge and cloud processing" },
      { id: "targets", label: "Interoperable machine outputs" },
      { id: "waterproof", label: "Privacy-conscious data handling" },
      { id: "weather", label: "Verifiable network coordination" },
    ] satisfies NodeSpec[],
    prototype: {
      headline: "From observed state to coordinated action",
      body: "Traffic coordination is one working application of the platform: local state, neighboring context, and a safe response remain synchronized.",
      accessibleLabel:
        "Prototype visualization of the QVET sensing and decision concept.",
      imageAlt:
        "QVET Node sensing vehicles and pedestrian demand across an urban intersection.",
      stages: [
        { index: "01", label: "Sense" },
        { index: "02", label: "Track" },
        { index: "03", label: "Estimate" },
        { index: "04", label: "Coordinate" },
        { index: "05", label: "Decide" },
      ],
    },
  },
  quantumVerse: {
    eyebrow: "Quantum Verse",
    headline: "One intelligence system. Different operating loops.",
    body: "Local control stays at the edge. WorldGraph and network workflows run in the cloud.",
    modes: [
      {
        label: "Time-critical edge",
        detail:
          "Nodes resolve immediate state and select safe local actions without waiting for a cloud or on-chain round trip.",
      },
      {
        label: "Environment intelligence cloud",
        detail:
          "Distributed observations become versioned WorldGraph tiles, freshness signals, and aggregated movement intelligence.",
      },
    ],
    marketplace: {
      eyebrow: "Solana marketplace",
      headline: "Demand funds the places that need new data.",
      body: "Enterprise customers fund mapping missions in USDC. Accepted contributions are paid from program-controlled escrow with quote-level replay protection.",
      flow: [
        "Customer funds a mission",
        "Fleet covers requested cells",
        "QVET verifies the contribution",
        "USDC is released from escrow",
      ],
      note: "Sensor captures, session records, and WorldGraph tiles stay off-chain.",
    },
  },
  benchmark: {
    eyebrow: "Traffic intelligence",
    headline: "Signals that respond as one corridor.",
    body: "On the same 16-intersection simulation, coordinated control reduced network waiting time and queue pressure against fixed-time signals.",
    maps: {
      without: {
        label: "Fixed-time baseline",
        detail:
          "Queues propagate across intersections operating without network-level coordination.",
        alt: "Simulated corridor under fixed-time signal control, with heavier congestion along the route.",
      },
      with: {
        label: "Quantum Verse",
        detail:
          "Connected intersections share traffic state and coordinate timing within safety constraints.",
        alt: "Same simulated corridor under Quantum Verse coordination, with shorter bottlenecks and more balanced flow.",
      },
    },
    result: {
      value: "34%",
      label: "lower simulated congestion",
    },
  },
  businessModel: {
    eyebrow: "How QVET is bought",
    headline:
      "Buy environment data, deploy an operational system, or fund targeted coverage.",
    stages: [
      {
        label: "Environment data",
        scale: "Subscriptions and enterprise access",
        detail:
          "Versioned spatial products, change signals, and machine interfaces",
      },
      {
        label: "Operational system",
        scale: "Hardware-enabled software",
        detail:
          "Deployed nodes, integration, recurring intelligence software, monitoring, and support",
      },
      {
        label: "Targeted coverage",
        scale: "Funded collection",
        detail:
          "Targeted collection campaigns with contribution verification and programmable settlement",
      },
    ] satisfies DeploymentStage[],
  },
  contact: {
    eyebrow: "Work with QVET",
    headline: "Build what moves next.",
    cards: [
      {
        audience: "For machine builders",
        title: "Add current environment state",
        detail:
          "Discuss spatial products, change signals, operating areas, and machine interfaces.",
      },
      {
        audience: "For infrastructure operators",
        title: "Build local operational awareness",
        detail:
          "Review the physical environment, integration boundary, pilot scope, and measurable outcomes.",
      },
      {
        audience: "For strategic partners",
        title: "Build the sensing network",
        detail:
          "Work with QVET on fleet access, hardware integration, infrastructure, or market deployment.",
      },
    ] satisfies ContactCard[],
    email: "contact@qvet.ai",
    linkedin: "https://www.linkedin.com/company/qvetai",
    emailPrompt: "Reach us at",
    copyright:
      "© 2026 Quantum Verse Elevated Transportation. All rights reserved.",
  },
} as const;
