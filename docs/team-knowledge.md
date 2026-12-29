# Team knowledge in 2.5.0

When two outputs use the same business rule, start with the implementation, its public entry and the tests.
A record helps a future task find the decision by another name and distinguish it from similar behavior.
Keep personal preferences, one-time corrections and unconfirmed proposals out of shared records.

## Follow a decision into another task

Suppose the learner dashboard displays 66% after two of three lessons. An older report rounds the same fraction to 67%.
The requested CSV follows the dashboard. Show that distinction in the preview, including which learners it covers
and which report stays unchanged. A correction to the preview still needs approval.

1. Search with `akasha context "dashboard progress CSV"`. Inspect the caller, the calculation and the test.
   Use `akasha find "progress"` or `akasha map <folder>` to investigate alternatives.
2. Reuse the calculation where the meaning matches. Verify the CSV, the dashboard and the unchanged report.
   Keep separate behavior for other scopes. Ask about a suspended enrollment only if the choice changes the result
   and the existing sources leave it open.
3. If the decision is reusable, include the record in this task. The person approves the behavior in the normal
   preview. They do not have to fill in a knowledge form.
4. The reviewer runs `akasha context --task <task> --review`, reads the original preview, plan, code and tests,
   and verifies a counterexample. This view excludes worker notes. The worker can still read the last checked
   handoff with `akasha context --task <task>`.

## Store one concept

During the first task that needs a record, save the unmodified output of
`akasha map --knowledge --schema` as `team-knowledge/schema.json` in UTF-8. The installed package contains
the [same schema](../akasha/templates/team-knowledge-schema.json). The checker uses its bundled version.
Name this file and every changed record explicitly under the relevant `- files:` step in `plan.md`.
Use `team-knowledge/<area>/<concept>.json` or `team-knowledge/product/<concept>.json` without configured areas.
Setup creates neither a glossary nor an empty knowledge folder.

For example, a record in `team-knowledge/learning/progress.json` could describe two callers of one calculation.

```json
{
  "id": "learning.progress",
  "label": "Learner progress",
  "aliases": ["dashboard progress", "수강생 진도율"],
  "scope": "Active enrollments in the dashboard and learner CSV",
  "unit": "percent",
  "meaning": "Share of eligible lessons completed by the learner",
  "uses": ["reports/dashboard.py::display", "reports/export.py::csv_row"],
  "rules": [
    {
      "id": "learning.progress",
      "when": {"enrollment": "active"},
      "then": "Drop the fractional part of the percentage",
      "excludes": ["legacy report", "instructor payout"],
      "reason": "The learner CSV must agree with the dashboard",
      "examples": [
        {"input": {"enrollment": "active", "done": 2, "total": 3}, "expected": 66},
        {"input": {"enrollment": "active", "done": 3, "total": 3}, "expected": 100}
      ]
    }
  ],
  "evidence": [
    {
      "rule": "learning.progress",
      "use": "reports/dashboard.py::display",
      "implementation": "learning/progress.py::percent",
      "test": "tests/test_progress.py::test_display"
    },
    {
      "rule": "learning.progress",
      "use": "reports/export.py::csv_row",
      "implementation": "learning/progress.py::percent",
      "test": "tests/test_progress.py::test_csv"
    }
  ]
}
```

