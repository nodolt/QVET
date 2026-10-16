export const autonomyContent = {
  metadata: {
    title: "QVET Autonomy | Environment intelligence for moving systems",
    description:
      "QVET Autonomy converts synchronized mobile observations into versioned WorldGraph products for autonomous mobility, mapping, and robotics teams.",
  },
  hero: {
    eyebrow: "QVET platform application / Autonomy",
    headline: "A living view of the road.",
    body: "Vehicle-mounted sensing captures changing street environments. QVET Cloud turns synchronized observations into machine-readable WorldGraph products for AV, robotaxi, mapping, and delivery teams.",
    note: "Solana coordinates customer-funded mapping missions and contributor payments. Environment data stays off-chain.",
  },
  outputs: {
    eyebrow: "Environment intelligence",
    headline: "One sensing network. Four useful outputs.",
    body: "WorldGraph is a versioned spatial model, not a photorealistic city mesh. It describes the features and movement patterns machines need to reason about a changing road environment.",
    items: [
      {
        label: "Spatial structure",
        detail:
          "Road edges, curbs, barriers, and persistent physical landmarks in a local ENU coordinate frame.",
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
          "A mobile pod timestamps synchronized sensor and pose data and uploads encrypted capture chunks.",
      },
      {
        label: "Cloud processing",
        detail:
          "QVET aligns each observation with vehicle pose, accounts for ego motion, and separates moving objects from persistent returns.",
      },
      {
        label: "WorldGraph",
        detail:
          "Persistent features, behavior events, tile lineage, and freshness scores become versioned data products.",
      },
      {
        label: "Enterprise delivery",
        detail:
          "Customers receive scoped data through APIs and standard robotics or geospatial export formats.",
      },
    ],
  },
  buyers: {
    eyebrow: "Who uses it",
    headline: "Built for teams expanding autonomous systems into real places.",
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
          "Request targeted refreshes and consume versioned features with complete session and chunk lineage.",
      },
    ],
  },
  marketplace: {
    eyebrow: "Solana contribution network",
    headline: "Pay for useful coverage, not undirected collection.",
    body: "Customers fund mapping missions in integer atomic USDC units. Contributors cover requested cells, QVET verifies accepted observations, and the marketplace program releases payment from escrow. Quote-specific claim accounts prevent the same reward from being settled twice.",
    note: "Sensor data, MCAP sessions, and WorldGraph tiles remain off-chain. Solana handles escrow and settlement.",
  },
  status: {
    eyebrow: "Current status",
    headline: "A working system from capture to settlement.",
    body: "The implementation includes deterministic MCAP capture and replay, WorldGraph construction, behavior extraction, freshness scoring, mapping missions, robotics exports, an x402 data route, and an Anchor USDC marketplace program.",
  },
} as const;
