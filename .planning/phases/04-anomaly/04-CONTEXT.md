# Phase 4: Anomaly Detection & Validation - Context

**Gathered:** 2026-12-01
**Status:** Ready for planning

<domain>
## Phase Boundary

Detect and validate anomalies in TESS/Kepler light curves, solar wind/geomagnetic data, and Gaia stellar parameters; cross-dataset correlation engine; 3-pronged validation framework (synthetic injection, historical reproduction, cross-validation). This phase builds on Phase 2 ingestion (TESS/Kepler via MAST, NOAA SWPC + ACE, Gaia Archive) and Phase 3 literature intelligence (citations, entities, contradictions).
</domain>

<decisions>
## Implementation Decisions

### Light Curve Anomaly Detection (TESS/Kepler)
- **D-01:** Use `lightkurve` for TESS/Kepler light curve access via MAST; fallback to local FITS if available
- **D-02:** Preprocessing: remove NaNs, normalize flux, detrend with `lightkurve.Flatten()`, phase-fold on known periods
- **D-03:** Anomaly methods: IsolationForest (multivariate), LOF (local density), DBSCAN (clustering), custom transit outlier detector (residuals > 5σ)
- **D-04:** Periodicity detection: Lomb-Scargle + BLS for transit search; flag unexpected periodicities
- **D-05:** Stellar variability classification: quasi-periodic, eclipsing, flare, rotational; flag unclassified variables
- **D-06:** Instrumental artifact templates: TESS systematics (scattered light, momentum dumps), Kepler thruster firings, cosmic rays; template matching via cross-correlation

### Solar Wind / Geomagnetic Anomaly Detection
- **D-07:** Data sources: NOAA SWPC (real-time solar wind), ACE (L1 solar wind), OMNIWeb (hourly averages)
- **D-08:** Preprocessing: resample to common 1-min grid, forward-fill gaps < 5 min, flag larger gaps
- **D-09:** Change-point detection: `ruptures` library (PELT, Binseg); seasonal decomposition (STL) for trend/cycle separation
- **D-10:** Correlation analysis: cross-correlation with Kp/Ap/Dst indices; lag search ±2 hours; significance via permutation test (n=1000)
- **D-11:** Geomagnetic storm precursors: sudden impulse (SI), sudden commencement (SC), substorm onsets; flag via dB/dt thresholds
- **D-12:** Solar flare ↔ TESS false positive correlation: cross-match GOES X-ray flares with TESS momentum dumps/scattered light events

### Gaia Stellar Parameter Outlier Detection
- **D-13:** Query: Gaia DR3 via TAP/ADQL; filter: `parallax_over_error > 10`, `phot_g_mean_mag < 20`, `ruwe < 1.4`
- **D-14:** Features: 5D astrometry (ra, dec, parallax, pmra, pmdec) + 3 photometry (G, BP, RP) = 8D; add ruwe, ipd_gof_harmonic_amplitude
- **D-15:** Methods: IsolationForest (contamination=0.01), EllipticEnvelope (support_fraction=0.8), LocalOutlierFactor (n_neighbors=20)
- **D-16:** Specific detectors: astrometric binaries (ruwe > 1.4 + high ipd_gof), contaminated sources (high ipd_gof_harmonic_amplitude), duplicated sources (parallax + proper motion consistency)
- **D-17:** Validation: cross-match with known binary catalogs (SB9, Gaia DR3 NSS), Hipparcos-Gaia comparison

### Cross-Dataset Correlation Engine
- **D-18:** Temporal alignment: resample to common grid (1-min for solar/space, 1-hour for Gaia); common time range intersection
- **D-19:** Spatial alignment: Astropy `SkyCoord.match_coordinates_sky` with adaptive radius `max(2", 5 * sqrt(pm_ra^2 + pm_dec^2) * epoch_diff)`
- **D-20:** Unit harmonization: Astropy `Quantity` with `equivalencies`; convert all to SI + preserve original
- **D-21:** Uncertainty propagation: Monte Carlo (n=1000) for correlated uncertainties; analytical for independent
- **D-22:** Statistical significance: permutation test (n=1000) for correlations; Bonferroni correction for multiple testing
- **D-23:** Specific correlations: solar flare → TESS artifacts; CME arrival → geomagnetic indices; Gaia astrometric anomalies ↔ known binaries

