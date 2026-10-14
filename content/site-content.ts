export type ProofPoint = {
  value: string;
  label: string;
};

export type ApplicationPoint = {
  label: string;
  detail: string;
  status: string;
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
    title: "QVET | Radar-powered physical intelligence",
    description:
      "QVET turns radar observations into environment intelligence for autonomous mobility and transport infrastructure, with Solana-based USDC mapping missions.",
    keywords: [
      "physical AI",
      "environment intelligence",
      "autonomous mobility mapping",
      "radar sensing",
      "WorldGraph",
      "traffic intelligence",
      "Solana mapping marketplace",
    ],
  },
  navigation: [
    { label: "Autonomous mobility", href: "/autonomy" },
    { label: "Applications", href: "#applications" },
    { label: "Technology", href: "#system-overview" },
    { label: "Status", href: "#product-status" },
    { label: "Benchmark", href: "#benchmark" },
    { label: "Contact", href: "#contact" },
  ],
  hero: {
    eyebrow: "Radar sensing / Physical AI / WorldGraph",
    headline: "Intelligence for a world in motion",
    headlineLines: ["Intelligence for", "a world in motion"] as const,
    supporting:
      "QVET turns radar observations into useful environment intelligence for autonomous machines and transport infrastructure.",
    brandLine: "Sense movement. Understand change.",
    networkLine:
      "Solana powers customer-funded mapping missions and contributor settlement.",
    actions: [
      { label: "Explore the technology", href: "#system-overview" },
      { label: "Autonomous mobility", href: "/autonomy" },
    ],
  },
  commercialProof: {
    eyebrow: "Commercial proof",
    headline: "Demand grounded in transport operations.",
    body: "A paid municipal contract anchors QVET's traffic program. Signed LOIs show additional potential demand while hardware and field validation continue.",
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
      "The physical world changes faster than most maps and control systems.",
    primary:
      "Road geometry, traffic pressure, movement patterns, and physical hazards do not stay fixed. Machines and infrastructure need a current view of what is happening around them.",
    imageAlt:
      "An urban intersection at night with vehicles and pedestrians moving through several approaches.",
    applications: [
      {
        label: "Autonomous mobility",
        detail:
          "Fresh spatial features, road-change signals, and movement patterns for AV, robotaxi, mapping, and delivery systems.",
        status: "Primary product direction",
      },
      {
        label: "Traffic intelligence",
        detail:
          "Roadside sensing and local decision support for existing signal infrastructure and coordinated corridors.",
        status: "Existing program",
      },
      {
        label: "Rail and infrastructure",
        detail:
          "Exploratory use of radar sensing for monitored transport environments, subject to field validation.",
        status: "Exploratory",
      },
    ] satisfies ApplicationPoint[],
  },
  systemOverview: {
    eyebrow: "The QVET system",
    headline: "Hardware that senses. Intelligence that understands.",
    body: "QVET combines millimeter-wave radar with edge and cloud software. Roadside nodes support traffic perception and local control. Mobile sensing is a separate hardware path for building fresh environment intelligence from moving fleets.",
    platforms: [
      {
        label: "Roadside node",
        detail:
          "Multi-radar perception, edge processing, and controlled integration with existing traffic infrastructure.",
      },
      {
        label: "Mobile sensing pod",
        detail:
          "A separate vehicle-mounted architecture for synchronized radar, GNSS, and IMU capture. The roadside enclosure shown here is not the mobile pod.",
      },
    ] satisfies SystemStep[],
    model: {
      caption: "QVET roadside node concept",
      interactionHint: "Drag to rotate. Use controls to zoom.",
      loading: "Preparing product model",
      unavailable:
        "The interactive model is unavailable on this device. This static view shows the QVET roadside node concept.",
    },
  },
  productStatus: {
    eyebrow: "Product status",
    headline: "Software built. Hardware validation in progress.",
    readinessKicker: "Our technology readiness level",
    readinessIntro:
      "Technology Readiness Levels (TRL) measure how mature a technology is, from basic research through operational deployment.",
    currentTrl: 5,
    targetTrl: 9,
    evidence: [
      {
        label: "Built",
        detail:
          "Deterministic traffic simulation, autonomy capture and replay, WorldGraph generation, and Solana marketplace code.",
      },
      {
        label: "Validating",
        detail:
          "The traffic program is at TRL 5. Multi-radar hardware and field interfaces are moving through representative testing.",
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
      body: "A synchronized view of radar-derived state, neighboring context, and a safe coordinated response.",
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
    headline: "From signals to useful decisions.",
    body: "Quantum Verse turns radar-derived state into actions and machine-readable environment products. The computation stays close to the job it serves.",
    modes: [
      {
        label: "At the edge",
        detail:
          "Traffic nodes estimate pressure and select safe timing proposals locally, without waiting for an on-chain transaction.",
      },
      {
        label: "In the cloud",
        detail:
          "Mobile captures become versioned WorldGraph tiles, freshness signals, and aggregated behavior intelligence.",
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
      note: "Radar captures, MCAP sessions, and WorldGraph tiles stay off-chain.",
    },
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
    headline: "One sensing foundation. Different operational outputs.",
    body: "QVET combines radar-first observation with edge and cloud processing. It does not replace every sensor or map source. It adds a privacy-conscious RF layer where movement, freshness, and local response matter.",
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
        label: "Two processing paths",
        detail:
          "Traffic decisions stay local at the edge, while mobile observations are processed into cloud-delivered environment intelligence.",
      },
      {
        label: "Demand-directed coverage",
        detail:
          "Mapping missions direct contributors toward stale or high-value cells instead of collecting every place at the same rate.",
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
    headline: "Sell intelligence where movement creates value.",
    body: "QVET has separate commercial paths for machine-readable environment data and municipal traffic infrastructure. Solana supports the autonomy marketplace payment flow, not the sensing or safety-critical control loop.",
    stages: [
      {
        label: "Environment intelligence",
        scale: "Data access and freshness",
        detail:
          "Versioned WorldGraph products, change signals, and delivery through enterprise data interfaces",
      },
      {
        label: "Mapping missions",
        scale: "Customer-funded coverage",
        detail:
          "Targeted collection campaigns with integer USDC escrow, contribution verification, and platform fees",
      },
      {
        label: "Traffic infrastructure",
        scale: "Hardware-enabled software",
        detail:
          "Roadside sensing nodes, integration, recurring traffic software, monitoring, and support",
      },
    ] satisfies DeploymentStage[],
    channel:
      "Autonomy buyers include AV, robotaxi, mapping, and delivery robotics teams. Traffic buyers include public authorities and the integrators that support them.",
  },
  contact: {
    eyebrow: "Work with QVET",
    headline: "Build what moves next.",
    cards: [
      {
        audience: "For autonomy and mapping teams",
        title: "Evaluate environment intelligence",
        detail:
          "Discuss target cities, data products, freshness needs, and integration requirements.",
      },
      {
        audience: "For cities and integrators",
        title: "Evaluate a traffic deployment",
        detail:
          "Review the corridor, controller environment, pilot scope, and measurable outcomes.",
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
