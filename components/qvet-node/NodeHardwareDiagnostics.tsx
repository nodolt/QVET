"use client";

import { useEffect, useState } from "react";

type DiagnosticSample = {
  rfTemperatureC: number;
  snrDb: number;
  activeTargets: number;
  heartbeatMs: number;
};

const BASELINE: DiagnosticSample = {
  rfTemperatureC: 41.8,
  snrDb: 24.6,
  activeTargets: 72,
  heartbeatMs: 118,
};

export function NodeHardwareDiagnostics() {
  const [sample, setSample] = useState(BASELINE);

  useEffect(() => {
    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    if (reducedMotion) return;
    let cycle = 0;
    const interval = window.setInterval(() => {
      cycle += 1;
      setSample({
        rfTemperatureC: 41.8 + (cycle % 5) * 0.1,
        snrDb: 24.6 + ((cycle + 2) % 4) * 0.2,
        activeTargets: 72 + ((cycle * 3) % 7),
        heartbeatMs: 118 + ((cycle * 17) % 63),
      });
    }, 2_000);
    return () => window.clearInterval(interval);
  }, []);

  return (
    <section
      className="hardware-diagnostics"
      aria-labelledby="hardware-diagnostics-title"
    >
      <div className="hardware-diagnostics__head">
        <div>
          <p className="eyebrow">NODE HARDWARE DIAGNOSTICS</p>
          <h3 id="hardware-diagnostics-title">Field interface health</h3>
        </div>
        <p className="hardware-diagnostics__status">
          <span aria-hidden="true" /> Loopback nominal
        </p>
      </div>
      <dl className="hardware-diagnostics__grid">
        <div>
          <dt>77 GHz RF temperature</dt>
          <dd>{sample.rfTemperatureC.toFixed(1)} deg C</dd>
          <small>Thermal envelope nominal</small>
        </div>
        <div>
          <dt>Antenna SNR</dt>
          <dd>{sample.snrDb.toFixed(1)} dB</dd>
          <small>Clean return margin</small>
        </div>
        <div>
          <dt>Active targets</dt>
          <dd>{sample.activeTargets}</dd>
          <small>64+ tracking capacity</small>
        </div>
        <div>
          <dt>Instrumented range</dt>
          <dd>300 m</dd>
          <small>Radar coverage target</small>
        </div>
        <div>
          <dt>Enclosure seal</dt>
          <dd>IP68 sealed</dd>
          <small>Pressure stable</small>
        </div>
        <div>
          <dt>Controller heartbeat</dt>
          <dd>{sample.heartbeatMs} ms</dd>
          <small>500 ms watchdog</small>
        </div>
      </dl>
      <p className="hardware-diagnostics__note">
        Simulated field telemetry for the current cabinet loopback profile.
      </p>
    </section>
  );
}
