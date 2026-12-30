# CookBot Startup Strategy

## Product Thesis

CookBot turns a recipe into a versioned sequence of observable physical actions. The product is not a general autonomous chef in its first form. It is a local, safety-gated robotic workcell for repetitive kitchen operations.

The initial value is created by reducing active operator time while preserving repeatability, traceability, and a clear manual takeover path.

## Beachhead

The first target is a meal-prep or central kitchen with a standardized cold-prep operation that repeats at least several dozen times per shift.

Good first operations:

- pick and place between fixed containers;
- portioning with a verified dispenser;
- gripper-based transfer of known items;
- camera inspection of presence or placement;
- returning tools or containers to fixed zones.

Excluded from the first pilot:

- knives and free-form cutting;
- open flame, heating, or hot liquids;
- arbitrary household kitchens;
- unattended operation;
- ingredients or tools not included in the calibrated workspace.

## Ideal Pilot Partner

Buyer: owner, operations lead, or production manager.

Daily user: line operator or kitchen technologist.

Required environment:

- one measurable cold-prep workflow;
- stable containers and ingredient presentation;
- an operator available for supervised trials;
- permission to measure cycle time, interventions, failures, and reset time;
- no requirement to connect heating equipment during the first pilot.

## Pilot Offer

The pilot package is a commercial hypothesis, not a finalized price list. It should contain:

1. Process mapping and baseline timing.
2. Workcell layout and risk review.
3. Calibration of one station and up to three cold-prep scenarios.
4. Operator training and manual takeover procedure.
5. A supervised run of at least 100 control cycles.
6. A report with cycle time, successful completion rate, active operator time, interventions, safety events, and technical blockers.

Go criteria for the next stage:

- at least 95% successful cycles in the agreed controlled scenario;
- at least 30% reduction in active operator time;
- every failure and intervention has a machine-readable reason;
- zero ability to bypass the safety gate through the product UI or recipe layer.

These are pilot targets. They are not current performance claims.

## Economic Model

The first calculation uses labor time only:

```text
monthly_hours_released = cycles_per_day * minutes_saved_per_cycle * work_days / 60
monthly_labor_value = monthly_hours_released * loaded_operator_hourly_rate
```

Before quoting ROI, subtract:

- station lease or depreciation;
- installation and calibration;
- maintenance and replacement tooling;
- cleaning and reset time;
- electricity and compressed air, if used;
- expected downtime and operator interventions;
- software and support cost.

Price discovery begins only after the bill of materials and real pilot cycle are known.

## Business Model Hypotheses

Near term:

- paid process discovery and pilot;
- installation and calibration fee;
- station sale or lease.

Recurring layer:

- software, diagnostics, and validated workflow updates;
- preventive maintenance and support;
- additional calibrated tools, work zones, and recipe workflows.

The preferred sale versus lease model remains an open validation question.

## Defensibility

The robotic arm itself is not the moat. Defensibility should accumulate in four assets:

- a versioned library of reusable physical action primitives;
- calibration and workspace profiles for real tools and layouts;
- safety evidence, failure taxonomy, and intervention history;
- validated recipe workflows with known operating envelopes.

Each pilot must improve at least one reusable asset. A one-off integration that produces no reusable primitive or calibration knowledge should be rejected or priced as custom engineering.

## Validation Sequence

### Phase 1: Bench evidence

- finish verified pin map, limits, ESTOP, current, and microstep evidence;
- reproduce bounded motion and homing without manual assistance;
- record cycle and fault telemetry locally;
- demonstrate controlled recovery from ESTOP and limit activation.

### Phase 2: Controlled workcell

- fix containers, tools, camera, and workspace geometry;
- run three cold-prep workflows;
- establish baseline and robotic cycle timing;
- complete 100 control cycles and publish the result internally.

### Phase 3: Kitchen pilot

- run under an operator in a real production window;
- measure intervention and reset time, not only robot motion time;
- compare labor value with the complete station cost;
- decide whether to improve, narrow, scale, or stop the scenario.

## Kill Criteria

Stop or redesign a scenario when any of the following persists after a bounded engineering iteration:

- the process cannot be constrained into a repeatable workspace;
- intervention time removes the expected labor benefit;
- required cleaning makes the cycle uneconomic;
- safety depends on operator attention rather than enforceable interlocks;
- the solution requires custom mechanics with no reuse path;
- the station cannot reach the agreed success rate without lowering throughput below the manual baseline.

## Customer Interview Questions

1. Which operation repeats most often and consumes active attention rather than passive wait time?
2. How many times per shift does it occur?
3. What changes between cycles: ingredient, container, portion, tool, or location?
4. What is the current cycle time and active operator time?
5. What errors cause rework or waste?
6. How is the station cleaned and how long does reset take?
7. What would make an operator refuse to use the system?
8. Which safety and food-handling rules must be documented?
9. Who owns the budget and who signs off on a pilot?
10. What measurable result would justify a second station?

## Evidence Policy

CookBot should not publish TAM, payback, throughput, safety, or autonomy claims without traceable evidence. Until a real pilot is complete, all economic values are labeled scenarios, all success thresholds are labeled targets, and all motion capabilities remain bounded by the hardware gate.
