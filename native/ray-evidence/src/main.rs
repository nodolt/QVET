//! Bounded QVETRAY1 shadow evaluator. See world/ray_evidence.py for the wire layout.
use std::io::{self, Read, Write};

const MAX_RAYS: usize = 200_000;
const MAX_TARGETS: usize = 256;
const MAX_INPUT: usize = 16 + 56 * (MAX_RAYS + MAX_TARGETS);
const MAX_RANGE: f64 = 80.0;
type Row = [f64; 7];

fn coord(value: f64) -> bool {
    value.is_finite() && value.abs() <= 100_000.0
}

fn row(raw: &[u8; 56]) -> Row {
    std::array::from_fn(|i| {
        let mut bytes = [0_u8; 8];
        bytes.copy_from_slice(&raw[i * 8..(i + 1) * 8]);
        f64::from_le_bytes(bytes)
    })
}

fn valid_target(target: &Row) -> bool {
    let guard = target[6];
    guard.is_finite()
        && guard >= 0.0
        && target[..6].iter().copied().all(coord)
        && (0..3).all(|i| target[i + 3] - target[i] > 2.0 * guard)
}

struct Ray {
    raw: Row,
    delta: [f64; 3],
    length: f64,
}

impl Ray {
    fn new(raw: Row) -> Option<Self> {
        if !raw[..6].iter().copied().all(coord) || ![0.0, 1.0, 2.0].contains(&raw[6]) {
            return None;
        }
        let delta: [f64; 3] = std::array::from_fn(|i| raw[i + 3] - raw[i]);
        let length = (delta[0] * delta[0] + delta[1] * delta[1] + delta[2] * delta[2]).sqrt();
        (0.3..=MAX_RANGE)
            .contains(&length)
            .then_some(Self { raw, delta, length })
    }

    fn state(&self, target: &Row) -> u8 {
        let modality = self.raw[6];
        if modality == 0.0 {
            return 0;
        }
        let guard = target[6];
        let inside = |offset: usize, margin: f64| {
            (0..3).all(|i| {
                self.raw[i + offset] >= target[i] + margin
                    && self.raw[i + offset] < target[i + 3] - margin
            })
        };
        if inside(3, guard) {
            return if modality == 1.0 { 1 } else { 4 };
        }
        if inside(3, -guard) {
            return 5;
        }
        if modality != 1.0 || inside(0, 0.0) {
            return 0;
        }
        let mut entry = f64::NEG_INFINITY;
        let mut exit = f64::INFINITY;
        for i in 0..3 {
            let (lo, hi) = (target[i] + guard, target[i + 3] - guard);
            let (origin, delta) = (self.raw[i], self.delta[i]);
            if delta == 0.0 {
                if origin <= lo || origin >= hi {
                    return 0;
                }
            } else {
                let (a, b) = ((lo - origin) / delta, (hi - origin) / delta);
                entry = entry.max(a.min(b));
                exit = exit.min(a.max(b));
            }
        }
        if entry < 0.0 || exit <= entry {
            return 0;
        }
        if exit * self.length < self.length - guard {
            return 2;
        }
        let entry_range = entry * self.length;
        if entry_range > self.length + guard && entry_range <= MAX_RANGE {
            return 3;
        }
        0
    }
}

fn evaluate(input: &[u8]) -> io::Result<Vec<u8>> {
    let invalid = || io::Error::new(io::ErrorKind::InvalidData, "invalid QVETRAY1 batch");
    if input.len() < 16 || &input[..8] != b"QVETRAY1" {
        return Err(invalid());
    }
    let rays = u32::from_le_bytes(input[8..12].try_into().map_err(|_| invalid())?) as usize;
    let width = u32::from_le_bytes(input[12..16].try_into().map_err(|_| invalid())?) as usize;
    if rays > MAX_RAYS
        || !(1..=MAX_TARGETS).contains(&width)
        || rays * width > 2_000_000
        || input.len() != 16 + 56 * (rays + width)
    {
        return Err(invalid());
    }
    let (target_bytes, ray_bytes) = input[16..].split_at(width * 56);
    let targets: Vec<_> = target_bytes.as_chunks::<56>().0.iter().map(row).collect();
    if !targets.iter().all(valid_target) {
        return Err(invalid());
    }
    let mut output = Vec::with_capacity(rays * width);
    for bytes in ray_bytes.as_chunks::<56>().0 {
        let ray = Ray::new(row(bytes));
        output.extend(
            targets
                .iter()
                .map(|target| ray.as_ref().map_or(5, |value| value.state(target))),
        );
    }
    Ok(output)
}

fn main() -> io::Result<()> {
    let mut input = Vec::new();
    io::stdin()
        .take((MAX_INPUT + 1) as u64)
        .read_to_end(&mut input)?;
    if input.len() > MAX_INPUT {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "ray batch too large",
        ));
    }
    io::stdout().write_all(&evaluate(&input)?)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_incomplete_and_excessive_batches() {
        let mut raw = b"QVETRAY1".to_vec();
        assert!(evaluate(&raw).is_err());
        raw.extend_from_slice(&u32::MAX.to_le_bytes());
        raw.extend_from_slice(&1_u32.to_le_bytes());
        assert!(evaluate(&raw).is_err());
    }

    #[test]
    fn modes_preserve_occlusion_and_boundary_abstention() {
        let box_ = [0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 0.1];
        for (raw, expected) in [
            ([-2.0, 0.5, 0.5, 2.0, 0.5, 0.5, 1.0], 2),
            ([-2.0, 0.1, 0.5, 2.0, 0.1, 0.5, 1.0], 0),
            ([-2.0, 0.5, 0.5, -1.0, 0.5, 0.5, 1.0], 3),
            ([-2.0, 0.5, 0.5, 2.0, 0.5, 0.5, 2.0], 0),
        ] {
            assert_eq!(Ray::new(raw).unwrap().state(&box_), expected);
        }
    }
}
