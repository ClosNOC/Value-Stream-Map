# Metric Dictionary

How every number on the screens is worked out. The code refers to the section numbers used here.

Each metric and rule says where it comes from:

| Tag | Meaning |
|---|---|
| S | Stated in Martin and Osterling, *Value Stream Mapping* (2013), introduction or chapters 1 and 2 |
| F | Read from a figure in those chapters |
| P | Provisional: a sensible reading that those chapters do not settle |
| X | This project's own rule. The authors of the book have nothing to do with it |

A citation such as `[CH2 p.7]` or `[FIG 2.2]` points to a chapter and a page counted from the start of that chapter. This project is not connected with the authors or the publisher. "The supplied text" below means the introduction and chapters 1 and 2.

## 1. Read this first

The supplied excerpts name the metrics and show them on two example maps, but the chapter that defines them (Chapter 3) is not supplied. So:

- **Formulas** for the four summary metrics are *inferred from Figures 1.2 and 1.4* and reproduce both figures exactly (§5). They are tagged F.
- **Definitions** of LT, PT and %C&A at process-block level are tagged P. The wording below is a working definition to be checked against Chapter 3 before the metric engine is treated as final.
- **Aggregation over parallel paths, rework loops and variants** is not evidenced anywhere in the supplied material. It is left undefined; see §6.

The source metrics should not be implemented under the source's name beyond the serial case until the P items are verified. Non-serial models use the project's own labelled rules in §9.

## 2. Process-block metrics

### LT — lead time

| | |
|---|---|
| Tag | F for existence and unit; P for definition |
| Evidence | Shown on every process block and on the upper timeline level [FIG 1.2, FIG 1.4]. The timeline is described as a "ticking clock" measuring throughput [CH1 p.13]. |
| Working definition (P) | Elapsed time from the moment work becomes available to a process block until it is completed and available to the next one. Includes waiting. |
| Unit | Days in the figures. Stored as a duration with an explicit unit. |
| Prerequisites | A defined start and end event for the block; the working-time calendar used to express it (§4). |
| Valid range | LT > 0. LT ≥ PT once both are in the same unit. |

### PT — process time

| | |
|---|---|
| Tag | F for existence and unit; P for definition |
| Evidence | Shown on every process block and on the lower timeline level [FIG 1.2, FIG 1.4]. Described as "the time it takes for people to actually perform work tasks" [CH1 p.13]. |
| Working definition (P) | Time people spend actually performing the work of the block for one item, excluding waiting and interruptions. |
| Unit | Minutes in the figures. |
| Valid range | PT ≥ 0. PT ≤ LT in the same unit. |
| Do not confuse with | Value-adding time. PT is the time work is being done, whether or not the customer values that work. See §7. |

### %C&A — percent complete and accurate

| | |
|---|---|
| Tag | S for existence and purpose; P for the measurement rule |
| Evidence | Introduced by Keyte and Locher; called the most powerful metric for office, service and knowledge work [INTRO p.1]. "The quality metric", giving insight into errors that add cost, delay delivery and cause harm [CH1 p.13]. Shown on every process block [FIG 1.2, FIG 1.4]. |
| Working definition (P) | The percentage of the time that the work a block passes on is usable as received by those who use it, without their having to correct it, add missing information, or seek clarification. Assessed by the receiving party, not by the producer. |
| Unit | Percent, 0–100, stored as entered. Calculations use the ratio 0–1. |
| Open point | Whether the value is given by the immediate downstream block only or by all downstream users of the output. Chapter 3. |

### Queue (work-in-process)

| | |
|---|---|
| Tag | F |
| Evidence | In-box icons with item counts between blocks [FIG 1.2, FIG 1.4]; "work-in-process (queued work) at each process" [CH2 p.15]. |
| Definition | Count of items waiting ahead of a process block at the time of observation. |
| Unit | Items, in the queue's own unit of work, which may differ from the demand rate's. |
| Wait time (X) | An observed waiting time may be recorded with or without a count. It is displayed and, until U5 is settled, is not added to any total. |
| Aggregation | None shown in the source. Summing queues is an extension (X) and needs a common unit of work. |

### Block resource count

| | |
|---|---|
| Tag | P |
| Evidence | A small symbol with a number in each block [FIG 1.2]. No supplied text explains it. |
| Working definition (P) | Number of people who perform the process. |
| Use | Display only until confirmed. Not an input to any source-derived formula. |

