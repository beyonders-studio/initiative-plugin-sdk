# Automation steps

A plug-in lists which of its endpoints are steps in Automations. An `emit` is a
trigger, a `read` a condition and a `write` an action. An endpoint that isn't
listed is never a step, so a read that only fills a menu stays out of sight.

Automations offers the steps of Beyonders Studio's own plug-ins. Other
publishers' steps aren't offered yet.

```ts
automations: {
  steps: {
    "issue-opened": {
      label: text("An issue is opened", "Ein Issue wird eröffnet", "Se abre una incidencia", "Un ticket est ouvert"),
      fields: [
        { key: "project", required: true, options_from: { endpoint: "list-projects", key: "ids", label_key: "names" } },
        { key: "author", label: ONLY_THESE_AUTHORS, list: true },
      ],
    },
    "edit-issue": {
      label: EDIT_AN_ISSUE,
      at_least_one: ["title", "state", "note"],
      fields: [
        { key: "project", from_above: [{ output: "project" }] },
        { key: "number", required: true, min: 1 },
        { key: "title" },
        { key: "state", options: [{ value: "open", label: OPEN }, { value: "closed", label: CLOSED }] },
        { key: "note", multiline: true },
      ],
    },
  },
},
```

Steps are keyed by endpoint and stand in the order written. `text` is a helper
of the plug-in's own that answers `{ en, de, es, fr }`.

## Design a step

- **One step does one thing to one kind of item.** Changes a person may want
  together are optional fields of one edit step, not a step each. Alternatives,
  such as setting stock to a number and adjusting it by a number, are two steps.
- **A field left off changes nothing.** The endpoint is not sent it.
- **An edit that fails partway is the endpoint's to handle.** Make one request
  to the vendor where the vendor allows it. Otherwise make the call safe to
  repeat, and refuse when any part failed.
- **A published step stays.** People's automations hold it, its results and its
  settings. Add to it, and don't remove a result or make a setting required.

## Fields

A field is one of the endpoint's params, by `key`, in the order of the form.
Every param the endpoint requires must be one. A trigger's fields are the
event's returns a person may narrow it by, and it runs when each one given
matches. Type, label and menu come from the endpoint unless the field says
otherwise.

| Term | For | |
|---|---|---|
| `label` | any | Words that fit the form better than the endpoint's. |
| `hint` | any | What leaving it blank means. |
| `required` | any | A person must fill it in. |
| `options` | any | The choices, each `{ value, label }`. Required for a `select`. |
| `min`, `max` | `int` | Limits. |
| `multiline` | `string` | Holds paragraphs. |
| `options_from` | triggers | The menu's source, as on a param. Its `needs` names fields of the step. |
| `list` | triggers | Several values may be given, and any of them matches. |
| `from_above` | conditions, actions | Results of earlier steps, by key, that fill it when it is blank. The first one found is used. Its `with` sends other params beside it. |
| `paired_with` | conditions, actions | Another field. Both are lists, filled in as rows of one value beside the other. |

A step's endpoint, and every read its menus come from, is `public`.
`at_least_one`, on the step, names optional fields of which one must be given.

## Two terms on a param

- `clearable: true` lets a caller send null, to empty what the param sets. The
  handler is handed the null. Initiative refuses null for any other param.
- `options_from.with` sends the source fixed values, each to a text or a select
  param, so one read serves several menus: `{ endpoint: "list-fields", key: "keys", with: { kind: "issue" } }`.

## Results and languages

A step hands on everything its endpoint returns except `unavailable`. Every
word of a step is written in English, German, Spanish and French, at most 120
characters each: its label and description, its fields and their options, and
the label of each result. `initiative-plugin-sdk build` refuses a step missing any.
