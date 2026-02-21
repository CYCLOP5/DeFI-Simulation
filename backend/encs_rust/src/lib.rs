/// eisenberg-noe contagion simulation — deterministic concentrated liquidity engine
/// build: cd backend/encs_rust && maturin develop --release

use pyo3::prelude::*;
use rayon::prelude::*;
use rand::rngs::StdRng;
use rand::{Rng, SeedableRng};

const Q96: f64 = (1u128 << 96) as f64;
const MIN_SQRT_RATIO: f64 = 4295128739.0;
const MAX_SQRT_RATIO: f64 = 1461446703485210103287273052203988822378723970342.0;
const MIN_TICK: i32 = -887272;
const MAX_TICK: i32 = 887272;

/// converts a uni v3 tick index to its sqrt_price_x96 representation
fn tick_to_sqrt_price_x96(tick: i32) -> f64 {
    let base: f64 = 1.0001_f64;
    base.powf(tick as f64 / 2.0) * Q96
}

/// converts sqrt_price_x96 back to a human-readable price (token0 per token1)
fn sqrt_price_x96_to_price(sqrt_price_x96: f64) -> f64 {
    let ratio = sqrt_price_x96 / Q96;
    ratio * ratio
}

/// computes liquidity-adjusted output for a swap step
/// uses the x * y = L^2 invariant in sqrt-price space
fn compute_swap_step(
    sqrt_price_current: f64,
    liquidity: f64,
    amount_in: f64,
    zero_for_one: bool,
) -> (f64, f64) {
    if liquidity <= 0.0 || amount_in <= 0.0 {
        return (0.0, sqrt_price_current);
    }

    let sqrt_p = sqrt_price_current / Q96;

    let (amount_out, sqrt_p_new) = if zero_for_one {
        let sqrt_p_new = (liquidity * sqrt_p) / (liquidity + amount_in * sqrt_p);
        let sqrt_p_new = sqrt_p_new.max(MIN_SQRT_RATIO / Q96);
        let delta_y = liquidity * (sqrt_p - sqrt_p_new);
        (delta_y.abs(), sqrt_p_new * Q96)
    } else {
        let sqrt_p_new = sqrt_p + amount_in / liquidity;
        let sqrt_p_new = sqrt_p_new.min(MAX_SQRT_RATIO / Q96);
        let delta_x = liquidity * (1.0 / sqrt_p - 1.0 / sqrt_p_new);
        (delta_x.abs(), sqrt_p_new * Q96)
    };

    (amount_out, sqrt_p_new)
}

/// computes non-linear slippage percentage between two sqrt_price_x96 values
fn compute_slippage(
    sqrt_price_before: f64,
    sqrt_price_after: f64,
    zero_for_one: bool,
) -> f64 {
    let price_before = sqrt_price_x96_to_price(sqrt_price_before);
    let price_after = sqrt_price_x96_to_price(sqrt_price_after);

    if price_before <= 0.0 {
        return 0.0;
    }

    let raw = (price_after - price_before) / price_before;

    if zero_for_one {
        (-raw).max(0.0) * 100.0
    } else {
        raw.max(0.0) * 100.0
    }
}

#[pyclass]
#[derive(Clone)]
/// concentrated liquidity amm pool state
struct AMMPool {
    #[pyo3(get, set)]
    sqrt_price_x96: f64,
    #[pyo3(get, set)]
    tick: i32,
    #[pyo3(get, set)]
    liquidity: f64,
    initial_sqrt_price_x96: f64,
    initial_liquidity: f64,
}

#[pymethods]
impl AMMPool {
    #[new]
    /// create pool from sqrt_price_x96, tick, and active liquidity
    fn new(sqrt_price_x96: f64, tick: i32, liquidity: f64) -> Self {
        AMMPool {
            sqrt_price_x96,
            tick,
            liquidity,
            initial_sqrt_price_x96: sqrt_price_x96,
            initial_liquidity: liquidity,
        }
    }

    /// construct pool from a human-readable price instead of sqrt_price_x96
    #[staticmethod]
    fn from_price(price: f64, liquidity: f64) -> Self {
        let sqrt_p = price.sqrt();
        let sqrt_price_x96 = sqrt_p * Q96;
        let tick = (price.ln() / 1.0001_f64.ln()).round() as i32;
        let tick = tick.clamp(MIN_TICK, MAX_TICK);
        AMMPool {
            sqrt_price_x96,
            tick,
            liquidity,
            initial_sqrt_price_x96: sqrt_price_x96,
            initial_liquidity: liquidity,
        }
    }

