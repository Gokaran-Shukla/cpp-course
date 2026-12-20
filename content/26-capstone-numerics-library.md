---
title: "Capstone: A Numerical Linear Algebra Library"
part: Part VI · Capstones and Practice
focus: ★★★ Capstone
time: 12 h
summary: "Putting the course together in a library design. Value-semantic Vector and Matrix types with operators, checked and unchecked access, and std::span/std::mdspan-style views; dense direct solvers (LU with partial pivoting, Cholesky, the Thomas algorithm for tridiagonal systems); QR factorisation by Householder reflections and linear least squares; eigenvalues by power iteration and the symmetric QR algorithm; sparse matrices in CSR format and the conjugate gradient method; conditioning and why it limits accuracy; testing numerical code. Project: the library itself, applied to polynomial fitting, a 2-D Poisson equation solved with sparse conjugate gradients, and the normal modes of a vibrating chain."
---

This capstone builds a small but genuinely useful **numerical linear algebra library**, the kind of code at the heart of simulations, data fitting, machine learning and engineering software. Along the way it uses most of the course: value types with operator overloading (Modules 6, 9), RAII containers and move semantics (Modules 7, 8), templates and concepts (Modules 11, 12), algorithms and ranges (Modules 15, 16), error handling (Module 13), performance-aware data layout (Module 22) and testing (Module 21).

The goal is not to replace Eigen, Blaze, Armadillo or LAPACK (use them in production: they are faster and far more thoroughly tested), but to understand what such libraries do, and to be able to write the specialised kernels they don't provide.

## 26.1 Design decisions

- **Value semantics.** `Vector` and `Matrix` own their data in a `std::vector<double>`; copying copies, moving is cheap, and there is no manual memory management (rule of zero).
- **Row-major dense storage** with `operator()(i, j)` (or C++23 `operator[](i, j)`), and `data()` for interoperability with C libraries.
- **Checked construction, unchecked access.** Dimensions are checked when objects are combined (throwing `std::invalid_argument`), but element access in inner loops is unchecked, with an `at()` alternative. Debug builds add assertions.
- **Factorisations as objects.** `LU lu(A);` factorises once; `lu.solve(b)` can then be called for many right-hand sides cheaply, the way LAPACK and Eigen work.
- **Free functions for algorithms** (`dot`, `norm`, `cg_solve`), so that they work with any type satisfying the needed operations.

## 26.2 Direct solvers

**LU decomposition with partial pivoting** factorises PA = LU (P a permutation, L unit lower triangular, U upper triangular) in about ⅔n³ operations; each subsequent solve costs 2n². Pivoting (choosing the largest available pivot in each column) is essential for stability: without it, a tiny pivot amplifies rounding errors catastrophically.

```cpp
#include <cmath>
#include <print>
#include <vector>

int main() {
    // solving [[eps, 1], [1, 1]] x = [1, 2] without and with pivoting; the true solution is close to (1, 1)
    double eps = 1e-17;
    // no pivoting: eliminate with the tiny pivot eps
    double l21 = 1.0 / eps;
    double u22 = 1.0 - l21 * 1.0;
    double y2 = 2.0 - l21 * 1.0;
    double x2 = y2 / u22, x1 = (1.0 - x2) / eps;
    std::println("without pivoting: x = ({}, {})", x1, x2);
    // with pivoting: swap rows first, pivot is 1
    double l = eps / 1.0;
    double u = 1.0 - l * 1.0;
    double yy = 1.0 - l * 2.0;
    double p2 = yy / u, p1 = 2.0 - p2;
    std::println("with pivoting:    x = ({}, {})", p1, p2);
}
```

**Cholesky** (A = LLᵀ for symmetric positive definite A) needs half the work of LU and no pivoting; it is the method of choice for covariance matrices, normal equations and finite-element stiffness matrices. **Tridiagonal systems**, which arise from 1-D differential equations and splines, are solved in O(n) by the **Thomas algorithm**.

:::quiz single
A 1000 × 1000 system must be solved for 500 different right-hand sides. What is the efficient approach?
- [ ] Compute the inverse matrix, then multiply it by each right-hand side
- [x] Factorise once (LU), then do 500 forward/back substitutions
- [ ] Run Gaussian elimination from scratch 500 times
- [ ] Use Cramer's rule
> The factorisation costs about ⅔n³ ≈ 6.7 × 10⁸ operations once; each solve then costs 2n² = 2 × 10⁶, so the total is about 1.7 × 10⁹. Repeating elimination would cost 500 × 6.7 × 10⁸. Forming the inverse costs about 2n³ and the products 2n² each, more work and less accurate than solving with the factors. Cramer's rule is hopelessly expensive.
:::

## 26.3 Least squares and QR

An overdetermined system Ax ≈ b (more equations than unknowns, as in data fitting) is solved in the least-squares sense: minimise ‖Ax − b‖. The textbook route through the **normal equations** AᵀAx = Aᵀb squares the condition number and loses half the available digits. The **QR factorisation** A = QR (Q orthogonal, R upper triangular), computed stably with **Householder reflections**, solves it as Rx = Qᵀb without that loss.

