"""Run fixed-time baseline simulation."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from qvet_demo import __version__
from qvet_demo.config.settings import FIXED_TIME_METRICS, FIXED_TIME_STEPS
from qvet_demo.decision_engine.fixed_time_controller import step_action
from qvet_demo.simulation.scenario_loader import load_scenario, resolve_scenario_id
from qvet_demo.simulation.gui_presentation import configure_sumo_gui, hold_gui_after_run, pause_for_recording
from qvet_demo.simulation.sumo_runtime import (
    FlowCounters,
    close_environment_safely,
    create_environment,
    enrich_flow_metrics,
    traci_disconnect_hint,
)
from qvet_demo.telemetry.artifacts import ensure_output_dir
from qvet_demo.telemetry.demo_report import write_demo_report
from qvet_demo.telemetry.event_logger import get_logger
from qvet_demo.telemetry.metrics import MetricsTracker, save_summary_csv, save_timeseries_csv

LOG_EVERY_STEPS = 20


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="QVET fixed-time baseline (SUMO).")
    parser.add_argument("--gui", action="store_true", help="Run with SUMO GUI.")
    parser.add_argument("--seconds", type=int, default=None, help="Override simulation duration.")
    parser.add_argument("--scenario", default=None, help="Scenario id from demo_scenarios.yaml")
    parser.add_argument("--delta-time", type=int, default=None)
    parser.add_argument("--min-green", type=int, default=None)
    parser.add_argument("--yellow-time", type=int, default=None)
    parser.add_argument("--seed", default=None)
    parser.add_argument("--log-every", type=int, default=LOG_EVERY_STEPS)
    parser.add_argument("--output", type=Path, default=FIXED_TIME_METRICS)
    parser.add_argument("--timeseries-output", type=Path, default=FIXED_TIME_STEPS)
    parser.add_argument("--gui-hold-seconds", type=int, default=None, help="Keep SUMO-GUI open after run.")
    return parser.parse_args()


def normalize_seed(seed_arg: str | int) -> str | int:
    if isinstance(seed_arg, int):
        return seed_arg
    if str(seed_arg).lower() == "random":
        return "random"
    return int(seed_arg)


def main() -> None:
    args = parse_args()
    log = get_logger()
    scenario = load_scenario(resolve_scenario_id(scenario=args.scenario, use_gui=args.gui))
    seed = normalize_seed(args.seed if args.seed is not None else scenario.seed)
    sim_seconds = args.seconds if args.seconds is not None else scenario.sim_seconds
    delta_time = args.delta_time if args.delta_time is not None else (
        scenario.gui_delta_time
        if args.gui and scenario.gui_delta_time is not None
        else scenario.delta_time
    )
    min_green = args.min_green if args.min_green is not None else scenario.min_green
    yellow_time = args.yellow_time if args.yellow_time is not None else scenario.yellow_time
    gui_hold_seconds = (
        args.gui_hold_seconds
        if args.gui_hold_seconds is not None
        else (scenario.gui_hold_seconds if args.gui else 0)
    )

    ensure_output_dir()

    if args.gui and gui_hold_seconds > 0:
        os.environ["QVET_GUI_HOLD"] = "1"

    log.boot(f"QVET.AI simulation engine v{__version__}")
    log.section("Fixed-time baseline")
    log.boot(f"scenario={scenario.scenario_id} duration={sim_seconds}s seed={seed} gui={args.gui}")
    log.simulation(scenario.description)
    log.pilot("traditional fixed-timing  -  comparison baseline for QVET adaptive")

    env = create_environment(
        net_file=scenario.net_file,
        route_file=scenario.route_file,
        use_gui=args.gui,
        sim_seconds=sim_seconds,
        delta_time=delta_time,
        min_green=min_green,
        yellow_time=yellow_time,
        fixed_ts=True,
        seed=seed,
        presentation=scenario.presentation or args.gui,
        max_green=scenario.max_green,
        gui_delay_ms=scenario.gui_delay_ms,
    )

    tracker = MetricsTracker(delta_time=delta_time)
    done = {"__all__": False}
    control_step = 0
    num_intersections = 0
    flow_counters = FlowCounters()
    log_every = 5 if args.gui else max(args.log_every, 1)

    try:
        env.reset(seed=seed if isinstance(seed, int) else None)
        configure_sumo_gui(
            env,
            scenario_id=scenario.scenario_id,
            delay_ms=scenario.gui_delay_ms,
            zoom_factor=scenario.gui_zoom_factor,
            log=log,
        )
        if args.gui:
            pause_for_recording(env, seconds=1.5, log=log)
        num_intersections = len(env.ts_ids)
        log.simulation(f"controlled_intersections={num_intersections} delta_time={delta_time}s gui={args.gui}")
        if args.gui:
            log.pilot("running simulation  -  keep the SUMO window open until this finishes")

        while not done["__all__"]:
            try:
                _, _, done, info = env.step(step_action())
            except Exception as exc:
                exc_name = type(exc).__name__
                if exc_name == "FatalTraCIError":
                    log.pilot(traci_disconnect_hint())
                raise
            enrich_flow_metrics(info, env.sumo, flow_counters)
            tracker.record(info)
            control_step += 1

            if control_step % log_every == 0:
                sim_t = int(info.get("step", 0))
                queued = info.get("agents_total_stopped", 0)
                arrived = info.get("system_total_arrived", 0)
                log.simulation(f"control_step={control_step} sim_time={sim_t}s")
                log.metric(f"network_queue={queued} throughput_arrived={arrived}")
                log.decision("phase_changes=none (fixed program in network file)")
        if args.gui and gui_hold_seconds > 0:
            log.pilot(
                f"simulation finished  -  holding SUMO-GUI for {gui_hold_seconds}s "
                "(close window or Ctrl+C to exit early)"
            )
            hold_gui_after_run(
                env, seconds=gui_hold_seconds, delay_ms=scenario.gui_delay_ms, log=log
            )
    except KeyboardInterrupt:
        log.pilot("Interrupted  -  closing SUMO")
    finally:
        close_environment_safely(env)
        os.environ.pop("QVET_GUI_HOLD", None)

    summary = tracker.build_summary(
        mode="fixed_time",
        scenario=scenario.scenario_id,
        sim_seconds=sim_seconds,
        extra={"control_steps": control_step, "intersections": num_intersections},
    )
    save_summary_csv(args.output, summary)
    save_timeseries_csv(args.timeseries_output, tracker)

    log.artifact(f"metrics_csv={args.output}")
    log.artifact(f"timeseries_csv={args.timeseries_output}")
    if os.environ.get("QVET_DEMO_SEQUENCE", "").strip() not in ("1", "true", "yes"):
        report_path = write_demo_report()
        log.artifact(f"demo_report={report_path}")
        log.print_run_summary(
            mode="Fixed-Time Baseline Simulation",
            input_desc=f"scenario={scenario.scenario_id} | {sim_seconds}s | {num_intersections} intersections",
            artifacts=[str(args.output), str(args.timeseries_output), str(report_path)],
            key_results=[
                f"total_waiting_time={summary['total_waiting_time']:,.1f}",
                f"avg_queue_length={summary['avg_queue_length']:.2f}",
                f"throughput (arrived)={summary['throughput']:,}",
                f"control_steps={control_step}",
            ],
            pilot_notes=[
                "Establishes baseline congestion before QVET adaptive control",
                "Same network and demand as adaptive run for fair comparison",
            ],
        )


if __name__ == "__main__":
    main()