    /// current human-readable price (token0 per token1)
    fn price(&self) -> f64 {
        sqrt_price_x96_to_price(self.sqrt_price_x96)
    }

    /// reset pool to initial state
    fn reset(&mut self) {
        self.sqrt_price_x96 = self.initial_sqrt_price_x96;
        self.liquidity = self.initial_liquidity;
        self.tick = (self.price().ln() / 1.0001_f64.ln()).round() as i32;
    }

    /// execute a swap returning (amount_out, execution_price, slippage_pct)
    fn execute_swap(&mut self, amount_in: f64, zero_for_one: bool) -> (f64, f64, f64) {
        let sqrt_p_before = self.sqrt_price_x96;

        let (amount_out, sqrt_p_after) = compute_swap_step(
            self.sqrt_price_x96,
            self.liquidity,
            amount_in,
            zero_for_one,
        );

        self.sqrt_price_x96 = sqrt_p_after;
        self.tick = (self.price().ln() / 1.0001_f64.ln()).round() as i32;
        self.tick = self.tick.clamp(MIN_TICK, MAX_TICK);

        let execution_price = if amount_out > 0.0 {
            amount_in / amount_out
        } else {
            0.0
        };

        let slippage = compute_slippage(sqrt_p_before, sqrt_p_after, zero_for_one);

        (amount_out, execution_price, slippage)
    }

    /// drain a fraction of active liquidity, simulating lp withdrawal
    fn drain_liquidity(&mut self, fraction: f64) {
        let fraction = fraction.clamp(0.0, 1.0);
        self.liquidity *= 1.0 - fraction;
    }

    /// monte carlo flash crash simulation via rayon parallel threads
    /// drain_percentage: fraction of liquidity removed per step (0.0-1.0)
    /// num_simulations: number of independent shuffled replay paths
    /// returns dict with slippage_pcts, time_to_drain_steps, mean_slippage, max_slippage, median_ttd
    fn simulate_flash_crash(
        &self,
        drain_percentage: f64,
        num_simulations: usize,
        py: Python<'_>,
    ) -> PyResult<PyObject> {
        let pool_snapshot = self.clone();
        let drain_pct = drain_percentage.clamp(0.001, 0.99);

        let results: Vec<(f64, usize)> = (0..num_simulations)
            .into_par_iter()
            .map(|sim_idx| {
                let mut pool = pool_snapshot.clone();
                let mut rng = StdRng::seed_from_u64(sim_idx as u64);
                let mut cumulative_slippage = 0.0;
                let mut steps = 0_usize;

                let swap_size_base = pool.liquidity * 0.01;

                while pool.liquidity > pool.initial_liquidity * 0.05 {
                    let jitter: f64 = rng.gen_range(0.5..1.5);
                    let drain_frac = drain_pct * jitter;
                    pool.drain_liquidity(drain_frac);

                    let swap_amount = swap_size_base * rng.gen_range(0.1..3.0);
                    let zero_for_one = rng.gen_bool(0.7);
                    let (_, _, slippage) = pool.execute_swap(swap_amount, zero_for_one);
                    cumulative_slippage += slippage;
                    steps += 1;

                    if steps > 10_000 {
                        break;
                    }
                }

                (cumulative_slippage, steps)
            })
            .collect();

        let slippage_pcts: Vec<f64> = results.iter().map(|(s, _)| *s).collect();
        let ttd_steps: Vec<usize> = results.iter().map(|(_, t)| *t).collect();

        let mean_slippage = slippage_pcts.iter().sum::<f64>() / slippage_pcts.len() as f64;
        let max_slippage = slippage_pcts.iter().cloned().fold(0.0_f64, f64::max);

        let mut sorted_ttd = ttd_steps.clone();
        sorted_ttd.sort();
        let median_ttd = if sorted_ttd.len() % 2 == 0 {
            let mid = sorted_ttd.len() / 2;
            (sorted_ttd[mid - 1] + sorted_ttd[mid]) as f64 / 2.0
        } else {
            sorted_ttd[sorted_ttd.len() / 2] as f64
        };

        let dict = pyo3::types::PyDict::new(py);
        dict.set_item("slippage_pcts", slippage_pcts)?;
        dict.set_item("time_to_drain_steps", ttd_steps)?;
        dict.set_item("mean_slippage", mean_slippage)?;
        dict.set_item("max_slippage", max_slippage)?;
        dict.set_item("median_ttd", median_ttd)?;
        dict.set_item("num_simulations", num_simulations)?;
        dict.set_item("drain_percentage", drain_pct)?;

        Ok(dict.into())
    }