## 26.4 Eigenvalues

**Power iteration** (repeatedly multiply a vector by A and normalise) converges to the eigenvector of the largest-magnitude eigenvalue, at a rate set by the ratio |λ₂/λ₁|. Applying it to (A − σI)⁻¹ (**inverse iteration**) finds the eigenvalue closest to σ. For all eigenvalues of a symmetric matrix, the **QR algorithm** (factorise A = QR, form RQ, repeat; with shifts and a preliminary reduction to tridiagonal form in production codes) converges to a diagonal matrix of eigenvalues.

## 26.5 Sparse matrices and conjugate gradients

Discretised differential equations produce matrices with millions of rows but only a handful of non-zeros per row. Storing them densely is impossible (10⁶ × 10⁶ doubles = 8 TB). The **compressed sparse row** (CSR) format stores, row by row, the non-zero values, their column indices, and the offset where each row starts:

:::flow CSR storage of a 4x4 matrix with 7 non-zeros
values = [4, -1, -1, 4, -1, -1, 4] -> [col_index = 0 1 | 0 1 2 | 1 2 ...] -> row_start = [0, 2, 5, ...]
y = A x -> [for each row i: sum values[k] * x[col_index[k]] over k in row_start[i] .. row_start[i+1]] -> O(non-zeros) work
:::

Iterative methods need only matrix–vector products. For symmetric positive definite systems, the **conjugate gradient** (CG) method converges in at most n steps in exact arithmetic, and in practice reaches a good tolerance in O(√κ) steps, where κ is the condition number; preconditioning reduces κ.

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] Partial pivoting makes LU decomposition numerically stable in practice
- [ ] Solving least squares via the normal equations AᵀAx = Aᵀb is as accurate as QR
- [x] CSR storage needs memory proportional to the number of non-zeros, not to n²
- [x] The condition number limits how accurately a linear system can be solved, whatever the algorithm
- [ ] The conjugate gradient method works for any square invertible matrix
> Pivoting keeps the multipliers bounded. The normal equations square the condition number (κ(AᵀA) = κ(A)²), losing accuracy for ill-conditioned problems. CSR scales with the number of non-zeros. A relative perturbation of size ε in the data can change the solution by up to κ·ε, a property of the problem, not the method. CG requires a symmetric positive definite matrix; GMRES or BiCGSTAB handle general matrices.
:::

:::exercise Cholesky factorisation
Write `std::vector<double> cholesky(const std::vector<double>& a, int n)` returning the lower-triangular factor L (row-major, n × n, zeros above the diagonal) with A = LLᵀ, and `std::vector<double> cholesky_solve(const std::vector<double>& L, int n, std::vector<double> b)` solving Ax = b by forward substitution (Ly = b) and back substitution (Lᵀx = y). Throw `std::domain_error` if A is not positive definite (a non-positive value under a square root).

The algorithm, for j = 0 … n−1: L[j][j] = √(A[j][j] − Σₖ<ⱼ L[j][k]²), and for i > j: L[i][j] = (A[i][j] − Σₖ<ⱼ L[i][k]·L[j][k]) / L[j][j].

```cpp starter
#include <stdexcept>
#include <vector>

std::vector<double> cholesky(const std::vector<double>& a, int n) {
    return std::vector<double>(n * n, 0.0);
}

std::vector<double> cholesky_solve(const std::vector<double>& L, int n, std::vector<double> b) {
    return b;
}
```

```cpp solution
#include <cmath>
#include <stdexcept>
#include <vector>

std::vector<double> cholesky(const std::vector<double>& a, int n) {
    std::vector<double> L(static_cast<std::size_t>(n) * n, 0.0);
    for (int j = 0; j < n; ++j) {
        double d = a[j * n + j];
        for (int k = 0; k < j; ++k) d -= L[j * n + k] * L[j * n + k];
        if (!(d > 0.0)) throw std::domain_error("matrix is not positive definite");
        double ljj = std::sqrt(d);
        L[j * n + j] = ljj;
        for (int i = j + 1; i < n; ++i) {
            double s = a[i * n + j];
            for (int k = 0; k < j; ++k) s -= L[i * n + k] * L[j * n + k];
            L[i * n + j] = s / ljj;
        }
    }
    return L;
}

std::vector<double> cholesky_solve(const std::vector<double>& L, int n, std::vector<double> b) {
    for (int i = 0; i < n; ++i) {                 // forward: L y = b
        for (int k = 0; k < i; ++k) b[i] -= L[i * n + k] * b[k];
        b[i] /= L[i * n + i];
    }
    for (int i = n - 1; i >= 0; --i) {            // back: L^T x = y  (L^T[i][k] = L[k][i])
        for (int k = i + 1; k < n; ++k) b[i] -= L[k * n + i] * b[k];
        b[i] /= L[i * n + i];
    }
    return b;
}
```