### Validation Framework (3 Approaches)
- **D-24:** Synthetic injection: inject known transits (period=3d, depth=100ppm) + outliers (5σ spikes, 1% contamination) into real TESS light curves; measure recall/precision/F1
- **D-25:** Historical reproduction: Boyajian's star (KIC 8462852), Tabby's star dips, GW170817 kilonova (AT2017gfo), SN 1987A neutrino burst; verify detections match literature
- **D-26:** Cross-validation: NASA Exoplanet Archive disposition flags (PC, CP, FP) vs. our transit detections; Gaia DR3 NSS (Non-Single Stars) vs. our binary flags; SIMBAD classifications vs. our variability types

### Filtering & Uncertainty
- **D-27:** Uncertainty propagation: all numerical results carry `value_si`, `unit_si`, `uncertainty_si`; combined uncertainty = sqrt(σ₁² + σ₂²)
- **D-28:** Deviation threshold: |deviation| > 3 × combined_uncertainty for anomaly candidacy
- **D-29:** Effect size thresholds: Cliff's delta > 0.33 (medium), Cohen's d > 0.5 (medium) for practical significance
- **D-30:** Robust estimators: median/MAD instead of mean/std; Huber loss for regression; Theil-Sen for trends
- **D-31:** Multi-stage filter: 
  1. Statistical (IsolationForest/LOF/DBSCAN) → 
  2. Domain rules (artifact templates, physical plausibility) → 
  3. ML ensemble (IsolationForest + EllipticEnvelope + LOF voting) → 
  4. Human review queue (flagged for review)

### Validation & Evidence
- **D-32:** Every anomaly record: deviation_score, significance (p-value), combined_uncertainty, evidence trail (source dataset, record IDs, method params)
- **D-33:** Provenance: track anomaly from raw data → preprocessing → detection → filtering → validation
- **D-34:** Confidence classification: 6 levels (Established/Strongly Supported/Preliminary/Exploratory/Speculative/Rejected)
- **D-35:** Reproducibility: deterministic algorithms with fixed seeds; hash of input data + params = output hash

### Agent Discretion
- **D-36:** Lightkurve detrending window/period — agent decides
- **D-37:** IsolationForest contamination parameter (default 0.01) — agent decides
- **D-38:** Change-point detection penalty (BIC vs AIC) — agent decides
- **D-39:** Correlation significance threshold (default p < 0.01 with Bonferroni) — agent decides
- **D-40:** Human review queue capacity (default 100/day) — agent decides

</decisions>

<canonical_refs>
## Canonical References

### Project Context
- `.planning/PROJECT.md` — Full project context, requirements, constraints, key decisions
- `.planning/REQUIREMENTS.md` — 48 v1 requirements (ANOM-01 through ANOM-07)
- `.planning/ROADMAP.md` — Phase 4 plans (6 plans)
- `.planning/STATE.md` — Current phase status, session history, metrics

### Phase 1-3 Decisions (Carried Forward)
- `.planning/phases/01-foundation/01-CONTEXT.md` — DB schemas, config, scheduler, OpenRouter, Docker, logging
- `.planning/phases/02-ingestion/02-CONTEXT.md` — Adapter framework, 7 adapters, normalization, provenance
- `.planning/phases/03-literature/03-CONTEXT.md` — Literature models, extraction, citations, entity resolution

### Research
- `.planning/research/STACK.md` — Libraries: lightkurve, ruptures, astropy, scikit-learn, statsmodels, scipy, lightkurve
- `.planning/research/ARCHITECTURE.md` — Anomaly Detection component boundaries
- `.planning/research/PITFALLS.md` — Critical pitfalls: false positives, uncertainty, coordinate matching
- `.planning/research/FEATURES.md` — Table stakes vs differentiators for anomaly detection

