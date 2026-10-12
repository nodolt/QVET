import type { CoverageZone } from "./driver-data";

export interface CoverageCellQuote {
  readonly cell: string;
  readonly amountAtomic: number;
  readonly freshnessNeedBps: number;
  readonly importanceBps: number;
  readonly accessDifficultyBps: number;
}

const BASE_CAPTURE_ATOMIC = 750_000;
const BASIS_POINTS = 10_000;

export function quoteCoverageCell(zone: CoverageZone): CoverageCellQuote {
  const freshnessNeedBps =
    BASIS_POINTS + Math.round((1 - zone.freshness) * 7_000);
  const importanceBps = BASIS_POINTS + Math.round(zone.importanceScore * 6_000);
  const accessDifficultyBps =
    BASIS_POINTS + Math.round(zone.accessDifficultyScore * 4_000);
  const weightedForFreshness = multiplyBasisPoints(
    BASE_CAPTURE_ATOMIC,
    freshnessNeedBps,
  );
  const weightedForImportance = multiplyBasisPoints(
    weightedForFreshness,
    importanceBps,
  );
  return {
    cell: zone.cell,
    amountAtomic: multiplyBasisPoints(
      weightedForImportance,
      accessDifficultyBps,
    ),
    freshnessNeedBps,
    importanceBps,
    accessDifficultyBps,
  };
}

export function quoteCoverageSelection(
  zones: readonly CoverageZone[],
  selectedCells: ReadonlySet<string>,
): number {
  return zones.reduce(
    (total, zone) =>
      selectedCells.has(zone.cell)
        ? total + quoteCoverageCell(zone).amountAtomic
        : total,
    0,
  );
}

export function coverageUrgencyScore(zone: CoverageZone): number {
  const freshnessNeed = 1 - zone.freshness;
  const coverageNeed = 1 - zone.coverageScore;
  return (
    freshnessNeed * 0.52 +
    coverageNeed * 0.18 +
    zone.importanceScore * 0.22 +
    zone.accessDifficultyScore * 0.08
  );
}

function multiplyBasisPoints(value: number, basisPoints: number): number {
  const numerator = BigInt(value) * BigInt(basisPoints);
  return Number((numerator + BigInt(BASIS_POINTS / 2)) / BigInt(BASIS_POINTS));
}
