# Discovery and Ranking Algorithms

## 1. Repository binding

Do not rebuild import inference, DFG discovery, variants, or Journey assembly.
Reuse:

- `src/process_app/services/log_profile_service.py`;
- `src/process_app/services/journey_service.py`;
- `src/process_app/services/process_map_service.py`;
- `src/tools/process_mining_core.py`;
- `src/tools/event_log_tools.py`.

The first Process Story slice adds only stage projection, long-wait findings,
rework findings, ranking, and evidence references.

All observed facts are deterministic. LLM output may propose labels or explain
facts but may not calculate metrics, select cases, rank findings, or invent
relationships.

## 2. Canonical input

Finding calculation accepts the generated Journey event log with:

```text
case_id
activity
timestamp
resource (optional)
source_log_id
source_filename
source_row_number
source_column (when available)
```

Preconditions:

1. required columns exist;
2. case and activity are non-empty;
3. timestamps are parsed once with the existing event-log loader;
4. events are stably sorted by case, timestamp, then original row order;
5. negative durations are excluded and reported as limitations;
6. source provenance remains attached to each canonical event.

If these preconditions fail, return a degraded story. Do not infer missing
facts.

## 3. Import and mapping inference

The current log-profile and Journey heuristics remain canonical for:

- likely case identifier;
- activity and timestamp columns;
- wide milestone conversion;
- multi-file relationship suggestions;
- cardinality warnings;
- step confirmation.

Terra must add fixtures around current behavior before changing a heuristic.
Do not implement a parallel scoring system from this document.

High-confidence automatic choices still require visible confirmation when they
change case identity, activity meaning, or file relationships. Many-to-many
relationships are never silently accepted.

## 4. Stage projection

### 4.1 Deterministic first pass

Start with one stage per confirmed activity and preserve observed order and
branches. Remove no activity from the advanced DFG.

### 4.2 Simplified primary story

The primary story prefers 4–8 stages and allows at most 9 ungrouped stages.
Grouping sources:

1. exact normalized activity aliases confirmed by the user;
2. persisted user-confirmed groups;
3. optional Agent proposal.

An Agent proposal contains only:

```text
proposed_label
activity_names
reason
confidence
```

It is not applied until the user confirms it. When no safe grouping exists,
show the ungrouped story in a degraded state and link to the advanced map.

## 5. Long-wait finding

### 5.1 Measurement

For each direct transition within each case:

```text
waiting_seconds = target_timestamp - source_timestamp
```

Exclude null, unparsable, and negative values and record excluded counts.
Require at least five valid observations before statistical outlier detection.

### 5.2 Statistical threshold

For transition durations:

```text
statistical_threshold = max(
    Q3 + 1.5 * IQR,
    median * 2,
)
```

When median and IQR are both zero, do not create a statistical long-wait
finding from that transition.

### 5.3 SLA threshold

An SLA threshold is evaluated separately:

```text
sla_breach = waiting_seconds > configured_sla_seconds
```

Do not combine SLA and statistical thresholds with `max()`. A duration may be:

- statistically unusual;
- an SLA breach;
- both.

SLA values must come from confirmed user input or process documentation with
an evidence reference. The Agent cannot invent an SLA.

### 5.4 Finding output

Aggregate by transition:

- valid observation count;
- excluded observation count;
- median and p90;
- threshold and threshold source;
- affected case count and share;
- excess ratio;
- affected case IDs;
- representative source-row references.

## 6. Rework finding

Reuse `detect_rework_loops_core` as the baseline definition:

1. repeated activity within a case;
2. two-step return pattern `A → B → A`.

Do not describe every repetition as harmful rework. The observed fact is
"activity repeated" or "`A → B → A` observed." Business interpretation stays
separate and may be absent.

Aggregate:

- pattern;
- occurrence count;
- affected case count and share;
- extra event count;
- representative cases;
- source-row references.

More complex cycle discovery belongs in the advanced-map roadmap and is not
part of the first Process Story implementation.

## 7. Deferred finding types

`incomplete_path` is blocked until both are defined:

- which terminal states count as complete;
- how recent ongoing cases are separated from abandoned cases.

`unmatched_record` may reuse Journey relationship diagnostics later, but it is
not part of the first finding engine.

Terra must not implement either by guessing.

## 8. Ranking

Rank only findings of supported types. Calculate normalized components in
`[0, 1]`:

```text
impact = affected_case_count / total_case_count
magnitude = min(excess_ratio / 3, 1)          # long wait
magnitude = min(extra_event_share / 0.25, 1) # rework
confidence = confidence_score

rank_score = round(
    0.50 * impact +
    0.30 * magnitude +
    0.20 * confidence,
    6,
)
```

Sort by:

1. `rank_score` descending;
2. affected case count descending;
3. finding type;
4. stable finding ID.

The weights are product defaults, not scientific truth. Keep them as named
constants and change them only with fixture-based acceptance evidence.

Severity mapping:

```text
urgent    rank_score >= 0.70
important rank_score >= 0.35
notice    otherwise
```

## 9. Confidence

Start at `1.0` and subtract documented penalties:

```text
-0.25 user mapping not confirmed
-0.20 more than 10% relevant timestamps excluded
-0.15 fewer than 10 valid observations
-0.15 stage grouping is Agent-proposed and unconfirmed
-0.10 source provenance incomplete
```

Clamp to `[0, 1]`.

```text
high   >= 0.80
medium >= 0.55
low    < 0.55
```

Store reasons with the score.

## 10. Suggested questions

Questions are templates selected from actual findings:

- long wait: "Why do cases wait between {source} and {target}?";
- rework: "What is associated with repeated {activity}?";
- low confidence: "Which mapping should be confirmed before interpreting this?";

Do not show a question that the available evidence cannot support.

## 11. Cache identity

Finding cache keys include:

```text
generated_log_content_hash
confirmed_mapping_fingerprint
confirmed_relationship_fingerprint
confirmed_stage_grouping_fingerprint
finding_algorithm_version
configured_sla_fingerprint
```

The current `AnalysisCache` may be extended. Do not add a second cache.

## 12. Required fixtures

Minimum deterministic fixtures:

1. normal transitions with no finding;
2. one transition with clear statistical long waits;
3. an SLA breach below the statistical threshold;
4. repeated activity;
5. `A → B → A`;
6. invalid and negative timestamps;
7. fewer than five valid observations;
8. stable tie ordering;
9. preserved source-row references;
10. all three repository sample logs after confirmed mappings.

Expected case IDs and counts must be asserted, not only snapshots of prose.
