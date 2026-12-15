export const autonomyContent = {
  metadata: {
    title: "QVET Autonomy | Road mapping with WorldGraph",
    description:
      "Compare versions of mapped road features, check when each landmark was last observed, and request fresh radar coverage with QVET Autonomy.",
  },
  demoMetadata: {
    title: "QVET Autonomy Demo | From radar to WorldGraph",
    description:
      "Replay a simulated radar capture and follow it through WorldGraph mapping, contributor rewards, and a mock Solana settlement.",
  },
  hero: {
    eyebrow: "QVET platform application / Autonomy",
    headline: "A living view of the road.",
    body: "Vehicle-mounted sensing turns synchronized observations into versioned WorldGraph products for autonomy, mapping, and robotics teams.",
    note: "Solana coordinates customer-funded mapping missions and contributor payments. Environment data stays off-chain.",
  },
  outputs: {
    eyebrow: "Environment intelligence",
    headline: "One sensing network. Four useful outputs.",
    body: "WorldGraph is a versioned spatial model of persistent features, movement patterns, and freshness. It is not a photorealistic city mesh.",
    items: [
      {
        label: "Spatial structure",
        detail:
          "Road edges, curbs, barriers, and persistent landmarks in a consistent machine coordinate frame.",
      },
      {
        label: "Change and freshness",
        detail:
          "Versioned tiles show where observations are recent and where new coverage is needed.",
      },
      {
        label: "Movement patterns",
        detail:
          "Aggregated stopping, braking, acceleration, and turn events without driver identity records.",
      },
      {
        label: "Requested refresh",
        detail:
          "Customers can direct new collection toward stale or operationally important spatial cells.",
      },
    ],
  },
  workflow: {
    eyebrow: "How it works",
    headline: "Capture once. Build several products.",
    steps: [
      {
        label: "Fleet sensing",
        detail:
          "A mobile pod timestamps synchronized sensor and pose data, then securely uploads each capture segment.",
      },
      {
        label: "Cloud processing",
        detail:
          "QVET aligns each observation with vehicle pose, accounts for ego motion, and separates moving objects from persistent returns.",
      },
      {
        label: "WorldGraph",
        detail:
          "Persistent features, movement events, source history, and freshness scores become versioned data products.",
      },
      {
        label: "Enterprise delivery",
        detail:
          "Customers receive scoped WorldGraph tiles, freshness signals, requested-area exports, and machine APIs.",
      },
    ],
  },
  buyers: {
    eyebrow: "Who uses it",
    headline: "For teams operating autonomous systems in real places.",
    items: [
      {
        label: "Robotaxi and AV teams",
        detail:
          "Prioritize new-city coverage, compare fresh observations, and add RF-derived context to existing mapping stacks.",
      },
      {
        label: "Delivery robotics",
        detail:
          "Monitor road-edge changes, stopping behavior, and route conditions across operating areas.",
      },
      {
        label: "Mapping providers",
        detail:
          "Request targeted refreshes and consume versioned features with clear source history.",
      },
    ],
  },
  marketplace: {
    eyebrow: "Solana contribution network",
    headline: "Pay for useful coverage, not undirected collection.",
    body: "Customers fund requested cells in USDC. QVET verifies accepted observations, then the marketplace program releases payment once from escrow.",
    note: "Sensor captures and WorldGraph products remain off-chain. Solana handles escrow, settlement, and replay protection.",
  },
  status: {
    eyebrow: "Current status",
    headline: "A working system from capture to settlement.",
    body: "The desktop demonstration uses deterministic fixture data to connect capture replay, WorldGraph updates, coverage requests, and one-time USDC settlement.",
  },
  demoMobileGate: {
    eyebrow: "Desktop technical demo",
    headline: "Continue on a larger screen.",
    body: "The operational demo combines 3D scene replay, spatial controls, and a settlement workflow. It is intentionally available on laptops and desktops.",
    action: "Explore QVET Autonomy",
  },
} as const;
