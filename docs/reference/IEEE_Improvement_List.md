# Underground Cable Monitoring System — IEEE-Based Improvement List

> Based on IEEE Xplore research on underground cable condition assessment, health index, and asset management.
> Date: 2026-06-11

---

## 1. Health Index Calculation (Component-based)

**Current:** Single Route Health Index (%) for the whole route.

**IEEE Recommends:** Score 5 component groups separately with weighting factors, then combine into an overall Health Index:
- Cable insulation condition
- Joint condition
- Termination condition
- Manhole/vault condition
- Ductbank condition

**References:**
- [Health Index Prediction of Underground Cable System using ANN](https://ieeexplore.ieee.org/document/9429013/)
- [Condition Assessment of MV Underground Cable Systems](https://ieeexplore.ieee.org/document/9158268/)

---

## 2. Remaining Life Estimation (RUL)

**Current:** No remaining life prediction.

**IEEE Recommends:** Add Remaining Useful Life (RUL) column per circuit based on:
- PD trend data
- Aging index calculations
- Loading factor history
- Bayesian estimation under uncertainty

**References:**
- [Diagnostics Framework for Lifetime Estimation](https://ieeexplore.ieee.org/document/9171477/)
- [Remaining Life Prediction via PD](https://ieeexplore.ieee.org/document/9011113/)

---

## 3. Additional Diagnostic Test Parameters

**Current:** Only IR (MΩ) and PD (pC) tracked.

**IEEE Recommends adding:**
| Parameter | Description | Pass Threshold |
|-----------|-------------|----------------|
| **Tan Delta (TD)** | Dielectric loss angle | < 0.1% for new cable |
| **Polarization Index (PI)** | IR(10 min) / IR(1 min) | ≥ 1.5 = good |
| **Dielectric Absorption Ratio (DAR)** | IR(60s) / IR(30s) | ≥ 1.25 = good |

**References:**
- IEEE 400 Series — Field Testing of Shielded Power Cable Systems
- [Condition Assessment using PI Test](https://ieeexplore.ieee.org/document/4570270/)

---

## 4. PD Severity Index / Mapping

**Current:** PD value in pC with Normal/Monitor/Abnormal classification.

**IEEE Recommends:**
- PD Severity Index per manhole/section
- PD location mapping along cable route
- PD pattern type classification: internal, surface, corona
- Pulse repetition rate tracking

**References:**
- [Development of Severity Index using PD Mapping](https://ieeexplore.ieee.org/document/6021647/)
- [Analysis of PD in Cable Joints](https://ieeexplore.ieee.org/document/7193000/)

---

## 5. Manhole Multidimensional Risk Ranking

**Current:** Manholes shown on GPS map with status color (Normal/Warning/Critical).

**IEEE Recommends:** Rank each manhole vault by multiple dimensions:
- Flood/water ingress risk
- Fire risk
- Gas accumulation risk
- Structural condition
- Access difficulty

**References:**
- [Multidimensional Risk Assessment of Manhole Events](https://ieeexplore.ieee.org/document/6571256/)

---

## 6. Joint Condition as Separate Tracking Item

**Current:** Joints grouped with cable segment, no dedicated tracking.

**IEEE Recommends:** Separate Joint Health sub-table with:
- Joint ID
- Age (years)
- IR measurement
- Visual inspection result
- Thermal imaging result
- Joint type (straight/termination)

**References:**
- [Asset Management of Underground Cable in Thailand](https://ieeexplore.ieee.org/document/8712331)

---

## 7. ML-based Health Index Prediction

**Current:** Health index calculated from current test data only.

**IEEE Recommends:** Use historical test data (IR, PD, Tan Delta trends over time) to predict future Health Index using:
- Artificial Neural Network (ANN)
- Machine Learning regression models

**References:**
- [Health Index Prediction using ANN](https://ieeexplore.ieee.org/document/9429013/)
- [XLPE HI using Machine Learning](https://ieeexplore.ieee.org/document/9376573/)

---

## 8. Condition-based Maintenance Priority Score

**Current:** Recommended Action Plan is a static text table.

**IEEE Recommends:** Rank each circuit/manhole by a calculated priority score:

```
Priority Score = Health Index × Criticality Factor × Age Factor
```

Drives maintenance scheduling and budget allocation.

**References:**
- [Condition Assessment using Fuzzy Logic and Scoring](https://ieeexplore.ieee.org/document/10473896/)

---

## 9. Online PD Monitoring Integration

**Current:** Data from periodic field tests only (yearly/bi-yearly).

**IEEE Recommends:** Add support for continuous online PD sensor data feed:
- Online PD sensors detect degradation 6–12 months before failure
- Real-time dashboard update
- Alert threshold triggers

**References:**
- [Online PD Monitoring for HV Cable Systems](https://ieeexplore.ieee.org/document/10148167/)

---

## 10. Trend Forecasting in Test Trend Charts

**Current:** Historical data points only on trend charts.

**IEEE Recommends:** Add a forecast line for next 1–2 test cycles based on:
- Linear regression on IR trend
- Polynomial regression on PD trend
- Show confidence interval band

**References:**
- [Remaining Life via PD and Cable Failure History](https://ieeexplore.ieee.org/document/8988904/)

---

## Priority Order for Implementation

| Priority | Item | Effort | Impact |
|----------|------|--------|--------|
| 1 | Additional Test Parameters (PI, DAR, Tan Delta) | Low | High |
| 2 | Component-based Health Index Calculation | Medium | High |
| 3 | Remaining Life Estimation (RUL) | Medium | High |
| 4 | PD Severity Index / Mapping | Medium | Medium |
| 5 | Condition-based Maintenance Priority Score | Low | High |
| 6 | Manhole Multidimensional Risk Ranking | Medium | Medium |
| 7 | Joint Condition Tracking | Medium | Medium |
| 8 | Trend Forecasting in Charts | Low | Medium |
| 9 | ML-based Health Index Prediction | High | Medium |
| 10 | Online PD Monitoring Integration | High | High |

---

*Sources: IEEE Xplore — underground cable condition assessment, health index, remaining life estimation, partial discharge, asset management (2019–2024)*