## 3. Value-stream metrics

### Total LT

| | |
|---|---|
| Tag | F |
| Formula (serial stream) | Sum of LT over all process blocks. |
| Unit | Same unit as block LT (days in the figures). |
| Prerequisites | Every block in scope has an LT. If any is missing, the result is "incomplete", not a partial sum. |

### Total PT

| | |
|---|---|
| Tag | F |
| Formula (serial stream) | Sum of PT over all process blocks. |
| Unit | Same unit as block PT (minutes in the figures). |
| Prerequisites | Every block in scope has a PT. |

### Activity ratio (AR)

| | |
|---|---|
| Tag | F |
| Formula | Total PT ÷ Total LT × 100, with both expressed in the same unit through the working-time calendar. |
| Unit | Percent. |
| Prerequisites | Total PT, Total LT, and an agreed calendar (§4). The calendar must be recorded with the result; the ratio is meaningless without it. |
| Not the same as | Value-added ratio. See §7. |

### Rolled %C&A

| | |
|---|---|
| Tag | F |
| Formula (serial stream) | Product of the block %C&A values, expressed as ratios, × 100. |
| Unit | Percent. |
| Prerequisites | Every block in scope has a %C&A. A missing value makes the result "incomplete"; it is never treated as 100%. |
| Interpretation | Never higher than the lowest block value. It falls as blocks are added, so comparing two maps with different numbers of blocks needs care. |

### Demand rate

| | |
|---|---|
| Tag | S |
| Definition | Volume of incoming work per day, week, month, quarter or year [CH2 p.7; FIG 2.2]. |
| Unit | Count of a named unit of work per period (for example 400 service orders / month). Both the unit of work and the period are mandatory. |
| Companions | Variation in demand, regular or erratic [CH2 p.7]; current and forecasted demand for the next one to two years [CH2 p.15]. |
| Aggregation | Conversion between periods needs a calendar (working days per week, month, year). Demand across variants adds only when the unit of work is the same. |
| Appears | Charter scope and map title block. The two must agree for a given charter version. |

### Percentage improvement (target conditions)

| | |
|---|---|
| Tag | S |
| Formula | \|Y − X\| ÷ X × 100, where X is the current value and Y the target, with direction stated as "reduce" or "increase" [FIG 2.2; CH2 p.8–9]. |
| Prerequisites | A baseline X ≠ 0. The source allows a target to be stated as a percentage alone until the baseline is known [CH2 p.9]. |
| Source examples | Quality from 5% to 15% is a 200% improvement. Two weeks off a four-week lead time is 50%. Two weeks off a 12-month lead time is under 4%. [CH2 p.9] |

## 4. Units and the working-time calendar

The figures state LT in days and PT in minutes. The activity ratio therefore depends on how many working minutes a day contains. No supplied text states the convention. **Eight working hours per day reproduces both of its map figures; 24 hours does not.**

Rules proposed for implementation:

1. Every duration is stored with its unit. Nothing is stored as a bare number.
2. Each map names one working-time calendar: hours per working day, working days per week. The default of 8 hours per day is tagged F.
3. Converting between working time and calendar time is explicit and never implied.
4. Summary metrics record the calendar they were computed with.
5. Displayed values are rounded for display only; calculations use unrounded values. The figures show one decimal place for ratios. A ratio that is greater than zero but would display as 0.0% is shown to three significant figures instead, for example 0.000312% (X).

## 5. Validation fixtures

Made up for this project, with numbers that can be checked by hand. They are the first tests the metric engine must pass.

**Five steps** (in series, 8-hour day)

| Block | LT (days) | PT (min) | %C&A |
|---|---|---|---|
| Step 1 | 2 | 20 | 60% |
| Step 2 | 1 | 15 | 70% |
| Step 3 | 6 | 90 | 80% |
| Step 4 | 1.5 | 45 | 98% |
| Step 5 | 1.5 | 30 | 96% |

| Metric | Calculation | Expected |
|---|---|---|
| Total LT | 2 + 1 + 6 + 1.5 + 1.5 | 12 days |
| Total PT | 20 + 15 + 90 + 45 + 30 | 200 min |
| Activity ratio | 200 ÷ (12 × 480) = 3.472% | 3.5% |
| Rolled %C&A | 0.60 × 0.70 × 0.80 × 0.98 × 0.96 = 31.61% | 31.6% |

**Three steps** (in series, 8-hour day)

