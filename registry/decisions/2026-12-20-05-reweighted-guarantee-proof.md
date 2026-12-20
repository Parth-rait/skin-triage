# 2026-12-20-05 The reweighted repair's guarantee holds with several cancer types (R5 arbitration)

Decided by: Opus orchestrator. R5 (stats-reviewer) said the guarantee at the scanned λ̂ is unproven when there are 2 or more types. **This must be confirmed by the human statistics reviewer (D8) before Task 15.**

## Claim
Suppose the target cancer mix `m` is the TRUE one. Suppose also that each type's miss-rate curve is the same in source and target (no appearance change).

Then `fit_reweighted` gives P( Σ_s m_s F_s(λ̂) > β ) ≤ δ, where F_s(λ) = P(score < λ | type s).

## Proof (a fixed-sequence test, as in Bates et al. 2021, "Learn then Test")
1. The grid λ_1 < … < λ_G is fixed before any data is seen (`GRID`, a module constant).
2. R(λ) = Σ m_s F_s(λ) does not decrease as λ rises.
3. Let λ\* be the first grid point with R(λ\*) > β. λ\* is **not random**.
4. The procedure stops at its first failure. So λ̂ ≥ λ\* only if the event A(λ\*) = { Σ m_s U_s(λ\*) ≤ β } occurs, where U_s(λ) = CP_upper(k_s(λ), n_s, δ/K) and k_s(λ) ~ Binomial(n_s, F_s(λ)).
5. If U_s(λ\*) ≥ F_s(λ\*) for every s, then Σ m_s U_s(λ\*) ≥ R(λ\*) > β. So A(λ\*) cannot occur.
6. Therefore A(λ\*) ⊆ ∪_s { U_s(λ\*) < F_s(λ\*) }. At a fixed λ\*, each of these events has probability ≤ δ/K, by Clopper–Pearson validity.
7. So P(λ̂ ≥ λ\*) ≤ δ. Because R is monotone, R(λ̂) > β ⇔ λ̂ ≥ λ\*. □

The proof does NOT need the bounds to hold uniformly over λ. It needs (a) the fixed grid, (b) the scan from low to high, and (c) the stop at the first failure. The code does all three, and the "stop at first failure" test protects (c).

## Consequences
- The guarantee is claimed only with the **true** mix (rule `reweighted`). With an estimated mix (rule `plug_in`) there is no guarantee, as plan 3.5 already says.
- It needs no appearance shift between source and target. That is exactly the part of H2 the repair targets; the appearance term is measured separately.
- R5's other finding stands: T5.5 is too weak to detect a broken repair. It is strengthened with a near-binding scenario and a negative control.