```cpp tests
#include <cmath>
#include <stdexcept>
#include <vector>
int main() {
    std::vector<double> A{4, 12, -16, 12, 37, -43, -16, -43, 98};     // the classic example
    auto L = cholesky(A, 3);
    check_close("L", L, std::vector<double>{2, 0, 0, 6, 1, 0, -8, 5, 3}, 1e-12);
    auto x = cholesky_solve(L, 3, {1, 2, 3});
    std::vector<double> Ax(3, 0.0);
    for (int i = 0; i < 3; ++i) for (int j = 0; j < 3; ++j) Ax[i] += A[i * 3 + j] * x[j];
    check_close("A x = b", Ax, std::vector<double>{1, 2, 3}, 1e-9);
    int n = 30;                                       // a larger SPD matrix: tridiagonal 2, -1
    std::vector<double> T(n * n, 0.0);
    for (int i = 0; i < n; ++i) { T[i * n + i] = 2; if (i > 0) T[i * n + i - 1] = T[(i - 1) * n + i] = -1; }
    auto LT = cholesky(T, n);
    auto ones = cholesky_solve(LT, n, std::vector<double>(n, 1.0));
    check_close("middle of the parabola", ones[14], 15.0 * 16.0 / 2.0, 1e-9);
    bool threw = false;
    try { cholesky({1, 2, 2, 1}, 2); } catch (const std::domain_error&) { threw = true; }
    check("indefinite matrix rejected", threw);
    return check_done();
}
```

**Line by line.** Column by column, the diagonal entry is what remains of A[j][j] after removing the contributions of the already computed part of row j; if that is not positive, A is not positive definite (the test `!(d > 0.0)` also catches NaN). The entries below the diagonal follow by dividing by the new pivot. The solve uses L for the forward substitution and reads Lᵀ by swapping indices for the back substitution, so the transpose is never formed. For the 2/−1 tridiagonal matrix (the 1-D Laplacian), the solution of Tx = 1 is the discrete parabola x_i = (i+1)(n−i)/2, whose middle value for n = 30 is 15·16/2 = 120, a good analytic check.
:::

:::exercise The Thomas algorithm
Write `std::vector<double> solve_tridiagonal(std::vector<double> a, std::vector<double> b, std::vector<double> c, std::vector<double> d)` solving a tridiagonal system in O(n): `a` is the sub-diagonal (`a[0]` unused), `b` the diagonal, `c` the super-diagonal (`c[n-1]` unused), `d` the right-hand side. Use the forward sweep `c'ᵢ = cᵢ / (bᵢ − aᵢc'ᵢ₋₁)`, `d'ᵢ = (dᵢ − aᵢd'ᵢ₋₁)/(bᵢ − aᵢc'ᵢ₋₁)` and back substitution `xᵢ = d'ᵢ − c'ᵢxᵢ₊₁`. Throw `std::domain_error` on a zero pivot.

```cpp starter
#include <vector>

std::vector<double> solve_tridiagonal(std::vector<double> a, std::vector<double> b,
                                      std::vector<double> c, std::vector<double> d) {
    return d;
}
```

```cpp solution
#include <stdexcept>
#include <vector>

std::vector<double> solve_tridiagonal(std::vector<double> a, std::vector<double> b,
                                      std::vector<double> c, std::vector<double> d) {
    const std::size_t n = b.size();
    if (n == 0) return {};
    for (std::size_t i = 0; i < n; ++i) {
        double denom = b[i] - (i > 0 ? a[i] * c[i - 1] : 0.0);
        if (denom == 0.0) throw std::domain_error("zero pivot in tridiagonal solve");
        c[i] = (i + 1 < n) ? c[i] / denom : 0.0;
        d[i] = (d[i] - (i > 0 ? a[i] * d[i - 1] : 0.0)) / denom;
    }
    for (std::size_t i = n - 1; i-- > 0;) d[i] -= c[i] * d[i + 1];
    return d;
}
```

```cpp tests
#include <cmath>
#include <numbers>
#include <stdexcept>
#include <vector>
int main() {
    auto x = solve_tridiagonal({0, 1, 1}, {4, 4, 4}, {1, 1, 0}, {5, 6, 5});
    check_close("3x3 system", x, std::vector<double>{1, 1, 1}, 1e-12);
    // -u'' = pi^2 sin(pi x) on (0, 1), u(0) = u(1) = 0, exact u = sin(pi x)
    const int n = 999;
    const double h = 1.0 / (n + 1);
    std::vector<double> a(n, -1.0), b(n, 2.0), c(n, -1.0), d(n);
    for (int i = 0; i < n; ++i) d[i] = h * h * std::numbers::pi * std::numbers::pi * std::sin(std::numbers::pi * (i + 1) * h);
    auto u = solve_tridiagonal(a, b, c, d);
    double err = 0;
    for (int i = 0; i < n; ++i) err = std::max(err, std::abs(u[i] - std::sin(std::numbers::pi * (i + 1) * h)));
    check("second-order accurate Poisson solve (error < 1e-6)", err < 1e-6);
    check_close("single equation", solve_tridiagonal({0}, {2}, {0}, {3}), std::vector<double>{1.5}, 0.0);
    bool threw = false;
    try { solve_tridiagonal({0, 1}, {0, 1}, {1, 0}, {1, 1}); } catch (const std::domain_error&) { threw = true; }
    check("zero pivot detected", threw);
    return check_done();
}
```