| Block | LT (days) | PT (min) | %C&A |
|---|---|---|---|
| Step 1 | 1.5 | 15 | 98% |
| Step 2 | 1 | 60 | 90% |
| Step 3 | 2 | 45 | 95% |

| Metric | Calculation | Expected |
|---|---|---|
| Total LT | 1.5 + 1 + 2 | 4.5 days |
| Total PT | 15 + 60 + 45 | 120 min |
| Activity ratio | 120 ÷ (4.5 × 480) = 5.556% | 5.6% |
| Rolled %C&A | 0.98 × 0.90 × 0.95 = 83.79% | 83.8% |

**Further tests to write before implementation**

- A missing LT, PT or %C&A on any block yields "incomplete", with the offending block named.
- PT greater than LT on a block (after unit conversion) raises a validation warning.
- %C&A outside 0–100 is rejected.
- Changing the calendar from 8 to 24 hours changes the activity ratio and leaves Total LT, Total PT and Rolled %C&A unchanged.
- The three percentage-improvement examples from CH2 p.9.
- A demand rate without a unit of work or a period is rejected.
- Charter demand rate and map title-block demand rate disagreeing raises a warning.

## 6. Aggregation rules that are not yet defined

| Case | Why it matters | Status |
|---|---|---|
| Parallel (concurrent) process blocks | The source says activities can run in parallel [CH1 p.1–2]. Summing LT across parallel branches would overstate elapsed time. | Undefined. Chapter 3. |
| Rolled %C&A with parallel branches | Whether every branch multiplies in, or only the timeline path. | Undefined. Chapter 3. |
| Rework loops | Whether rework is already reflected in LT and %C&A or modelled separately. | Undefined. Chapter 3. |
| Variation within scope | CH2 p.16 says Chapter 3 addresses the variation that remains inside a narrow scope. | Undefined. Chapter 3. |
| Queue time versus block LT | Whether the waiting represented by a queue icon is inside the downstream block's LT or additional to it. In both figures the timeline carries only block LTs. | Undefined. Chapter 3. |
| Segments and extended streams | Whether segment totals may be added to obtain a full-stream total. | Undefined. |
| Summary metrics beyond the four shown | Appendices B–F each include a summary metrics table that may contain more (for example labour effort or cost). | Unknown. Appendices. |

Until these are resolved, the four source summary metrics are computed under the source's name only for models whose level-1 activities form a single serial path. For parallel, branching and converging maps the engine applies the project's own graph rules in §9 and labels the results "graph-derived".

## 7. Activity ratio is not value-added ratio

| | Activity ratio | Value-added ratio |
|---|---|---|
| Numerator | Total process time: all time spent working on the item. | Only the working time the customer values. |
| Needs | LT and PT per block. | A value classification of the work inside each block. |
| In the supplied source | Shown on both example maps. | Not mentioned. The supplied excerpts define no value-added or non-value-added classification. |

Process time can contain work that adds no customer value (checking, re-entry, approvals). The activity ratio therefore states how much of the elapsed time the work is being touched, not how much of it creates value. The application will not label, alias or substitute one for the other. A value-added ratio, if wanted, is an extension metric (X) with its own classification rules and its own name.

## 8. Extension metrics (X)

Not attributed to the authors. Every one is reported in a list separate from the source metrics. A phase of 2 or higher in the tables means: defined, not built.

### 8.1 Comparison and attainment

| Metric | Definition | Prerequisites | Phase |
|---|---|---|---|
| Lead-time reduction | (LT baseline − LT scenario) ÷ LT baseline × 100 | Two versions under the same charter and calendar. | 2 |
| Target attainment | (current value − baseline) ÷ (target − baseline) × 100 for a charter target condition. | Baseline, target and a current measurement. | 2 |

Implemented for a map and its improved version. The comparison has four rows: time from start to finish (total lead time, or the graph-derived end-to-end lead time on a branching map), hands-on work (total process time or work content), the activity ratio, and rolled %C&A. Durations are converted to minutes with each map's own calendar before they are compared. The change is |after − before| ÷ before × 100, the source's percentage-improvement formula [FIG 2.2], worded "shorter" or "longer" for durations and "higher" or "lower" for ratios. Two values within one part in a billion are "no change". A row with a missing figure is not compared and says so. Shorter time and less hands-on work count as better; a higher activity ratio and a higher %C&A count as better. If the two maps use different calendars the comparison says so instead of refusing. Steps are matched by their identifier: a step in today's map and not in the improved one is "taken out", the reverse is "added", and a matched step whose name, lead time, process time or kind differs is "changed". The two time bars (§8.8) are drawn to one scale: each bar's length is its total ÷ the longer total × 100.

