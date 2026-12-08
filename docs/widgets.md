# Widgets

A widget is a module exporting `render`, typed from the endpoint it draws:

```ts
// src/widgets/open-count.ts
import type { Scene, WidgetData } from "initiative-plugin-sdk/widget";
import type { openTickets } from "../plugin.js";

export function render(data: WidgetData<typeof openTickets>): Scene {
  return { v: 1, scene: { kind: "metric", value: data.values.total ?? 0, label: "Open" } };
}
```

`data.rows` holds one entry per index across the endpoint's `list` returns,
and `data.values` its single-valued returns. `render` also receives the tile's
options and `{ locale, slots }`.

The build bundles each widget, with everything it imports, into the one script
Initiative runs in a sandbox with no network, DOM or timers, and checks the
contract's size cap. A widget imports nothing at run time.

## Following a dashboard's dates

A widget never sees the dashboard it sits on. To narrow by date, its read
takes two `date` parameters, each one calendar day (`YYYY-MM-DD`, not a
`list`), and answers what falls between them:

```ts
params: {
  from: { type: "date", label: { en: "From" } },
  to: { type: "date", label: { en: "To" } },
},
```

A tile follows the dashboard's Date range by naming them in its binding's
`dates`. Initiative fills them on each call with the first and the last day
of the range the reader picked, whether it looks back (`last-30-days`) or
ahead (`next-8-weeks`). A bundled dashboard holds the Date range in its
`controls`, with the range it starts on:

```ts
dashboards: [{
  uid: "0123456789ABCD",
  public_id: "acme.due",
  name: "Coming up",
  controls: [{ type: "date_range", options: { range: "next-30-days" } }],
  widgets: [{ type: "due", binding: { endpoint_id: "due", dates: { first: "from", last: "to" } } }],
}],
```

A tile without `dates` never sees the range, so a read should answer
everything when the two are absent and leave windows to the dashboard. A
`date` return is a date column to a dashboard query over the read, which
`in_date_range` can follow too.