Use a stable concept ID and a unique ID for each rule across the repository. Each rule has at least two distinct example inputs. Record an unknown reason as `null`.
Give each rule and each use an evidence link. Use paths relative to the repository and public symbol names.
When [official definitions](team-config.md#definitions) are enabled, replace `meaning` with
`"definition_ref": "learning.progress"` for a matching registered definition. Link its implementation.
The definition remains the source of the meaning. One official definition can have one record.

For a dated rule, include `valid_from` or `valid_to` in YYYY-MM-DD format, plus `basis` and `timezone`.
The dates are inclusive. A replacement names the earlier rule ID in `replaces`. Search asks the reader to
verify the relevant event date and time zone before applying a dated rule. Inspect the original record for history.

Never include personal data, credentials, commands, raw conversations, approval flags or commit IDs.
Validation rejects unknown fields, duplicate keys, unsafe paths and common sensitive values. Review the content
before committing. Detection cannot identify every form of personal information.

## Change an existing record

A knowledge file or its linked implementation, consumer or test requires the full workflow. An administrator
can use the [no-screen workflow](workflow/task-types.md#a-task-without-a-screen) when appropriate.
The quick and routine allowlists do not authorize these changes. Changes to the records themselves also
require an Akasha task for accounts listed in `[team] own_procedure`. That list grants no administrator
rights over team knowledge.

| Proposed change | Review requirement |
|---|---|
| Add a verified alias, use or evidence link | Keep existing entries and check the referenced tests. |
| Add a condition | An ordinary teammate can append an exact selector only if a shared field has a different value of the same type from each earlier selector. Each example must match the new selector. |
| Change an existing outcome, meaning, unit, scope, rule or link, remove a concept, or introduce an overlapping or dated exception | A base-branch administrator explains the impact on consumers in a `change` row of the plan’s **Public changes** table. |
| Reuse a name in another scope | Give the distinction in a `different` row for the new concept. Duplicate names in the same scope fail. |

For example, `{"region":"standard"}` and `{"region":"island"}` are disjoint. Adding `{"coupon":true}`
can affect either region. Free text cannot establish disjointness. Selector comparison can only check the
recorded fields. Reviewers must still verify that the business categories mean what the code assumes.

For a full task, include new or changed rule IDs in the approved preview. R3 and V4 require independent
PASS decisions with evidence for record changes, including a JSON-only correction. Compare current and earlier
behavior, actual uses, the example that changes and an unaffected case. A successful test command alone cannot
establish that an assertion tests the intended behavior.

## Verify an actual test run

Place a marker immediately above the test or the first decorator. Use one unambiguous test name per file.

```python
# akasha: rule=learning.progress
def test_csv():
    assert csv_row(done=2, total=3)["progress"] == 66
    assert legacy_report(done=2, total=3) == 67
```

The local check and CI each compare the previous and current evidence. An affected path can satisfy an existing
`only_when` pattern. Only real changes trigger `run_all_when`, permissions, secret checks and plan scope.
Keep your usual test patterns. There is no need to add `team-knowledge/**` to every check.

| Change | How Akasha selects checks and cases |
|---|---|
| Alias or formatting only | Use test paths for the whole record. |
| Condition, outcome, example, use or evidence | Use the changed rule's earlier and current implementations, consumers and tests. Adding a use also checks existing uses of that rule. |
| Shared source or test file | Include each rule directly linked to the changed file. Derived paths do not trigger an expanding chain of other records. |
| Meaning, scope, unit or official definition | Include every rule of the affected concept. Administrator and review requirements still apply. |
| Removed rule, record or link | Include earlier consumers and test paths. A surviving test must still pass. If a test is removed in the same change, the reviewer checks the removal and remaining coverage. |

Akasha runs the team's configured commands unchanged. A selected command can still run its full suite.
Each affected case needs a fresh passing execution in a required server-backed check. An unmatched filter,
a skip, a local-only command, a missing report or a different passing case leaves that case unverified.

| Runner | Reference and report |
|---|---|
| Direct `python -m unittest` | `tests/test_progress.py::ProgressTests.test_csv`. The bundled runner records successful methods and source files. |
| Direct `pytest` or `python -m pytest` | `tests/test_progress.py::test_csv` or `tests/test_progress.py::TestProgress.test_csv`. Akasha requests a fresh xunit1 JUnit file. Avoid overriding the report destination. Parameterized cases are identified by their function. |
| Other commands | Configure the runner to write a fresh JUnit XML report with file and name, or Jest JSON with suite file and passed assertion titles, to the path in `AKASHA_TEST_REPORT`. A static JS or TS `test` or `it` title follows `::` and uses a `// akasha: rule=...` comment. |

Custom discovery, dynamic names and reports without file identity may need a different test or a runner adapter.
The check trusts the configured runner and its output. It does not authenticate test reports or evaluate business
meaning. Protect the CI configuration, review changes to test infrastructure and keep required server checks enabled.

## Find and export

Search ranks eligible rules using condition values, linked files, definitions, aliases and example inputs.
The same spelling with different spacing or case is searchable. The 2,000-character context keeps the
checked worker handoff, a compact candidate, a contrasting case when available and source locations for
other conditions. A reviewer never receives the handoff. A rule's position in the file confers no priority.
Explicit exclusions and superseded rules are omitted. Verify the event date and time zone for a dated rule.

If the person's words miss, try a screen label or a test name with `akasha find`, then follow
the actual file with `akasha context "<request>" --scope <path>`. Inspect the original data,
callers and assertions before choosing. Ask only when a difference in the outcome remains unresolved.
Use guessed synonyms only for this search. Include a verified alias within its own scope in the normal
preview and review. A separate alias approval is unnecessary. Search itself never writes a record.

Search uses the locally available default branch of `origin`. Fetch updates before relying on it.
A changed draft or changed source is flagged for review. A match by name or import does not establish that
the rule applies. The search cache in `.docs/state/` can be rebuilt from source.

Run `akasha map --knowledge` for a list or `akasha map --knowledge --json` for a portable snapshot.
These commands verify the current default commit with `origin` and read that commit's Git objects.
They fail if the remote cannot be checked or the objects are unavailable locally. Fetch the default branch and retry.
Local edits, task notes, approvals and the search cache are excluded. The export includes the commit, schema version,
records and static reference status. `references-present` means that the symbols and marked tests were found.
Historical execution is unknown. Inspect `unverified` records before reuse.