    fn __repr__(&self) -> String {
        format!(
            "AMMPool(price={:.6}, tick={}, liquidity={:.0})",
            self.price(),
            self.tick,
            self.liquidity,
        )
    }
}

#[pymodule]
/// encs_rust: eisenberg-noe contagion simulation engine
fn encs_rust(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<AMMPool>()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_tick_to_sqrt_price_roundtrip() {
        let tick = 200000;
        let sqrt_p = tick_to_sqrt_price_x96(tick);
        let price = sqrt_price_x96_to_price(sqrt_p);
        let reconstructed_tick = (price.ln() / 1.0001_f64.ln()).round() as i32;
        assert!((reconstructed_tick - tick).abs() <= 1);
    }

    #[test]
    fn test_swap_zero_for_one_decreases_price() {
        let mut pool = AMMPool::new(
            1.0 * Q96,
            0,
            1_000_000_000.0,
        );
        let price_before = pool.price();
        let (amount_out, _, slippage) = pool.execute_swap(1_000_000.0, true);
        assert!(amount_out > 0.0);
        assert!(pool.price() < price_before);
        assert!(slippage > 0.0);
    }

    #[test]
    fn test_swap_one_for_zero_increases_price() {
        let mut pool = AMMPool::new(
            1.0 * Q96,
            0,
            1_000_000_000.0,
        );
        let price_before = pool.price();
        let (amount_out, _, _) = pool.execute_swap(1_000_000.0, false);
        assert!(amount_out > 0.0);
        assert!(pool.price() > price_before);
    }

    #[test]
    fn test_drain_reduces_liquidity() {
        let mut pool = AMMPool::from_price(2000.0, 1e12);
        let liq_before = pool.liquidity;
        pool.drain_liquidity(0.5);
        assert!((pool.liquidity - liq_before * 0.5).abs() < 1.0);
    }

    #[test]
    fn test_larger_swap_more_slippage() {
        let mut pool_small = AMMPool::from_price(2000.0, 1e12);
        let mut pool_large = AMMPool::from_price(2000.0, 1e12);
        let (_, _, slip_small) = pool_small.execute_swap(1_000.0, true);
        let (_, _, slip_large) = pool_large.execute_swap(1_000_000.0, true);
        assert!(slip_large > slip_small);
    }

    #[test]
    fn test_reset_restores_initial_state() {
        let mut pool = AMMPool::from_price(2000.0, 1e12);
        pool.execute_swap(1_000_000.0, true);
        pool.drain_liquidity(0.3);
        pool.reset();
        assert!((pool.liquidity - 1e12).abs() < 1.0);
    }

    #[test]
    fn test_flash_crash_deterministic_seeding() {
        let pool = AMMPool::from_price(2000.0, 1e12);
        let r1: Vec<(f64, usize)> = (0..10_usize)
            .into_par_iter()
            .map(|i| {
                let mut p = pool.clone();
                let mut rng = StdRng::seed_from_u64(i as u64);
                let mut slip = 0.0;
                let mut steps = 0;
                for _ in 0..50 {
                    let jitter: f64 = rng.gen_range(0.5..1.5);
                    p.drain_liquidity(0.05 * jitter);
                    let amt = 1e9 * rng.gen_range(0.1..3.0);
                    let zfo = rng.gen_bool(0.7);
                    let (_, _, s) = p.execute_swap(amt, zfo);
                    slip += s;
                    steps += 1;
                }
                (slip, steps)
            })
            .collect();

        let r2: Vec<(f64, usize)> = (0..10_usize)
            .into_par_iter()
            .map(|i| {
                let mut p = pool.clone();
                let mut rng = StdRng::seed_from_u64(i as u64);
                let mut slip = 0.0;
                let mut steps = 0;
                for _ in 0..50 {
                    let jitter: f64 = rng.gen_range(0.5..1.5);
                    p.drain_liquidity(0.05 * jitter);
                    let amt = 1e9 * rng.gen_range(0.1..3.0);
                    let zfo = rng.gen_bool(0.7);
                    let (_, _, s) = p.execute_swap(amt, zfo);
                    slip += s;
                    steps += 1;
                }
                (slip, steps)
            })
            .collect();

        for (a, b) in r1.iter().zip(r2.iter()) {
            assert!((a.0 - b.0).abs() < 1e-10);
            assert_eq!(a.1, b.1);
        }
    }
}