### 8.2 Time composition

| Metric | Definition | Prerequisites | Phase |
|---|---|---|---|
| Non-process time (per activity) | LT − PT, in the same unit. | LT and PT. | 1 |
| Lead-time share (per activity) | Activity LT ÷ end-to-end LT × 100. | End-to-end LT computable. | 1 |
| Total queued items | Sum of queue counts. | Same unit of work on all queues. | 1 |

Non-process time is the part of lead time when the item is not being worked on. It is not labelled waste: the supplied reference gives no rule for calling it that.

### 8.3 Capacity and load

| Metric | Definition | Prerequisites | Phase |
|---|---|---|---|
| Demand reaching an activity | Demand rate × the product of branch shares on the way to it, converted into the activity's unit of work. First pass only; rework is not included. | Demand rate; shares on branching edges; unit conversions where units differ. | 2 |
| Capacity of an activity with a throughput limit | The stated limit, in items per period. | `throughput_limit`. | 2A, implemented |
| Utilization of an activity with a throughput limit | Demand reaching the activity ÷ throughput limit × 100. Metric id `UTILIZATION`. Demand reaching an activity follows branch shares; at an activity that waits for all parallel branches the branches count once. Periods are converted with the calendar's working days per week. | Demand rate; shares on the way; the same unit of work or a conversion. Otherwise `incomplete`. | 2A, implemented |
| Available time of a resource pool, per period | Units × working time per period × availability. | Pool calendar and availability. | 2 |
| Workload on a pool, per period | Sum over the activities drawing on it of: demand reaching the activity × PT per item × units required. | PT, resource requirements. | 2 |
| Utilization of a pool | Workload ÷ available time × 100. | Both of the above, same period. | 2 |
| Capacity of an activity with a dedicated pool | Available time ÷ (PT per item × units required), in items per period. | A pool used by that activity alone. | 2 |
| Queue cover time | Queue count ÷ demand reaching the downstream activity. The time the queue represents at the current rate of work. | Queue count and demand, same unit of work. | 2 |

### 8.4 Bottlenecks

The supplied reference does not define a bottleneck. The engine reports two different things and does not merge them:

| Finding | Rule | Meaning |
|---|---|---|
| Capacity constraint | The resource pool with the highest utilization. Flagged as overloaded above 100%, and as at risk above a configurable threshold (proposed default 85%). | The stream cannot keep up with demand here. |
| Delay hotspot | The activity with the largest lead-time share; separately, the hand-off with the largest queue cover time. | Most of the customer's waiting happens here. |

A delay hotspot is often downstream of the capacity constraint, or caused by batching, approvals or information gaps and not by capacity at all. Presenting both, with their inputs, lets a user ask why.

Implemented in step 2A as "where to look first" (`backend/src/vsm/analytics/targets.py`), for stated throughput limits only; resource pools remain step 2D. Thresholds, all project choices: a capacity target at 85% utilization and above ("over" from 100%); a delay target for up to three activities holding at least 20% of the lead time; a quality target below 90% %C&A; a queue target for the three longest recorded waits of an hour or more.

### 8.5 Cost

| Metric | Definition | Prerequisites | Phase |
|---|---|---|---|
| Cost per item (per activity) | PT × units required × pool cost rate + other cost per item. | Cost rates. | 2 |
| Cost per item (end to end) | Sum over activities, weighted by branch shares. | As above. | 2 |
| Cost per period | Cost per item × demand rate. | Demand rate. | 2 |

### 8.6 Simulated metrics

| Metric | Definition | Prerequisites | Phase |
|---|---|---|---|
| Simulated lead-time distribution | Percentiles of end-to-end lead time over a simulation run. | Variability inputs. | 3 |
| Simulated utilization and queue length | Time-averaged values per pool and per hand-off. | As above. | 3 |

Simulated values are of kind `Simulated` and are never shown in the same field as calculated or observed values.

### 8.7 Not defined

| Metric | Status |
|---|---|
| Value-added ratio | See §8.15. |
| Waste measures | No classification scheme is defined. |

### 8.8 The time bar: the timeline to scale (X)

The drawn map's timeline, redrawn so that length means time. It is a display of values defined elsewhere in this dictionary, plus one new rule: which steps are on it.

