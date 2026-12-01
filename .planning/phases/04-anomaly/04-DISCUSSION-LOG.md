# Phase 4: Anomaly Detection & Validation - Discussion Log

**Gathered:** 2026-12-01
**Mode:** default (interactive)

---

## Area 1: Light Curve Anomaly Detection (TESS/Kepler)

**Decisions Captured:**
- D-01: Use `lightkurve` for TESS/Kepler via MAST; fallback to local FITS
- D-02: Preprocessing with `lightkurve.Flatten()`, phase-fold on known periods
- D-03: Methods: IsolationForest, LOF, DBSCAN, custom transit outlier detector (5σ residuals)
- D-04: Periodicity: Lomb-Scargle + BLS; flag unexpected periodicities
- D-05: Stellar variability classification; flag unclassified
- D-06: Instrumental artifact templates (TESS systematics, Kepler thruster, cosmic rays)

---

## Area 2: Solar Wind / Geomagnetic Anomaly Detection

**Decisions Captured:**
- D-07: NOAA SWPC + ACE + OMNIWeb; 1-min resample
- D-08: Resample to 1-min grid, forward-fill <5 min gaps
- D-09: Change-point: `ruptures` (PELT/Binseg); STL seasonal decomposition
- D-10: Cross-correlation with Kp/Ap/Dst; lag ±2 hours; permutation test n=1000
- D-11: Storm precursors: SI, SC, substorms via dB/dt thresholds
- D-12: Solar flare ↔ TESS false positive correlation via GOES X-ray

---

## Area 3: Gaia Stellar Parameter Outlier Detection

**Decisions Captured:**
- D-13: Gaia DR3 TAP/ADQL; filter parallax_over_error>10, G<20, ruwe<1.4
- D-14: 8D features (5D astrometry + 3 photometry) + ruwe + ipd_gof
- D-15: IsolationForest (contamination=0.01), EllipticEnvelope (0.8), LOF (n=20)
- D-16: Astrometric binaries (ruwe>1.4), contaminated (ipd_gof), duplicates
- D-17: Validation vs SB9, Gaia NSS, Hipparcos-Gaia

---

## Area 4: Cross-Dataset Correlation Engine

**Decisions Captured:**
- D-18: Temporal alignment: resample to common grid, common time range
- D-19: Spatial alignment: SkyCoord with adaptive radius
- D-20: Unit harmonization: Astropy Quantity with equivalencies
- D-21: Uncertainty propagation: Monte Carlo n=1000 + analytical
- D-22: Significance: permutation test n=1000, Bonferroni correction
- D-23: Specific correlations: solar flare→TESS, CME→geomagnetic, Gaia↔binaries

---

## Area 5: Validation Framework (3 Approaches)

**Decisions Captured:**
- D-24: Synthetic injection: known transits + 5σ outliers into TESS light curves
- D-25: Historical reproduction: Boyajian's star, GW170817, SN 1987A
- D-26: Cross-validation: Exoplanet Archive dispositions vs detections; Gaia NSS vs binary flags

---

## Area 5: Filtering & Uncertainty

**Decisions Captured:**
- D-27: Uncertainty propagation: all results carry value_si, unit_si, uncertainty_si
- D-28: Deviation threshold: |deviation| > 3 × combined_uncertainty
- D-29: Effect size: Cliff's delta > 0.33, Cohen's d > 0.5
- D-30: Robust estimators: median/MAD, Huber loss, Theil-Sen
- D-31: Multi-stage filter: statistical → domain rules → ML ensemble → human review

---

## Area 7: Validation & Evidence

**Decisions Captured:**
- D-32: Every anomaly: deviation_score, significance, combined_uncertainty, evidence trail
- D-33: Provenance: raw → preprocessing → detection → filtering → validation
- D-34: Confidence: 6 levels (Established → Rejected)
- D-35: Reproducibility: deterministic + fixed seeds + hash verification

---

## Agent Discretion Items

**Decisions Captured:**
- D-36: Lightkurve detrending window/period
- D-37: IsolationForest contamination (default 0.01)
- D-38: Change-point penalty (BIC vs AIC)
- D-39: Correlation significance threshold (p<0.01 + Bonferroni)
- D-40: Human review queue capacity (default 100/day)

---

## Deferred Ideas

None — all discussion stayed within Phase 4 scope.

---

## Summary

**Total Decisions Captured:** 40 (D-01 through D-40)
**Ready for planning:** ✓