**Line by line.** The forward sweep eliminates the sub-diagonal, overwriting `c` and `d` with the modified coefficients (the vectors are taken by value, so the caller's data is untouched); the back substitution then runs from the last unknown up. The reverse loop `for (std::size_t i = n - 1; i-- > 0;)` counts down safely with an unsigned index. The algorithm needs no pivoting for diagonally dominant matrices such as the discrete Laplacian. The Poisson test solves −u″ = π² sin(πx) with the standard second-order finite-difference stencil and checks the error against the exact solution; it is about π²h²/12 ≈ 8 × 10⁻⁷ for h = 10⁻³, and halving h divides it by four: second-order accuracy. A million-unknown system takes milliseconds.
:::

## Challenge questions

**1.** The solution of a linear system computed in double precision has a residual ‖Ax − b‖ of 10⁻¹⁵, yet x is wrong in the third digit. How is that possible?

:::answer Answer
A small residual means x solves a *nearby* system exactly (backward stability), but the error in x can still be large if A is **ill-conditioned**: the forward error is bounded by roughly κ(A) times the backward error. With κ ≈ 10¹³ (a Hilbert matrix of order 10, or a near-singular fit), relative errors near 10⁻¹⁶ in the data turn into errors of 10⁻³ in x. Remedies are mathematical, not numerical: reformulate the problem (orthogonal bases instead of monomials in fitting), regularise (Tikhonov / ridge), scale the variables, or accept that the data doesn't determine x to more digits. Estimating κ (LAPACK's `dgecon`) tells you how many digits to trust.
:::

**2.** Why do production libraries implement matrix–matrix multiplication and LU factorisation in terms of *blocked* algorithms, even though the arithmetic is the same as the textbook version?

:::answer Answer
Because the textbook versions are memory-bound: each element is loaded from memory and used once or twice before being evicted. Blocked algorithms (LAPACK's `dgetrf` calling level-3 BLAS) reorganise the same arithmetic so that most of it happens in matrix–matrix products on cache-sized tiles, where each loaded number is used O(block size) times (Module 22's project). That turns an O(n³) computation that runs at memory speed into one that runs near the processor's peak floating-point rate, often 10–50× faster, with identical results up to rounding.
:::

**3.** CG on a 2-D Poisson problem needs about 2× more iterations each time the grid spacing is halved. Explain, and name a remedy.

