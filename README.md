# Refinery Flange Management & Pre-Commissioning Predictive Analytics

An end-to-end Python ETL pipeline and 3-page Power BI executive dashboard built to monitor hydraulic torquing/tensioning execution, forecast unit completion dates, and quantify mechanical bolt complexity across a mega-refinery pre-commissioning scope.

## Problem Statement
In large-scale refinery pre-commissioning, tracking raw flange counts hides critical-path bottlenecks: a 44-inch 300# column manway requires vastly more crew hours and bolt load than a standard 4-inch 150# piping joint. Furthermore, static daily progress reports fail to highlight which units are silently decelerating before hydrotest deadlines slip.

## Solution Architecture
1. **Python ETL & Forecasting Pipeline (`pandas`, `numpy`):**
   - Parsed and cleaned 32 days of multi-unit daily progress logs (1,152 completed flanges across 401 crew-days; 704 remaining backlog) alongside static equipment and allied piping bolt schedules (747 joints / 16,250 bolts).
   - Engineered a **Normalized Joint Equivalent (NJE)** complexity index weighted by flange diameter and ASME pressure rating (`150#`, `300#`, `600#`).
   - Built a trailing 14-day crew velocity forecasting model to project `Est_Days_To_Finish` and flag `Critical Delay` units.
2. **Power BI Executive Dashboard (3 Pages):**
   - **Page 1 – Executive Overview:** Cumulative S-curve progression and unit-level completion vs. remaining backlog.
   - **Page 2 – Bottleneck & Crew Forecast:** Risk-ranked schedule matrix and overall vs. trailing 14-day crew productivity comparison.
   - **Page 3 – Bolt Scope & Complexity:** Raw joint count vs. NJE workload comparison and bolt distribution across ASME pressure classes.

## Key Analytical Findings
- **Productivity Divergence:** While `UNIT-02` accelerated to `4.00` flanges/crew-day over the trailing 14 days, `UNIT-04` decelerated from `2.04` to `0.67` flanges/crew-day—projecting an ~81-day completion tail without crew reallocation from near-complete units (`UNIT-01` at 97%).
- **Hidden Mechanical Complexity:** Fractionation Columns accounted for fewer joints than Allied Piping (`265` vs. `297`), yet represented nearly **1.7x the Normalized Joint Equivalent (NJE)** workload due to large-bore (24"–82") high-bolt-count manways.
## Executive Dashboard Preview
### 1. Executive Pre-Commissioning Overview
![Executive Overview](1.png)

### 2. Bottleneck & Crew Velocity Forecast
![Bottleneck and Crew Forecast](2.png)

### 3. Bolt Scope & Mechanical Complexity
![Bolt Scope and Complexity](3.png)
