# braidio.commentary_rules

The rules a commentary production’s spend runs by: one copy, two surfaces.

Two surfaces drive the same production: the MCP connector’s `braidio_*` tools
(`braidio.mcp.tools`) and the `commentary_weave` genre ops
(`braidio.genre_ops`, which a browser host serves). Both price a script, validate
a sound-design cap, voice a weave with a model and meter a failed run’s partial spend by
the same rules, so the rules live here (braidio#268) and each surface only translates
[`Refused`](#braidio.commentary_rules.Refused) into its own error (`ToolError` / `CommentaryOpRefused`).

Import-safe: it needs neither `fastmcp` nor `nw` (the free `estimate_cost` tool
runs without the nw layer), and braidio’s core is imported lazily in the functions.
A refusal’s text is what both surfaces show a caller, so a tool pins it in its tests.

### Module Attributes

| [`COST_NOTE`](#braidio.commentary_rules.COST_NOTE)   | What the two spend figures of a weave mean, for whoever reads the result.   |
|--------------------------------------------------------------|-----------------------------------------------------------------------------|

### Functions

| [`delivery_for`](#braidio.commentary_rules.delivery_for)(name)                               | The [`braidio.Delivery`](braidio.html.md#braidio.Delivery) a delivery/register preset `name` resolves to.       |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------|
| [`delivery_ignored_reason`](#braidio.commentary_rules.delivery_ignored_reason)(model_id, delivery, \*)  | Why a `delivery` was not applied: said by the weave result and by the quote, one wording.                                                   |
| [`format_for`](#braidio.commentary_rules.format_for)(format_id)                            | The [`Format`](braidio.formats.html.md#braidio.formats.Format) for `format_id` (`None` = none).                         |
| [`graph_config`](#braidio.commentary_rules.graph_config)(project, fmt, \*[, delivery, warn]) | The weave config the GRAPH voices `project` with (a bare one when it has none).                                                             |
| [`graph_models`](#braidio.commentary_rules.graph_models)(project, fmt)                       | The models the GRAPH voices with: the project's weave config, the format's cast.                                                            |
| [`price_beats`](#braidio.commentary_rules.price_beats)(scr, profile, \*, model_id, ...)     | The estimate of the beats that WILL render under `profile` (a rate estimate).                                                               |
| [`profile_for`](#braidio.commentary_rules.profile_for)(profile)                             | The [`Profile`](braidio.rights.html.md#braidio.rights.Profile) for `profile`, or a refusal naming the choices.         |
| [`render_models`](#braidio.commentary_rules.render_models)(fmt[, delivery])                   | `(narration model_id, dialogue model_id)` a one-shot render voices with.                                                                    |
| [`run_sound_design`](#braidio.commentary_rules.run_sound_design)(project, design, \*, cap)       | Design the project's sound; a failure carries the spend bound for the ledger.                                                               |
| [`sound_design_for`](#braidio.commentary_rules.sound_design_for)(\*, cap, allow_generate, ...)   | The [`SoundDesign`](braidio.sound_design.html.md#braidio.sound_design.SoundDesign) a capped call asks for.                   |
| [`sound_design_result`](#braidio.commentary_rules.sound_design_result)(receipt, design, \*, cap)    | The surface-independent result of a sound design.                                                                                           |
| [`spend_cap`](#braidio.commentary_rules.spend_cap)(max_usd)                               | `max_usd` as a finite positive float within `MAX_DESIGN_USD` (mandatory).                                                                   |
| [`weave_estimate_model`](#braidio.commentary_rules.weave_estimate_model)(project, fmt, delivery, \*) | `(narration model_id, delivery_ignored_reason or None)` a weave of `project` bills at, so a quote prices what the weave will (braidio#276). |
| [`weave_spend`](#braidio.commentary_rules.weave_spend)(receipt)                             | What a weave actually synthesized, for the spend ledger (braidio#159).                                                                      |

### Exceptions

| [`Refused`](#braidio.commentary_rules.Refused)   | A rule declined an argument; the message names the choices.   |
|------------------------------------------------------------|---------------------------------------------------------------|

### braidio.commentary_rules.COST_NOTE *= 'cost_usd estimates synthesizing the whole script; cost_usd_actual is what this run synthesized (0 when every take was reused)'*

What the two spend figures of a weave mean, for whoever reads the result.

### *exception* braidio.commentary_rules.Refused

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A rule declined an argument; the message names the choices.

### braidio.commentary_rules.delivery_for(name)

The [`braidio.Delivery`](braidio.html.md#braidio.Delivery) a delivery/register preset `name` resolves to.

### braidio.commentary_rules.delivery_ignored_reason(model_id, delivery, `*`, delivery_applies=True)

Why a `delivery` was not applied: said by the weave result and by the quote,
one wording. A weave that takes no delivery says that, not “already voiced”.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.commentary_rules.format_for(format_id)

The [`Format`](braidio.formats.html.md#braidio.formats.Format) for `format_id` (`None` = none).

### braidio.commentary_rules.graph_config(project, fmt, `*`, delivery=None, warn=True)

The weave config the GRAPH voices `project` with (a bare one when it has none).

A project already voiced keeps its narration model and ignores a later `delivery`.

### braidio.commentary_rules.graph_models(project, fmt)

The models the GRAPH voices with: the project’s weave config, the format’s cast.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### braidio.commentary_rules.price_beats(scr, profile, `*`, model_id, dialogue_model_id)

The estimate of the beats that WILL render under `profile` (a rate estimate).

[`braidio.cost.price_plan()`](braidio.cost.html.md#braidio.cost.price_plan) over [`braidio.plan_production()`](braidio.html.md#braidio.plan_production) (the SSOT for the
rights projection: under `"published"` dropped clips cost nothing and synthesized
substitutes are billed), at the models the render submits. Characters are exact.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### braidio.commentary_rules.profile_for(profile)

The [`Profile`](braidio.rights.html.md#braidio.rights.Profile) for `profile`, or a refusal naming the choices.

### braidio.commentary_rules.render_models(fmt, delivery=None)

`(narration model_id, dialogue model_id)` a one-shot render voices with.

The named `delivery` when given (it wins over the format’s), else the format’s
narration delivery, else [`DEFAULT_DELIVERY`](braidio.wire_limits.html.md#braidio.wire_limits.DEFAULT_DELIVERY); the format’s
cast, else `DEFAULT_CAST`. Stated once, so `estimate_cost` prices exactly what
`render_format` / `render_production` will submit (braidio#175).

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### braidio.commentary_rules.run_sound_design(project, design, `*`, cap)

Design the project’s sound; a failure carries the spend bound for the ledger.

`ValueError` (no episode yet, a bad knob) and a missing foley are [`Refused`](#braidio.commentary_rules.Refused)
(before any spend). Any other failure is re-raised with its receipt’s unknown spend
raised to `cap`: foley may have spent, and the cap is the bound to record.

### braidio.commentary_rules.sound_design_for(`*`, cap, allow_generate, max_events)

The [`SoundDesign`](braidio.sound_design.html.md#braidio.sound_design.SoundDesign) a capped call asks for.

### braidio.commentary_rules.sound_design_result(receipt, design, `*`, cap)

The surface-independent result of a sound design.

foley’s spend is a bound, not a reading: when the receipt cannot price it, the ledger
records the cap (`cost_usd`) as the upper bound, never `0.0`; a priced run
reports `cost_usd_actual` too. Any failure building it carries the bound.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### braidio.commentary_rules.spend_cap(max_usd)

`max_usd` as a finite positive float within `MAX_DESIGN_USD` (mandatory).

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### braidio.commentary_rules.weave_estimate_model(project, fmt, delivery, `*`, delivery_applies=True)

`(narration model_id, delivery_ignored_reason or None)` a weave of `project`
bills at, so a quote prices what the weave will (braidio#276).

A project already voiced keeps the model it was first voiced with
([`graph_config()`](#braidio.commentary_rules.graph_config)), and a weave that takes no `delivery` never applies one
(`delivery_applies=False`): either way a `delivery` that names another model
is reported as ignored, not priced.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### braidio.commentary_rules.weave_spend(receipt)

What a weave actually synthesized, for the spend ledger (braidio#159).

`cost_usd_actual` is what *this* run synthesized (`0.0` on a re-run that reused
every render), `None` when some stage could not be priced, so a ledger falls back
to the estimate rather than recording an unknown spend as free. A run that fails
part-way reports nothing here: its partial spend is on the exception
(`exc.weave_receipt`).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