### External Specifications
- lightkurve docs: https://docs.lightkurve.org/
- ruptures docs: https://centre-borelli.github.io/ruptures-docs/
- Astropy coordinates/units/time: https://docs.astropy.org/
- NASA Exoplanet Archive API: https://exoplanetarchive.ipac.caltech.edu/docs/api.html
- Gaia Archive ADQL: https://gea.esac.esa.int/tap-server/
- NOAA SWPC API: https://www.swpc.noaa.gov/products/data
- ACE data: https://www.swpc.noaa.gov/products/ace-real-time-solar-wind
- NASA Exoplanet Archive dispositions: https://exoplanetarchive.ipac.caltech.edu/docs/catalogs.html
- SIMBAD: http://simbad.u-strasbg.fr/simbad/
- Gaia DR3 NSS: https://www.cosmos.esa.int/web/gaia/dr3-non-single-stars
</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets (from Phase 1-3)
- **Adapters**: `GaiaArchiveAdapter`, `MastAdapter` (for TESS/Kepler), `NoaaSwpcAdapter` — already ingest Gaia, TESS/Kepler, solar wind data
- **Normalization**: `CoordinateNormalizer` (ICRS/J2000), `UnitNormalizer` (SI + original) — reuse for coordinate/unit alignment
- **Deduplication**: `DeduplicationManager` (xxh3 content hash) — extend for anomaly deduplication
- **Entity Resolution**: `EntityResolver` (SkyCoord 1"/10", name fuzzy 85%) — reuse for cross-dataset matching
- **Validators**: `ScientificValidator` (coordinates, proper motion, parallax, RV, mag, Teff, logg, [Fe/H]) — extend for anomaly validation
- **Provenance**: `ProvenanceTracker` (5 types) — extend for anomaly provenance
- **Pipeline**: `IngestionPipeline` pattern — adapt for `AnomalyPipeline`
- **CLI**: Click + Rich pattern — extend with `anomaly` command group
- **Provenance/Validation**: `ProvenanceTracker`, `ScientificValidator` — extend for anomaly provenance/validation

### Established Patterns
- **Adapter Pattern**: `@register_adapter` decorator for automatic discovery
- **Pipeline Orchestration**: `IngestionPipeline` → adapt for `AnomalyPipeline`
- **Structured LLM Output**: Instructor + Pydantic for validated structured output
- **Provenance Tracking**: 5 types per field (identified/discovered/verified/user_provided/inferred)
- **Checkpointing**: Per-source per-batch with resume capability
- **Graceful Degradation**: Source-level independence; failed source skipped, others continue

### Integration Points
- **Ingestion Adapters**: `MastAdapter` → TESS/Kepler light curves; `GaiaArchiveAdapter` → stellar params; `NoaaSwpcAdapter` → solar wind/geomagnetic
- **Entity Resolution**: Link anomalies to Phase 2 observations + Phase 3 papers/objects
- **Literature Integration**: `ContradictionDetector` anomalies → Phase 3 contradictions; `GapDetector` anomalies → Phase 4 gaps
- **Entity Resolution**: Anomaly objects → Phase 3 `Object` table; observations → Phase 2 `Observation` table

</code_context>

<specifics>
## Specific Ideas

- **CLI Commands**: `cosmos anomaly detect --source tess --validate`, `cosmos anomaly validate --all`, `cosmos anomaly correlate --solar-flare --tess`
- **Validation CLI**: `cosmos anomaly validate --synthetic --historical --crossval`
- **Artifact Templates**: Store known TESS systematics as FITS templates; match via cross-correlation
- **Boyajian's Star Test**: KIC 8462852 light curve as regression test case
- **Solar Flare → TESS Correlation**: GOES X-ray flux vs. TESS momentum dump timestamps
- **Gaia Binary Validation**: Cross-match with SB9 catalog + Gaia DR3 NSS
- **Validation Dashboard**: Real-time recall/precision/F1 for synthetic injection tests
- **Human Review Queue**: Web UI for flagged anomalies (Phase 7+)

</specifics>

<deferred>
## Deferred Ideas

### Out of Scope (from REQUIREMENTS.md)
- **ANOM-08**: Bayesian anomaly scoring (PyMC) — Phase 4+
- **ANOM-09**: Multi-wavelength correlation (X-ray/optical/radio) — Phase 4+
- **ANOM-10**: Deep learning anomaly detection (autoencoders) — Phase 4+
- **ANOM-11**: Real-time alerting — Phase 5+

### Future Phase Dependencies
- Anomaly evidence → Phase 5 hypothesis generation (literature context for hypotheses)
- Anomaly gaps → Phase 5 gap prioritization
- Entity resolution → Phase 5 hypothesis context (linked observations)
- Cross-dataset correlations → Phase 6 report "Cross-Disciplinary Findings"
- Human review queue → Phase 7 dashboard "Anomaly Observatory"

</deferred>

---

*Phase: 04-anomaly*
*Context gathered: 2026-12-01*