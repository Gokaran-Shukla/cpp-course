---
title: "Capstone: A Molecular Dynamics Simulation"
part: Part VI · Capstones and Practice
focus: ★★★ Capstone
time: 11 h
summary: "A complete scientific simulation in modern C++. Newtonian particle dynamics and the Lennard-Jones potential; symplectic time integration with velocity Verlet and why it conserves energy over long runs; periodic boundary conditions and the minimum-image convention; cell lists that turn the O(N²) force calculation into O(N); a struct-of-arrays data layout; reduced units; initialising a lattice with a target temperature; measuring energy conservation, temperature and the radial distribution function; parallelising the force loop; verifying a simulation. Project: a Lennard-Jones liquid simulator with cell lists, energy diagnostics and g(r), compared against the O(N²) reference."
---

Molecular dynamics (MD) simulates matter atom by atom: compute the forces between particles, move them according to Newton's equations for a tiny time step, and repeat millions of times. It is how chemists study proteins and liquids, how materials scientists predict properties of alloys, and how physicists test statistical mechanics. Production codes such as LAMMPS, GROMACS and OpenMM are large C++ (and CUDA) programs, but their core fits in a few hundred lines, which this capstone builds. It draws on performance (Module 22), data layout (struct of arrays), concurrency (Module 23), numerics (Modules 2, 12, 26) and careful verification.

## 28.1 The physics

Particles interact through the **Lennard-Jones potential**, a classic model for noble gases such as argon:

U(r) = 4ε [ (σ/r)¹² − (σ/r)⁶ ]

The r⁻¹² term models short-range repulsion (overlapping electron clouds), the r⁻⁶ term the attractive van der Waals interaction. The force on particle i from particle j is F = −∇U, which along the separation vector r = rᵢ − rⱼ is

F(r) = 24ε [ 2(σ/r)¹² − (σ/r)⁶ ] r / r².

In **reduced units** (ε = σ = m = 1), energies are in units of ε, lengths in σ, and time in σ√(m/ε) (about 2 ps for argon). The potential is cut off at r_c = 2.5σ (and shifted so it is zero there), so each particle interacts only with nearby neighbours.

## 28.2 Time integration: velocity Verlet

The simplest integrator, explicit Euler (x ← x + v·dt, v ← v + a·dt), gains energy every step and blows up. **Velocity Verlet** is barely more complex but is **symplectic** (it preserves phase-space volume, like the true dynamics) and **time-reversible**, so its energy error stays bounded and oscillates instead of drifting, even over millions of steps:

```
v ← v + ½ a dt          (half kick)
x ← x + v dt            (drift)
a ← F(x) / m            (new forces)
v ← v + ½ a dt          (half kick)
```

It needs one force evaluation per step (the expensive part) and has second-order accuracy.

```cpp fast
#include <cmath>
#include <print>

int main() {
    // harmonic oscillator x'' = -x, exact energy 0.5; compare Euler and velocity Verlet over 100 periods
    const double dt = 0.05;
    const int steps = static_cast<int>(100 * 2 * 3.141592653589793 / dt);
    double xe = 1, ve = 0, xv = 1, vv = 0, av = -xv;
    for (int s = 0; s < steps; ++s) {
        double ae = -xe;                                // explicit Euler
        xe += ve * dt;
        ve += ae * dt;
        vv += 0.5 * av * dt;                           // velocity Verlet
        xv += vv * dt;
        av = -xv;
        vv += 0.5 * av * dt;
    }
    std::println("after 100 periods: Euler energy {:.4f}, Verlet energy {:.6f} (exact 0.5)",
                 0.5 * (xe * xe + ve * ve), 0.5 * (xv * xv + vv * vv));
}
```

Euler's energy has grown by orders of magnitude, while Verlet's is still 0.5 to about four digits.

## 28.3 Periodic boundaries and the minimum image

To simulate a bulk liquid with a few thousand particles, the box is surrounded by periodic copies of itself: a particle leaving through one face re-enters through the opposite one, and each particle interacts with the **nearest image** of every other particle (the **minimum-image convention**, valid when the cutoff is less than half the box length):