| | |
|---|---|
| Route | The longest route through the level-1 work flow, measured by lead time. In a serial map it is every step. Where the flow branches, steps off the longest route are listed beside the bar and are not counted. Ties keep the order in which the steps were entered. |
| Total | The sum of the lead times on the route, shown in the largest unit used on the route. For a map whose branches all run in parallel this equals the graph-derived end-to-end lead time (§9). For a map with alternative routes it is the longest alternative, not the share-weighted figure of §9, and the bar says "along the longest route". When that figure differs from §9's, the server adds a sentence saying that §9 averages the routes. |
| Segment | One per step on the route. Share = step lead time / total x 100. |
| Hands-on part | Step process time / step lead time x 100, capped at 100. Empty when the step has no process time. |
| Work total and share | The sum of process times on the route, and that sum / total x 100. Not shown when any step on the route has no process time. |
| Prerequisites | Every level-1 step has a lead time, and the work flow has no loop. Otherwise the bar is not drawn and the reason is shown. |
| Not a claim about value | The bar shows waiting, moving and working time. It does not label any of them waste (§7). |

### 8.9 Where the time goes, step by step (X)

What a map shows first (`time_story`). It places every level-1 step in time and, unlike the time bar of §8.8, works from whatever is recorded.

| | |
|---|---|
| Start of a step | The latest end of the steps before it, along work flows without rework. Queue waits are not added (open question U5). |
| Total | The latest end of any step, which is the longest route. When a step has no lead time it counts as zero, the step is listed as missing, and the total is shown as "at least". |
| Width and share | Step lead time / total x 100. The share is shown only for steps on the longest route, and only when no lead time is missing. |
| Hands-on part | As in §8.8. Not recorded when the step has no process time. "Waiting" is the rest of the lead time: time with no hands-on work, not a claim that it is waste (§7). |
| Emphasis | Major from 25% of the total, notable from 10%. These thresholds are a project choice, for drawing only. |
| Working and waiting totals | Only when every lead time is known and every step on the route has a process time. |
| Loop | The steps are listed with their times; there is no total. |
| Caution | A charter boundary that shares a word with the step's name, as for targets. A prompt for a person, not a ruling: they are asked whether the time has to stay (§8.10). |

This share is of the longest route. The lead-time share of §8.2 is of the end-to-end lead time, which averages alternative routes (§9), so on such maps the two differ.

### 8.10 Time that has to stay (X)

Some time cannot be cut: a required inspection, a legal waiting period, a drying time. The supplied text defines no such measure. What comes nearest is the charter's boundaries [CH2 p.7-8], which are sentences, not amounts. It is not a value-added classification (§7) and does not call the rest waste.

| | |
|---|---|
| Input | `fixed_time` on an activity at any level: all of its time, or a stated part, with a reason. Entered by a person. Never set by the platform; a matching charter boundary only prompts the question, once. A stated part of zero is the answer "none of it". |
| Of one step | The stated part, or the whole lead time, never more than the lead time. A step with no lead time uses its process time as its length. |
| From the steps inside | The longest way through the inside steps, counting only their fixed time. An activity has the larger of its own and this. It is a lower bound: fixed times on parallel paths overlap. |
| Still to settle | The lead time of a step on the longest route that a charter boundary may protect, while nobody has answered. It is counted neither as time that has to stay nor as time that can change, and no screen offers it as a saving (§8.11, §8.13). |
| Adds value | The value-added time of a step (§8.15) that is not already counted as having to stay. Shown as a part of its own, and never offered as a saving. |
| Can change | Lead time less the time that has to stay, the time still to settle and the time that adds value. |
| Other route | When items take one of several routes, at most 8, the longest route that is not the longest of all: its share, its total and how much of it can change. |
| Totals | Summed over the longest route (§8.9). "Can change" is shown only when every lead time is known. |
| Delay target | An activity is listed as a delay when its lead-time share (§8.2) times the part that can change is at least 20%. |
| A wait on a line | It has to stay when it can only be part of a neighbouring step whose time all has to stay. A wait longer than a step's whole lead time cannot be part of it. Such a wait is not a place to look. |
| Second look | "All of it", given for a charter sentence that does not state that length of time, is checked once with the note on the step's time. |
| Rule N1 | Warning when the stated part is longer than the step's lead time. |

### 8.11 What would help most (X)

