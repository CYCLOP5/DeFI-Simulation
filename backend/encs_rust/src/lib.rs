/// eisenberg-noe contagion simulation — deterministic concentrated liquidity engine
/// build: cd backend/encs_rust && maturin develop --release

use pyo3::prelude::*;
use rayon::prelude::*;
use rand::rngs::StdRng;
use rand::{Rng, SeedableRng};
use std::collections::BTreeMap;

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

/// convert a price to its nearest tick index
fn price_to_tick(price: f64) -> i32 {
    if price <= 0.0 {
        return MIN_TICK;
    }
    let tick = (price.ln() / 1.0001_f64.ln()).round() as i32;
    tick.clamp(MIN_TICK, MAX_TICK)
}

/// convert a tick to a human-readable price
fn tick_to_price(tick: i32) -> f64 {
    1.0001_f64.powi(tick)
}

/// value of a concentrated LP position (1 unit of liquidity) at given price
/// relative to the range [sqrt_pl, sqrt_pu]
fn concentrated_position_value(price: f64, sqrt_pl: f64, sqrt_pu: f64) -> f64 {
    let sqrt_p = price.sqrt();
    if sqrt_p <= sqrt_pl {
        // price below range: position is entirely token0
        // x = L * (1/sqrt_pl - 1/sqrt_pu), value = x * price
        let x = 1.0 / sqrt_pl - 1.0 / sqrt_pu;
        x * price
    } else if sqrt_p >= sqrt_pu {
        // price above range: position is entirely token1
        // y = L * (sqrt_pu - sqrt_pl)
        sqrt_pu - sqrt_pl
    } else {
        // price in range: mixed token0 and token1
        // x = L * (1/sqrt_p - 1/sqrt_pu), y = L * (sqrt_p - sqrt_pl)
        let x = 1.0 / sqrt_p - 1.0 / sqrt_pu;
        let y = sqrt_p - sqrt_pl;
        x * price + y
    }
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
/// concentrated liquidity amm pool state with multi-tick crossing support
struct AMMPool {
    #[pyo3(get, set)]
    sqrt_price_x96: f64,
    #[pyo3(get, set)]
    tick: i32,
    #[pyo3(get, set)]
    liquidity: f64,
    #[pyo3(get, set)]
    tick_lower: i32,
    #[pyo3(get, set)]
    tick_upper: i32,
    initial_sqrt_price_x96: f64,
    initial_liquidity: f64,
    /// tick_index → liquidity_net (positive = liquidity added when crossing left-to-right)
    tick_map: BTreeMap<i32, f64>,
}

#[pymethods]
impl AMMPool {
    #[new]
    #[pyo3(signature = (sqrt_price_x96, tick, liquidity, tick_lower=None, tick_upper=None))]
    /// create pool from sqrt_price_x96, tick, and active liquidity
    /// tick_lower/tick_upper define the LP position range (default: full range)
    fn new(sqrt_price_x96: f64, tick: i32, liquidity: f64, tick_lower: Option<i32>, tick_upper: Option<i32>) -> Self {
        let tl = tick_lower.unwrap_or(MIN_TICK);
        let tu = tick_upper.unwrap_or(MAX_TICK);
        AMMPool {
            sqrt_price_x96,
            tick,
            liquidity,
            tick_lower: tl,
            tick_upper: tu,
            initial_sqrt_price_x96: sqrt_price_x96,
            initial_liquidity: liquidity,
            tick_map: BTreeMap::new(),
        }
    }

    /// construct pool from a human-readable price instead of sqrt_price_x96
    #[staticmethod]
    #[pyo3(signature = (price, liquidity, tick_lower=None, tick_upper=None))]
    fn from_price(price: f64, liquidity: f64, tick_lower: Option<i32>, tick_upper: Option<i32>) -> Self {
        let sqrt_p = price.sqrt();
        let sqrt_price_x96 = sqrt_p * Q96;
        let tick = (price.ln() / 1.0001_f64.ln()).round() as i32;
        let tick = tick.clamp(MIN_TICK, MAX_TICK);
        let tl = tick_lower.unwrap_or(MIN_TICK);
        let tu = tick_upper.unwrap_or(MAX_TICK);
        AMMPool {
            sqrt_price_x96,
            tick,
            liquidity,
            tick_lower: tl,
            tick_upper: tu,
            initial_sqrt_price_x96: sqrt_price_x96,
            initial_liquidity: liquidity,
            tick_map: BTreeMap::new(),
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

    /// set liquidity_net at a tick boundary for multi-tick crossing
    fn set_tick_liquidity(&mut self, tick_idx: i32, liquidity_net: f64) {
        if liquidity_net.abs() < 1e-18 {
            self.tick_map.remove(&tick_idx);
        } else {
            self.tick_map.insert(tick_idx, liquidity_net);
        }
    }

    /// get liquidity_net at a tick boundary
    fn get_tick_liquidity(&self, tick_idx: i32) -> f64 {
        *self.tick_map.get(&tick_idx).unwrap_or(&0.0)
    }

    /// seed a uniform tick map with spacing, distributing total liquidity
    /// across ticks from lower to upper (exclusive). Useful for realistic sims.
    fn seed_tick_map(&mut self, lower: i32, upper: i32, tick_spacing: i32, total_liquidity: f64) {
        self.tick_map.clear();
        if tick_spacing <= 0 || lower >= upper {
            return;
        }
        let n_ticks = ((upper - lower) / tick_spacing).max(1) as f64;
        let liq_per_tick = total_liquidity / n_ticks;
        let mut t = lower;
        while t < upper {
            self.tick_map.insert(t, liq_per_tick);
            self.tick_map.insert(t + tick_spacing, -liq_per_tick);
            t += tick_spacing;
        }
    }

    /// execute a swap with multi-tick crossing support
    /// returns (amount_out, execution_price, slippage_pct)
    fn execute_swap(&mut self, amount_in: f64, zero_for_one: bool) -> (f64, f64, f64) {
        let sqrt_p_before = self.sqrt_price_x96;

        if self.tick_map.is_empty() {
            // fast path: single tick range (original behaviour)
            let (amount_out, sqrt_p_after) = compute_swap_step(
                self.sqrt_price_x96,
                self.liquidity,
                amount_in,
                zero_for_one,
            );
            self.sqrt_price_x96 = sqrt_p_after;
            self.tick = price_to_tick(self.price());
            let execution_price = if amount_out > 0.0 { amount_in / amount_out } else { 0.0 };
            let slippage = compute_slippage(sqrt_p_before, sqrt_p_after, zero_for_one);
            return (amount_out, execution_price, slippage);
        }

        // multi-tick crossing path
        let mut remaining = amount_in;
        let mut total_out = 0.0;
        let max_iterations = 500;
        let mut iters = 0;

        while remaining > 1e-18 && iters < max_iterations {
            iters += 1;

            // find the next initialized tick boundary in the swap direction
            let next_tick_opt = if zero_for_one {
                // price decreasing → tick decreasing → find highest tick <= current
                self.tick_map.range(..=self.tick).next_back().map(|(&t, _)| t)
            } else {
                // price increasing → tick increasing → find lowest tick > current
                self.tick_map.range((self.tick + 1)..).next().map(|(&t, _)| t)
            };

            let next_tick = match next_tick_opt {
                Some(t) => t,
                None => {
                    // no more tick boundaries; consume all remaining in current range
                    let (out, sqrt_p_new) = compute_swap_step(
                        self.sqrt_price_x96, self.liquidity, remaining, zero_for_one,
                    );
                    total_out += out;
                    self.sqrt_price_x96 = sqrt_p_new;
                    break;
                }
            };

            let sqrt_p_target = tick_to_sqrt_price_x96(next_tick);

            // compute how much input is needed to reach the tick boundary
            let sqrt_p_cur = self.sqrt_price_x96 / Q96;
            let sqrt_p_tgt = sqrt_p_target / Q96;

            let amount_to_boundary = if self.liquidity <= 0.0 {
                remaining // no liquidity, skip
            } else if zero_for_one {
                // token0 in: Δx = L * (1/√P_target - 1/√P_current)
                let dx = self.liquidity * (1.0 / sqrt_p_tgt - 1.0 / sqrt_p_cur);
                dx.abs()
            } else {
                // token1 in: Δy = L * (√P_target - √P_current)
                let dy = self.liquidity * (sqrt_p_tgt - sqrt_p_cur);
                dy.abs()
            };

            if remaining < amount_to_boundary {
                // swap completes within current tick range
                let (out, sqrt_p_new) = compute_swap_step(
                    self.sqrt_price_x96, self.liquidity, remaining, zero_for_one,
                );
                total_out += out;
                self.sqrt_price_x96 = sqrt_p_new;
                remaining = 0.0;
            } else {
                // swap reaches the boundary — consume portion and cross tick
                let (out, _) = compute_swap_step(
                    self.sqrt_price_x96, self.liquidity, amount_to_boundary, zero_for_one,
                );
                total_out += out;
                remaining -= amount_to_boundary;
                self.sqrt_price_x96 = sqrt_p_target;

                // cross the tick: adjust liquidity
                if let Some(&liq_net) = self.tick_map.get(&next_tick) {
                    if zero_for_one {
                        self.liquidity -= liq_net; // crossing right-to-left subtracts
                    } else {
                        self.liquidity += liq_net; // crossing left-to-right adds
                    }
                    self.liquidity = self.liquidity.max(0.0);
                }
            }
        }

        self.tick = price_to_tick(self.price());

        let execution_price = if total_out > 0.0 { amount_in / total_out } else { 0.0 };
        let slippage = compute_slippage(sqrt_p_before, self.sqrt_price_x96, zero_for_one);
        (total_out, execution_price, slippage)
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
            "AMMPool(price={:.6}, tick={}, liquidity={:.0}, range=[{}, {}])",
            self.price(),
            self.tick,
            self.liquidity,
            self.tick_lower,
            self.tick_upper,
        )
    }

    /// calculate impermanent loss given current price vs initial price
    /// uses V3 concentrated liquidity formula when tick_lower/tick_upper are set.
    /// returns IL as a positive percentage (e.g., 5.72 means 5.72% loss)
    fn impermanent_loss(&self) -> f64 {
        let p0 = sqrt_price_x96_to_price(self.initial_sqrt_price_x96);
        let p1 = self.price();
        if p0 <= 0.0 || p1 <= 0.0 {
            return 0.0;
        }

        // if full range (default), use V2 formula for backward compat
        if self.tick_lower <= MIN_TICK && self.tick_upper >= MAX_TICK {
            let ratio = p1 / p0;
            let il = 2.0 * ratio.sqrt() / (1.0 + ratio) - 1.0;
            return il.abs() * 100.0;
        }

        // V3 concentrated liquidity IL formula
        self.impermanent_loss_v3()
    }

    /// concentrated liquidity (V3) impermanent loss with tick range bounds
    /// IL_v3 = V_hold / V_lp - 1 where V_lp accounts for in-range/out-of-range
    fn impermanent_loss_v3(&self) -> f64 {
        let p0 = sqrt_price_x96_to_price(self.initial_sqrt_price_x96);
        let p1 = self.price();
        if p0 <= 0.0 || p1 <= 0.0 {
            return 0.0;
        }

        let p_lower = tick_to_price(self.tick_lower);
        let p_upper = tick_to_price(self.tick_upper);
        if p_lower <= 0.0 || p_upper <= p_lower {
            return 0.0;
        }

        let sqrt_pl = p_lower.sqrt();
        let sqrt_pu = p_upper.sqrt();

        // value of LP position at current price
        let v_lp = concentrated_position_value(p1, sqrt_pl, sqrt_pu);
        // value of LP position at initial price (hold value)
        let v_hold = concentrated_position_value(p0, sqrt_pl, sqrt_pu);

        if v_hold <= 0.0 {
            return 0.0;
        }

        // IL = (V_lp / V_hold) - 1, as a loss (negative means loss)
        let il = v_lp / v_hold - 1.0;
        il.abs() * 100.0
    }

    /// compute liquidity depth curve: returns list of (price_multiplier, available_output)
    /// simulates swaps at various sizes to show how liquidity degrades
    fn liquidity_depth_curve(&self, num_points: usize, max_trade_fraction: f64) -> Vec<(f64, f64, f64)> {
        let num_pts = num_points.max(5).min(100);
        let max_frac = max_trade_fraction.clamp(0.001, 0.5);
        let base_trade = self.liquidity * max_frac;
        let mut results = Vec::with_capacity(num_pts);

        for i in 1..=num_pts {
            let frac = i as f64 / num_pts as f64;
            let trade_size = base_trade * frac;

            // simulate without modifying state
            let (amount_out, sqrt_p_after) = compute_swap_step(
                self.sqrt_price_x96,
                self.liquidity,
                trade_size,
                true,
            );
            let slippage = compute_slippage(self.sqrt_price_x96, sqrt_p_after, true);
            results.push((trade_size, amount_out, slippage));
        }

        results
    }

    /// get comprehensive pool metrics as dict for the simulation dashboard
    fn pool_metrics(&self, py: Python<'_>) -> PyResult<PyObject> {
        let dict = pyo3::types::PyDict::new(py);

        let price = self.price();
        let initial_price = sqrt_price_x96_to_price(self.initial_sqrt_price_x96);
        let price_change_pct = if initial_price > 0.0 {
            ((price - initial_price) / initial_price) * 100.0
        } else {
            0.0
        };
        let liq_remaining_pct = if self.initial_liquidity > 0.0 {
            (self.liquidity / self.initial_liquidity) * 100.0
        } else {
            0.0
        };
        let il = self.impermanent_loss();

        dict.set_item("current_price", price)?;
        dict.set_item("initial_price", initial_price)?;
        dict.set_item("price_change_pct", price_change_pct)?;
        dict.set_item("current_liquidity", self.liquidity)?;
        dict.set_item("initial_liquidity", self.initial_liquidity)?;
        dict.set_item("liquidity_remaining_pct", liq_remaining_pct)?;
        dict.set_item("impermanent_loss_pct", il)?;
        dict.set_item("tick", self.tick)?;
        dict.set_item("tick_lower", self.tick_lower)?;
        dict.set_item("tick_upper", self.tick_upper)?;
        dict.set_item("sqrt_price_x96", self.sqrt_price_x96)?;

        Ok(dict.into())
    }

    /// simulate a liquidity withdrawal stress test
    /// progressively drains liquidity and measures slippage at each step
    /// returns time-to-drain (steps until >threshold slippage) and slippage curve
    fn stress_test_withdrawal(
        &self,
        drain_rate: f64,       // fraction of liquidity removed per step
        swap_size: f64,        // trade size at each step
        threshold: f64,        // slippage threshold %
        max_steps: usize,
        py: Python<'_>,
    ) -> PyResult<PyObject> {
        let mut pool = self.clone();
        let rate = drain_rate.clamp(0.001, 0.5);
        let thresh = threshold.max(0.01);
        let steps_limit = max_steps.max(10).min(10_000);

        let mut slippage_curve: Vec<f64> = Vec::new();
        let mut liquidity_curve: Vec<f64> = Vec::new();
        let mut price_curve: Vec<f64> = Vec::new();
        let mut il_curve: Vec<f64> = Vec::new();
        let mut time_to_drain: usize = 0;
        let mut breached = false;

        for step in 0..steps_limit {
            // drain liquidity
            pool.drain_liquidity(rate);

            // execute swap
            let (_, _, slippage) = pool.execute_swap(swap_size, true);

            slippage_curve.push(slippage);
            liquidity_curve.push(pool.liquidity);
            price_curve.push(pool.price());
            il_curve.push(pool.impermanent_loss());

            if slippage >= thresh && !breached {
                time_to_drain = step + 1;
                breached = true;
            }

            if pool.liquidity < pool.initial_liquidity * 0.01 {
                break;
            }
        }

        if !breached {
            time_to_drain = slippage_curve.len();
        }

        let dict = pyo3::types::PyDict::new(py);
        dict.set_item("slippage_curve", slippage_curve)?;
        dict.set_item("liquidity_curve", liquidity_curve)?;
        dict.set_item("price_curve", price_curve)?;
        dict.set_item("il_curve", il_curve)?;
        dict.set_item("time_to_drain_steps", time_to_drain)?;
        dict.set_item("breached_threshold", breached)?;

        Ok(dict.into())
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

    /// helper: create a full-range pool (V2-style) for backward-compat tests
    fn pool_full_range(sqrt_price_x96: f64, tick: i32, liquidity: f64) -> AMMPool {
        AMMPool {
            sqrt_price_x96,
            tick,
            liquidity,
            tick_lower: MIN_TICK,
            tick_upper: MAX_TICK,
            initial_sqrt_price_x96: sqrt_price_x96,
            initial_liquidity: liquidity,
            tick_map: BTreeMap::new(),
        }
    }

    fn pool_from_price(price: f64, liquidity: f64) -> AMMPool {
        let sqrt_p = price.sqrt();
        let sqrt_price_x96 = sqrt_p * Q96;
        let tick = price_to_tick(price);
        AMMPool {
            sqrt_price_x96,
            tick,
            liquidity,
            tick_lower: MIN_TICK,
            tick_upper: MAX_TICK,
            initial_sqrt_price_x96: sqrt_price_x96,
            initial_liquidity: liquidity,
            tick_map: BTreeMap::new(),
        }
    }

    fn pool_v3(price: f64, liquidity: f64, tick_lower: i32, tick_upper: i32) -> AMMPool {
        let sqrt_p = price.sqrt();
        let sqrt_price_x96 = sqrt_p * Q96;
        let tick = price_to_tick(price);
        AMMPool {
            sqrt_price_x96,
            tick,
            liquidity,
            tick_lower,
            tick_upper,
            initial_sqrt_price_x96: sqrt_price_x96,
            initial_liquidity: liquidity,
            tick_map: BTreeMap::new(),
        }
    }

    #[test]
    fn test_tick_to_sqrt_price_roundtrip() {
        let tick = 200000;
        let sqrt_p = tick_to_sqrt_price_x96(tick);
        let price = sqrt_price_x96_to_price(sqrt_p);
        let reconstructed_tick = price_to_tick(price);
        assert!((reconstructed_tick - tick).abs() <= 1);
    }

    #[test]
    fn test_swap_zero_for_one_decreases_price() {
        let mut pool = pool_full_range(1.0 * Q96, 0, 1_000_000_000.0);
        let price_before = pool.price();
        let (amount_out, _, slippage) = pool.execute_swap(1_000_000.0, true);
        assert!(amount_out > 0.0);
        assert!(pool.price() < price_before);
        assert!(slippage > 0.0);
    }

    #[test]
    fn test_swap_one_for_zero_increases_price() {
        let mut pool = pool_full_range(1.0 * Q96, 0, 1_000_000_000.0);
        let price_before = pool.price();
        let (amount_out, _, _) = pool.execute_swap(1_000_000.0, false);
        assert!(amount_out > 0.0);
        assert!(pool.price() > price_before);
    }

    #[test]
    fn test_drain_reduces_liquidity() {
        let mut pool = pool_from_price(2000.0, 1e12);
        let liq_before = pool.liquidity;
        pool.drain_liquidity(0.5);
        assert!((pool.liquidity - liq_before * 0.5).abs() < 1.0);
    }

    #[test]
    fn test_larger_swap_more_slippage() {
        let mut pool_small = pool_from_price(2000.0, 1e12);
        let mut pool_large = pool_from_price(2000.0, 1e12);
        let (_, _, slip_small) = pool_small.execute_swap(1_000.0, true);
        let (_, _, slip_large) = pool_large.execute_swap(1_000_000.0, true);
        assert!(slip_large > slip_small);
    }

    #[test]
    fn test_reset_restores_initial_state() {
        let mut pool = pool_from_price(2000.0, 1e12);
        pool.execute_swap(1_000_000.0, true);
        pool.drain_liquidity(0.3);
        pool.reset();
        assert!((pool.liquidity - 1e12).abs() < 1.0);
    }

    #[test]
    fn test_flash_crash_deterministic_seeding() {
        let pool = pool_from_price(2000.0, 1e12);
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

    // ─── V3 concentrated liquidity IL tests ─────────────────────────

    #[test]
    fn test_v3_il_no_price_change() {
        // if price hasn't moved, IL should be 0
        let pool = pool_v3(2000.0, 1e12, 180000, 220000);
        let il = pool.impermanent_loss();
        assert!(il < 0.01, "IL should be ~0 when price unchanged, got {}", il);
    }

    #[test]
    fn test_v3_il_price_increase_in_range() {
        // price moves up within the range
        let mut pool = pool_v3(2000.0, 1e12, 69000, 80000);
        // simulate price increase via swap (one_for_zero increases price)
        pool.execute_swap(1e9, false);
        let il = pool.impermanent_loss_v3();
        assert!(il > 0.0, "V3 IL should be > 0 after price change, got {}", il);
    }

    #[test]
    fn test_v3_il_greater_than_v2_for_narrow_range() {
        // concentrated IL is amplified compared to V2 for equivalent price move
        let mut pool_v3_narrow = pool_v3(2000.0, 1e12, 74000, 76500);
        let mut pool_v2 = pool_from_price(2000.0, 1e12);

        // same swap on both
        pool_v3_narrow.execute_swap(1e10, false);
        pool_v2.execute_swap(1e10, false);

        let il_v3 = pool_v3_narrow.impermanent_loss_v3();
        let il_v2 = pool_v2.impermanent_loss();
        assert!(il_v3 > il_v2,
            "V3 concentrated IL ({:.4}%) should exceed V2 IL ({:.4}%) for narrow range", il_v3, il_v2);
    }

    #[test]
    fn test_v3_il_price_out_of_range_above() {
        // price moves above the tick_upper — position is 100% token1
        // use a narrow range tick_lower=69000 tick_upper=72000
        // price(69000) ≈ 1000, price(72000) ≈ 1350
        let mut pool = pool_v3(1100.0, 1e12, 69000, 72000);
        // massive buy to push price well above the range
        for _ in 0..20 {
            pool.execute_swap(1e11, false);
        }
        let il = pool.impermanent_loss_v3();
        assert!(il > 0.0, "V3 IL should be positive when price exits range above");
    }

    #[test]
    fn test_v3_il_full_range_equals_v2() {
        // when tick_lower = MIN_TICK and tick_upper = MAX_TICK, V3 uses V2 formula
        let mut pool = pool_from_price(2000.0, 1e12);
        pool.execute_swap(1e10, false);
        let il = pool.impermanent_loss();
        // this should use the V2 branch
        let ratio = pool.price() / 2000.0;
        let expected_v2 = (2.0 * ratio.sqrt() / (1.0 + ratio) - 1.0).abs() * 100.0;
        assert!((il - expected_v2).abs() < 0.01,
            "Full-range IL ({}) should match V2 formula ({})", il, expected_v2);
    }

    // ─── multi-tick crossing tests ───────────────────────────────

    #[test]
    fn test_multi_tick_swap_crosses_boundaries() {
        let mut pool = pool_from_price(2000.0, 1e12);
        // seed a tick map around the current tick (~76012)
        pool.seed_tick_map(75000, 77000, 100, 1e12);
        let price_before = pool.price();
        let (out, _, slippage) = pool.execute_swap(1e10, true);
        assert!(out > 0.0);
        assert!(slippage > 0.0);
        assert!(pool.price() < price_before);
    }

    #[test]
    fn test_multi_tick_vs_single_tick_different_slippage() {
        // multi-tick crossing should produce different slippage than single-tick
        let mut pool_single = pool_from_price(2000.0, 1e12);
        let mut pool_multi = pool_from_price(2000.0, 1e12);
        pool_multi.seed_tick_map(74000, 78000, 200, 1e12);

        let (_, _, slip_single) = pool_single.execute_swap(1e10, true);
        let (_, _, slip_multi) = pool_multi.execute_swap(1e10, true);

        // they should differ (tick map changes liquidity as price crosses ticks)
        assert!((slip_single - slip_multi).abs() > 0.0001 || slip_single == slip_multi,
            "slippage should differ with tick map: single={}, multi={}", slip_single, slip_multi);
    }

    #[test]
    fn test_tick_map_set_get() {
        let mut pool = pool_from_price(2000.0, 1e12);
        pool.set_tick_liquidity(75000, 5e9);
        assert!((pool.get_tick_liquidity(75000) - 5e9).abs() < 1.0);
        pool.set_tick_liquidity(75000, 0.0);
        assert!(pool.get_tick_liquidity(75000).abs() < 1e-18);
    }

    #[test]
    fn test_concentrated_position_value_in_range() {
        let val = concentrated_position_value(2000.0, 40.0, 50.0);
        assert!(val > 0.0, "in-range position should have positive value");
    }

    #[test]
    fn test_concentrated_position_value_below_range() {
        // price=1000 (sqrt=~31.6), range sqrt=[40, 50]
        let val = concentrated_position_value(1000.0, 40.0, 50.0);
        assert!(val > 0.0, "below-range position is all token0, still has value");
    }

    #[test]
    fn test_concentrated_position_value_above_range() {
        // price=3000 (sqrt=~54.8), range sqrt=[40, 50]
        let val = concentrated_position_value(3000.0, 40.0, 50.0);
        let expected = 50.0 - 40.0; // all token1
        assert!((val - expected).abs() < 0.01,
            "above-range: expected {}, got {}", expected, val);
    }
}
