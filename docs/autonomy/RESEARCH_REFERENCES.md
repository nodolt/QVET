# QVET Autonomy Engineering References

These references are guidance, not frozen API contracts. Check current official documentation before implementing integrations.

## Automotive/map interoperability

- NDS.Live: automotive map delivery, dynamic updates, tiling, ADAS/automated-driving use cases.
- ASAM OpenDRIVE: static road-network description and simulation interchange.
- H3: hierarchical geospatial index suitable for coverage, freshness, mission demand, and analytics partitioning.
- MCAP: timestamped multimodal robotics/sensor log container suitable for capture/replay.

## Solana

- Solana Payments documentation: stablecoin payments, fee abstraction, payouts, production readiness.
- Solana Kit: current recommended TypeScript SDK.
- Kora: fee sponsorship/paymaster with transaction policy.
- x402 V2 and MPP: machine/agent payments for HTTP resources.
- Subscription Delegation Program: future recurring/capped billing.
- Token Extensions: optional advanced token behavior when product needs it.

## Design interpretation for QVET

- NDS.Live is an export/interoperability target, not the canonical internal model.
- OpenDRIVE is a static road-network interchange format, not a live WorldGraph database.
- H3 is a coverage/economics index, not a lane geometry replacement.
- MCAP is an engineering/replay format, not a customer query database.
- Solana is the payment/economic plane, not the sensor-data plane.

## Current Solana implementation note

The existing repository already uses `@solana/kit`. Keep current Kit-based architecture for new TypeScript payment clients instead of reintroducing legacy `@solana/web3.js` unless a dependency forces it.

## URLs

- https://solana.com/docs/payments
- https://solana.com/docs/clients/official/javascript
- https://solana.com/docs/payments/agentic-payments
- https://solana.com/docs/payments/agentic-payments/x402
- https://solana.com/docs/payments/subscriptions/overview
- https://solana.com/docs/payments/send-payments/payment-processing/fee-abstraction
- https://solana.com/docs/tools/production-readiness
- https://nds-association.org/
- https://www.asam.net/standards/detail/opendrive/
- https://h3geo.org/docs/
- https://mcap.dev/