| | |
|---|---|
| Half off one step | Take away half of the time of one level-1 step that can change (§8.10) and work out the whole again. The saving is the difference. The whole is the longest route, or, when items take one of several routes with recorded shares, the average over the routes (section 9, the end-to-end lead time), so that a step on a shorter route counts for its share. Half is a yardstick for comparing steps, not a forecast. |
| Limited | The saving is less than the half taken away: another route is then the longest, or not every item goes this way. |
| Large maps | With routes, only the 40 steps with the most open time are tried. |
| No effect | The saving is zero: the step is beside the longest route, or an equally long route exists. |
| Together | The same for the best three at once. |
| Whose time, where | Lead time of the steps on the longest route, by team and by location. Adds up to the total. |
| How full | Utilization (§8.3) where it has a value. Over: 100% or more. Nearly full: from 85% (project choice). |
| Waiting between steps | The wait recorded on work flows, longest first, at most six. Marked as having to stay by the rule in §8.10. Not in the total (open question U5). |
| How sure | Share of the longest route's time by the source recorded for each lead time. |
| Prerequisites | At least one lead time and no loop. With missing lead times the results are shown with a warning. |

### 8.12 The steps inside, over time (X)

A detail picture of one activity, drawn as a flow shop: one row for each step, items passing down through them. It is not the value stream map; laying steps out in rows is a mark of a process-level map [CH1 p.11].

| | |
|---|---|
| Time of a step | An item stays for the lead time, or the process time when that is longer or the only one recorded. It keeps the step busy for the process time, or for the whole stay when no process time is recorded. So a waiting room holds many items at once, and a bench holds one. |
| One item | The longest way through the inside steps. |
| Several in a row | Items keep their order. A step starts an item when the steps before it are done with that item and it is no longer busy with the previous one. Shown for 1, 3 and 5. |
| Pace | The step that is busy longest per item. At best one item leaves in that time. |
| Not in any step | The activity's lead time less the time for one item. |
| Not modelled | Variation, breaks, several people or machines at one step, batches. It is the best case, not a simulation (§8.6). |
| Not drawn | A loop, a step where an item takes only one of several paths, or no times at all; the reason is shown. A missing time counts as zero and the result reads "at least". |

Fixture: "Move to the warehouse": 5, 4, 16, 5 and 10 min. One truck 40 min; pace 16 min; three 72 min; five 104 min. The step takes 3 h, so 2.33 h is not explained by the steps inside.

### 8.13 The map as a short talk (X)

The results of §8.9 to §8.11 in round numbers (`presentation`). It measures nothing new.

| | |
|---|---|
| Round numbers | In the largest unit used for a step's lead time. A whole number from 10 up, one decimal below. "About" is added when rounding changes the value by more than 0.05%. Less than one of a unit is said in the next smaller one; below one minute it is "less than a minute". |
| Journey | The steps on the longest route, in order. The area of a circle follows the step's share of the total. Very small circles are drawn larger, and the slide says so. Above 12 steps, neighbours outside the 8 longest are drawn as one stop. |
| A hundred squares | Shares of the longest route for the three longest steps and the rest together, as whole squares that add up to 100 (largest remainder). |
| Hands-on work | Sum of process times on the route / total, drawn as an area. Only when every lead time, and every process time on the route, is known. |
| What if | §8.11 for the best three steps, and for every combination of them. With several routes the bars are averages, and the slide says so. |
| Estimates | Share of the route's time whose source is Assumed or Team estimate, in whole parts of 100. |
| Prerequisites | At least one lead time and no loop. With missing lead times the total reads "at least". |

### 8.14 The Overview picture (X)

| | |
|---|---|
| Circle | Its area follows the step's time as a share of the longest step on the same level. Very small ones are drawn larger, and the page says so. |
| Order | Columns follow the work flow. The longest route is the first line; other routes are below it and drawn lighter. |
| Steps inside | The same picture one level down, at any depth, in the listed order when they are not connected. Time and gap as in §8.12. |
| Loop | The steps in the listed order, without a total. |

### 8.15 Value-added time (X)

The supplied text defines no value classification (§7), so this is this project's rule: work adds value when it changes the product in a way the customer wants. It is the common lean usage.

