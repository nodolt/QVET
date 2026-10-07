export type ProofPoint = {
  value: string;
  label: string;
};

export type FailureMode = {
  label: string;
  detail: string;
};

export type ProblemStat = {
  value: string;
  label: string;
  source: string;
};

export type SystemStep = {
  label: string;
  detail: string;
};

export type NetworkLayerItem = {
  label: string;
  detail: string;
};

export type NodeSpec = {
  id: string;
  label: string;
  value?: string;
};

export type MetricTarget = {
  value: string;
  label: string;
};

export type TrlLevel = {
  level: number;
  phase: "research" | "development" | "demonstration" | "deployment";
  title: string;
  summary: string;
  qvetContext: string;
  status: "complete" | "current" | "next" | "target" | "upcoming";
};

export type ComparisonRow = {
  system: string;
  sensing: string;
  data: string;
  decision: string;
  coordination: string;
  deployment: string;
  highlight?: boolean;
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

export type MoatPoint = {
  label: string;
  detail: string;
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
    title: "QVET | Radar-powered edge AI for coordinated city traffic",
    description:
      "QVET builds radar-powered edge AI infrastructure for coordinated city traffic, using Solana-backed shared network state to connect physical nodes into one verifiable network.",
    keywords: [
      "intelligent traffic management",
      "adaptive traffic signal control",
      "smart city infrastructure",
      "edge AI infrastructure",
      "urban mobility technology",
      "radar traffic sensing",
    ],
  },
  navigation: [
    { label: "Autonomy Console", href: "/autonomy" },
    { label: "System", href: "#system-overview" },
    { label: "Quantum Verse", href: "#quantum-verse" },
    { label: "Product status", href: "#product-status" },
    { label: "Benchmark", href: "#benchmark" },
    { label: "Why QVET", href: "#difference" },
    { label: "Contact", href: "#contact" },
  ],
  hero: {
    eyebrow: "Radar-powered traffic infrastructure",
    headline: "Coordinate city traffic as one intelligent network",
    headlineLines: [
      "Coordinate city traffic",
      "as one intelligent",
      "network",
    ] as const,
    supporting:
      "QVET combines privacy-preserving radar nodes, decentralized edge AI, and Solana-backed network state to give intersections live awareness and coordinate existing traffic signals as one verifiable network.",
    brandLine: "Move the city, not just the lights",
  },
  commercialProof: {
    eyebrow: "Commercial proof",
    headline: "Paid city demand. Regional deployment access.",
    body: "QVET has secured a $140,000 municipal contract and is building its deployment network through government technology, infrastructure, and smart-city partners across Eurasia.",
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
      {
        label: "Regional partners",
        logos: [
          {
            src: "/sergek-group.png",
            name: "Sergek Group",
            role: "Smart-city platforms, Kazakhstan",
            width: 900,
            height: 900,
          },
          {
            src: "/Qaztech.png",
            name: "Qaztech Alliance",
            role: "Technology alliance, Kazakhstan",
            width: 1680,
            height: 985,
          },
          {
            src: "/Center-for-Management-Technologies-of-Yerevan-City.png",
            name: "CMT Yerevan",
            role: "Digitalization arm, Yerevan Municipality",
            width: 447,
            height: 447,
          },
          {
            src: "/Balcom-Group.png",
            name: "Balcom Group",
            role: "Government infrastructure technology",
            width: 362,
            height: 138,
          },
        ],
      },
    ] satisfies PartnerGroup[],
  },
  editorial: {
    eyebrow: "The problem",
    statement: "Traffic is a network problem. Most signals still act alone.",
    primary:
      "Preset signals cannot respond to changing demand. Camera-heavy systems depend on visibility, placement, and privacy acceptance. Infrastructure-heavy adaptive platforms remain difficult for many growing cities to deploy at network scale.",
    impact:
      "The result is preventable queue growth, unnecessary stopping, longer pedestrian waits, fuel waste, and slower movement through critical corridors.",
    supporting:
      "Cities do not only need better signal software. They need a reliable sensing and decision layer at every intersection.",
    failureModes: [
      {
        label: "Fixed schedules",
        detail:
          "Preset timing plans hold green over empty lanes while queues build a block away, because nothing at the intersection observes live demand.",
      },
      {
        label: "Camera dependency",
        detail:
          "Camera performance can degrade in darkness, rain, fog, and glare, coverage depends on placement, and video collection faces privacy resistance.",
      },
      {
        label: "Infrastructure-heavy legacy systems",
        detail:
          "Adaptive platforms built around large sensor and communication buildouts remain costly and slow for many growing cities to deploy at network scale.",
      },
    ] satisfies FailureMode[],
    stats: [
      {
        value: "62%",
        label: "Of urban areas saw higher traffic delay in 2025 than in 2024",
        source: "INRIX 2025 Global Traffic Scorecard",
      },
      {
        value: "19–44%",
        label: "Delay reductions reported across adaptive signal deployments",
        source: "U.S. DOT ITS Deployment Evaluation synthesis",
      },
      {
        value: "500K–5M",
        label:
          "Target city profile: dense cities with existing signal networks",
        source: "QVET beachhead ICP",
      },
    ] satisfies ProblemStat[],
    economicCost: {
      value: "$85.8B",
      label: "Annual time cost of congestion in the United States",
      source: "INRIX 2025 Global Traffic Scorecard",
    } satisfies ProblemStat,
  },
  systemOverview: {
    eyebrow: "The QVET system",
    headline: "Every intersection gets its own sensing and decision layer",
    body: "QVET combines radar-based traffic perception with decentralized edge decisioning. Each node builds a live traffic state, Quantum Verse selects safe timing actions locally, and Solana provides the authenticated shared state that connects physical QVET Nodes into one network. Time-critical control remains at the edge.",
    steps: [
      {
        label: "Sense",
        detail:
          "QVET Node tracks vehicles, queues, movement, speed, direction, and pedestrian demand without recording video.",
      },
      {
        label: "Decide",
        detail:
          "Quantum Verse evaluates local and neighboring traffic pressure and selects an action within controller safety constraints.",
      },
      {
        label: "Coordinate",
        detail:
          "Nodes publish and read authenticated network state through Solana, while low-latency local links handle time-critical coordination.",
      },
    ] satisfies SystemStep[],
    controllerNote:
      "QVET is designed to integrate with existing traffic controllers through supported standard or relay interfaces.",
    architecture: [
      {
        index: "01",
        label: "Sense",
        detail: "Privacy-preserving multi-radar perception at the intersection",
      },
      {
        index: "02",
        label: "Process",
        detail: "On-device perception, tracking, and inference",
      },
      {
        index: "03",
        label: "Connect",
        detail:
          "Solana-backed shared state with low-latency local coordination",
      },
      {
        index: "04",
        label: "Control",
        detail: "Standard or relay interface to existing traffic controllers",
      },
    ],
    model: {
      caption: "QVET Node",
      interactionHint: "Drag to rotate. Use controls to zoom.",
      loading: "Preparing product model",
      unavailable:
        "The interactive product model is unavailable on this device. This static view shows the QVET Node design.",
    },
  },
  productStatus: {
    eyebrow: "Product status",
    headline: "Software validated. Hardware moving into field testing.",
    readinessKicker: "Our technology readiness level",
    readinessIntro:
      "Technology Readiness Levels (TRL) measure how mature a technology is, from basic research through operational deployment.",
    currentTrl: 5,
    targetTrl: 9,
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
    targetsLabel: "Technical design targets",
    specs: [
      { id: "coverage", label: "Broad-angle multi-radar coverage" },
      {
        id: "range",
        label: "Vehicle detection under suitable conditions",
        value: "Up to 300 m",
      },
      { id: "accuracy", label: "Distance accuracy", value: "≤0.2 m" },
      { id: "altitude", label: "Stable altitude output", value: "≤40 m" },
      { id: "targets", label: "Simultaneous tracked objects", value: "≥64" },
      { id: "waterproof", label: "Enclosure rating", value: "IP68" },
      { id: "weather", label: "Outdoor continuous operation" },
    ] satisfies NodeSpec[],
    prototype: {
      headline: "From traffic state to coordinated action",
      body: "The prototype visualization shows how QVET identifies changing demand, builds a local traffic state, exchanges context with neighboring intersections, and selects a coordinated response.",
      accessibleLabel:
        "AI-generated prototype visualization of the QVET sensing and decision concept.",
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
    headline: "Local decisions. Shared network intelligence.",
    body: "Quantum Verse is QVET's decentralized multi-agent intelligence engine. Each intersection evaluates live traffic locally, reads authenticated network state from other QVET Nodes, and coordinates signal timing within the traffic controller's existing safety constraints.",
    logic: [
      "Estimate live state",
      "Detect pressure and queue imbalance",
      "Read authenticated network state",
      "Select a safe coordinated action",
      "Execute, verify, and measure the result",
    ],
    networkLayer: {
      eyebrow: "Solana network layer",
      depinLabel: "Decentralized physical infrastructure",
      headline: "QVET is a Solana-native DePIN",
      summary:
        "QVET Nodes make decisions locally, then participate in one shared and verifiable global network through Solana.",
      items: [
        {
          label: "Identity",
          detail: "Verify legitimate QVET Nodes",
        },
        {
          label: "Shared state",
          detail: "Authenticate selected operating state",
        },
        {
          label: "Proof",
          detail: "Preserve verifiable decision history",
        },
      ] satisfies NetworkLayerItem[],
      note: "Raw radar data stays local. Only selected network state and verification records are shared.",
      diagram: {
        nodeA: "QVET Node A",
        nodeB: "QVET Node B",
        network: "Solana network",
        sharedState: "Shared network state",
        localLink: "Low-latency coordination",
        accessibleLabel:
          "QVET Node A and QVET Node B use a direct low-latency link for immediate coordination while both participate in Solana-backed shared network state.",
      },
    },
    videos: [
      {
        src: "/quantum-decision-queue-v1.mp4",
        poster: "/quantum-decision-queue-v1.webp",
        label: "Vehicle and queue tracking",
        meta: "PCD+TRK",
      },
      {
        src: "/quantum-decision-lanes-v1.mp4",
        poster: "/quantum-decision-lanes-v1.webp",
        label: "Multi-lane traffic-state estimation",
        meta: "PCD+TRK",
      },
    ],
  },
  benchmark: {
    eyebrow: "Same-input simulation benchmark",
    headline: "Same network. Same demand. Different signal intelligence.",
    body: "We ran the same simulated corridor twice using identical traffic demand, routes, road geometry, and evaluation time. Only the signal-control method changed.",
    variables: [
      "Same network",
      "Same demand",
      "Same routes",
      "Same evaluation period",
      "Different signal-control method",
    ],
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
      detail:
        "Measured as lower network waiting time and queue pressure against a fixed-time baseline on the same 16-intersection network, traffic demand, routes, and evaluation period.",
    },
    methodology: {
      title: "View benchmark methodology",
      body: "Both runs used the same 16-intersection network, traffic volume, routes, and simulation window. Quantum Verse was the only changed variable. It coordinated signal phases using shared traffic state while remaining within predefined timing and safety constraints. Congestion improvement reflects reduced network waiting time and queue pressure relative to the fixed-time baseline. The methodology and result were reviewed by DELTA traffic engineers.",
    },
  },
  difference: {
    eyebrow: "Why QVET",
    headline:
      "Integrated sensing and decentralized control for cities legacy systems under-serve.",
    body: "QVET combines radar-first perception, local decisioning, Solana-backed network state, controller integration, and node-to-node coordination in one retrofit architecture. The system is designed for cities that need network-level traffic intelligence without relying entirely on camera infrastructure, continuous cloud control, or large-scale signal replacement.",
    moats: [
      {
        label: "Integrated stack",
        detail:
          "QVET controls both the sensing layer and the decision layer, reducing dependence on fragmented city data.",
      },
      {
        label: "Retrofit deployment",
        detail:
          "The system is designed to work with existing traffic-light infrastructure rather than requiring complete signal replacement.",
      },
      {
        label: "Regional access",
        detail:
          "Government technology and infrastructure partners create a route into cities where procurement access is a major barrier.",
      },
      {
        label: "Operational learning",
        detail:
          "Each deployment produces traffic-state, integration, and corridor-performance knowledge that improves deployment and optimization workflows.",
      },
    ] satisfies MoatPoint[],
    tableCaption: "How common traffic-control system architectures compare",
    columns: [
      "System",
      "Sensing",
      "Data collection",
      "Decision model",
      "Coordination",
      "Deployment model",
    ],
    rows: [
      {
        system: "Fixed timing",
        sensing: "None or basic detection",
        data: "Minimal",
        decision: "Preset plans",
        coordination: "None",
        deployment: "Low complexity",
      },
      {
        system: "Camera-based adaptive",
        sensing: "Visual sensing",
        data: "Video or derived data",
        decision: "Central, cloud, or edge",
        coordination: "Varies",
        deployment: "Depends on camera coverage",
      },
      {
        system: "Legacy adaptive systems",
        sensing: "Existing detectors or mixed sensing",
        data: "Varies",
        decision: "Central or hierarchical",
        coordination: "Network or corridor-level",
        deployment: "Infrastructure-intensive",
      },
      {
        system: "QVET",
        sensing: "Radar-first sensing",
        data: "No video collection",
        decision: "Local edge decisioning",
        coordination: "Node-to-node + authenticated shared state",
        deployment: "Retrofit architecture",
        highlight: true,
      },
    ] satisfies ComparisonRow[],
  },
  businessModel: {
    eyebrow: "Business model",
    headline: "Start with one corridor. Expand through the network.",
    body: "QVET uses a hardware-enabled software model. Cities begin with a paid pilot, expand into connected corridors, and add recurring Quantum Verse licenses, monitoring, analytics, and support as the network grows. The path is built for measurable corridor outcomes (shorter queues, better throughput, and lower operating cost) without major signal-infrastructure replacement.",
    stages: [
      {
        label: "Paid pilot",
        scale: "5 to 10 intersections",
        detail:
          "Hardware, integration, benchmark definition, and KPI reporting",
      },
      {
        label: "Corridor deployment",
        scale: "25 to 50 intersections",
        detail: "Connected QVET Nodes and recurring Quantum Verse software",
      },
      {
        label: "City network",
        scale: "150 to 500 intersections",
        detail:
          "Recurring software, monitoring, analytics, support, and network optimization",
      },
    ] satisfies DeploymentStage[],
    channel:
      "QVET sells directly to public authorities and through ITS integrators, government infrastructure consultants, and smart-city contractors already serving municipalities.",
    targetsLabel: "Deployment target outcomes",
    targets: [
      {
        value: "20–35%",
        label:
          "Lower congestion delay targeted on optimized corridors, within the range reported for adaptive deployments",
      },
      {
        value: "8–12%",
        label:
          "Lower fuel use and related traffic CO₂ targeted on optimized corridors from reduced stop-and-go",
      },
    ] satisfies MetricTarget[],
  },
  contact: {
    eyebrow: "Work with QVET",
    headline:
      "Build the sensing and decision layer for the next generation of city traffic.",
    cards: [
      {
        audience: "For cities and integrators",
        title: "Evaluate a corridor deployment",
        detail:
          "Discuss the road network, controller environment, pilot scope, and success KPIs.",
      },
      {
        audience: "For investors",
        title: "Review the investor overview",
        detail:
          "Technology, traction, global opportunity, and hardware roadmap.",
      },
    ] satisfies ContactCard[],
    email: "contact@qvet.ai",
    emailPrompt: "Reach us at",
    copyright: "© 2026 Quantum Verse Elevated Traffic. All rights reserved.",
  },
} as const;