```cpp
#include <cmath>
#include <print>

double wrap(double x, double L) { return x - L * std::floor(x / L); }             // into [0, L)
double minimum_image(double dx, double L) { return dx - L * std::round(dx / L); }  // into [-L/2, L/2]

int main() {
    const double L = 10.0;
    std::println("wrap: {} {} {}", wrap(10.5, L), wrap(-0.25, L), wrap(3.0, L));
    std::println("minimum image: {} {} {}", minimum_image(9.0, L), minimum_image(-6.0, L), minimum_image(4.0, L));
}
```

:::quiz single
In a periodic box of length L = 10, particle A is at x = 0.5 and B at x = 9.8. What separation (B − A, minimum image) is used for the force?
- [ ] 9.3
- [x] −0.7
- [ ] 0.7
- [ ] The particles don't interact, because they are on opposite sides of the box
> The raw separation is 9.3, more than L/2, so the nearest image of B is at 9.8 − 10 = −0.2, giving B − A = −0.7: they are close neighbours across the boundary.
:::

## 28.4 Making it fast: cell lists

Computing all N(N−1)/2 pair distances is O(N²): fine for a few hundred particles, hopeless for millions. Since forces vanish beyond r_c, divide the box into **cells** of side ≥ r_c: a particle can only interact with particles in its own cell and the 26 neighbouring cells. Sorting particles into cells costs O(N), so the whole force calculation becomes **O(N)** at fixed density.

:::flow Cell lists: only neighbouring cells can contain interacting particles
positions -> [assign each particle to cell (floor(x / cell_size), ...)] -> cell -> particle lists (counting sort: head + next arrays)
for each cell -> [loop over itself and its 26 neighbours (periodic)] -> pairs within r_c -> forces in O(N)
:::