| | |
|---|---|
| Input | `value_time` on an activity at any level: all of its hands-on time, a stated part, or a part of zero, which means none. Entered by a person, never derived from process time. |
| Of one step | The stated part, or the process time. Never more than the lead time. A step with zero process time and no answer counts as none and is not asked about. |
| From the steps inside | Used when the activity itself has no answer: the longest way through the inside steps, counting only their value-added time. |
| Accumulated | The running sum along the longest route (§8.9). Within a step it is drawn at the end, because the moment is not recorded. |
| Share | Value-added time / total lead time x 100. Only when every step on the route is judged and has its times; otherwise the sum reads "at least". It is not the activity ratio. |
| Rule N2 | Warning when the stated part is longer than the step's lead time. |

### 8.16 Who to call first (X)

This project's rule. Computed for one route and one day.

| | |
|---|---|
| Rate | The whole price of one load on one route, in the route's currency, to the cent. |
| Usable | The carrier is approved, has a rate for the route, and the rate has not run out. The last valid day still counts. No end date counts as usable and is pointed out. |
| Order | Usable carriers by rate, lowest first. The same rate is a tie: both are first, and a person chooses. |
| First to call | The lowest rate among usable carriers that can take the load. |
| Extra cost | That carrier's rate minus the lowest usable rate, including carriers that cannot take the load. |
| Cheaper but out of date | An approved carrier whose rate ran out and was lower than the pick. A prompt to ask, never the pick. |

Fixture: made-up carriers at 1,180, 1,150, 1,225.50, 1,100 (ran out) and 990 (not approved). First: 1,150. Without that carrier: 1,180, 30.00 more.

### 8.17 Where to start (X)

Two answers side by side, never blended into a score. The same function serves every screen and the MCP server (`projections/start.py`).

| | |
|---|---|
| To get more through | The step with the highest utilization of its stated capacity, from 85% (§8.3), said in amounts: the need, the limit, and the need at the recorded maximum of the demand. It also says how many steps have no limit recorded, because the fullest step known is not proof of what limits the volume. |
| To be faster | The first lever of §8.11. |
| For a company | The highest utilization over its maps, and the largest saving among customer-facing maps. |
| How sure | The number of steps without a time, and the share of the longest route's time that is assumed or a team estimate. |

An improved version whose starting map is in the same view is a plan for the same work. It adds no dependency, no place to look and no answer here.

## 9. Graph aggregation rules for non-serial models (X, provisional)

These rules are this project's, needed for parallel and branching maps. They are to be replaced or confirmed when Chapter 3 is available. Results computed with them carry the label "graph-derived".

They apply to models that are *well nested*: every split has one matching join, and sections do not overlap. For any other structure the engine reports "not computable" and names the activities involved.

| Structure | Lead time | Process time | %C&A |
|---|---|---|---|
| Series | Sum. | Sum. | Product. |
| Parallel section (all branches performed) | The longest branch. | Two values are kept: *work content* is the sum over all branches; *critical-path PT* is the PT of the longest-LT branch. | Product over every activity in every branch. |
| Branching section (one branch taken) | Share-weighted average of the branches. | Share-weighted average. | Share-weighted average of the branch products. |
| Rework edge | Not reflected. The engine states that rework is present and not included. | Not reflected. | Not reflected. |

Resulting summary values:

| Value | Definition |
|---|---|
| End-to-end lead time (graph-derived) | Lead time of the whole model reduced by the rules above. |
| Work content (graph-derived) | Process time of all work performed for one item. |
| Activity ratio (graph-derived) | Critical-path PT ÷ end-to-end lead time × 100. |
| Rolled %C&A (graph-derived) | %C&A of the whole model reduced by the rules above. |

Why the activity ratio uses critical-path PT: summing the process time of concurrent branches against an elapsed time that counts only the longest branch could produce a ratio above 100%.

For a serial model these rules give exactly the values of §3, so the fixtures of §5 hold under both.

**Worked example (test fixture for §9)**, 8-hour day:

A (LT 1 day, PT 60 min, 100%) → parallel: B (LT 2 days, PT 120 min, 90%) and C (LT 3 days, PT 30 min, 80%) → D (LT 1 day, PT 60 min, 100%).

| Value | Calculation | Expected |
|---|---|---|
| End-to-end lead time | 1 + max(2, 3) + 1 | 5 days |
| Work content | 60 + 120 + 30 + 60 | 270 min |
| Critical-path PT | 60 + 30 + 60 (through C) | 150 min |
| Activity ratio | 150 ÷ (5 × 480) | 6.25% → 6.3% |
| Rolled %C&A | 1.00 × 0.90 × 0.80 × 1.00 | 72.0% |
