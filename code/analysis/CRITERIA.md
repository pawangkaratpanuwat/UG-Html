# Condition-Scoring Criteria Reference

All scores are 0-100. Values between band edges are interpolated linearly.

## Tan delta (VLF 0.1 Hz, mean @ U0, PERCENT %) — IEEE 400.2-2013 Table 2 (PE/XLPE)
| Value (%) | Score |
|-----------|-------|
| <= 0.4    | 100 (No Action) |
| 5         | 60 (Further Study) |
| >= 10     | 20 (Action) |

## Partial discharge (pC) — IEEE 400.3-2006 / IEC 60270 / CIGRE TB 815
| Value | MV 22 kV (IEC 60502-2) | HV 115 kV (IEC 60840) |
|-------|------------------------|------------------------|
| <= 5  | 100 | 100 |
| mid   | 100 pC -> 60 | 50 pC -> 60 |
| high  | 200 pC -> 20 | 100 pC -> 20 |

Pattern multiplier (applied to PD score): none x1.0, corona x0.9, surface x0.7, internal x0.4.

## Insulation resistance (DC, MOhm) — IEEE 400-2012 / IEEE 43
| Value | Score |
|-------|-------|
| <= 1000   | 20 |
| 5500      | 60 |
| >= 10000  | 100 |

## IR thermography delta-T (deg C) — NETA MTS-2019 Table 100.18
| Value | Score |
|-------|-------|
| < 1   | 100 |
| 3     | 80 |
| 15    | 50 |
| >= 30 | 20 |

## Sheath / bonding current (% of load current) — IEEE 575-2014 / CIGRE TB 283
| Value | Score |
|-------|-------|
| <= 10 | 100 |
| 20    | 60 |
| >= 40 | 20 |

## Qualitative fallback (visual / legacy records)
Normal = 100, Monitor = 60, Abnormal = 20.
