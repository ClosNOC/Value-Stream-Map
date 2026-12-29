# Model file format

A model version is exchanged as one JSON document, by convention named `*.vsm.json`. More, Save as file writes one. The API equivalents are `GET /api/versions/{id}/export` and `POST /api/import`.

Format name `vsm-model`, version 1.

## Structure

```json
{
  "format": "vsm-model",
  "format_version": 1,
  "name": "Order fulfilment, current state",
  "value_stream": { "name": "...", "kind": "CustomerFacing", "request": "...", "deliverable": "...", "customer": "..." },
  "scope": { "first_step": "...", "last_step": "...", "demand_rate": { "quantity": 400, "unit_of_work": "order", "period": "month" } },
  "graph": {
    "calendar": { "hours_per_day": 8, "days_per_week": 5 },
    "title_block": { "organization": "...", "value_stream_name": "..." },
    "settings": { "block_count_warning_threshold": 30 },
    "functions": [ { "id": "sales", "name": "Sales" } ],
    "unit_conversions": [],
    "nodes": [ ... ],
    "edges": [ ... ]
  }
}
```

| Field | Required | Meaning |
|---|---|---|
| `format`, `format_version` | Yes | Identify the format. A document with a higher version than the platform knows is rejected. |
| `name` | Yes | Name of the model. |
| `value_stream` | Yes | Identity of the value stream. `request`, `deliverable` and `customer` are mandatory. |
| `scope` | No | The charter's scope section and target conditions. |
| `graph` | Yes | The map itself: nodes and edges, below. |

## Nodes

Every node has `id`, `type` and `name`. `type` is one of `Customer`, `ExternalParty`, `InformationSystem`, `Annotation`, `Activity`.

An activity may also carry `level` (1 is the value stream map), `function_id`, `performed_by`, `lead_time`, `process_time`, `percent_complete_accurate`, `resource_count`, `metric_origin`, `split_mode`, `join_mode`, `unit_of_work`, `location` and `sequence_number`.

A duration is `{ "value": 2, "unit": "day" }` with unit `min`, `h` or `day`. Entered durations may add `minimum`, `maximum` and `provenance`:

```json
{ "value": 18, "unit": "min", "minimum": 10, "maximum": 20,
  "provenance": { "source": "TeamEstimate", "note": "From two interviews" } }
```

`source` is `DirectObservation`, `SystemData`, `TeamEstimate`, `Assumption` or `Derived`. A `Derived` value must list `derived_from`.

%C&A is `{ "percent": 85 }`, between 0 and 100.

## Edges

Every edge has `id`, `type`, `source` and `target`. `type` is `WorkFlow`, `MaterialFlow`, `InformationFlow` or `Contains`.

| Attribute | Applies to | Meaning |
|---|---|---|
| `queue` | Work and material flows | `count`, `unit_of_work`, `wait_time`, `observed_on`, `note`; all optional |
| `share` | Work flows | Fraction of items taking this edge at a branching activity, 0 to 1 |
| `is_rework` | Work flows | Sends work back upstream |
| `medium` | Information flows | `Manual` or `Electronic` |

A `Contains` edge goes from an activity to an activity exactly one level below it.

## What is not in the file

Layout. Positions and collapsed groups are view state and are stored per model and user on the server. Two exports of the same version are identical whatever the layout.

## Validation

An import is all or nothing. An invalid document is rejected with a list of every problem found, and nothing is stored. Unknown fields are an error.

The authoritative schema is generated from the code: `frontend/src/generated/api.schema.json`, under `ExchangeDocument`.

## The whole company in one file

The optional `carriers` list holds the carriers, routes and rates of each company. On import, a company that already has carriers keeps its own, and the answer says so.

`GET /api/company/export` and the company page's "Download backup" write every map and every link between maps as one document, by convention `*.vsm-company.json`. The first page and the Start a new map page import it.

```json
{
  "format": "vsm-company",
  "format_version": 1,
  "name": "Example Co",
  "streams": [ { "key": "goods", "document": { "format": "vsm-model", "...": "..." } } ],
  "links": [ { "from_key": "orders", "to_key": "goods", "kind": "Triggers", "description": "..." } ]
}
```

`key` identifies a stream inside the file only. `kind` is `Triggers`, `Supplies`, `Supports` or `SegmentOf`. Import is all or nothing and always creates new maps; it never overwrites existing ones.