Further optimisations used by production codes: **Verlet neighbour lists** (store each particle's neighbours within r_c + skin and rebuild only every 10–20 steps), Newton's third law (compute each pair once), struct-of-arrays layout for vectorisation, spatial sorting for cache locality, domain decomposition with MPI across nodes, and GPUs.

## 28.5 Measuring and verifying

A simulation is only useful if you can trust it. Standard checks:

- **Energy conservation**: total energy E = K + U must stay constant up to small fluctuations; a drift signals a bug or a too-large time step. Report the relative fluctuation.
- **Momentum conservation**: the total momentum must stay at its initial value (zero) to rounding.
- **Comparison with a reference**: the cell-list forces must agree with the O(N²) forces to rounding.
- **Physical observables**: the temperature T = 2K/(3N k_B); the **radial distribution function** g(r), which shows the shells of neighbours in a liquid; comparison with published results for the Lennard-Jones fluid.

:::quiz multi
Which statements about this kind of simulation are true? (Select all that apply.)
- [x] Velocity Verlet keeps the energy error bounded over long runs, unlike explicit Euler
- [x] With a cutoff, cell lists reduce the force calculation from O(N²) to O(N) at fixed density
- [ ] A larger time step always gives a more accurate result faster
- [x] The minimum-image convention requires the cutoff to be less than half the box length
- [ ] Total energy conservation proves that the forces are physically correct
> Symplectic integrators have bounded energy error. Cell lists exploit the cutoff. Too large a time step makes the integration unstable (energy explodes). If the cutoff exceeded L/2, a particle could interact with two images of the same neighbour. Energy conservation shows the integration is consistent with *some* potential; a wrong but conservative force law (a sign error in the attraction, say) also conserves energy, which is why forces are compared against a reference and observables against known results.
:::

:::exercise Lennard-Jones pair interaction
Write `struct PairResult { double energy; double fx, fy, fz; };` and `PairResult lj_pair(double dx, double dy, double dz, double rc)` returning the **shifted** Lennard-Jones energy U(r) − U(r_c) and the force on the first particle, with ε = σ = 1, for the separation vector (dx, dy, dz) = rᵢ − rⱼ; return all zeros for r ≥ r_c. Compute with r² and powers of 1/r² (no `sqrt`, no `pow`).

```cpp starter
struct PairResult { double energy; double fx, fy, fz; };

PairResult lj_pair(double dx, double dy, double dz, double rc) {
    return {0, 0, 0, 0};
}
```

```cpp solution
struct PairResult { double energy; double fx, fy, fz; };

PairResult lj_pair(double dx, double dy, double dz, double rc) {
    double r2 = dx * dx + dy * dy + dz * dz;
    double rc2 = rc * rc;
    if (r2 >= rc2) return {0, 0, 0, 0};
    double inv2 = 1.0 / r2;
    double inv6 = inv2 * inv2 * inv2;                        // (1/r)^6
    double inv12 = inv6 * inv6;                              // (1/r)^12
    double rc_inv6 = 1.0 / (rc2 * rc2 * rc2);
    double shift = 4.0 * (rc_inv6 * rc_inv6 - rc_inv6);      // U(rc)
    double energy = 4.0 * (inv12 - inv6) - shift;
    double f_over_r = 24.0 * (2.0 * inv12 - inv6) * inv2;    // |F| / r
    return {energy, f_over_r * dx, f_over_r * dy, f_over_r * dz};
}
```

```cpp tests
#include <cmath>
int main() {
    double rmin = std::pow(2.0, 1.0 / 6.0);                  // minimum of the potential: force 0
    auto at_min = lj_pair(rmin, 0, 0, 1e9);
    check_close("U(2^(1/6)) = -1 (no cutoff)", at_min.energy, -1.0, 1e-12);
    check_close("zero force at the minimum", at_min.fx, 0.0, 1e-12);
    auto at_sigma = lj_pair(0, 1.0, 0, 1e9);
    check_close("U(sigma) = 0", at_sigma.energy, 0.0, 1e-12);
    check_close("repulsive at sigma: +24 along +y", at_sigma.fy, 24.0, 1e-12);
    auto attract = lj_pair(1.5, 0, 0, 2.5);
    check("attractive at 1.5 (force points back towards the other particle)", attract.fx < 0);
    check_close("shifted: zero just inside the cutoff", lj_pair(2.4999999, 0, 0, 2.5).energy, 0.0, 1e-7);
    auto beyond = lj_pair(2.0, 2.0, 0, 2.5);
    check("beyond the cutoff", beyond.energy == 0 && beyond.fx == 0);
    // force = -dU/dr, checked by a finite difference along a diagonal direction
    double h = 1e-6, r = 1.3, ux = 0.6, uy = 0.8;
    double dU = (lj_pair((r + h) * ux, (r + h) * uy, 0, 2.5).energy - lj_pair((r - h) * ux, (r - h) * uy, 0, 2.5).energy) / (2 * h);
    auto f = lj_pair(r * ux, r * uy, 0, 2.5);
    check_close("F = -dU/dr", f.fx * ux + f.fy * uy, -dU, 1e-6);
    return check_done();
}
```

**Line by line.** Everything is computed from r² and powers of 1/r², avoiding the expensive `sqrt` and `pow` in what is the innermost loop of an MD code. The force magnitude divided by r, 24(2r⁻¹² − r⁻⁶)/r², multiplies the separation vector directly to give the force components. The energy is shifted by U(r_c) so that it goes continuously to zero at the cutoff (the force still has a small jump there; production codes sometimes also shift the force). The finite-difference test checks the defining relation F = −dU/dr in an arbitrary direction, which catches sign errors and missing factors that the other tests might not.
:::

:::exercise Cell assignment with periodic neighbours
Write the indexing helpers of a cell list for a cubic box of side `L` divided into `nc × nc × nc` cells:

- `int cell_of(double x, double y, double z, double L, int nc)`: the linear index `(ix * nc + iy) * nc + iz` of the cell containing a point in `[0, L)³` (clamp an index of `nc`, which can arise from rounding at `x` just below `L`, to `nc − 1`);
- `std::vector<int> neighbour_cells(int c, int nc)`: the 27 cells (itself and its 26 neighbours) with periodic wrap-around, **without duplicates** (when `nc < 3`, several offsets map to the same cell), sorted ascending.

```cpp starter
#include <vector>

int cell_of(double x, double y, double z, double L, int nc) { return 0; }
std::vector<int> neighbour_cells(int c, int nc) { return {c}; }
```

```cpp solution
#include <algorithm>
#include <vector>

int cell_of(double x, double y, double z, double L, int nc) {
    auto idx = [&](double v) {
        int i = static_cast<int>(v / L * nc);
        return std::clamp(i, 0, nc - 1);
    };
    return (idx(x) * nc + idx(y)) * nc + idx(z);
}

std::vector<int> neighbour_cells(int c, int nc) {
    int ix = c / (nc * nc), iy = (c / nc) % nc, iz = c % nc;
    std::vector<int> out;
    for (int dx = -1; dx <= 1; ++dx)
        for (int dy = -1; dy <= 1; ++dy)
            for (int dz = -1; dz <= 1; ++dz) {
                int jx = (ix + dx + nc) % nc, jy = (iy + dy + nc) % nc, jz = (iz + dz + nc) % nc;
                out.push_back((jx * nc + jy) * nc + jz);
            }
    std::ranges::sort(out);
    out.erase(std::unique(out.begin(), out.end()), out.end());
    return out;
}
```

```cpp tests
#include <vector>
int main() {
    check_eq("origin", cell_of(0, 0, 0, 10, 4), 0);
    check_eq("last cell", cell_of(9.99, 9.99, 9.99, 10, 4), 63);
    check_eq("index order", cell_of(2.6, 0.1, 5.1, 10, 4), (1 * 4 + 0) * 4 + 2);
    check_eq("rounding at L is clamped", cell_of(10.0 - 1e-15, 0, 0, 10, 4), 48);
    auto n = neighbour_cells(0, 4);
    check_eq("27 distinct neighbours for nc = 4", n.size(), std::size_t{27});
    check("wraps around: contains the far corner", std::ranges::binary_search(n, 63));
    auto inner = neighbour_cells((1 * 4 + 1) * 4 + 1, 4);
    check("interior cell neighbours span 0..2 in each index", inner.front() == 0 && inner.back() == (2 * 4 + 2) * 4 + 2);
    check_eq("nc = 2: every cell is a neighbour", neighbour_cells(5, 2).size(), std::size_t{8});
    check_eq("nc = 1: just itself", neighbour_cells(0, 1).size(), std::size_t{1});
    return check_done();
}
```

**Line by line.** `cell_of` scales each coordinate to a cell index; `std::clamp` guards against the index `nc` produced when `v / L * nc` rounds up to exactly `nc` for a coordinate just below `L`. The linear index is row-major over (ix, iy, iz). `neighbour_cells` decomposes the index back into three coordinates, adds every offset in {−1, 0, 1}³, and wraps with `(i + d + nc) % nc` (adding `nc` first keeps the operand non-negative, since `%` of a negative number is negative in C++). With fewer than 3 cells per side, different offsets wrap to the same cell, and visiting it twice would double-count pairs, hence the sort-and-unique. A real code with `nc < 3` falls back to the O(N²) loop, because the cells are too few to help.
:::

## Challenge questions

**1.** A student doubles the time step to halve the run time, and the total energy, previously constant to 10⁻⁴, now grows steadily until the simulation explodes. Explain.

:::answer Answer
Verlet's stability requires the time step to be small compared with the fastest motion in the system: here the vibration period of two particles in close contact, where the r⁻¹² wall is steep. Its energy error scales like dt² while stable, but above a threshold (roughly when ω·dt approaches 2 for the stiffest mode), the integration becomes unstable: particles overshoot into the steep repulsive wall, gain huge energy, and the error grows exponentially. Typical Lennard-Jones simulations use dt ≈ 0.005 in reduced units. Checking energy conservation for every new set of parameters is the standard safeguard.
:::

**2.** Why is computing each pair's force once and applying it to both particles (Newton's third law) easy in a serial code but tricky in a parallel one?