:::answer Answer
The condition number of the discrete Laplacian grows like 1/h² (the largest eigenvalue is about 8/h², the smallest about 2π²), and CG needs O(√κ) = O(1/h) iterations; halving h doubles the iterations, and since the number of unknowns quadruples in 2-D, the total work grows by 8×. **Preconditioning** reduces κ: incomplete Cholesky gives a constant-factor improvement; **multigrid** preconditioners (or multigrid as a solver) make the iteration count independent of h, giving optimal O(N) work. That is why multigrid (as in hypre, AMGX, PETSc's GAMG) dominates large-scale PDE solvers.
:::

## Module project: the library and three applications

**Goal.** Implement `namespace la` with:

- `Vector` and `Matrix` value types (row-major, `operator()(i, j)`, `+`, `-`, scalar `*`, `Matrix * Vector`, `Matrix * Matrix`, `transpose()`, `identity(n)`, a `std::formatter`), dimension checks throwing `std::invalid_argument`;
- `class LU` (partial pivoting; `solve`, `determinant`) and `class QR` (Householder; `solve_least_squares`);
- `power_iteration(A)` and `symmetric_eigenvalues(A)` (unshifted QR iterations, enough for small well-separated problems);
- `class CsrMatrix` built from (row, col, value) triplets, with `multiply`, and `cg_solve(A, b, tol)` returning the solution and iteration count.

Applications:

1. **polynomial least-squares fit** of noisy data with QR, comparing with the normal equations for a high-degree fit to show the loss of accuracy;
2. a **2-D Poisson equation** −∇²u = f on the unit square with a 5-point stencil in CSR format, solved by CG, checked against an exact solution, with iteration counts for several grid sizes;
3. the **normal modes of a chain** of n masses and springs: eigenvalues of the tridiagonal stiffness matrix, compared with the exact formula 4 sin²(kπ/(2(n+1))).

:::answer Full solution with line-by-line explanation
```cpp
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <format>
#include <numbers>
#include <print>
#include <stdexcept>
#include <tuple>
#include <utility>
#include <vector>

namespace la {

// ---------------------------------------------------------------------------------- Vector
class Vector {
public:
    Vector() = default;
    explicit Vector(std::size_t n, double v = 0.0) : d_(n, v) {}
    Vector(std::initializer_list<double> l) : d_(l) {}
    std::size_t size() const { return d_.size(); }
    double& operator()(std::size_t i) { return d_[i]; }
    double operator()(std::size_t i) const { return d_[i]; }
    double* data() { return d_.data(); }
    const double* data() const { return d_.data(); }
    Vector& operator+=(const Vector& o) { check(o); for (std::size_t i = 0; i < size(); ++i) d_[i] += o.d_[i]; return *this; }
    Vector& operator-=(const Vector& o) { check(o); for (std::size_t i = 0; i < size(); ++i) d_[i] -= o.d_[i]; return *this; }
    Vector& operator*=(double s) { for (double& x : d_) x *= s; return *this; }
    friend Vector operator+(Vector a, const Vector& b) { return a += b; }
    friend Vector operator-(Vector a, const Vector& b) { return a -= b; }
    friend Vector operator*(double s, Vector a) { return a *= s; }
private:
    void check(const Vector& o) const { if (o.size() != size()) throw std::invalid_argument("vector size mismatch"); }
    std::vector<double> d_;
};

double dot(const Vector& a, const Vector& b) {
    if (a.size() != b.size()) throw std::invalid_argument("dot: size mismatch");
    double s = 0;
    for (std::size_t i = 0; i < a.size(); ++i) s += a(i) * b(i);
    return s;
}
double norm(const Vector& a) { return std::sqrt(dot(a, a)); }

// ---------------------------------------------------------------------------------- Matrix
class Matrix {
public:
    Matrix() = default;
    Matrix(std::size_t r, std::size_t c, double v = 0.0) : r_(r), c_(c), d_(r * c, v) {}
    static Matrix identity(std::size_t n) { Matrix m(n, n); for (std::size_t i = 0; i < n; ++i) m(i, i) = 1; return m; }
    std::size_t rows() const { return r_; }
    std::size_t cols() const { return c_; }
    double& operator()(std::size_t i, std::size_t j) { return d_[i * c_ + j]; }
    double operator()(std::size_t i, std::size_t j) const { return d_[i * c_ + j]; }
    Matrix transpose() const {
        Matrix t(c_, r_);
        for (std::size_t i = 0; i < r_; ++i) for (std::size_t j = 0; j < c_; ++j) t(j, i) = (*this)(i, j);
        return t;
    }
private:
    std::size_t r_ = 0, c_ = 0;
    std::vector<double> d_;
};

Vector operator*(const Matrix& A, const Vector& x) {
    if (A.cols() != x.size()) throw std::invalid_argument("matrix-vector size mismatch");
    Vector y(A.rows());
    for (std::size_t i = 0; i < A.rows(); ++i) {
        double s = 0;
        for (std::size_t j = 0; j < A.cols(); ++j) s += A(i, j) * x(j);
        y(i) = s;
    }
    return y;
}

Matrix operator*(const Matrix& A, const Matrix& B) {
    if (A.cols() != B.rows()) throw std::invalid_argument("matrix-matrix size mismatch");
    Matrix C(A.rows(), B.cols());
    for (std::size_t i = 0; i < A.rows(); ++i)
        for (std::size_t k = 0; k < A.cols(); ++k) {
            double a = A(i, k);
            for (std::size_t j = 0; j < B.cols(); ++j) C(i, j) += a * B(k, j);   // i-k-j order (Module 22)
        }
    return C;
}

// ---------------------------------------------------------------------------------- LU
class LU {
public:
    explicit LU(Matrix A) : lu_(std::move(A)), perm_(lu_.rows()) {
        const std::size_t n = lu_.rows();
        if (lu_.cols() != n) throw std::invalid_argument("LU needs a square matrix");
        for (std::size_t i = 0; i < n; ++i) perm_[i] = i;
        for (std::size_t k = 0; k < n; ++k) {
            std::size_t p = k;                                       // partial pivoting
            for (std::size_t i = k + 1; i < n; ++i) if (std::abs(lu_(i, k)) > std::abs(lu_(p, k))) p = i;
            if (lu_(p, k) == 0.0) throw std::domain_error("matrix is singular");
            if (p != k) {
                for (std::size_t j = 0; j < n; ++j) std::swap(lu_(k, j), lu_(p, j));
                std::swap(perm_[k], perm_[p]);
                sign_ = -sign_;
            }
            for (std::size_t i = k + 1; i < n; ++i) {
                double l = lu_(i, k) /= lu_(k, k);                   // store L below the diagonal
                for (std::size_t j = k + 1; j < n; ++j) lu_(i, j) -= l * lu_(k, j);
            }
        }
    }
    Vector solve(const Vector& b) const {
        const std::size_t n = lu_.rows();
        Vector x(n);
        for (std::size_t i = 0; i < n; ++i) {                        // L y = P b
            double s = b(perm_[i]);
            for (std::size_t k = 0; k < i; ++k) s -= lu_(i, k) * x(k);
            x(i) = s;
        }
        for (std::size_t i = n; i-- > 0;) {                          // U x = y
            double s = x(i);
            for (std::size_t k = i + 1; k < n; ++k) s -= lu_(i, k) * x(k);
            x(i) = s / lu_(i, i);
        }
        return x;
    }
    double determinant() const {
        double d = sign_;
        for (std::size_t i = 0; i < lu_.rows(); ++i) d *= lu_(i, i);
        return d;
    }
private:
    Matrix lu_;
    std::vector<std::size_t> perm_;
    double sign_ = 1.0;
};

// ---------------------------------------------------------------------------------- QR (Householder)
class QR {
public:
    explicit QR(Matrix A) : qr_(std::move(A)), beta_(qr_.cols()), rdiag_(qr_.cols()) {
        const std::size_t m = qr_.rows(), n = qr_.cols();
        if (m < n) throw std::invalid_argument("QR least squares needs rows >= cols");
        for (std::size_t k = 0; k < n; ++k) {
            double s = 0;
            for (std::size_t i = k; i < m; ++i) s += qr_(i, k) * qr_(i, k);
            double alpha = std::sqrt(s);
            if (alpha == 0.0) throw std::domain_error("rank-deficient matrix");
            if (qr_(k, k) > 0) alpha = -alpha;                     // choose the sign that avoids cancellation
            double v0 = qr_(k, k) - alpha;                          // Householder vector v = x - alpha e1, stored in place
            qr_(k, k) = v0;
            beta_[k] = 1.0 / (alpha * v0);                         // H = I - beta v v^T with beta = -1 / (alpha v0)
            rdiag_[k] = alpha;
            for (std::size_t j = k + 1; j < n; ++j) {               // apply H to the remaining columns
                double t = 0;
                for (std::size_t i = k; i < m; ++i) t += qr_(i, k) * qr_(i, j);
                t *= beta_[k];
                for (std::size_t i = k; i < m; ++i) qr_(i, j) += t * qr_(i, k);
            }
        }
    }
    Vector solve_least_squares(Vector b) const {
        const std::size_t m = qr_.rows(), n = qr_.cols();
        for (std::size_t k = 0; k < n; ++k) {                       // b <- Q^T b
            double t = 0;
            for (std::size_t i = k; i < m; ++i) t += qr_(i, k) * b(i);
            t *= beta_[k];
            for (std::size_t i = k; i < m; ++i) b(i) += t * qr_(i, k);
        }
        Vector x(n);
        for (std::size_t i = n; i-- > 0;) {                         // R x = (Q^T b)[0..n)
            double s = b(i);
            for (std::size_t k = i + 1; k < n; ++k) s -= qr_(i, k) * x(k);
            x(i) = s / rdiag_[i];
        }
        return x;
    }
private:
    Matrix qr_;
    std::vector<double> beta_, rdiag_;
};

// ---------------------------------------------------------------------------------- eigenvalues
std::pair<double, Vector> power_iteration(const Matrix& A, int max_iter = 10'000, double tol = 1e-12) {
    Vector v(A.rows());
    for (std::size_t i = 0; i < v.size(); ++i) v(i) = 1.0 + 0.1 * static_cast<double>(i);   // not symmetric: overlaps every mode
    v *= 1.0 / norm(v);
    double lambda = 0;
    for (int it = 0; it < max_iter; ++it) {
        Vector w = A * v;
        double new_lambda = dot(v, w);                              // Rayleigh quotient
        v = (1.0 / norm(w)) * w;
        if (std::abs(new_lambda - lambda) < tol * std::abs(new_lambda)) return {new_lambda, v};
        lambda = new_lambda;
    }
    return {lambda, v};
}

std::vector<double> symmetric_eigenvalues(Matrix A, int iterations = 2000) {
    const std::size_t n = A.rows();
    for (int it = 0; it < iterations; ++it) {                       // unshifted QR algorithm via Gram-Schmidt
        Matrix Q(n, n), R(n, n);
        for (std::size_t j = 0; j < n; ++j) {
            Vector v(n);
            for (std::size_t i = 0; i < n; ++i) v(i) = A(i, j);
            for (std::size_t k = 0; k < j; ++k) {
                double r = 0;
                for (std::size_t i = 0; i < n; ++i) r += Q(i, k) * v(i);
                R(k, j) = r;
                for (std::size_t i = 0; i < n; ++i) v(i) -= r * Q(i, k);
            }
            R(j, j) = norm(v);
            for (std::size_t i = 0; i < n; ++i) Q(i, j) = v(i) / R(j, j);
        }
        A = R * Q;                                                  // similar to A: same eigenvalues
    }
    std::vector<double> ev(n);
    for (std::size_t i = 0; i < n; ++i) ev[i] = A(i, i);
    std::ranges::sort(ev);
    return ev;
}

// ---------------------------------------------------------------------------------- sparse
class CsrMatrix {
public:
    CsrMatrix(std::size_t n, std::vector<std::tuple<std::size_t, std::size_t, double>> triplets) : n_(n), row_start_(n + 1, 0) {
        std::ranges::sort(triplets);                                // by row, then column
        for (const auto& [i, j, v] : triplets) {
            if (!values_.empty() && row_of_last_ == i && col_.back() == j) { values_.back() += v; continue; }   // sum duplicates
            values_.push_back(v);
            col_.push_back(j);
            ++row_start_[i + 1];
            row_of_last_ = i;
        }
        for (std::size_t i = 0; i < n; ++i) row_start_[i + 1] += row_start_[i];   // counts -> offsets
    }
    Vector multiply(const Vector& x) const {
        Vector y(n_);
        for (std::size_t i = 0; i < n_; ++i) {
            double s = 0;
            for (std::size_t k = row_start_[i]; k < row_start_[i + 1]; ++k) s += values_[k] * x(col_[k]);
            y(i) = s;
        }
        return y;
    }
    std::size_t size() const { return n_; }
    std::size_t nonzeros() const { return values_.size(); }
private:
    std::size_t n_;
    std::vector<double> values_;
    std::vector<std::size_t> col_, row_start_;
    std::size_t row_of_last_ = static_cast<std::size_t>(-1);
};

std::pair<Vector, int> cg_solve(const CsrMatrix& A, const Vector& b, double tol = 1e-10, int max_iter = 100'000) {
    Vector x(b.size(), 0.0), r = b, p = r;
    double rr = dot(r, r), bnorm = norm(b);
    for (int it = 1; it <= max_iter; ++it) {
        Vector Ap = A.multiply(p);
        double alpha = rr / dot(p, Ap);
        x += alpha * p;
        r -= alpha * Ap;
        double rr_new = dot(r, r);
        if (std::sqrt(rr_new) <= tol * bnorm) return {x, it};
        p = r + (rr_new / rr) * p;
        rr = rr_new;
    }
    throw std::runtime_error("CG did not converge");
}

}  // namespace la

template <>
struct std::formatter<la::Vector> : std::formatter<double> {
    auto format(const la::Vector& v, std::format_context& ctx) const {
        auto out = std::format_to(ctx.out(), "[");
        for (std::size_t i = 0; i < v.size(); ++i) {
            if (i) out = std::format_to(out, ", ");
            out = std::formatter<double>::format(v(i), ctx);
        }
        return std::format_to(out, "]");
    }
};

int main() {
    using namespace la;

    // ---- sanity: LU on a small system -----------------------------------------------------
    Matrix A(3, 3);
    double vals[] = {2, 1, 1, 4, -6, 0, -2, 7, 2};
    for (int k = 0; k < 9; ++k) A(k / 3, k % 3) = vals[k];
    LU lu(A);
    Vector x = lu.solve({5, -2, 9});
    std::println("LU: x = {:.6f}, det = {}", x, lu.determinant());

    // ---- 1. polynomial least squares: QR versus normal equations ----------------------------
    const int m = 60, degree = 12;
    Matrix V(m, degree + 1);
    Vector y(m);
    std::uint64_t seed = 7;
    for (int i = 0; i < m; ++i) {
        double t = static_cast<double>(i) / (m - 1);
        seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
        double noise = 1e-12 * (static_cast<double>(seed >> 11) / 9007199254740992.0 - 0.5);
        y(i) = std::exp(t) + noise;
        for (int p = 0; p <= degree; ++p) V(i, p) = std::pow(t, p);   // a Vandermonde matrix: ill-conditioned
    }
    Vector c_qr = QR(V).solve_least_squares(y);
    Matrix Vt = V.transpose();
    Vector c_ne = LU(Vt * V).solve(Vt * y);                           // normal equations
    double res_qr = norm(V * c_qr - y), res_ne = norm(V * c_ne - y);
    std::println("\ndegree-{} fit of exp(t): residual with QR {:.2e}, with normal equations {:.2e}", degree, res_qr, res_ne);
    std::println("coefficient of t^1 (exact 1): QR {:.10f}, normal equations {:.10f}", c_qr(1), c_ne(1));

    // ---- 2. 2-D Poisson with CSR + CG ----------------------------------------------------------
    std::println("\n-laplace(u) = f with exact solution u = sin(pi x) y (1 - y)");
    for (int N : {16, 32, 64}) {
        const double h = 1.0 / (N + 1);
        auto id = [N](int i, int j) { return static_cast<std::size_t>(i * N + j); };
        std::vector<std::tuple<std::size_t, std::size_t, double>> trip;
        Vector rhs(static_cast<std::size_t>(N) * N);
        for (int i = 0; i < N; ++i)
            for (int j = 0; j < N; ++j) {
                trip.emplace_back(id(i, j), id(i, j), 4.0);
                if (i > 0) trip.emplace_back(id(i, j), id(i - 1, j), -1.0);
                if (i + 1 < N) trip.emplace_back(id(i, j), id(i + 1, j), -1.0);
                if (j > 0) trip.emplace_back(id(i, j), id(i, j - 1), -1.0);
                if (j + 1 < N) trip.emplace_back(id(i, j), id(i, j + 1), -1.0);
                double xx = (i + 1) * h, yy = (j + 1) * h;
                const double pi = std::numbers::pi;
                rhs(id(i, j)) = h * h * std::sin(pi * xx) * (pi * pi * yy * (1 - yy) + 2);   // f = -laplace(u)
            }
        CsrMatrix L(static_cast<std::size_t>(N) * N, std::move(trip));
        auto [u, iters] = cg_solve(L, rhs, 1e-10);
        double err = 0;
        for (int i = 0; i < N; ++i)
            for (int j = 0; j < N; ++j)
                err = std::max(err, std::abs(u(id(i, j)) - std::sin(std::numbers::pi * (i + 1) * h) * ((j + 1) * h) * (1 - (j + 1) * h)));
        std::println("  N = {:3}: {:5} unknowns, {:5} non-zeros, CG iterations {:4}, max error {:.2e}",
                     N, L.size(), L.nonzeros(), iters, err);
    }

    // ---- 3. normal modes of a chain of masses and springs -----------------------------------------
    const int n = 8;
    Matrix K(n, n);
    for (int i = 0; i < n; ++i) { K(i, i) = 2; if (i > 0) K(i, i - 1) = K(i - 1, i) = -1; }
    auto ev = symmetric_eigenvalues(K);
    auto [lmax, mode] = power_iteration(K);
    std::println("\nchain of {} masses: squared frequencies (numerical vs exact 4 sin^2(k pi / 18))", n);
    for (int k = 1; k <= n; ++k) {
        double exact = 4 * std::pow(std::sin(k * std::numbers::pi / (2 * (n + 1))), 2);
        std::println("  k = {}: {:.10f}  {:.10f}", k, ev[k - 1], exact);
    }
    std::println("power iteration: largest {:.10f}, mode {:+.3f}", lmax, mode);
}
```

**Value types.** `Vector` and `Matrix` hold a `std::vector<double>` and nothing else, so copying, moving and destruction are generated correctly (rule of zero). Arithmetic operators are built from compound assignment as in Module 9; dimension mismatches throw `std::invalid_argument` when objects are combined, while element access stays unchecked for speed.

**LU** stores L (below the diagonal, with implicit unit diagonal) and U in one matrix, as LAPACK does, plus the row permutation and its sign for the determinant. The constructor takes the matrix **by value** and moves it into the factor storage, so callers who don't need their matrix any more can `std::move` it in and avoid a copy.

**QR** applies Householder reflections column by column, storing each reflection vector in place below the diagonal and R above it, and never forms Q explicitly: Qᵀb is computed by applying the stored reflections. The sign choice for α avoids cancellation. On the degree-12 polynomial fit, the monomial (Vandermonde) matrix has a condition number around 10⁸; QR reaches a residual at the level of the 10⁻¹² noise, while the normal equations (condition number squared, about 10¹⁶) give a residual roughly 10⁵ times larger and visibly wrong coefficients.

**Sparse CG.** The CSR constructor sorts triplets by (row, column), sums duplicates, counts entries per row and turns counts into row offsets with a prefix sum. The matrix–vector product touches only non-zeros. CG converges for the symmetric positive definite 5-point Laplacian; the iteration count roughly doubles when N doubles (the √κ ∝ 1/h behaviour from challenge question 3), and the error falls by about 4× per doubling (second-order accuracy). The test solution sin(πx)·y(1 − y) is chosen deliberately: a right-hand side like sin(πx)sin(πy) is an exact eigenvector of the discrete Laplacian, and CG would then converge in a single iteration, hiding its real behaviour.

**Eigenvalues.** For the spring chain, the stiffness matrix's eigenvalues are known exactly; the plain QR algorithm (with Gram–Schmidt factorisation, adequate for this small, well-separated example) reproduces all eight to about 10 digits, and power iteration finds the largest with its alternating-sign mode shape (neighbouring masses moving in opposite directions). Its starting vector must overlap that mode: with a constant start vector, which is orthogonal to the antisymmetric top mode of a chain with an even number of masses, power iteration would converge to the second-largest eigenvalue instead, a classic pitfall.

**Extensions.** Template everything on the scalar type (`float`, `long double`, `std::complex<double>`); add a Jacobi or incomplete-Cholesky preconditioner to CG and measure the iteration counts; replace the Gram–Schmidt QR algorithm with tridiagonalisation plus Wilkinson shifts; parallelise the CSR product with `std::execution::par`; bind the library to Python with pybind11 (Module 25) and compare with NumPy/SciPy.
:::
