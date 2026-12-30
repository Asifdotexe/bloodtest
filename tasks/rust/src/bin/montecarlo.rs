use std::env;
use std::process;

const INV_2_53: f64 = 1.0 / ((1u64 << 53) as f64);

struct SplitMix64 {
    state: u64,
}

impl SplitMix64 {
    fn new(seed: u64) -> Self {
        Self { state: seed }
    }

    #[inline]
    fn next_u64(&mut self) -> u64 {
        self.state = self.state.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.state;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    #[inline]
    fn next_f64(&mut self) -> f64 {
        ((self.next_u64() >> 11) as f64) * INV_2_53
    }
}

pub fn run_montecarlo(trials: usize, seed: u64) -> String {
    if trials == 0 {
        return "{\"trials\":0,\"mean\":0.0,\"var_95\":0.0,\"tvar_99\":0.0}".to_string();
    }

    let mut rng = SplitMix64::new(seed);
    let mut non_zero_losses: Vec<f64> = Vec::with_capacity(trials / 6);
    let mut zero_count: usize = 0;
    let mut total_sum: f64 = 0.0;

    for _ in 0..trials {
        let u1 = rng.next_f64();
        if u1 < 0.15 {
            let events = 1 + ((u1 / 0.05) as usize);
            let mut loss = 0.0;
            for _ in 0..events {
                let u2 = rng.next_f64();
                loss += 1000.0 / (1.0 - 0.98 * u2);
            }
            non_zero_losses.push(loss);
            total_sum += loss;
        } else {
            zero_count += 1;
        }
    }

    non_zero_losses.sort_by(|a, b| a.total_cmp(b));

    let mean = total_sum / (trials as f64);
    let idx_95 = (95 * trials) / 100;
    let var_95 = if idx_95 < zero_count {
        0.0
    } else {
        non_zero_losses[idx_95 - zero_count]
    };

    let idx_99 = (99 * trials) / 100;
    let tail_count = trials - idx_99;
    let start_nz = idx_99.saturating_sub(zero_count);
    let tail_sum: f64 = non_zero_losses[start_nz..].iter().sum();
    let tvar_99 = if tail_count > 0 {
        tail_sum / (tail_count as f64)
    } else {
        0.0
    };

    format!(
        "{{\"trials\":{trials},\"mean\":{:.6},\"var_95\":{:.6},\"tvar_99\":{:.6}}}",
        round6(mean),
        round6(var_95),
        round6(tvar_99)
    )
}

#[inline]
fn round6(x: f64) -> f64 {
    (x * 1_000_000.0).round() / 1_000_000.0
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let mut trials: usize = 5_000_000;
    let mut seed: u64 = 42;
    let mut i = 1;
    while i < args.len() {
        if args[i] == "--trials" && i + 1 < args.len() {
            trials = args[i + 1].parse().unwrap_or_else(|_| process::exit(2));
            i += 2;
        } else if args[i] == "--seed" && i + 1 < args.len() {
            seed = args[i + 1].parse().unwrap_or_else(|_| process::exit(2));
            i += 2;
        } else {
            i += 1;
        }
    }
    println!("{}", run_montecarlo(trials, seed));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_small_seed() {
        let out = run_montecarlo(1000, 42);
        assert!(out.contains("\"trials\":1000"));
    }
}