:::answer Answer
With i < j, the serial loop adds F to particle i and −F to particle j, halving the work. In parallel, two threads processing different pairs may update the same particle j at the same time: a data race on its force accumulator. Options: compute every pair twice (each thread only writes the forces of its own particles; double the arithmetic, but no races and perfectly parallel, which is what GPU codes often do), use atomic additions (contention), give each thread a private force array and sum them afterwards (memory and a reduction step), or partition space so that threads work on cells that can't share particles at the same time (colouring schemes).
:::

**3.** How can you check that a simulation's g(r) and pressure are right, beyond energy conservation?

:::answer Answer
Compare with independent references: published Lennard-Jones equations of state (Johnson, Zollweg and Gubbins; Thol et al.) give pressure and energy as functions of density and temperature, and published g(r) curves exist for standard state points (e.g. ρ = 0.8442, T = 0.722, near the triple point). Check limits: at low density g(r) → e^{−U(r)/kT} and the pressure → ρkT (ideal gas); g(r) → 1 at large r. Check invariances: results shouldn't depend on the number of particles beyond finite-size effects, on the cell-list implementation (compare with O(N²)), or on dt once it is small enough. Run several independent seeds to estimate statistical errors.
:::

## Module project: a Lennard-Jones liquid simulator

**Goal.** Simulate N = 512 Lennard-Jones particles at density ρ = 0.8 and initial temperature T = 1.2 (a dense liquid) in a periodic cube:

