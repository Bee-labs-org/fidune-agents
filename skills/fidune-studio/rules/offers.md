# Service offers (`fidune.offer.v1`)

An **offer** states the terms of a recurring service a Space offers ("a run plan each week, made by my coach agent"):
what recurs and when, who delivers it, what it is personalised from, the runs included, any human review, and what
happens when information is missing, on cancelling and on a missed period (BRD-STU SSV-16). The terms are kept as
bought: a person keeps the version they enrolled in, and a new version applies to new enrolments only (SSV-17). It is
a Space record, never part of a package (lead D-80, D-91). The format is `spec/FORMAT.md` "Offers" in
`fidune-agents`; `validate` runs the same checks and rule ids as the server and the app (`spec/vectors/offer-v1.json`).

Start from `starters/offer/offer.json`. One record per file, or one `offer.json` per folder.

## Fields

`format: fidune.offer.v1`, `id` (`^[a-z0-9][a-z0-9-]{0,63}$`), `space` (the Space's id), `title` (≤ 120), `version`,
`level` (`basic`: on the person's device with Studio Free; `pro`: Fidune Cloud), `recurs {every: week | month,
first_on, weekday? 0..6 (0 = Monday, week only), day? 1..28 (month only)}`, `delivers` (`creator` | `agent` | `both`),
`personalised_from` (the data names it reads, such as `goal`, `progress.summary`), `allowance {runs}` (a failed run
uses none), `human?` (a review or reply and its hours; only when the creator delivers), `missing_info`, `on_cancel`,
`on_missed` (plain sentences), `price`, `complaint_days?`, `refund_decided_by?`, `backup_reviewer: false`.

## Rules

- **A basic offer promises no time** (STV-37): no `weekday`, `day` or `human`, and no clock time in any text ("7:00",
  "7 pm"). Fidune shows the fixed line "Ready when you next open Fidune" (`SSV-16.basic_time`). A promised day or
  time needs `pro`, and the server refuses it while Fidune's scheduler is off.
- **Terms that add up** (`SSV-16.terms`): `weekday` only with `every: week`, `day` only with `every: month`, a real
  `first_on` date; `human` needs `delivers` `creator` or `both`.
- **Price**: you never choose or change a price (an assistant never sets prices; the creator does it in the Fidune
  app). Start from `{"kind": "free"}`; if the creator states a paid kind, its shape is: `credits` needs `credits` and
  no `product`; `membership` and `iap` need a `product` and no `credits`; free has neither. There are no real charges
  in testing builds.
- **Three promises** (SSV-45): every offer says what arrives and when (its cadence and runs), how many days the person
  has to say something went wrong, and who decides a refund. Fill them in from the kind of offer: a paid offer
  (`credits`, `membership`, `iap`) needs `complaint_days` (at least 14, `SSV-45.floor`; the creator may give more,
  never less) and `refund_decided_by`, which the price kind fixes: `credits` -> `fidune`, `membership` and `iap` (App
  Store products) -> `apple` (`SSV-45.promises`). A free offer sets no `refund_decided_by` (nothing to refund) and
  may state `complaint_days`. Fidune shows them as "14 days after each delivery to say something went wrong" and
  "Fidune decides refunds for this" or "Apple decides refunds for this".
- **Plain text** in `title`, `missing_info`, `on_cancel` and `on_missed`: no markup, link, control or bidi character
  (`SSV-16.text`). Say plainly what happens; never pressure people to stay or pay (rules/age-and-safety.md).
- **The record holds no content** (STD-69): no plan, conversation or person's data, only the terms.

Rule ids `validate` names: `SSV-16.schema`, `SSV-16.terms`, `SSV-45.promises`, `SSV-45.floor`, `SSV-16.text`,
`SSV-16.basic_time`; with `--pii`,
`SPK-06.pii`; with `--strict`, `lint.placement`.

## Check and hand back

Run `scripts/check.sh <offer.json or its folder>` until it prints `CHECKS PASSED`. There is no upload of an offer
from this skill or the CLI: the creator uploads it in the Fidune portal, where Fidune reviews it before anyone can
enrol. Nothing is published or sold by an assistant.
