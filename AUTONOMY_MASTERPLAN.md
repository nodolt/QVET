# QVET masterplan

This page owns QVET's direction: who it serves, what it sells and the principles that shape every technical choice. The [architecture](docs/autonomy/ARCHITECTURE.md) describes the system and the [roadmap](docs/autonomy/IMPLEMENTATION_ROADMAP.md) sets the next steps.

## Direction

QVET provides environmental and behavioural intelligence for autonomous machines. Vehicles carry a compact 76-81 GHz radar device through ordinary driving, and QVET has a working hardware prototype of it. QVET turns those observations into WorldGraph: versioned data about road surroundings, how vehicles behave there and how recently each place was seen.

Entering a new city is expensive because an autonomy team must learn it first. QVET's aim is to have a city observed, structured and refreshed before a customer's own fleet arrives.

## Customers

In priority order:

1. Autonomous-driving developers and robotaxi operators entering or expanding in cities.
2. Delivery-robot companies.
3. Ride-hailing and other fleets that can both contribute and use data.
4. Automotive and autonomy map providers.
5. Simulation, validation and Physical AI dataset companies.
6. Public transport authorities preparing autonomous buses, shuttles or trams.
7. Logistics fleets and vehicle manufacturers.

## What customers need

Static maps answer where a road is. Autonomous systems also need:

- the position of curbs, barriers, entrances and stopping areas;
- where drivers stop, slow, turn, merge and yield;
- pickup, parking and pedestrian crossing patterns;
- construction, closures and moved barriers;
- the age and confidence of every observation.

QVET publishes static radar landmarks and ego-vehicle behaviour today. The other items are the product direction, and each one ships when its input data and accuracy tests support it.

## Commercial model

- A sponsor funds a mapping mission for places where data is missing or old.
- Contributors earn USDC for accepted coverage, freshness and quality, not for uptime or distance.
- Buyers purchase a fixed version of a corridor and can retrieve it again.

Solana moves the money: campaign escrow, contributor payouts and paid data access. Sensor data, WorldGraph and precise locations stay off-chain. QVET pays in USDC and issues no token.

## Principles

1. **The device senses.** It records, timestamps, buffers and uploads. Interpretation runs off the device.
2. **WorldGraph is data, not a picture.** Visualizations come from it; it is not a 3D mesh.
3. **Raw captures are immutable.** Derived data can be reproduced from the capture and a versioned pipeline.
4. **Uncertainty travels with the data.** Missing values stay missing and every spatial value names its frame.
5. **Evidence sets the claim.** Fixtures, recorded replay and field measurements carry separate labels.
6. **Formats are exports.** The internal model does not depend on any single map standard.

## Privacy

- QVET does not recognize faces or identify licence plates.
- It does not sell profiles of individual drivers. Behaviour products aggregate by road segment, time and conditions.
- Contributor and device identities stay out of customer datasets.
- Every deployment sets a retention limit for raw captures.

Radar captures contain no images, but detailed trajectories can still be sensitive and are handled as such.

## Outside the product

Traffic signal control was QVET's first application and is [discontinued](docs/legacy/TRAFFIC.md).

QVET does not build vehicle control, a self-driving stack, a photorealistic world model or a blockchain.