- **data layout**: struct of arrays (`x, y, z, vx, vy, vz, fx, fy, fz` as `std::vector<double>`);
- **initialisation**: particles on a simple cubic lattice, random velocities with the total momentum removed and rescaled to the target temperature;
- **forces**: an O(N²) reference and a cell-list version; verify they agree;
- **integration**: velocity Verlet with dt = 0.005 for 1000 steps;
- **diagnostics**: total, kinetic and potential energy every 100 steps, relative energy fluctuation, total momentum, temperature;
- **g(r)**: the radial distribution function accumulated over the second half of the run, printed as a text plot;
- **timing**: O(N²) versus cell-list force time, for a larger system of 4096 particles.

:::answer Full solution with line-by-line explanation
```cpp fast
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <numbers>
#include <print>
#include <random>
#include <string>
#include <vector>

struct System {
    int n = 0;
    double L = 0, rc = 2.5;
    std::vector<double> x, y, z, vx, vy, vz, fx, fy, fz;
    double potential = 0;
};

double min_image(double d, double L) { return d - L * std::round(d / L); }

// ---- forces: O(N^2) reference ---------------------------------------------------------------------
void forces_all_pairs(System& s) {
    std::ranges::fill(s.fx, 0.0); std::ranges::fill(s.fy, 0.0); std::ranges::fill(s.fz, 0.0);
    const double rc2 = s.rc * s.rc, ic6 = 1.0 / (rc2 * rc2 * rc2), shift = 4.0 * (ic6 * ic6 - ic6);
    double u = 0;
    for (int i = 0; i < s.n; ++i)
        for (int j = i + 1; j < s.n; ++j) {
            double dx = min_image(s.x[i] - s.x[j], s.L), dy = min_image(s.y[i] - s.y[j], s.L), dz = min_image(s.z[i] - s.z[j], s.L);
            double r2 = dx * dx + dy * dy + dz * dz;
            if (r2 >= rc2) continue;
            double i2 = 1.0 / r2, i6 = i2 * i2 * i2, i12 = i6 * i6;
            u += 4.0 * (i12 - i6) - shift;
            double f = 24.0 * (2.0 * i12 - i6) * i2;
            s.fx[i] += f * dx; s.fy[i] += f * dy; s.fz[i] += f * dz;   // Newton's third law: each pair once
            s.fx[j] -= f * dx; s.fy[j] -= f * dy; s.fz[j] -= f * dz;
        }
    s.potential = u;
}

// ---- forces: cell lists ------------------------------------------------------------------------------
void forces_cells(System& s) {
    const int nc = std::max(1, static_cast<int>(s.L / s.rc));       // cells at least rc wide
    if (nc < 3) { forces_all_pairs(s); return; }
    const double cell = s.L / nc;
    std::vector<int> head(nc * nc * nc, -1), next(s.n, -1);          // linked lists in two arrays
    auto ci = [&](double v) { return std::clamp(static_cast<int>(v / cell), 0, nc - 1); };
    for (int i = 0; i < s.n; ++i) {
        int c = (ci(s.x[i]) * nc + ci(s.y[i])) * nc + ci(s.z[i]);
        next[i] = head[c];
        head[c] = i;
    }
    std::ranges::fill(s.fx, 0.0); std::ranges::fill(s.fy, 0.0); std::ranges::fill(s.fz, 0.0);
    const double rc2 = s.rc * s.rc, ic6 = 1.0 / (rc2 * rc2 * rc2), shift = 4.0 * (ic6 * ic6 - ic6);
    double u = 0;
    for (int cx = 0; cx < nc; ++cx)
        for (int cy = 0; cy < nc; ++cy)
            for (int cz = 0; cz < nc; ++cz) {
                int c = (cx * nc + cy) * nc + cz;
                for (int dx = -1; dx <= 1; ++dx)
                    for (int dy = -1; dy <= 1; ++dy)
                        for (int dz = -1; dz <= 1; ++dz) {
                            int d = (((cx + dx + nc) % nc) * nc + (cy + dy + nc) % nc) * nc + (cz + dz + nc) % nc;
                            if (d < c) continue;                        // each pair of cells once (and d == c once)
                            for (int i = head[c]; i != -1; i = next[i])
                                for (int j = (d == c ? next[i] : head[d]); j != -1; j = next[j]) {
                                    double rx = min_image(s.x[i] - s.x[j], s.L), ry = min_image(s.y[i] - s.y[j], s.L),
                                           rz = min_image(s.z[i] - s.z[j], s.L);
                                    double r2 = rx * rx + ry * ry + rz * rz;
                                    if (r2 >= rc2) continue;
                                    double i2 = 1.0 / r2, i6 = i2 * i2 * i2, i12 = i6 * i6;
                                    u += 4.0 * (i12 - i6) - shift;
                                    double f = 24.0 * (2.0 * i12 - i6) * i2;
                                    s.fx[i] += f * rx; s.fy[i] += f * ry; s.fz[i] += f * rz;
                                    s.fx[j] -= f * rx; s.fy[j] -= f * ry; s.fz[j] -= f * rz;
                                }
                        }
            }
    s.potential = u;
}

// ---- set-up and diagnostics --------------------------------------------------------------------
System make_system(int n_side, double density, double temperature, std::uint64_t seed) {
    System s;
    s.n = n_side * n_side * n_side;
    s.L = std::cbrt(s.n / density);
    for (auto* v : {&s.x, &s.y, &s.z, &s.vx, &s.vy, &s.vz, &s.fx, &s.fy, &s.fz}) v->assign(s.n, 0.0);
    double a = s.L / n_side;
    std::mt19937_64 rng(seed);
    std::normal_distribution<double> g(0.0, 1.0);
    for (int i = 0, k = 0; i < n_side; ++i)
        for (int j = 0; j < n_side; ++j)
            for (int l = 0; l < n_side; ++l, ++k) {
                s.x[k] = (i + 0.5) * a; s.y[k] = (j + 0.5) * a; s.z[k] = (l + 0.5) * a;
                s.vx[k] = g(rng); s.vy[k] = g(rng); s.vz[k] = g(rng);
            }
    double px = 0, py = 0, pz = 0;                                    // remove the centre-of-mass drift
    for (int i = 0; i < s.n; ++i) { px += s.vx[i]; py += s.vy[i]; pz += s.vz[i]; }
    double k = 0;
    for (int i = 0; i < s.n; ++i) {
        s.vx[i] -= px / s.n; s.vy[i] -= py / s.n; s.vz[i] -= pz / s.n;
        k += 0.5 * (s.vx[i] * s.vx[i] + s.vy[i] * s.vy[i] + s.vz[i] * s.vz[i]);
    }
    double scale = std::sqrt(1.5 * s.n * temperature / k);            // K = 3/2 N T  (k_B = 1)
    for (int i = 0; i < s.n; ++i) { s.vx[i] *= scale; s.vy[i] *= scale; s.vz[i] *= scale; }
    return s;
}

double kinetic(const System& s) {
    double k = 0;
    for (int i = 0; i < s.n; ++i) k += 0.5 * (s.vx[i] * s.vx[i] + s.vy[i] * s.vy[i] + s.vz[i] * s.vz[i]);
    return k;
}

void verlet_step(System& s, double dt) {
    for (int i = 0; i < s.n; ++i) {
        s.vx[i] += 0.5 * dt * s.fx[i]; s.vy[i] += 0.5 * dt * s.fy[i]; s.vz[i] += 0.5 * dt * s.fz[i];
        s.x[i] += dt * s.vx[i]; s.y[i] += dt * s.vy[i]; s.z[i] += dt * s.vz[i];
        s.x[i] -= s.L * std::floor(s.x[i] / s.L);                     // wrap back into the box
        s.y[i] -= s.L * std::floor(s.y[i] / s.L);
        s.z[i] -= s.L * std::floor(s.z[i] / s.L);
    }
    forces_cells(s);
    for (int i = 0; i < s.n; ++i) {
        s.vx[i] += 0.5 * dt * s.fx[i]; s.vy[i] += 0.5 * dt * s.fy[i]; s.vz[i] += 0.5 * dt * s.fz[i];
    }
}

int main() {
    // verify the cell-list forces against the O(N^2) reference, and compare their cost, for N = 4096
    {
        System big = make_system(16, 0.8, 1.2, 1);
        System ref = big;
        auto t0 = std::chrono::steady_clock::now();
        forces_all_pairs(ref);
        auto t1 = std::chrono::steady_clock::now();
        forces_cells(big);
        auto t2 = std::chrono::steady_clock::now();
        double maxdiff = 0;
        for (int i = 0; i < big.n; ++i)
            maxdiff = std::max({maxdiff, std::abs(big.fx[i] - ref.fx[i]), std::abs(big.fy[i] - ref.fy[i]), std::abs(big.fz[i] - ref.fz[i])});
        auto ms = [](auto a, auto b) { return std::chrono::duration<double, std::milli>(b - a).count(); };
        std::println("N = {}: forces with all pairs {:.1f} ms, with cell lists {:.1f} ms; max difference {:.1e}",
                     big.n, ms(t0, t1), ms(t1, t2), maxdiff);
    }

    System s = make_system(8, 0.8, 1.2, 2026);                         // the run: 512 particles
    forces_cells(s);
    std::println("N = {}, box L = {:.4f}, cutoff {}", s.n, s.L, s.rc);

    // run
    const double dt = 0.005;
    const int steps = 1000;
    const int bins = 50;
    const double rmax = s.L / 2;
    std::vector<double> hist(bins, 0.0);
    int samples = 0;
    double e0 = kinetic(s) + s.potential, emin = e0, emax = e0;
    std::println("\n step     kinetic   potential       total  temperature");
    for (int step = 1; step <= steps; ++step) {
        verlet_step(s, dt);
        double k = kinetic(s), e = k + s.potential;
        emin = std::min(emin, e); emax = std::max(emax, e);
        if (step % 100 == 0) std::println("{:5} {:11.4f} {:11.4f} {:11.4f} {:12.4f}", step, k, s.potential, e, 2 * k / (3 * s.n));
        if (step > steps / 2 && step % 10 == 0) {                      // accumulate g(r) over the second half
            ++samples;
            for (int i = 0; i < s.n; ++i)
                for (int j = i + 1; j < s.n; ++j) {
                    double dx = min_image(s.x[i] - s.x[j], s.L), dy = min_image(s.y[i] - s.y[j], s.L), dz = min_image(s.z[i] - s.z[j], s.L);
                    double r = std::sqrt(dx * dx + dy * dy + dz * dz);
                    if (r < rmax) hist[static_cast<int>(r / rmax * bins)] += 2;
                }
        }
    }
    double px = 0, py = 0, pz = 0;
    for (int i = 0; i < s.n; ++i) { px += s.vx[i]; py += s.vy[i]; pz += s.vz[i]; }
    std::println("\nrelative energy fluctuation (max - min) / |E| = {:.2e}; total momentum ({:.1e}, {:.1e}, {:.1e})",
                 (emax - emin) / std::abs(e0), px, py, pz);

    // normalise g(r): pairs in a shell divided by the ideal-gas expectation
    const double rho = s.n / (s.L * s.L * s.L), dr = rmax / bins;
    std::println("\n   r     g(r)");
    for (int b = 0; b < bins; b += 2) {
        double r_lo = b * dr, r_hi = r_lo + dr;
        double shell = 4.0 / 3.0 * std::numbers::pi * (r_hi * r_hi * r_hi - r_lo * r_lo * r_lo);
        double gr = hist[b] / (samples * s.n * rho * shell);
        std::println("{:5.2f} {:6.3f} {}", r_lo + dr / 2, gr, std::string(static_cast<std::size_t>(std::lround(gr * 20)), '#'));
    }
}
```

**Data layout.** Positions, velocities and forces are separate contiguous arrays (struct of arrays), so each loop streams through exactly the data it needs and the integration loops vectorise. The whole state is one copyable `System` value, which makes the reference comparison (`System ref = s;`) trivial.

**Initialisation.** A simple cubic lattice avoids overlapping particles (which would produce enormous forces). Velocities are drawn from a normal distribution, the centre-of-mass motion is subtracted (so the total momentum is zero), and the velocities are rescaled so that the kinetic energy matches 3/2·N·T. Starting from a lattice, the system "melts" in the first few hundred steps: kinetic energy converts into potential energy and the temperature drops from 1.2 to a lower equilibrium value, which is visible in the table.

**Cell lists** are stored as two integer arrays: `head[c]` is the first particle in cell c and `next[i]` the following particle in the same cell, built in one O(N) pass. Each pair of neighbouring cells is visited once (`d < c` is skipped) and, within a cell, each pair once (`j` starts at `next[i]`), so Newton's third law applies as in the reference. The comparison uses a larger box of 4096 particles: the cell-list forces agree with the O(N²) forces to rounding (only the summation order differs), and the cell version is roughly eight times faster, a gap that grows linearly with N. (For the 512-particle run itself, the box is only 3.4 cut-off lengths wide, so there are just 3 cells per side and every cell is a neighbour of every other: cell lists only start to pay off for larger boxes.)

**Diagnostics.** The total energy fluctuates by about 10⁻³ of its value with no systematic drift (halving dt would reduce that fourfold): the signature of a correct symplectic integration with an adequate time step. The total momentum stays at the 10⁻¹³ level. The radial distribution function shows the structure of a dense liquid: zero inside r ≈ 0.9 (the repulsive core), a tall first peak near r ≈ 1.1 (the first shell of neighbours), a second, weaker peak near 2.1, and oscillations that decay towards 1 at large r.

**Extensions.** Add a Verlet neighbour list with a skin and rebuild only when a particle has moved more than half the skin; parallelise the force loop with the Module 23 thread pool, using per-thread force arrays; add a thermostat (velocity rescaling, then Nosé–Hoover) to run at constant temperature; compute the pressure from the virial; compute the mean-squared displacement and the diffusion coefficient; write trajectories in the XYZ format and visualise them with OVITO or VMD.
:::
