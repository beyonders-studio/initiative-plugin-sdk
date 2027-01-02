/**
 * The plug-in contract, as TypeScript.
 *
 * GENERATED from `manifest.contract.json` by `scripts/generate.mjs`. Do not
 * edit it: change the contract and run `npm run generate`.
 *
 * These are the enums, caps and character sets the bundled JSON Schema is built
 * from, and the shape of every object it defines, so this package's types
 * cannot describe a manifest the schema refuses, nor miss a term it allows.
 */

export type Feature = "actions" | "automations" | "dashboards" | "endpoints" | "fields" | "pages" | "parts" | "tool" | "widgets";
export const FEATURES: readonly Feature[] = ["actions", "automations", "dashboards", "endpoints", "fields", "pages", "parts", "tool", "widgets"];

export type Protocol = 1;
export const PROTOCOLS: readonly Protocol[] = [1];

export type Availability = "beta" | "none" | "operations";
export const AVAILABILITIES: readonly Availability[] = ["beta", "none", "operations"];

export type ConnectionScope = "interactive" | "static";
export const CONNECTION_SCOPES: readonly ConnectionScope[] = ["interactive", "static"];

export type FlowType = "oauth2";
export const FLOW_TYPES: readonly FlowType[] = ["oauth2"];

export type TokenType = "jwt_bearer";
export const TOKEN_TYPES: readonly TokenType[] = ["jwt_bearer"];

export type RevokeMethod = "github_grant" | "hook" | "rfc7009";
export const REVOKE_METHODS: readonly RevokeMethod[] = ["github_grant", "hook", "rfc7009"];

export type JwtAlgorithm = "ES256" | "RS256";
export const JWT_ALGORITHMS: readonly JwtAlgorithm[] = ["ES256", "RS256"];

export type FieldType = "bool" | "int" | "secret" | "select" | "string" | "url";
export const FIELD_TYPES: readonly FieldType[] = ["bool", "int", "secret", "select", "string", "url"];

export type VendorFieldType = "secret" | "string" | "url";
export const VENDOR_FIELD_TYPES: readonly VendorFieldType[] = ["secret", "string", "url"];

export type GithubPermissionLevel = "read" | "write";
export const GITHUB_PERMISSION_LEVELS: readonly GithubPermissionLevel[] = ["read", "write"];

export type GithubAppValue = "client_id" | "client_secret" | "id" | "pem" | "slug" | "webhook_secret";
export const GITHUB_APP_VALUES: readonly GithubAppValue[] = ["client_id", "client_secret", "id", "pem", "slug", "webhook_secret"];

export type WebhookScheme = "hmac_sha1" | "hmac_sha256";
export const WEBHOOK_SCHEMES: readonly WebhookScheme[] = ["hmac_sha1", "hmac_sha256"];

export type WebhookEncoding = "base64" | "hex";
export const WEBHOOK_ENCODINGS: readonly WebhookEncoding[] = ["base64", "hex"];

export type ParamType = "bool" | "date" | "datetime" | "int" | "select" | "string" | "url";
export const PARAM_TYPES: readonly ParamType[] = ["bool", "date", "datetime", "int", "select", "string", "url"];

export type ReturnValueType = "bool" | "date" | "datetime" | "int" | "string" | "url";
export const RETURN_VALUE_TYPES: readonly ReturnValueType[] = ["bool", "date", "datetime", "int", "string", "url"];

export type Direction = "emit" | "read" | "write";
export const DIRECTIONS: readonly Direction[] = ["emit", "read", "write"];

export type ActorKind = "installation" | "member";
export const ACTOR_KINDS: readonly ActorKind[] = ["installation", "member"];

export type Scope = "projects:read" | "projects:write" | "files:read" | "files:write" | "calendars:read" | "calendars:write" | "dashboards:read" | "dashboards:write" | "posts:read" | "posts:write" | "wikis:read" | "wikis:write" | "contacts:read" | "contacts:write" | "forms:read" | "forms:write" | "comments:read" | "comments:write" | "relationships:read" | "relationships:write" | "tags:read" | "tags:write" | "sharing:read" | "sharing:write" | "members:read" | "initiatives:read" | "initiatives:moderate" | "community:admin";
export const SCOPES: readonly Scope[] = ["projects:read", "projects:write", "files:read", "files:write", "calendars:read", "calendars:write", "dashboards:read", "dashboards:write", "posts:read", "posts:write", "wikis:read", "wikis:write", "contacts:read", "contacts:write", "forms:read", "forms:write", "comments:read", "comments:write", "relationships:read", "relationships:write", "tags:read", "tags:write", "sharing:read", "sharing:write", "members:read", "initiatives:read", "initiatives:moderate", "community:admin"];

export type SurfaceScope = "community" | "initiative";
export const SURFACE_SCOPES: readonly SurfaceScope[] = ["community", "initiative"];

export type PageCapability = "camera" | "clipboard-read" | "clipboard-write" | "display-capture" | "fullscreen" | "geolocation" | "microphone";
export const PAGE_CAPABILITIES: readonly PageCapability[] = ["camera", "clipboard-read", "clipboard-write", "display-capture", "fullscreen", "geolocation", "microphone"];

export type ItemKind = "task" | "calendar_event" | "post";
export const ITEM_KINDS: readonly ItemKind[] = ["task", "calendar_event", "post"];

export type FieldKind = "text" | "number" | "date" | "datetime" | "link" | "badge" | "scale" | "checkbox" | "url" | "currency" | "select" | "multi_select" | "user_reference";
export const FIELD_KINDS: readonly FieldKind[] = ["text", "number", "date", "datetime", "link", "badge", "scale", "checkbox", "url", "currency", "select", "multi_select", "user_reference"];

export type ToolFieldKind = "text" | "number" | "date" | "datetime" | "checkbox" | "url" | "currency" | "select" | "multi_select" | "user_reference" | "scale" | "counter" | "color";
export const TOOL_FIELD_KINDS: readonly ToolFieldKind[] = ["text", "number", "date", "datetime", "checkbox", "url", "currency", "select", "multi_select", "user_reference", "scale", "counter", "color"];

export type ToolIcon = "beaker" | "book" | "bookmark" | "box" | "briefcase" | "calendar" | "camera" | "chart-bar" | "chart-line" | "chart-pie" | "clipboard-list" | "clock" | "dice-5" | "file-text" | "flag" | "flask-conical" | "folder" | "gauge" | "gift" | "hammer" | "heart" | "hourglass" | "image" | "inbox" | "kanban" | "layers" | "leaf" | "lightbulb" | "list" | "list-checks" | "map" | "map-pin" | "message-square" | "notebook" | "package" | "palette" | "puzzle" | "receipt" | "rotate-ccw" | "shield" | "shopping-cart" | "star" | "table" | "tag" | "target" | "timer" | "trophy" | "user" | "users" | "wallet" | "wrench";
export const TOOL_ICONS: readonly ToolIcon[] = ["beaker", "book", "bookmark", "box", "briefcase", "calendar", "camera", "chart-bar", "chart-line", "chart-pie", "clipboard-list", "clock", "dice-5", "file-text", "flag", "flask-conical", "folder", "gauge", "gift", "hammer", "heart", "hourglass", "image", "inbox", "kanban", "layers", "leaf", "lightbulb", "list", "list-checks", "map", "map-pin", "message-square", "notebook", "package", "palette", "puzzle", "receipt", "rotate-ccw", "shield", "shopping-cart", "star", "table", "tag", "target", "timer", "trophy", "user", "users", "wallet", "wrench"];

export type ToolColumn = "id" | "initiative_id" | "name" | "position" | "created_at" | "updated_at" | "created_by" | "created_by_kind" | "deleted_at" | "deleted_by" | "deleted_by_kind" | "purge_at" | "archived_at" | "held_at" | "hold_id" | "listing_uid" | "listing_version" | "comments_enabled" | "comments_locked_at" | "actions" | "tableoid" | "xmin" | "cmin" | "xmax" | "cmax" | "ctid";
export const TOOL_COLUMNS: readonly ToolColumn[] = ["id", "initiative_id", "name", "position", "created_at", "updated_at", "created_by", "created_by_kind", "deleted_at", "deleted_by", "deleted_by_kind", "purge_at", "archived_at", "held_at", "hold_id", "listing_uid", "listing_version", "comments_enabled", "comments_locked_at", "actions", "tableoid", "xmin", "cmin", "xmax", "cmax", "ctid"];

export type ToolLayoutField = "name" | "created_by" | "created_at" | "updated_at" | "tags";
export const TOOL_LAYOUT_FIELDS: readonly ToolLayoutField[] = ["name", "created_by", "created_at", "updated_at", "tags"];

export type ToolSortField = "name" | "created_at" | "updated_at";
export const TOOL_SORT_FIELDS: readonly ToolSortField[] = ["name", "created_at", "updated_at"];

export type ToolListKind = "grid" | "masonry" | "rows" | "table";
export const TOOL_LIST_KINDS: readonly ToolListKind[] = ["grid", "masonry", "rows", "table"];

export type ToolDetailPart = "byline" | "notice" | "actions" | "relations" | "comments";
export const TOOL_DETAIL_PARTS: readonly ToolDetailPart[] = ["byline", "notice", "actions", "relations", "comments"];

export type FieldDisplay = "number" | "stars" | "bar" | "clock";
export const FIELD_DISPLAYS: readonly FieldDisplay[] = ["number", "stars", "bar", "clock"];

export type SortDir = "asc" | "desc";
export const SORT_DIRS: readonly SortDir[] = ["asc", "desc"];

export type Tone = "accent" | "positive" | "negative" | "warning" | "neutral" | "muted";
export const TONES: readonly Tone[] = ["accent", "positive", "negative", "warning", "neutral", "muted"];

export type SettingType = "string";
export const SETTING_TYPES: readonly SettingType[] = ["string"];

export type SettingAssignment = "community_name";
export const SETTING_ASSIGNMENTS: readonly SettingAssignment[] = ["community_name"];

export type ListingKind = "plugin" | "dashboard";
export const LISTING_KINDS: readonly ListingKind[] = ["plugin", "dashboard"];

export type HttpMethod = "DELETE" | "GET" | "PATCH" | "POST" | "PUT";
export const HTTP_METHODS: readonly HttpMethod[] = ["DELETE", "GET", "PATCH", "POST", "PUT"];

export type PageLimit = "refuse" | "truncate";
export const PAGE_LIMITS: readonly PageLimit[] = ["refuse", "truncate"];

export type StatusRange = "2xx" | "3xx" | "4xx" | "5xx";
export const STATUS_RANGES: readonly StatusRange[] = ["2xx", "3xx", "4xx", "5xx"];

export type ConnectionState = "ok" | "removed" | "suspended" | "unavailable";
export const CONNECTION_STATES: readonly ConnectionState[] = ["ok", "removed", "suspended", "unavailable"];

export type PlatformCode = "invalid" | "mapping-failed" | "not-authorized" | "not-found" | "range-too-large";
export const PLATFORM_CODES: readonly PlatformCode[] = ["invalid", "mapping-failed", "not-authorized", "not-found", "range-too-large"];

export type StepLanguage = "en" | "de" | "es" | "fr";
export const STEP_LANGUAGES: readonly StepLanguage[] = ["en", "de", "es", "fr"];

/** Every cap the platform enforces, by the name the contract gives it. */
export const CAPS = {
  connections: 20,
  fieldsPerConnection: 12,
  setupSteps: 8,
  setupQuestions: 64,
  setupOptions: 50,
  setupTextLength: 1000,
  vendorFields: 12,
  vendorChecks: 12,
  githubAppPermissions: 100,
  githubAppEvents: 100,
  flowScopes: 24,
  authorizeParams: 12,
  tokenLifetimeSeconds: 600,
  selectOptions: 24,
  optionValueLength: 64,
  accessHintScopes: 24,
  requiresTerms: 10,
  widgets: 32,
  widgetEndpoints: 8,
  endpoints: 64,
  paramsPerEndpoint: 12,
  returnsPerEndpoint: 24,
  pages: 12,
  pageCapabilities: 8,
  fields: 32,
  parts: 16,
  actions: 16,
  toolFields: 32,
  toolItems: 4,
  toolActions: 16,
  toolChecks: 8,
  permissions: 16,
  partNodes: 50,
  partDepth: 4,
  facetsPerField: 4,
  valuesPerFacet: 12,
  propertyKeyLength: 64,
  propertyValueBytes: 8192,
  propertyLookupLength: 255,
  propertyKeysPerObject: 32,
  propertyBytesPerObject: 65536,
  installPropertyKeys: 256,
  installPropertyBytes: 1048576,
  writeTargets: 100,
  partsPlacedPerItem: 3,
  settings: 16,
  uniqueSettingValueLength: 16,
  helpLength: 2000,
  bundledDashboards: 8,
  dashboardWidgets: 50,
  dashboardGridColumns: 12,
  dashboardBindingParams: 12,
  dashboardWidgetOptions: 12,
  dashboardQueryLength: 20000,
  dashboardControls: 1,
  controlPickLength: 40,
  identifierLength: 64,
  toolKeyLength: 17,
  layoutNodes: 300,
  layoutDepth: 6,
  layoutBytes: 65536,
  layoutTitleLength: 100,
  layoutPresets: 20,
  presetSorts: 4,
  slugLength: 64,
  previewItems: 8,
  previewFields: 4,
  publicIdLength: 120,
  pathLength: 200,
  endpointIdLength: 200,
  nameLength: 255,
  labelLength: 120,
  hintLength: 120,
  descriptionLength: 500,
  paramValueLength: 2000,
  uidLength: 14,
  textLength: 120,
  locales: 40,
  cacheTtlSeconds: 86400,
  moduleSourceBytes: 65536,
  sampleDataBytes: 32768,
  serviceDefinitionBytes: 524288,
  versionLength: 32,
  publisherNameLength: 120,
  urlLength: 300,
  localeTagLength: 12,
  widgetDescriptionLength: 400,
  widgetOptions: 12,
  valuesPerOption: 24,
  identityKeyParts: 4,
  stepSources: 4,
  pluginScopes: 24,
  schedules: 8,
  scheduleMinMinutes: 5,
  scheduleMaxMinutes: 1440,
  scheduleEveryLength: 5,
  hosts: 8,
  hostLength: 253,
  steps: 3,
  maxPages: 10,
  perPage: 100,
  requestQuery: 24,
  requestHeaders: 12,
  errorRules: 12,
  unavailableCodes: 12,
  webhookEvents: 32,
  webhookStatuses: 12,
  healthStates: 12,
  statusCode: 599,
  expressionLength: 16384,
  graphqlLength: 16384,
  expressionTimeMs: 1000,
  expressionDepth: 500,
  expressionOutputBytes: 1048576,
  minimumAgeRegions: 64,
  minimumAgeYears: 21,
} as const;

/** The character sets ids and paths are drawn from. */
export const CHARSETS = {
  identifier: "-0123456789_abcdefghijklmnopqrstuvwxyz",
  namespacedId: "-.0123456789_abcdefghijklmnopqrstuvwxyz",
  publicId: "-.0123456789_abcdefghijklmnopqrstuvwxyz",
  uid: "0123456789ABCDEFGHJKMNPQRSTVWXYZ",
  path: "-./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz",
  headerName: "-0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
  fieldPath: "-.0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz",
  localeTag: "-ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
  version: "0123456789.-+abcdefghijklmnopqrstuvwxyz",
  artwork: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/._-",
  queryName: "-.0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ[]_abcdefghijklmnopqrstuvwxyz~",
  propertyKey: "._0123456789abcdefghijklmnopqrstuvwxyz",
  uniqueSettingValue: "0123456789abcdefghijklmnopqrstuvwxyz",
  toolKey: "_0123456789abcdefghijklmnopqrstuvwxyz",
  slug: "0123456789abcdefghijklmnopqrstuvwxyz",
} as const;

/**
 * Every field the contract declares, by the object that owns it.
 *
 * The inventory the platform holds its normalizer to, exported so a consumer
 * can enumerate what a manifest may carry without parsing the schema.
 */
export const FIELDS = {
  requires: ["all_of", "any_of"],
  accessHint: ["api", "scopes"],
  connectionField: ["key", "type", "required", "label", "description", "options", "managed"],
  vendor: ["label", "fields", "setup", "check"],
  vendorField: ["key", "type", "required", "label"],
  vendorCheck: ["request", "sign", "auth", "expect"],
  vendorCheckRequest: ["method", "url", "query", "headers", "body"],
  vendorCheckSigning: ["iss", "key", "alg", "lifetime"],
  vendorCheckRule: ["status", "holds", "fields", "message", "shows"],
  githubAppManifestSetup: ["kind", "app", "values"],
  githubAppManifest: ["name", "url", "public", "default_permissions", "default_events"],
  optionsSource: ["endpoint", "key", "label_key", "needs", "with"],
  endpointParam: ["key", "type", "required", "label", "options", "options_from", "list", "clearable"],
  endpointReturn: ["key", "type", "label", "list", "of"],
  connection: ["id", "scope", "label", "fields", "flow", "after_connect", "token", "access_hint", "health", "setup", "summary", "lend", "borrow"],
  connectionBorrow: ["plugin", "connection"],
  connectionFlow: ["type", "authorize_url", "token_url", "client_id", "client_secret", "scopes", "pkce", "authorize_params", "install_url", "after_connect", "revoke", "revoke_url"],
  connectionToken: ["type", "exchange_url", "exchange_body", "iss", "key", "alg", "lifetime"],
  webhooks: ["verify", "dedup", "route", "events", "status"],
  webhookVerify: ["scheme", "header", "prefix", "encoding", "secret"],
  webhookRoute: ["path", "header", "connection", "field"],
  schedule: ["id", "every", "endpoint", "params", "write"],
  endpoint: ["id", "label", "description", "returns", "group", "needs_subject", "direction", "params", "actors", "permission", "public", "requires", "cache_ttl_seconds", "identity", "unavailable", "request", "steps", "map", "errors"],
  widget: ["id", "meta", "module_source", "endpoints", "sample_data", "requires"],
  page: ["id", "path", "name", "scopes", "permission", "capabilities", "requires"],
  field: ["key", "name", "kind", "list", "on", "description", "tone", "currency", "options", "states", "actions", "permission", "requires"],
  fieldOption: ["value", "label", "color"],
  stateFacet: ["name", "values"],
  stateValue: ["label", "tone"],
  sectionNode: ["type", "props", "children"],
  stackNode: ["type", "props", "children"],
  fieldNode: ["type", "props"],
  valueNode: ["type", "props"],
  textNode: ["type", "props"],
  buttonNode: ["type", "props"],
  part: ["id", "name", "on", "tree", "description", "permission", "requires"],
  action: ["id", "name", "endpoint", "params", "write", "on", "confirm", "menu", "permission", "requires"],
  automations: ["steps"],
  automationStep: ["endpoint", "label", "description", "fields", "at_least_one"],
  automationField: ["key", "label", "hint", "required", "options", "options_from", "list", "min", "max", "multiline", "paired_with", "from_above"],
  automationOption: ["value", "label"],
  stepSource: ["output", "with"],
  tool: ["key", "name", "instance_name", "icon", "fields", "checks", "layouts", "items", "actions"],
  toolField: ["key", "name", "kind", "currency", "options", "default", "required", "counter"],
  toolCounter: ["min", "max", "step", "initial"],
  toolItem: ["key", "name", "parent", "fields", "checks", "layouts", "open_while"],
  toolOpenWhile: ["field", "below", "at_most", "above", "at_least", "equals", "not_equals", "is", "in", "not_passed"],
  toolCheck: ["field", "below", "at_most", "above", "at_least", "equals", "not_equals"],
  toolAction: ["id", "name", "on", "params", "write", "confirm", "icon"],
  toolChange: ["set", "items"],
  toolItemChange: ["id", "set"],
  toolLayouts: ["lists", "detail"],
  toolListLayout: ["kind", "card", "columns", "displays", "presets"],
  toolDisplayFrom: ["from"],
  layoutPreset: ["slug", "name", "sort"],
  layoutPresetSort: ["field", "dir"],
  toolDetailLayout: ["header", "main", "side"],
  layoutCard: ["type", "props", "children"],
  layoutCardProps: ["tint"],
  layoutCardStack: ["type", "props", "children"],
  layoutStackProps: ["direction", "gap", "wrap", "align", "tone"],
  layoutCardField: ["type", "props"],
  layoutFieldProps: ["field"],
  layoutProperties: ["type"],
  layoutItems: ["type", "props"],
  layoutItemsProps: ["item", "fields", "limit", "tint"],
  layoutDetailStack: ["type", "props", "children"],
  layoutSection: ["type", "props", "children"],
  layoutSectionProps: ["title", "collapsed"],
  layoutDetailField: ["type", "props"],
  layoutDetailFieldProps: ["field", "required"],
  layoutOwnPart: ["type"],
  permission: ["id", "name", "level", "members"],
  change: ["set", "upsert", "remove"],
  targetedChange: ["target", "set", "upsert", "remove"],
  listElement: ["ref", "value", "url", "text", "tone", "max", "state"],
  setting: ["key", "type", "label", "description", "suffix", "unique", "assigned"],
  bundledDashboard: ["uid", "public_id", "name", "description", "layout", "widgets", "controls"],
  bundledDashboardControl: ["id", "type", "options"],
  bundledDashboardWidget: ["id", "type", "title", "grid", "options", "binding"],
  endpointIdentity: ["kind", "key"],
  vendorAuth: ["header", "prefix"],
  vendorRequest: ["method", "url", "query", "headers", "body", "graphql", "connection", "paging"],
  graphqlRequest: ["query", "variables"],
  actorConnections: ["member", "installation"],
  requestStep: ["name", "request"],
  pageNumberPaging: ["kind", "page_param", "per_page_param", "per_page", "items", "max_pages", "on_limit"],
  linkHeaderPaging: ["kind", "items", "max_pages", "on_limit"],
  cursorPaging: ["kind", "next", "more", "param", "variable", "items", "max_pages", "on_limit"],
  errorRule: ["status", "when", "code"],
  afterConnect: ["request", "steps", "map", "refuse_when", "code"],
  connectionHealth: ["request", "every", "states"],
  healthState: ["status", "when", "state"],
  webhookEvent: ["when", "emit", "map", "write"],
  webhookStatus: ["when", "connection", "state"],
  manifest: ["plugin_kind", "service", "tool", "features", "default_name", "minimum_age", "min_plugin_api", "availability", "hosts", "auth", "scopes", "vendor", "connections", "webhooks", "email", "schedules", "endpoints", "community_summary", "widgets", "pages", "sign_in", "dashboards", "fields", "parts", "actions", "automations", "settings", "permissions", "help"],
} as const;

export type Identifier = string;

/**
 * A route on the plug-in's own service, never an address. The deployment joins
 * it to the base URL its registration supplies.
 */
export type Path = string;

/**
 * Localized text, keyed by language tag. At least one usable entry; the
 * platform falls back to the reader's language, then to any entry. Values
 * should be strings: text longer than 120 characters is truncated, and an entry
 * that is not a string, is not a language tag, or falls past the first 40 is
 * ignored rather than refused.
 */
export type LocalizedText = Record<string, string>;

/**
 * Connection ids that must hold a value before this is offered. Exactly one of
 * 'all_of' or 'any_of'; each id must name a connection this manifest declares.
 * Absent means always available.
 */
export interface Requires {
  all_of?: Identifier[];
  any_of?: Identifier[];
}

/**
 * What the credential will be used for. Display-only: it is shown beside the
 * form so an admin can mint a minimal credential, and no other system's
 * permissions are enforced from it.
 */
export interface AccessHint {
  api?: string;
  scopes?: string[];
}

export interface ConnectionField {
  key: Identifier;
  type: FieldType;
  required?: boolean;
  label: LocalizedText;
  /**
   * A line under the label.
   */
  description?: LocalizedText;
  /**
   * Required when type is 'select'.
   */
  options?: string[];
  /**
   * Returned by the plug-in's after_connect hook, when a flow finishes or when
   * an admin saves a connection that declares 'after_connect'; it is not typed
   * into the settings form.
   */
  managed?: boolean;
}

/**
 * What an operator supplies once per deployment for the vendor's own client:
 * its id, its secret, its signing key. Declared here and never valued here: the
 * values are entered on the deployment, or written there by the vendor's own
 * setup flow, and referenced from a connection's flow or token as
 * '{vendor.<key>}'.
 */
export interface Vendor {
  /**
   * What the vendor client is called, for the operator's form.
   */
  label?: LocalizedText;
  fields: VendorField[];
  /**
   * How the vendor's client can be made for a deployment by the vendor itself,
   * rather than registered by hand. Absent: the operator enters every value.
   */
  setup?: VendorSetup;
  /**
   * How Initiative asks the vendor, when an operator saves the vendor values,
   * whether they name one client it knows. Absent: the values are saved as they
   * are typed.
   */
  check?: VendorCheck;
}

export interface VendorField {
  key: Identifier;
  /**
   * A 'secret' is written once and never shown again.
   */
  type: VendorFieldType;
  /**
   * The plug-in is not live on a deployment until every required value is set.
   */
  required?: boolean;
  label: LocalizedText;
}

/**
 * A call Initiative makes to the vendor when an operator saves the vendor
 * values, before they are written, to learn whether they name one client the
 * vendor knows. An answer an 'expect' row refuses keeps the values from being
 * written: the operator's form marks that row's fields and shows its message.
 * When the vendor cannot be reached, an expression fails, or the answer is not
 * 2xx and no row applies to it, the values are written and the form says the
 * check could not run. It runs when a save sets a vendor value the check reads,
 * as typed on the form or written by the vendor's setup.
 */
export interface VendorCheck {
  request: VendorCheckRequest;
  sign?: VendorCheckSigning;
  /**
   * How the signed JWT is put on the request. Absent: 'Authorization: Bearer
   * <jwt>'. Only beside 'sign'.
   */
  auth?: VendorAuth;
  /**
   * Tried in order. A row applies to an answer its 'status' matches and refuses
   * it when its 'holds' does not answer true; the first row that refuses
   * decides. An answer no row refuses is accepted.
   */
  expect: VendorCheckRule[];
}

/**
 * The call a vendor check makes: https, and on one of the plug-in's hosts when
 * it names hosts. It carries no connection's credential: with 'sign', the
 * check's own signed JWT, and otherwise none.
 */
export interface VendorCheckRequest {
  method: HttpMethod;
  /**
   * The address, as an expression answering a string. Query parameters may be
   * written into it or given in 'query'.
   */
  url: Expression;
  /**
   * Query parameters by name, each an expression. One answering null or nothing
   * is left out, and a list repeats the parameter once per value.
   */
  query?: Record<string, Expression>;
  /**
   * Headers by name, each an expression answering a string; one answering null
   * or nothing is left out. Never the header the signed JWT is put in.
   */
  headers?: Record<string, Expression>;
  /**
   * The JSON body, as an expression.
   */
  body?: Expression;
}

/**
 * A JWT Initiative signs with a vendor value and sends as the check's
 * credential, for a vendor that knows its client by such a JWT. Nothing is
 * exchanged: the JWT itself is put on the request.
 */
export interface VendorCheckSigning {
  /**
   * The JWT's issuer, normally a vendor value such as '{vendor.app_id}'. May
   * name vendor values as '{vendor.<key>}'.
   */
  iss: string;
  /**
   * The signing key, as one secret vendor value: '{vendor.private_key}'. A PEM
   * private key.
   */
  key: string;
  alg?: JwtAlgorithm;
  /**
   * How long the signed JWT lives, in seconds.
   */
  lifetime?: number;
}

/**
 * One thing a vendor check's answer must show, and which vendor values are
 * wrong when it does not.
 */
export interface VendorCheckRule {
  /**
   * The answers the row applies to. Absent: '2xx'.
   */
  status?: StatusMatch;
  /**
   * Must answer true for the answer to pass this row. Reads the answer as
   * 'response' and the non-secret values being saved as 'vendor'. 'false'
   * refuses every answer the row applies to.
   */
  holds: Expression;
  /**
   * The vendor fields that are wrong when the row refuses. The form marks them.
   */
  fields: Identifier[];
  /**
   * What the operator is told when the row refuses.
   */
  message: LocalizedText;
  /**
   * A short text the form shows beside the message when the row refuses, such
   * as the value the vendor holds instead. Reads what 'holds' reads. An answer
   * that is not a string shows nothing.
   */
  shows?: Expression;
}

/**
 * A flow at the vendor that creates the vendor's client and answers with its
 * values. Initiative runs it from the operator's browser and writes what the
 * vendor answers into the deployment's vendor values, so none is typed or
 * copied. One member per flow, told apart by 'kind'.
 */
export type VendorSetup = GithubAppManifestSetup;

/**
 * A GitHub App created from a manifest (GitHub's app manifest flow). The
 * operator confirms it on GitHub, and Initiative exchanges the code GitHub
 * returns for the new app's values. Initiative fills in every address itself
 * (the callback, setup, webhook and redirect URLs), so the manifest names none.
 */
export interface GithubAppManifestSetup {
  kind: "github_app_manifest";
  app: GithubAppManifest;
  /**
   * Which vendor value each of GitHub's answers is written to: one of this
   * plug-in's vendor field keys to one field of GitHub's manifest-conversion
   * response. Every key must be a field of the vendor block, each response
   * field is written at most once, and 'client_secret', 'pem' and
   * 'webhook_secret' are written only to a 'secret' field.
   */
  values: Record<string, GithubAppValue>;
}

/**
 * What GitHub is asked to create: the parts of a GitHub App manifest a plug-in
 * decides.
 */
export interface GithubAppManifest {
  /**
   * The name GitHub offers for the new app. The operator may change it on
   * GitHub, where an app's name is unique.
   */
  name: string;
  /**
   * The app's homepage, https.
   */
  url: string;
  /**
   * Any GitHub account may install the new app. Absent: only the account that
   * owns it.
   */
  public?: boolean;
  /**
   * The permissions the app is created with, by GitHub's name for each, such as
   * 'issues'. At most 100.
   */
  default_permissions?: Record<string, GithubPermissionLevel>;
  /**
   * The webhook events the app subscribes to, by GitHub's name for each, such
   * as 'issues'. GitHub accepts an event only beside a permission that covers
   * it. At most 100.
   */
  default_events?: Identifier[];
}

/**
 * Where this parameter's values come from when only the plug-in can know them.
 * Names a read endpoint in THIS manifest and which of its returns holds the
 * values; a consumer building a form asks the deployment to resolve it rather
 * than showing a text box. For everything a manifest cannot list because the
 * answer differs per install and changes after it — a repository, a channel, a
 * board, a project. `options` is the other case: a set that is the same on
 * every deployment forever. Declaring values, not a control: what to draw is
 * still the consumer's. Resolution is server-side, inherits the source
 * endpoint's `requires` and `cache_ttl_seconds`, and a source that cannot be
 * resolved leaves the parameter enterable rather than unusable.
 */
export interface OptionsSource {
  /**
   * A read endpoint this same manifest declares. Not another plug-in's: reading
   * across plug-ins has no consent story, and an id from elsewhere is refused
   * on publish.
   */
  endpoint: NamespacedId;
  /**
   * Which of that endpoint's returns holds the values. Must be one it declares,
   * and a list: a menu comes from a column of values, not from one.
   */
  key: Identifier;
  /**
   * Optional. A second return, parallel to `key`, holding what a person reads —
   * a board's title beside its opaque id. Absent means the value is its own
   * label.
   */
  label_key?: Identifier;
  /**
   * Optional. What to send that endpoint, written as one of ITS parameter names
   * to one of THIS endpoint's. A repository's labels, a board's fields, a
   * field's values — past the first source in a form, most of them answer
   * differently depending on what has been chosen already, and a source that
   * could not be told a sibling's answer could only ever offer the whole
   * account's worth. Every named sibling must be a parameter this endpoint
   * declares, and none of them this one. Until all of them have a value the
   * source is not called and the parameter stays enterable, exactly as for a
   * source that will not resolve.
   */
  needs?: Record<string, Identifier>;
  /**
   * Optional. Values that endpoint is always sent, by ITS parameter names,
   * beside what 'needs' sends: one read listing a kind of thing serves each
   * parameter that wants one kind of it. Each must be a single 'string' or
   * 'select' parameter it takes, and not one 'needs' also sends.
   */
  with?: Record<string, string>;
}

export interface EndpointParam {
  key: Identifier;
  /**
   * What the value is: 'string' text; 'int' a whole number; 'bool' true or
   * false; 'date' a calendar day, 'YYYY-MM-DD'; 'datetime' an ISO 8601 date and
   * time with its offset; 'url' an address; 'select' one of 'options'. Two
   * 'date' parameters can take a dashboard's dates: see a bundled dashboard
   * tile's 'dates'.
   */
  type: ParamType;
  required?: boolean;
  label: LocalizedText;
  /**
   * Required when type is 'select'. The values themselves — a consumer that
   * shows a menu writes its own words for them.
   */
  options?: string[];
  options_from?: OptionsSource;
  /**
   * Several values rather than one. Cardinality is a fact about the value, so
   * it is yours; what to draw for it is the consumer's. Without it, a plug-in
   * wanting several of something declares a string and documents a comma —
   * which nothing downstream can validate or complete.
   */
  list?: boolean;
  /**
   * An optional parameter a caller may send as null, to empty what it sets. The
   * endpoint is handed the null; left out, it changes nothing. Null is refused
   * for every other parameter.
   */
  clearable?: boolean;
}

export interface EndpointReturn {
  key: Identifier;
  /**
   * The parameter vocabulary minus 'select', because a select is a control and
   * the value behind one is a string.
   */
  type: ReturnValueType;
  label?: LocalizedText;
  /**
   * Several values rather than one. It matters to a consumer with somewhere to
   * put exactly one — a form field, a tile's number — which is why it is a flag
   * rather than a second set of types.
   */
  list?: boolean;
  /**
   * Another return of this same endpoint that this one is counted against:
   * 'used' of 'allowed', so a consumer can draw the pair as one measure. Both
   * must be single 'int' returns, and a return is never counted against itself.
   * The other return answering null means there is no ceiling, and the figure
   * stands alone. Absent: a figure in its own right — a balance, a tally, a
   * date it resets.
   */
  of?: Identifier;
}

export interface Connection {
  id: Identifier;
  /**
   * Who the credential belongs to. 'static' is one credential the whole
   * community uses; 'interactive' is each member's own account at a vendor that
   * authorizes people. It does not say how the credential is obtained: a static
   * connection with a 'flow' is still one credential for the whole community,
   * run by an admin through the vendor's own pages rather than typed into a
   * form. An interactive connection always declares a 'flow'.
   */
  scope: ConnectionScope;
  label: LocalizedText;
  /**
   * Without a 'flow', what an admin types, and the managed values its
   * 'after_connect' returns. With one, only the values the plug-in's
   * after_connect hook returns, and every field is 'managed'. The tokens a flow
   * obtains are held apart from these, under reserved keys the plug-in never
   * declares.
   */
  fields: ConnectionField[];
  /**
   * How the connection is established. Initiative runs it: the redirect, the
   * code exchange, refreshing and revoking. The plug-in never holds the vendor
   * client's secret or a refresh token.
   */
  flow?: ConnectionFlow;
  /**
   * Static connections without a 'flow', container plug-ins only. True: when an
   * admin saves the connection, Initiative sends what they typed to the
   * plug-in's after_connect hook before storing anything, and stores it with
   * the managed values and account label the hook answers; when the hook
   * refuses, nothing is stored. When the connection is cleared or replaced,
   * Initiative sends the plug-in's revoke hook with the values it held, so it
   * can remove what it made at the vendor.
   */
  after_connect?: boolean;
  /**
   * How a usable access token is got for this connection. Absent: the tokens
   * the flow stored, refreshed as needed. Static connections only.
   */
  token?: ConnectionToken;
  access_hint?: AccessHint;
  health?: ConnectionHealth;
  /**
   * Static connections, container plug-ins only: the connection may have a
   * setup to go through, which the plug-in's setup hook describes and
   * Initiative draws as a wizard in its own dialog over the plug-in's settings.
   * Once the connection is made (saved and checked, or a flow completed),
   * Initiative asks the hook what to set up, and opens the wizard when it
   * answers steps: each step's title and text, each question as a choice with
   * its suggestion selected, Back and Next, and the hook's 'submit' on the last
   * step's button. While the connection is connected, Initiative asks again
   * whenever it draws the connection, and while there are steps it shows a
   * button bearing 'label' that opens the wizard. Submitting sends the hook the
   * answers to the questions that wizard asked; a refusal's message shows in
   * the wizard, and success closes it. Only people who may manage the
   * connection see any of it. An answer holds at most 8 steps, 64 questions in
   * all and 50 options a question.
   */
  setup?: {
    /**
     * What the button that opens the setup says.
     */
    label: LocalizedText;
  };
  /**
   * A read endpoint whose declared returns describe the connection, named as
   * 'community_summary' names one and held to the same rules: a read, with
   * returns, and no parameter somebody has to answer. Wherever Initiative shows
   * the connection while it is connected, it reads the endpoint as the
   * installation and draws each return under its label beneath the connection,
   * as it draws the community summary's. It reads it again when the
   * connection's setup is submitted.
   */
  summary?: NamespacedId;
  /**
   * Static connections only. True: another plug-in of the same publisher (the
   * public id before its first '.') may use this connection through a
   * connection of its own that names it in 'borrow', once the community lets
   * that plug-in call this one ('plugins:<this public id>'). It is handed this
   * connection's access token and non-secret values, so it reaches whatever the
   * credential reaches. The connection itself, its flow, its refreshing and its
   * webhook routing stay this plug-in's.
   */
  lend?: boolean;
  /**
   * Another plug-in's connection this one uses in place of a credential of its
   * own.
   */
  borrow?: ConnectionBorrow;
}

/**
 * Another plug-in's static connection that one of this plug-in's uses in place
 * of a credential of its own. Container plug-ins only, on a static connection
 * that declares no flow, token or health, whose fields are all managed and
 * which sets 'after_connect'. The other plug-in is the same publisher's, its
 * connection declares 'lend', and 'service.scopes' asks for 'plugins:<plugin>'.
 * Connecting it sends the after_connect hook the lent connection's non-secret
 * values and its access token, and stores what the hook answers along with the
 * lent connection's values as they were. A token asked for it is the lent
 * connection's, refreshed by Initiative, while the lent connection still holds
 * those values. Once they change, the other plug-in is uninstalled or switched
 * off, or the community stops letting this one call it, asking is refused until
 * an admin connects it again.
 */
export interface ConnectionBorrow {
  /**
   * The lending plug-in's public id.
   */
  plugin: string;
  /**
   * The id of the connection it lends.
   */
  connection: Identifier;
}

/**
 * An OAuth 2.0 authorization code flow (RFC 6749 §4.1) that Initiative runs for
 * a connection, with the redirect addresses the deployment publishes.
 */
export interface ConnectionFlow {
  type: FlowType;
  /**
   * The vendor's authorization endpoint, https. May name a vendor value as
   * '{vendor.<key>}', one of this connection's own fields as '{<key>}', and one
   * of the plug-in's settings as '{settings.<key>}'. The host is the plug-in's
   * own, except that it may begin with one value that fills a '*.' host it
   * calls, as in 'https://{settings.shop}.myshopify.com/admin/oauth/authorize',
   * or the address may begin with one 'hosts' names, as in
   * '{connections.server.address}/oauth/authorize'. While it names a setting
   * that holds nothing yet, Connect opens 'install_url' instead, where the
   * vendor's own install fills it in.
   */
  authorize_url: string;
  /**
   * The vendor's token endpoint, https. May name a vendor value as
   * '{vendor.<key>}', one of this connection's own fields as '{<key>}', and one
   * of the plug-in's settings as '{settings.<key>}'. The host is the plug-in's
   * own, except that it may begin with one value that fills a '*.' host it
   * calls, as in 'https://{settings.shop}.myshopify.com/admin/oauth/authorize',
   * or the address may begin with one 'hosts' names, as in
   * '{connections.server.address}/oauth/authorize'.
   */
  token_url: string;
  /**
   * The vendor client's id, normally '{vendor.client_id}'. May name a vendor
   * value as '{vendor.<key>}', one of this connection's own fields as
   * '{<key>}', and a field of a static connection with no flow as
   * '{connections.<id>.<field>}', for a client each community makes at its own
   * server.
   */
  client_id: string;
  /**
   * The name of the value holding the vendor client's secret: one vendor value,
   * '{vendor.client_secret}', one of this connection's own fields, '{<key>}',
   * or a field of a static connection with no flow,
   * '{connections.<id>.<field>}'. Absent for a public client.
   */
  client_secret?: string;
  /**
   * The vendor scopes asked for, sent space-separated.
   */
  scopes?: string[];
  /**
   * Send an S256 code challenge (RFC 7636).
   */
  pkce?: boolean;
  /**
   * Extra query parameters for the authorization request. May name a vendor
   * value as '{vendor.<key>}', one of this connection's own fields as
   * '{<key>}', and one of the plug-in's settings as '{settings.<key>}'.
   */
  authorize_params?: Record<string, string>;
  /**
   * Static connections only. The vendor's install page, for a connection an
   * organization installs. The person signs in first, and after_connect runs
   * with no installation_id: it answers the installations the person controls
   * as choices, and the install page opens when there are none. The vendor then
   * returns to the setup address with the installation's id, and one more
   * authorization trip follows so the plug-in can check who installed it.
   * Requires 'after_connect'. May name a vendor value as '{vendor.<key>}', one
   * of this connection's own fields as '{<key>}', and one of the plug-in's
   * settings as '{settings.<key>}'. The host is the plug-in's own, except that
   * it may begin with one value that fills a '*.' host it calls, as in
   * 'https://{settings.shop}.myshopify.com/admin/oauth/authorize', or the
   * address may begin with one 'hosts' names, as in
   * '{connections.server.address}/oauth/authorize'.
   */
  install_url?: string;
  /**
   * What runs once the code is exchanged, with the fresh access token, to learn
   * the connection's managed values and an account label, the accounts the
   * person picks from, or to refuse it. A container plug-in sets true, and
   * Initiative calls its after_connect hook; a declarative plug-in gives the
   * call and its mapping.
   */
  after_connect?: boolean | AfterConnect;
  /**
   * How a grant is ended at the vendor when the connection ends: 'rfc7009'
   * posts to 'revoke_url' with the client's credentials; 'github_grant' sends
   * DELETE to 'revoke_url' (GitHub's 'Delete an app authorization') with the
   * client's credentials as HTTP Basic auth and the access token in the JSON
   * body as 'access_token'; 'hook' calls the plug-in's revoke hook with the
   * tokens, so a container plug-in's only. Absent: the tokens are deleted and
   * nothing is sent.
   */
  revoke?: RevokeMethod;
  /**
   * The vendor's revocation endpoint: RFC 7009's for 'rfc7009', or GitHub's
   * grant address
   * (https://api.github.com/applications/{vendor.client_id}/grant) for
   * 'github_grant'. Required when 'revoke' is either. May name a vendor value
   * as '{vendor.<key>}' and one of this connection's own fields as '{<key>}'.
   * The host is the plug-in's own, except that it may begin with one value that
   * fills a '*.' host it calls.
   */
  revoke_url?: string;
}

/**
 * An access token minted on demand rather than stored: Initiative signs a JWT
 * with the vendor key and exchanges it, and caches the answer until shortly
 * before it expires.
 */
export interface ConnectionToken {
  type: TokenType;
  /**
   * Where the signed JWT is posted, https. The answer's 'token' (or
   * 'access_token') and 'expires_at' (or 'expires_in') are read. May name a
   * vendor value as '{vendor.<key>}' and one of this connection's own fields as
   * '{<key>}'. The host is the plug-in's own, except that it may begin with one
   * value that fills a '*.' host it calls.
   */
  exchange_url: string;
  /**
   * A JSON body posted with the signed JWT, such as the narrower permissions a
   * token is asked for. Absent: none. A string anywhere in it may name a vendor
   * value as '{vendor.<key>}' and one of this connection's own fields as
   * '{<key>}'. Or an expression answering the body, which reads only
   * 'connection': this connection's own non-secret fields by key, its managed
   * values included, as 'after_connect' stored them. A body that names a vendor
   * value is written as an object. An answer that is not an object fails the
   * token request, so the connection cannot be used until the expression
   * answers one.
   */
  exchange_body?: Record<string, unknown> | Expression;
  /**
   * The JWT's issuer, normally '{vendor.app_id}'. May name a vendor value as
   * '{vendor.<key>}' and one of this connection's own fields as '{<key>}'.
   */
  iss: string;
  /**
   * The name of the value holding the signing key, a PEM private key: one
   * vendor value, '{vendor.private_key}', or one of this connection's own
   * fields, '{<key>}'.
   */
  key: string;
  alg?: JwtAlgorithm;
  /**
   * How long the signed JWT lives, in seconds.
   */
  lifetime?: number;
}

/**
 * The vendor's webhooks, received by Initiative at one address per plug-in on
 * the deployment, '/api/v1/plugin-hooks/<public_id>'. Initiative checks each
 * delivery's signature, drops one it has already delivered, by its id or its
 * body, finds the communities it belongs to by a value in its body, and
 * forwards it to the plug-in's webhook hook once for each. A container
 * plug-in's hook receives each delivery; a declarative plug-in maps it with
 * 'events' and 'status' instead.
 */
export interface Webhooks {
  verify: WebhookVerify;
  /**
   * The header carrying the vendor's id for one delivery, such as
   * 'X-GitHub-Delivery'. A delivery with an id already forwarded to a
   * community, or with the body of one, is not forwarded to it again.
   */
  dedup: string;
  route: WebhookRoute;
  /**
   * Declarative plug-ins: what a delivery does: emit one of this plug-in's
   * events, change the plug-in's values, or both. The first row whose 'when'
   * holds applies, its 'emit' and its 'write' both; a delivery no row matches
   * is dropped.
   */
  events?: WebhookEvent[];
  /**
   * Declarative plug-ins: deliveries that say what state a connection is in at
   * the vendor. The first row whose 'when' holds sets it.
   */
  status?: WebhookStatus[];
}

/**
 * How a delivery's signature is checked: an HMAC over the raw body, under a
 * vendor value or under the routed connection's own secret.
 */
export interface WebhookVerify {
  scheme: WebhookScheme;
  /**
   * The header carrying the signature, such as 'X-Hub-Signature-256'.
   */
  header: string;
  /**
   * What precedes the signature in the header, such as 'sha256='. Absent:
   * nothing does.
   */
  prefix?: string;
  /**
   * How the signature is written.
   */
  encoding: WebhookEncoding;
  /**
   * The signing secret: one vendor value, written '{vendor.<key>}', which signs
   * every community's deliveries; or a managed 'secret' field of the connection
   * 'route' names, written '{<key>}', which that connection's after_connect
   * hook returned. With a connection's secret, a delivery is routed first and
   * checked under the secret of each connection its route value names; one that
   * none of them verifies is refused.
   */
  secret: string;
}

/**
 * Which communities a delivery belongs to: a value in its body or in one of its
 * headers, matched against one field of a static connection as each community's
 * connect stored it. Exactly one of 'path' and 'header'.
 */
export interface WebhookRoute {
  /**
   * Where the value is in the JSON body, as keys joined by '.', such as
   * 'installation.id'.
   */
  path?: string;
  /**
   * The header carrying the value, such as 'X-Shopify-Shop-Domain'.
   */
  header?: string;
  /**
   * A static connection this plug-in declares.
   */
  connection: Identifier;
  /**
   * A field that connection declares, whose stored value the body's value is
   * matched against.
   */
  field: Identifier;
}

/**
 * Something Initiative runs on an interval, once for each community that
 * installed the plug-in, with when it last succeeded there as 'since'. A
 * container plug-in's schedule calls its schedule hook, and names nothing more.
 * A declarative plug-in's makes one of its read endpoints' calls as the
 * installation and changes the plug-in's values from the answer: it names the
 * 'endpoint' and the 'write', and 'params' when the endpoint takes any.
 */
export interface Schedule {
  /**
   * Unique within the manifest. A container's hook is told which schedule is
   * due by it. A declarative plug-in's differs from every connection's id:
   * Initiative keys connection health checks by connection id.
   */
  id: Identifier;
  /**
   * How often: a whole number of minutes ('15m') or hours ('6h'), at least 5
   * minutes and at most 1440 minutes.
   */
  every: string;
  /**
   * Declarative plug-ins: a read endpoint this manifest declares, whose
   * 'actors' include 'installation': no person is present when a schedule runs.
   */
  endpoint?: NamespacedId;
  /**
   * Declarative plug-ins: the endpoint's params, as one expression answering an
   * object. It reads 'since', when the schedule last succeeded in the community
   * (ISO 8601), or null the first time; 'now'; 'connection', the non-secret
   * fields of the connection the endpoint's first request names; 'settings' and
   * 'aliases'. Absent: none.
   */
  params?: Expression;
  /**
   * Declarative plug-ins: the changes Initiative makes to the plug-in's values
   * from the endpoint's answer, as the install: a list of at most 100 targeted
   * changes ('targetedChange'). It reads 'result', the endpoint's mapped
   * answer, 'since', 'now', 'settings' and 'aliases'. Answering nothing changes
   * nothing.
   */
  write?: Expression;
}

/**
 * Namespaced under the plug-in's own service id — 'plugin.<public_id>.<name>'.
 * The prefix is checked against the declaring registration at ingress.
 */
export type NamespacedId = string;

/**
 * 'plugins:<public_id>': permission to call another plug-in's public endpoints
 * through the deployment, as this community or as one of its members, and to
 * read the values that plug-in shows on items this one can read. Not one of the
 * fixed scopes: the family is open, one per plug-in, and the public id after
 * the prefix is the plug-in being called. The deployment never lets a plug-in
 * address another directly; the call goes through it, and the plug-in called is
 * handed its own references for whoever the call is for.
 */
export type PluginScope = `plugins:${string}`;

/**
 * '<kind>:read' or '<kind>:write': a tool plug-in's tool, reached as a built-in
 * tool's scopes reach its own: its rows and its items. The kind is the tool's
 * key, '.', and its plug-in's uid in lower case
 * ('counter_group.tsjvtcm0s7gv2x'). Not one of the fixed scopes: the family is
 * open, one per tool plug-in, and names a tool only a community that installed
 * it has; elsewhere it reaches nothing.
 */
export type ToolScope = `${string}.${string}:read` | `${string}.${string}:write`;

export interface Endpoint {
  id: NamespacedId;
  /**
   * What this endpoint IS, in words somebody picks it out of a list by. Every
   * direction, and an emission most of all: it is the one thing here chosen
   * without ever being called.
   */
  label?: LocalizedText;
  /**
   * A second line, where the label needs one.
   */
  description?: LocalizedText;
  /**
   * What this hands back, by name and type — the response for a read or a
   * write, the payload for an emission. Declared rather than discovered,
   * because a consumer binds one of these before the endpoint has ever run and
   * a bad binding has to be refusable when somebody arranges it.
   */
  returns?: EndpointReturn[];
  /**
   * Where a consumer that groups a plug-in's endpoints should file this one.
   * Opaque here: the grouping is the consumer's, and an endpoint that says
   * nothing sits in the flat list.
   */
  group?: Identifier;
  /**
   * What a caller must already have in hand for this to mean anything. Opaque
   * here — the vocabulary belongs to whoever consumes it; the automation
   * service names the subjects a run can be about.
   */
  needs_subject?: Identifier;
  /**
   * 'read' and 'write' are called through the deployment and answer in place;
   * 'emit' travels the other way — the plug-in posts it to a subscriber that
   * registered a URL, so it carries no parameters and nothing to gate.
   */
  direction: Direction;
  /**
   * What a caller may send. Read and write only.
   */
  params?: EndpointParam[];
  /**
   * Whose credential the call runs on, best first. Read and write only. An
   * endpoint offering only 'member' refuses when that member has connected
   * nothing, rather than quietly acting as the plug-in instead.
   */
  actors?: ActorKind[];
  /**
   * Read and write only. The initiative permission a reader holds, in the
   * initiative it is read in, to read or call this through a widget, an action
   * or a form: one this manifest declares at the initiative level, or 'use'.
   * Absent: whoever can see where it is used. Another plug-in calling it for a
   * member is held to that member's permission, the one named or 'use', where
   * its token is confined to an initiative or else in one this plug-in is
   * placed in; one calling it as the community, to what the community granted
   * it.
   */
  permission?: Identifier;
  /**
   * Read and write only. Other plug-ins may call this endpoint through the
   * deployment, when the community has let them use this plug-in
   * ('plugins:<your public id>'). A caller acts as the community or as one of
   * its members, and `actors` says which of the two this endpoint takes: one
   * that names neither is not callable this way. A write endpoint is reachable
   * only like this; a widget binds reads alone. Absent means only the
   * deployment's own surfaces reach it.
   */
  public?: boolean;
  requires?: Requires;
  /**
   * Read only. How long a response may be reused. Clamped into 0..86400 rather
   * than refused, so a value outside that range is accepted and takes effect at
   * the bound — which is why no range is asserted here.
   */
  cache_ttl_seconds?: number;
  /**
   * 'write' and 'emit': what this touched, or what it is about. Read endpoints
   * have none — they touched nothing, so there is no echo to suppress.
   */
  identity?: EndpointIdentity;
  /**
   * Read and write only. The codes this endpoint may answer 'unavailable' with
   * beyond Initiative's own (invalid, mapping-failed, not-authorized,
   * not-found, range-too-large), so a consumer can put each into words.
   */
  unavailable?: Identifier[];
  /**
   * Declarative plug-ins: the one call that answers this endpoint. Not beside
   * 'steps'.
   */
  request?: VendorRequest;
  /**
   * Declarative plug-ins: up to 3 calls made in order, each able to read the
   * answers of the ones before it. Not beside 'request'.
   */
  steps?: RequestStep[];
  /**
   * Declarative plug-ins: the endpoint's answer, from 'response' (the last
   * call's answer) and 'steps': an object of its declared returns, or
   * {"unavailable": "<code>"} naming one of its codes.
   */
  map?: Expression;
  /**
   * Declarative plug-ins: vendor answers this endpoint gives its own meaning,
   * tried on every answer before the defaults. The defaults: 401 and 403 are
   * not-authorized, 404 not-found, 400, 422 and any other 4xx invalid, and 429,
   * 3xx and 5xx transient.
   */
  errors?: ErrorRule[];
}

export interface Widget {
  id: Identifier;
  /**
   * The widget's own name and description, as the picker shows them. Must name
   * the widget in at least one language.
   */
  meta: Record<string, unknown>;
  /**
   * The widget's browser-side module. Stored as an opaque string and executed
   * only inside the sandbox; the platform never parses it. Capped in UTF-8
   * bytes, which this schema cannot express.
   */
  module_source: string;
  /**
   * Read endpoint ids this manifest also declares. Only a read answers with
   * something to draw.
   */
  endpoints?: NamespacedId[];
  /**
   * What each endpoint would answer with, keyed by declared read endpoint id,
   * so a preview renders with no network call. Written in the endpoint's own
   * returns and read through them exactly as a live answer is. Keys naming an
   * undeclared endpoint are dropped.
   */
  sample_data?: Record<string, unknown>;
  requires?: Requires;
}

export interface Page {
  id: Identifier;
  path: Path;
  name: LocalizedText;
  /**
   * Where the page renders. Declaring both gives it a community-wide entry and
   * an entry inside each initiative.
   */
  scopes?: SurfaceScope[];
  /**
   * The permission that opens it, at each level it renders in: one this
   * manifest declares at that level, or 'use'. Absent: 'use'. Who holds it is
   * the community's to decide, never the plug-in's.
   */
  permission?: Identifier;
  /**
   * Browser features the frame is granted. A page that names nothing is framed
   * with all of them denied.
   */
  capabilities?: PageCapability[];
  requires?: Requires;
}

/**
 * A key the plug-in keeps a value under, on an item or on its own install: a
 * lowercase letter, then lowercase letters, digits, '_' and '.'.
 */
export type PropertyKey = string;

/**
 * How one of the plug-in's property keys is shown on Initiative's items. The
 * value is kept in Initiative: a container plug-in writes it with its
 * installation token, and for a declarative plug-in Initiative writes it from
 * the plug-in's expressions. Initiative draws it with its own component for
 * `kind` and computes its plain text itself, so a field filters, sorts and
 * exports with no call to the plug-in. Which views show it is chosen by the
 * community's managers, never by the plug-in. Initiative holds what is kept,
 * and these caps are enforced there rather than here: a value of at most 8192
 * bytes as JSON, with a string of at most 255 characters to be found by, and
 * each element of a list a value of its own, found by its 'ref'; at most 32
 * keys and 65536 bytes on one item, and 256 keys and 1048576 bytes on the
 * install.
 */
export interface Field {
  /**
   * The property key whose value this shows. Unique among this manifest's
   * fields.
   */
  key: PropertyKey;
  /**
   * The field's label.
   */
  name: LocalizedText;
  /**
   * What the value is, and so how it is drawn: 'text' a string; 'number' a
   * number; 'date' a 'YYYY-MM-DD' string; 'datetime' an ISO 8601 string with
   * its offset; 'link' {url, text?}; 'badge' {text, tone?}; 'scale' a number
   * from 0 to 100, or {value, max}, which Initiative keeps as value ÷ max ×
   * 100, drawn as a number, stars or a bar; 'checkbox' a boolean; 'url' an
   * address, as a string; 'currency' a number, an amount in the field's
   * 'currency'; 'select' the value of one of the field's 'options';
   * 'multi_select' a list of them; 'user_reference' a person, as the install's
   * own reference for them: the 'id' Initiative gives the person wherever the
   * plug-in reads one.
   */
  kind: FieldKind;
  /**
   * Several values rather than one: the value is a list of elements, each one
   * value of 'kind' with a 'ref' that tells it from the others ('listElement').
   * A change gives the whole list in 'set', or adds, replaces and removes
   * elements by 'ref' with 'upsert' and 'remove'. Absent: one value, which a
   * change sets. Every kind but 'multi_select', whose one value is already
   * several.
   */
  list?: boolean;
  /**
   * The item kinds it is offered on.
   */
  on: ItemKind[];
  /**
   * The one line the view editor's Add picker shows beside the name.
   */
  description?: LocalizedText;
  /**
   * A badge's tone when its value names none.
   */
  tone?: Tone;
  /**
   * A currency field's ISO 4217 code, such as 'EUR': what its amounts are in.
   * Required on one.
   */
  currency?: string;
  /**
   * A select or multi_select field's options, each value at most once. Required
   * on one.
   */
  options?: FieldOption[];
  /**
   * What state the value is in, as facets by id, at most 4, each with keys of
   * its own. The value names a key of each facet it is in as 'state',
   * {"<facet>": "<key>"}, and Initiative draws each as a badge, labelled in the
   * reader's language. A list element, and a link, badge or scale value written
   * as an object, carries 'state' beside its other properties; any other value
   * that carries one is written as an element is, without the 'ref': {"value":
   * …, "state": …}.
   */
  states?: Record<string, StateFacet>;
  /**
   * Declarative plug-ins, on a list field: actions offered on each of its
   * elements, by id, each one offered on every item kind this field is. An
   * action run from an element reads that element's 'ref' as 'element'.
   */
  actions?: Identifier[];
  /**
   * The initiative permission a reader holds to see it: one this manifest
   * declares at the initiative level, or 'use'. Absent: 'use'.
   */
  permission?: Identifier;
  requires?: Requires;
}

/**
 * One option of a select or multi_select field: the value a value names, and
 * how Initiative shows it.
 */
export interface FieldOption {
  /**
   * What a value holds when it names this option: a letter or a digit, then
   * letters, digits, '_' and '-'. Unique among the field's options.
   */
  value: string;
  /**
   * The option's words, in the reader's language.
   */
  label: LocalizedText;
  /**
   * The option's colour, as '#rrggbb'.
   */
  color?: string;
}

/**
 * One facet of a field's state, such as whether a piece of work is open or what
 * review it has: its name, and the keys a value may name.
 */
export interface StateFacet {
  /**
   * What the facet is called.
   */
  name: LocalizedText;
  /**
   * The keys a value may name, at most 12, each with its badge's words and
   * tone.
   */
  values: Record<string, StateValue>;
}

/**
 * One key of a state facet, as its badge shows it.
 */
export interface StateValue {
  label: LocalizedText;
  tone?: Tone;
}

/**
 * One node of a part: one of Initiative's own components, told apart by 'type',
 * with its props and, for a section or a stack, the nodes inside it.
 */
export type PartNode = SectionNode | StackNode | FieldNode | ValueNode | TextNode | ButtonNode;

/**
 * A titled group, which the reader may fold.
 */
export interface SectionNode {
  type: "section";
  props?: {
    title?: LocalizedText;
    /**
     * Drawn folded until the reader opens it.
     */
    collapsed?: boolean;
  };
  /**
   * Drawn in order, inside this one.
   */
  children?: PartNode[];
}

/**
 * Nodes side by side or one above another.
 */
export interface StackNode {
  type: "stack";
  props?: {
    direction?: "row" | "column";
    /**
     * The space between the nodes. Absent: Initiative's own.
     */
    gap?: "none" | "small" | "medium" | "large";
    /**
     * A row runs onto a second line rather than past its edge.
     */
    wrap?: boolean;
  };
  /**
   * Drawn in order, inside this one.
   */
  children?: PartNode[];
}

/**
 * A field's label and its value.
 */
export interface FieldNode {
  type: "field";
  props: {
    /**
     * One of this manifest's fields, by its key, offered on every item kind the
     * part is.
     */
    field: PropertyKey;
  };
}

/**
 * A field's value alone.
 */
export interface ValueNode {
  type: "value";
  props: {
    /**
     * One of this manifest's fields, by its key, offered on every item kind the
     * part is.
     */
    field: PropertyKey;
  };
}

/**
 * Words the plug-in wrote.
 */
export interface TextNode {
  type: "text";
  props: {
    /**
     * May name '{item.id}', the item's id, and '{settings.<key>}', one of this
     * plug-in's settings, which Initiative fills in when it draws the part. Any
     * other '{…}' is refused.
     */
    text: LocalizedText;
    tone?: Tone;
  };
}

/**
 * A button that runs one of this plug-in's actions on the item, labelled with
 * the action's name.
 */
export interface ButtonNode {
  type: "button";
  props: {
    /**
     * One of this manifest's actions, by its id, offered on every item kind the
     * part is.
     */
    action: Identifier;
    variant?: "primary" | "secondary" | "ghost";
  };
}

/**
 * A piece of an item's page or view, built from Initiative's own components and
 * bound to this plug-in's fields and actions. Data only: Initiative draws each
 * node, and no plug-in code runs in the reader's browser. Which views show it
 * is chosen by the community's managers, never by the plug-in, and Initiative
 * places at most 3 of a plug-in's parts on one item.
 */
export interface Part {
  /**
   * Unique among this manifest's parts.
   */
  id: Identifier;
  /**
   * What the view editor calls it.
   */
  name: LocalizedText;
  /**
   * The item kinds it is offered on.
   */
  on: ItemKind[];
  /**
   * What is drawn: at most 50 nodes, at most 4 deep.
   */
  tree: PartNode;
  /**
   * The one line the view editor's Add picker shows beside the name.
   */
  description?: LocalizedText;
  /**
   * The initiative permission a reader holds to see it: one this manifest
   * declares at the initiative level, or 'use'. Absent: 'use'.
   */
  permission?: Identifier;
  requires?: Requires;
}

/**
 * Something a reader runs on one item, from a part's button, the item's own
 * menu, or an element of a list field that offers it. Initiative first asks the
 * reader for the 'params' the action names, when it names any. For a container
 * plug-in, Initiative only connects: it calls the write endpoint as the
 * installation, with those parameters, the reader as 'viewer' and the item as
 * 'subject' in the call's token, and the endpoint does the work, usually
 * writing the plug-in's properties. For a declarative plug-in, Initiative does
 * the work: it makes the endpoint's call, when the action names one, with those
 * parameters, on the credential its 'actors' say, its expressions reading the
 * item as 'item' and the element it was run from, if any, as 'element'; then it
 * makes the change 'write' answers, when the action has one, to the plug-in's
 * values on the item, as the install. Either way Initiative then answers the
 * reader with the item's properties as they stand.
 */
export interface Action {
  /**
   * Unique among this manifest's actions.
   */
  id: Identifier;
  /**
   * The button's or the menu entry's label.
   */
  name: LocalizedText;
  /**
   * An endpoint this manifest declares. A container plug-in's action names a
   * write, which its handler answers. A declarative plug-in's names a read or a
   * write, a 'write' expression, or both: a read fetches what the 'write'
   * keeps, a write changes something at the vendor.
   */
  endpoint?: NamespacedId;
  /**
   * Parameters of the action's endpoint, by key, that Initiative asks the
   * reader for before it runs the action, in a form drawn from the endpoint's
   * own declarations of them: each one's type and label, and its 'options' or
   * 'options_from'. The endpoint is sent these and nothing else, so every
   * parameter it requires is among them.
   */
  params?: Identifier[];
  /**
   * Declarative plug-ins: the change Initiative makes to the plug-in's values
   * on the action's item, as the install: one change ('change'). It reads
   * 'item', the item ({kind, id, title}); 'held', this install's values on it,
   * by key; 'result', the endpoint's mapped answer, absent when the action
   * names no endpoint; 'params', what the reader answered; 'element', the 'ref'
   * of the list element it was run from, absent when it was not; 'settings',
   * 'aliases' and 'now'. Answering nothing changes nothing.
   */
  write?: Expression;
  /**
   * The item kinds it is offered on.
   */
  on: ItemKind[];
  /**
   * A question Initiative asks before running it. Absent: it runs at once.
   */
  confirm?: LocalizedText;
  /**
   * Also offered in the item's own menu.
   */
  menu?: boolean;
  /**
   * The initiative permission a reader holds to run it: one this manifest
   * declares at the initiative level, or 'use'. Absent: 'use'.
   */
  permission?: Identifier;
  requires?: Requires;
}

/**
 * What this plug-in brings to automations.
 */
export interface Automations {
  /**
   * The endpoints that are automation steps, each at most once. An endpoint not
   * listed here is never one, so a read that only fills a menu stays out of
   * sight. Once published a step stays: an automation somebody built holds it.
   */
  steps: AutomationStep[];
}

/**
 * One endpoint as an automation step. Its direction says which kind: an 'emit'
 * is a trigger, a 'read' a condition, a 'write' an action, and a read or a
 * write must be 'public', as must every read its fields' values come from. What
 * the step hands on is everything the endpoint returns except 'unavailable', so
 * each of those needs a label. Every word of it, its endpoint's included, is
 * written in English, German, Spanish and French.
 */
export interface AutomationStep {
  /**
   * An endpoint this manifest declares.
   */
  endpoint: NamespacedId;
  /**
   * What the step does, as a person picks it from the menu: 'Edit a GitHub
   * issue'.
   */
  label: LocalizedText;
  /**
   * A second line, where the label needs one.
   */
  description?: LocalizedText;
  /**
   * The endpoint's parameters a person fills in, in the order of the form,
   * every required one among them. On a trigger, the returns a person may
   * narrow it by: it fires when each one given matches.
   */
  fields?: AutomationField[];
  /**
   * Optional fields of which one must be given: an edit that edits nothing is
   * unfinished.
   */
  at_least_one?: Identifier[];
}

/**
 * One setting of a step. It has its parameter's type, label, options and
 * source, or on a trigger its return's type and label, unless a term here says
 * otherwise. One that is not required is left off until a person turns it on,
 * and left off it is not sent.
 */
export interface AutomationField {
  /**
   * A parameter of the step's endpoint, or on a trigger one of its returns.
   */
  key: Identifier;
  /**
   * Its words in the form, where the endpoint's own do not fit a form or are
   * missing.
   */
  label?: LocalizedText;
  /**
   * What leaving it blank means: 'Any repository'.
   */
  hint?: LocalizedText;
  /**
   * A person must fill it in. Always so for a parameter the endpoint requires,
   * unless 'from_above' fills it.
   */
  required?: boolean;
  /**
   * Its choices, in words. Required for a 'select' parameter, whose values
   * these are among.
   */
  options?: AutomationOption[];
  /**
   * Where its values come from, as on a parameter, its 'needs' naming other
   * fields of this step. For a trigger's fields, whose returns name no source.
   */
  options_from?: OptionsSource;
  /**
   * A trigger's: several values may be given, and any one of them matches. A
   * parameter's own 'list' says it for the rest.
   */
  list?: boolean;
  /**
   * An 'int' field's least value.
   */
  min?: number;
  /**
   * An 'int' field's greatest value.
   */
  max?: number;
  /**
   * A 'string' field that holds paragraphs.
   */
  multiline?: boolean;
  /**
   * Another field of this step, both of them lists: the two are filled in as
   * rows, this one's value beside the one it names. A metafield and its value.
   */
  paired_with?: Identifier;
  /**
   * An action's or a condition's: what fills it when a person leaves it blank,
   * the first a step above it hands on.
   */
  from_above?: StepSource[];
}

export interface AutomationOption {
  /**
   * What is sent, or on a trigger compared.
   */
  value: string;
  /**
   * The choice's words.
   */
  label: LocalizedText;
}

/**
 * A result of an earlier step, by its key, that a blank field is filled from.
 */
export interface StepSource {
  output: Identifier;
  /**
   * Values sent for other fields of this step when this source is the one used:
   * a run's id comes with the record kind 'run'. Each is a single 'string' or
   * 'select' parameter.
   */
  with?: Record<string, string>;
}

/**
 * The tool a tool plug-in declares. Once a community installs the plug-in, the
 * tool works as a built-in tool does and is offered in every initiative:
 * Initiative creates its tables in that community, and every tool's rules
 * (sharing, trash, archive, holds, comments, tags, links, search, export, its
 * switch and its create permission) hold for it without being declared. So a
 * tool declares only what is its own: its key, names and icon, the fields of
 * its own rows and of each item table, what their rows hold to, which item
 * tables sit under which, which items stay open, what each table draws, and its
 * actions. What a table draws is its 'layouts', in the layout format
 * Initiative's own tools are drawn in: they are the tool's starting layouts,
 * which each community then changes in its layout editor. Every row holds the
 * universal columns ('toolColumn') beside the fields it declares.
 */
export interface Tool {
  /**
   * The tool's key: what its rows are called in Initiative's own names for it,
   * such as 'counter_group'. Two plug-ins may declare the same key; Initiative
   * tells them apart by the plug-in.
   */
  key: ToolKey;
  /**
   * The tool's name, as the sidebar and the initiative's tool switches show it:
   * 'Counters'.
   */
  name: LocalizedText;
  /**
   * What one of its rows is called: 'Counter group'.
   */
  instance_name: LocalizedText;
  /**
   * Its icon, by name, from the list Initiative draws.
   */
  icon: ToolIcon;
  /**
   * The fields of the tool's own rows, at most 32, each key at most once.
   * Absent: its rows hold the universal columns alone.
   */
  fields?: ToolField[];
  /**
   * What every row of the table holds to, at most 8. Initiative refuses a
   * change that breaks one.
   */
  checks?: ToolCheck[];
  /**
   * How the tool's own rows are listed, and how one of them is shown.
   */
  layouts: ToolLayouts;
  /**
   * The item tables under the tool's rows, at most 4, two levels deep at most:
   * an item sits under the tool or under an item that sits under the tool. Each
   * key at most once, and never the tool's.
   */
  items?: ToolItem[];
  /**
   * What a reader may run on the tool's rows or its items, at most 16, each id
   * at most once.
   */
  actions?: ToolAction[];
}

/**
 * A key a tool declares: a lower-case letter, then lower-case letters, digits
 * and '_', at most 17 characters, so a kind (the key, '.', the plug-in's uid)
 * fits Initiative's kind columns. Initiative builds table and column names from
 * it, so a field's key is never a universal column's name ('toolColumn') nor a
 * field every row has ('toolLayoutField'), and never ends in '_id', which
 * Initiative's own keys to a parent end in.
 */
export type ToolKey = string;

/**
 * One field of a tool's rows or of an item table: a column of its own, typed by
 * its kind, which Initiative draws, filters, sorts and exports as it does a
 * property of the same kind.
 */
export interface ToolField {
  /**
   * Unique among its table's fields.
   */
  key: ToolKey;
  /**
   * The field's label.
   */
  name: LocalizedText;
  /**
   * What the value is: 'text' a string; 'number' a number; 'date' a
   * 'YYYY-MM-DD' string; 'datetime' an ISO 8601 string with its offset;
   * 'checkbox' a boolean; 'url' an address; 'currency' an amount in the field's
   * 'currency'; 'select' the value of one of its 'options'; 'multi_select' a
   * list of them; 'user_reference' a person; 'scale' a number from 0 to 100;
   * 'counter' a number a reader steps, bounded as its 'counter' says; 'color' a
   * colour, as '#rrggbb'.
   */
  kind: ToolFieldKind;
  /**
   * A currency field's ISO 4217 code, such as 'EUR': what its amounts are in.
   * Required on one, and on no other kind.
   */
  currency?: string;
  /**
   * A select or multi_select field's options, each value at most once. Required
   * on one, and on no other kind.
   */
  options?: FieldOption[];
  /**
   * The value a new row starts with, of the field's kind: a string for text,
   * url, date and datetime; '#rrggbb' or 'random' for color, 'random' being a
   * colour Initiative picks from its palette for each new row; a number for
   * number, currency and scale; a boolean for checkbox; an option's value for
   * select; a list of them for multi_select. A counter starts at its 'initial',
   * and a person is never a default. Absent: no value.
   */
  default?: unknown;
  /**
   * The field is never empty: its column is NOT NULL. A required field has a
   * 'default', which a row added without the field takes, and which every row
   * already there takes when a version adds the field or makes it required. A
   * counter's default is its 'initial', so it needs none, and a person is never
   * a default, so a user_reference field is never required. Absent: false.
   */
  required?: boolean;
  counter?: ToolCounter;
}

/**
 * How a counter field moves: by 'step' a tap, never past 'min' or 'max', and
 * back to 'initial' on a reset. Each is a number, or the key of a number field
 * of the same table, so each row holds its own: {"max": "max"}. A counter
 * field's only. Absent: a step of 1, no bounds, and 0.
 */
export interface ToolCounter {
  /**
   * The lowest it goes. Absent: no floor.
   */
  min?: ToolBound;
  /**
   * The highest it goes. Absent: no ceiling.
   */
  max?: ToolBound;
  /**
   * How far a tap moves it; a number is above 0. Absent: 1.
   */
  step?: ToolBound;
  /**
   * Where it starts and where a reset puts it. Absent: 0.
   */
  initial?: ToolBound;
}

/**
 * A number, or the key of a number field of the same table, read from the row.
 */
export type ToolBound = number | ToolKey;

/**
 * An item table of a tool: rows that sit under one of the tool's rows, or under
 * another item's. Each is a table of its own, deleted with the row it sits
 * under.
 */
export interface ToolItem {
  /**
   * The item's key, unique among the tool's items and never the tool's:
   * 'counter'.
   */
  key: ToolKey;
  /**
   * What one item is called: 'Counter'.
   */
  name: LocalizedText;
  /**
   * The key of the item it sits under, which itself sits under the tool.
   * Absent: it sits under the tool's rows.
   */
  parent?: ToolKey;
  /**
   * Its fields, at most 32, each key at most once.
   */
  fields: ToolField[];
  /**
   * What every row of the table holds to, at most 8. Initiative refuses a
   * change that breaks one.
   */
  checks?: ToolCheck[];
  /**
   * How the item is listed under the row it sits under, and how one is shown.
   */
  layouts: ToolLayouts;
  open_while?: ToolOpenWhile;
}

/**
 * When an item is still open: an open item blocks what it is linked to until it
 * finishes, as a task blocks. One field of the item and exactly one condition
 * on it: a number or counter field compared with a number or another such field
 * ('below', 'at_most', 'above', 'at_least', 'equals', 'not_equals'); a checkbox
 * that 'is' true or false; a select whose value is 'in' a list of its options;
 * or a date or datetime 'not_passed' yet. Initiative turns it into its own
 * query. Absent: the item never blocks.
 */
export interface ToolOpenWhile {
  /**
   * The item's field the condition reads.
   */
  field: ToolKey;
  below?: ToolOperand;
  at_most?: ToolOperand;
  above?: ToolOperand;
  at_least?: ToolOperand;
  equals?: ToolOperand;
  not_equals?: ToolOperand;
  /**
   * A checkbox field: open while it holds this.
   */
  is?: boolean;
  /**
   * A select field: open while its value is one of these options.
   */
  in?: string[];
  /**
   * A date or datetime field: open until it passes.
   */
  not_passed?: true;
}

/**
 * One thing every row of a table holds to, in 'open_while''s comparison
 * grammar: a number or counter field of the table, and exactly one comparison
 * of it with a number or another such field ('below', 'at_most', 'above',
 * 'at_least', 'equals', 'not_equals'). Initiative makes it a CHECK on the
 * table, so a row where either side is empty passes. For example, {"field":
 * "min", "at_most": {"field": "max"}} and {"field": "step", "above": 0}.
 */
export interface ToolCheck {
  /**
   * The table's field the check reads.
   */
  field: ToolKey;
  below?: ToolOperand;
  at_most?: ToolOperand;
  above?: ToolOperand;
  at_least?: ToolOperand;
  equals?: ToolOperand;
  not_equals?: ToolOperand;
}

/**
 * What a number or counter field is compared with: a number, or {"field": key},
 * another number or counter field of the same table.
 */
export type ToolOperand = number | {
  field: ToolKey;
};

/**
 * Something a reader runs on one of the tool's rows or items, which Initiative
 * does itself: it asks for the 'params' the action names, then makes the change
 * 'write' answers, to the declared fields of the row it runs on and of the
 * items directly under it, under the reader's own standing. So an action does
 * nothing the reader could not do by hand.
 */
export interface ToolAction {
  /**
   * Unique among the tool's actions.
   */
  id: Identifier;
  /**
   * The button's or the menu entry's label.
   */
  name: LocalizedText;
  /**
   * What it runs on: the tool's key, for its rows, or an item's key.
   */
  on: ToolKey;
  /**
   * Fields of the table it runs on, by key, that Initiative asks the reader for
   * before it runs, in a form drawn from those fields.
   */
  params?: ToolKey[];
  /**
   * The change Initiative makes, as one 'toolChange'. It reads 'item', the row
   * it runs on: its 'id', 'name' and declared fields by key; 'items', the items
   * directly under it, by item key, each a list of rows read as 'item' is;
   * 'params', what the reader answered, by key; and 'now'. Answering nothing
   * changes nothing.
   */
  write: Expression;
  /**
   * A question Initiative asks before running it. Absent: it runs at once.
   */
  confirm?: LocalizedText;
  /**
   * The icon drawn before its name, from the list Initiative draws. Absent: its
   * name alone.
   */
  icon?: ToolIcon;
}

/**
 * What a tool action's 'write' answers: values for the declared fields of the
 * row it runs on, of the items directly under it, or both. A null clears a
 * field. Initiative holds each value to its field's kind and makes the change
 * as the reader, so a change the reader may not make is refused whole.
 */
export interface ToolChange {
  /**
   * Values by field key, on the row the action runs on.
   */
  set?: Record<string, unknown>;
  /**
   * Changes by item key, to items directly under the row the action runs on,
   * each naming one by its id. An id not under it changes nothing.
   */
  items?: Record<string, ToolItemChange[]>;
}

/**
 * Values for one item's declared fields, by field key.
 */
export interface ToolItemChange {
  id: number;
  set: Record<string, unknown>;
}

/**
 * What one of a tool's tables draws: the lists its rows are listed in, and how
 * one of them is shown on its own page. Both are written in the layout format
 * Initiative stores and draws for its own tools, naming the table's fields. On
 * install they become the community's layouts for the table, which its people
 * change in the layout editor as they change any tool's.
 */
export interface ToolLayouts {
  /**
   * The ways its rows are listed, each of a different kind. Each person picks
   * one, and the first is the one a person starts on.
   */
  lists: ToolListLayout[];
  detail: ToolDetailLayout;
}

/**
 * One way a table's rows are listed: as a 'grid' of cards, a 'masonry' wall of
 * them or 'rows' of them one under another, each as wide as the list, each
 * drawn as its 'card' says, or as a 'table', a column per field in 'columns'.
 * At most 300 parts and columns together, nested at most 6 deep.
 */
export interface ToolListLayout {
  kind: ToolListKind;
  /**
   * What a grid's, a masonry wall's or a rows list's card shows of a row.
   * Theirs only, and required on one.
   */
  card?: LayoutCard;
  /**
   * A table's columns, in order. A table's only, and required on one.
   */
  columns?: ToolKey[];
  /**
   * How a scale or counter field the list shows is drawn, by its key: a scale
   * as a 'number', 'stars' or a 'bar'; a counter as a 'number', a 'bar' or a
   * 'clock'; or, as {"from": key}, in the look a select field of the row names,
   * so each row keeps its own. A bar and a clock need the counter's 'min' and
   * 'max', and a row missing one draws a number. Absent: a number.
   */
  displays?: Record<string, FieldDisplay | ToolDisplayFrom>;
  /**
   * Sorts a person can pick the list in, at most 20, each slug at most once.
   * Picking one sorts what the person sees; the rows' own order, which people
   * drag, stays as it is.
   */
  presets?: LayoutPreset[];
}

/**
 * A look read from the row: the key of a select field of the same table, each
 * of whose options' values is a look the drawn field's kind has.
 */
export interface ToolDisplayFrom {
  from: ToolKey;
}

/**
 * A named sort a list offers.
 */
export interface LayoutPreset {
  /**
   * What a link to the preset carries.
   */
  slug: LayoutSlug;
  /**
   * The preset's name, in each reader's language.
   */
  name: LocalizedText;
  /**
   * What the list is sorted by, first to last, at most 4, each field at most
   * once.
   */
  sort: LayoutPresetSort[];
}

export interface LayoutPresetSort {
  /**
   * A field of the table: a number, counter, currency, scale, date, datetime or
   * checkbox field it declares, or one every row has that sorts
   * ('toolSortField'): 'name', 'created_at' or 'updated_at'.
   */
  field: ToolKey;
  /**
   * 'asc', lowest first, or 'desc'. Absent: 'asc'.
   */
  dir?: SortDir;
}

/**
 * Lower-case letters and digits, words joined by single '-', at most 64
 * characters: 'by-count'.
 */
export type LayoutSlug = string;

/**
 * How one row is shown on its own page, in three regions, each its parts in
 * order: 'header' across the top, 'main' and 'side' beside it. A region left
 * out holds nothing, and what is placed nowhere is not shown. At most 300 parts
 * across the three, nested at most 6 deep.
 */
export interface ToolDetailLayout {
  header?: LayoutDetailPart[];
  main?: LayoutDetailPart[];
  side?: LayoutDetailPart[];
}

/**
 * A card: what a list shows of one row, its parts in order.
 */
export interface LayoutCard {
  type: "card";
  props?: LayoutCardProps;
  children?: LayoutCardPart[];
}

export interface LayoutCardProps {
  /**
   * A color field of the table, which the card is drawn in. A row with no
   * colour draws plain.
   */
  tint?: ToolKey;
}

/**
 * One part of a card, told apart by 'type'.
 */
export type LayoutCardPart = LayoutCard | LayoutCardStack | LayoutCardField | LayoutProperties | LayoutItems;

/**
 * A card's parts side by side or one above another.
 */
export interface LayoutCardStack {
  type: "stack";
  props?: LayoutStackProps;
  children?: LayoutCardPart[];
}

/**
 * How a stack lays its parts out. Each absent: Initiative's own.
 */
export interface LayoutStackProps {
  direction?: "column" | "row";
  /**
   * The space between its parts.
   */
  gap?: "xs" | "sm";
  /**
   * A row runs onto a second line rather than past its edge.
   */
  wrap?: boolean;
  /**
   * Its parts keep their own width rather than filling the column: 'start'
   * along its start, 'center' centered in it, their text centered too.
   */
  align?: "start" | "center";
  /**
   * Drawn in a quieter colour.
   */
  tone?: "muted";
}

/**
 * One field of the row, drawn in its kind's look.
 */
export interface LayoutCardField {
  type: "field";
  props: LayoutFieldProps;
}

export interface LayoutFieldProps {
  /**
   * A field of the table the layout is for: one it declares, by its key, or one
   * every row has ('toolLayoutField'): 'name', 'created_by' (who made it),
   * 'created_at', 'updated_at' or 'tags'.
   */
  field: ToolKey;
}

/**
 * Every property the community's initiative gives the row, in its own order.
 */
export interface LayoutProperties {
  type: "properties";
}

/**
 * The row's first items of one item table, in their own order, each a small
 * tile with the fields 'fields' names: the first as its caption, the rest large
 * beneath it, each its value alone.
 */
export interface LayoutItems {
  type: "items";
  props: LayoutItemsProps;
}

export interface LayoutItemsProps {
  /**
   * The key of an item table directly under the table the card is for.
   */
  item: ToolKey;
  /**
   * The item's fields each shows, in order, at most 4, each at most once: ones
   * it declares, or ones every row has ('toolLayoutField').
   */
  fields: ToolKey[];
  /**
   * How many it shows at most, up to 8.
   */
  limit: number;
  /**
   * A color field of the item table, which each is drawn in.
   */
  tint?: ToolKey;
}

/**
 * One part of a page, told apart by 'type'.
 */
export type LayoutDetailPart = LayoutDetailStack | LayoutSection | LayoutDetailField | LayoutProperties | LayoutOwnPart;

/**
 * A page's parts side by side or one above another.
 */
export interface LayoutDetailStack {
  type: "stack";
  props?: LayoutStackProps;
  children?: LayoutDetailPart[];
}

/**
 * A bordered group of a page's parts.
 */
export interface LayoutSection {
  type: "section";
  props?: LayoutSectionProps;
  children?: LayoutDetailPart[];
}

export interface LayoutSectionProps {
  /**
   * Drawn as written, in every language, as the community's own section titles
   * are.
   */
  title?: string;
  /**
   * Drawn folded until the reader opens it.
   */
  collapsed?: boolean;
}

/**
 * One field of the row, which a reader edits there.
 */
export interface LayoutDetailField {
  type: "field";
  props: LayoutDetailFieldProps;
}

export interface LayoutDetailFieldProps {
  /**
   * A field of the table the layout is for: one it declares, by its key, or one
   * every row has ('toolLayoutField'): 'name', 'created_by' (who made it),
   * 'created_at', 'updated_at' or 'tags'.
   */
  field: ToolKey;
  /**
   * A person fills it in to add a row, and cannot empty it once it is filled.
   * Only a field the table declares, and never a counter or a checkbox, which
   * are never empty.
   */
  required?: boolean;
}

/**
 * One of the parts every tool's page has ('toolDetailPart'): 'byline', who made
 * it and when; 'notice', why the reader cannot change it; 'actions', the menu
 * of what else can be done with it; 'relations', what it is linked to;
 * 'comments'.
 */
export interface LayoutOwnPart {
  type: ToolDetailPart;
}

/**
 * Something the community decides who may do with the plug-in, at one level.
 * Inside an initiative, its roles hold it as they hold a tool's permissions,
 * and its managers and the community's admins always do. At the community
 * level, its admins hold it as they hold the parts of administering the
 * community, and a custom role on the admin rung keeps some of them. The
 * plug-in names a permission and says whether members start with it; who holds
 * it is the community's to decide.
 */
export interface Permission {
  /**
   * Unique among this manifest's permissions of its level. 'use' is every
   * plug-in's at each level, declared or not: declaring it names it, and inside
   * an initiative says whether members start with it.
   */
  id: Identifier;
  /**
   * What the community's role pages call it.
   */
  name: LocalizedText;
  /**
   * Where it is held: 'initiative' by an initiative's roles, 'community' by the
   * community's admins.
   */
  level: SurfaceScope;
  /**
   * An initiative permission's only: whether a role holds it where nobody in
   * the community said otherwise. Absent: only the roles the community chooses.
   */
  members?: boolean;
}

/**
 * A change to the plug-in's values on one item or on its install, as a
 * declarative plug-in's 'write' answers it. 'set' writes values by key, as a
 * container's client.properties.set does; 'upsert' and 'remove' change a list
 * field's elements by their 'ref'. A change gives at least one of the three,
 * and changes each key with only one. Initiative makes it as the install, and
 * holds what is kept to the caps a field's description gives.
 */
export interface Change {
  /**
   * Values by property key, each any JSON value of at most 8192 bytes; a null
   * removes its key. A list field's value is its whole list of elements, each
   * held to that cap.
   */
  set?: Record<string, unknown>;
  /**
   * Elements by property key ('listElement'): each is added to that key's list,
   * or merged into the element there with its 'ref': the properties it gives
   * replace that element's, the ones it leaves out stay, and its 'state' merges
   * the same way by facet. So a write that knows one fact about an element
   * changes that fact alone.
   */
  upsert?: Record<string, ListElement[]>;
  /**
   * Refs by property key: the element with each is taken from that key's list.
   * A ref the list does not hold changes nothing.
   */
  remove?: Record<string, ElementRef[]>;
}

/**
 * A change and where Initiative makes it. A webhook event's or a schedule's
 * 'write' answers a list of at most 100, and cannot read what their targets
 * hold.
 */
export interface TargetedChange {
  target: ChangeTarget;
  /**
   * As a change's: values by property key, a null removing its key.
   */
  set?: Record<string, unknown>;
  /**
   * As a change's: elements by property key, each added to its list or merged
   * into the one with its 'ref', property by property and its 'state' facet by
   * facet.
   */
  upsert?: Record<string, ListElement[]>;
  /**
   * As a change's: refs by property key, each element with one taken from its
   * list.
   */
  remove?: Record<string, ElementRef[]>;
}

/**
 * Where a change is made: {kind, id}, one item; {install: true}, the install
 * itself; or {holding: {key, value}}, every item on which this install holds
 * 'value' under 'key', as a container's client.properties.find finds them.
 * Initiative keeps each element of a list as a value of its own, so 'holding'
 * reaches an element by its 'ref'. A target the install cannot read is skipped.
 */
export type ChangeTarget = {
  kind: ItemKind;
  id: number;
} | {
  install: true;
} | {
  holding: {
    key: PropertyKey;
    /**
     * A value is found by its text: a string as it is, a number or a boolean as
     * JSON writes it; a list element by its 'ref'.
     */
    value: string;
  };
};

/**
 * One element of a list field's value: one value of the field's 'kind', with a
 * 'ref' that tells it from the list's others. A text, number, date, datetime,
 * checkbox, url, currency, select or user_reference element holds its value in
 * 'value'; a link element is {ref, url, text?}, a badge element {ref, text,
 * tone?} and a scale element {ref, value, max?}. Initiative keeps each element
 * as a value of its own, of at most 8192 bytes as JSON. An 'upsert' may give
 * only some of an element's properties: they are merged into the element with
 * its 'ref'.
 */
export interface ListElement {
  ref: ElementRef;
  /**
   * A text, number, date, datetime, checkbox, url, currency, select or
   * user_reference element's value, or a scale element's figure: from 0 to 100,
   * or out of its 'max'.
   */
  value?: string | number | boolean;
  /**
   * A link element's address.
   */
  url?: string;
  /**
   * A link element's words, or a badge element's.
   */
  text?: string;
  /**
   * A badge element's tone.
   */
  tone?: Tone;
  /**
   * A scale element's whole, when its figure is not already out of 100:
   * Initiative keeps value ÷ max × 100.
   */
  max?: number;
  /**
   * A key of each of the field's state facets this element is in, by facet id.
   */
  state?: Record<string, Identifier>;
}

/**
 * What tells a list's element from the others, such as the vendor's own id for
 * what it shows: unique in its list, and how a change replaces or removes the
 * element and a 'holding' target finds it.
 */
export type ElementRef = string;

/**
 * A value the community's admins see and may change on the install, which the
 * plug-in's expressions read as 'settings.<key>' and its parts' text names as
 * '{settings.<key>}'.
 */
export interface Setting {
  /**
   * Unique among this manifest's settings.
   */
  key: Identifier;
  /**
   * What the value is: 'string', a line of text.
   */
  type: SettingType;
  label: LocalizedText;
  /**
   * A line under the label.
   */
  description?: LocalizedText;
  /**
   * Text after the box, such as '.myshopify.com' after a store's name.
   */
  suffix?: LocalizedText;
  /**
   * No two communities on a deployment hold the same value for this plug-in,
   * and the value is a 'uniqueSettingValue'. An admin who renames it keeps the
   * earlier values, which no other community may take and the plug-in's
   * expressions read as 'aliases.<key>'.
   */
  unique?: boolean;
  /**
   * A unique setting's only: Initiative gives it a value when the community
   * installs the plug-in, which an admin may rename. 'community_name': the
   * letters and digits of the community's name, in lowercase, with a short
   * random suffix when another community holds that value.
   */
  assigned?: SettingAssignment;
}

/**
 * A unique setting's value: a lowercase letter, then lowercase letters and
 * digits, two to 16 characters in all. It holds no '-', so a reference such as
 * '<value>-<number>' reads one way.
 */
export type UniqueSettingValue = string;

export interface BundledDashboard {
  /**
   * This dashboard's own catalog id — publisher-assigned, immutable, never
   * reused. It becomes a listing of its own, so this is a real catalog identity
   * and not the plug-in's.
   */
  uid: string;
  /**
   * '<publisher>.<slug>', and not the plug-in's own — a bundled dashboard is a
   * separate listing.
   */
  public_id: string;
  name: string;
  description?: string;
  layout?: {
    columns?: number;
  };
  widgets: BundledDashboardWidget[];
  /**
   * What a reader of the dashboard may change for every tile that follows it,
   * as a community's own dashboard holds it: for now a Date range. A service
   * plug-in's tile follows it by its binding's 'dates', a tool plug-in's by a
   * query naming in_date_range. What a reader picks is theirs; the dashboard
   * only says where it starts.
   */
  controls?: BundledDashboardControl[];
}

export interface BundledDashboardControl {
  id?: Identifier;
  type: "date_range";
  options: {
    /**
     * The range it starts on, as Initiative spells one: 'last-30-days',
     * 'next-8-weeks', 'this-month', 'previous-quarter', 'month-to-date', or
     * 'YYYY-MM-DD..YYYY-MM-DD'. Initiative checks it when it publishes the
     * dashboard.
     */
    range: string;
    /**
     * What it starts compared with: 'none' (the default), 'previous-period',
     * 'previous-year' or 'previous-year-weekday'. A range reaching past today
     * is compared with nothing.
     */
    compare?: string;
  };
}

export interface BundledDashboardWidget {
  id?: Identifier;
  /**
   * What draws the tile. A service plug-in's names one of this manifest's own
   * widget ids, bare, with no uid: the platform stamps the plug-in's uid on
   * when it publishes, so the two can never disagree. A tool plug-in's names
   * one of Initiative's built-in widget types ('stat', 'progress', 'chart' and
   * the rest), which Initiative checks.
   */
  type: Identifier;
  title?: string;
  grid?: {
    x?: number;
    y?: number;
    w?: number;
    h?: number;
  };
  /**
   * A built-in widget's options, as Initiative's own dashboard listings give
   * them (a chart's 'mark'). Only a tool plug-in's tile has them, since only
   * its type is a built-in widget; Initiative checks each against the widget.
   */
  options?: Record<string, string | number | boolean>;
  /**
   * Where the tile's data comes from. A service plug-in's tile names one of its
   * own read endpoints ('endpoint_id', with 'params'). A tool plug-in has no
   * endpoints: its tile is a query, {"source": "query", "sql": "…"}, over the
   * plug-in's own tables.
   */
  binding: {
    /**
     * One of this manifest's own read endpoint ids. Only a read answers with
     * something to draw.
     */
    endpoint_id?: NamespacedId;
    params?: Record<string, string | number | boolean>;
    /**
     * A service plug-in's tile only. Which two of its read endpoint's 'date'
     * parameters take the first and the last day of the dashboard's Date range,
     * so the tile follows the range a reader picks, as a query naming
     * in_date_range does. Initiative fills them on each call; a tile without it
     * never sees the range. Both name parameters the endpoint declares as
     * 'date', and not the same one.
     */
    dates?: {
      first: Identifier;
      last: Identifier;
    };
    /**
     * 'query' for a tool plug-in's tile, whose data is 'sql'. Left out for a
     * service plug-in's, which names an endpoint.
     */
    source?: "query";
    /**
     * A tool plug-in's tile's query: a SELECT that reads only the plug-in's own
     * tables, named p_<uid in lower case>_<key>. It runs as whoever views the
     * dashboard, so it shows only rows they may already read.
     */
    sql?: string;
  };
}

/**
 * Which of this endpoint's returns identify the thing it touched. A consumer
 * keeps a change an automation made from firing that automation again, and for
 * a plug-in there was no key — so guessing would silently drop a fire somebody
 * was waiting on, and a rate cap was the only guard. Declare the SAME kind and
 * key on the write and on the emission about it, and the two produce the same
 * address.
 */
export interface EndpointIdentity {
  /**
   * Your own word for what sort of thing this is ('issue'). Namespaced by your
   * public id downstream, because two plug-ins declaring the same kind mean two
   * different things.
   */
  kind: Identifier;
  /**
   * Returns of this endpoint, in order, joined to form the address. Every one
   * must be a single value rather than a list — half an address matches
   * nothing, and one built from the parts that happened to be there matches the
   * wrong thing.
   */
  key: Identifier[];
}

/**
 * A JSONata expression (https://jsonata.org): standard JSONata, with no
 * functions added. It reads one document. On the way out that holds 'params',
 * the call's parameters as the caller sent them; 'connection', the non-secret
 * fields of the connection the request names; 'connections', on an endpoint's
 * requests and map, each connection its 'requires' names that the call has, by
 * its id, holding the same fields; 'now', the time of the call in ISO 8601,
 * which $now() and $millis() also answer; 'steps', each earlier step's answer
 * by its name; and, on the call an action makes, 'item', the item it runs on:
 * {kind, id, title}, and 'element', the 'ref' of the list element it was run
 * from, if it was. On the way back it also holds 'response', the answer being
 * read: {status, headers, body}, with header names in lowercase. Every
 * expression of a declarative plug-in also reads 'settings', the install's
 * settings by key, and 'aliases', each unique setting's earlier values by key,
 * as a list, except a token's 'exchange_body', which reads only its connection,
 * and a vendor check's, which read only 'vendor', the non-secret vendor values
 * being saved, by key, 'now' and, on the way back, 'response'. Each evaluation
 * is bounded: at most 1000 milliseconds, 500 levels of nesting and an answer of
 * 1048576 bytes as JSON. An expression that fails or passes a bound answers
 * 'unavailable: mapping-failed'.
 */
export type Expression = string;

/**
 * A host a declarative plug-in calls, in lowercase: exact ('api.github.com'),
 * or with one leading '*.' that stands for exactly one label
 * ('*.myshopify.com'). No scheme, port or path: every call is https on port
 * 443, and goes only to a public address. For a product each community hosts
 * itself, '{connections.<id>.<field>}' instead: the host of the address the
 * community gave in that field, a required 'url' field of a static connection
 * with no flow.
 */
export type Host = string;

export type HeaderName = string;

export type QueryName = string;

/**
 * How Initiative puts a connection's credential on a declarative plug-in's
 * requests: one header, holding the prefix and the token joined by a space.
 * Absent: 'Authorization: Bearer <token>'.
 */
export interface VendorAuth {
  header?: HeaderName;
  /**
   * Written before the token. Empty: the token alone.
   */
  prefix?: string;
}

/**
 * One call Initiative makes to the vendor for a declarative plug-in, rendered
 * from expressions. Initiative adds the credential itself, as 'auth' says, and
 * follows no redirect.
 */
export interface VendorRequest {
  method: HttpMethod;
  /**
   * The address, as an expression answering a string: https, on one of the
   * plug-in's hosts. Query parameters may be written into it or given in
   * 'query'.
   */
  url: Expression;
  /**
   * Query parameters by name, each an expression. One answering null or nothing
   * is left out, and a list repeats the parameter once per value.
   */
  query?: Record<string, Expression>;
  /**
   * Headers by name, each an expression answering a string; one answering null
   * or nothing is left out. Never the credential's header, which Initiative
   * sets.
   */
  headers?: Record<string, Expression>;
  /**
   * The JSON body, as an expression. Not beside 'graphql'.
   */
  body?: Expression;
  graphql?: GraphqlRequest;
  /**
   * Which connection's credential the request carries: one connection for every
   * call, or one per actor ('actorConnections'), so a call made as the member
   * carries the member's own credential and one made as the installation the
   * community's. A static connection's credential is the community's, an
   * interactive one's the acting member's, which a call made as the
   * installation does not have. A call made as a member carries a static
   * connection's credential only when the endpoint's 'requires' names that
   * connection, and is refused otherwise. Required on an endpoint's requests.
   * Absent on 'after_connect' and 'health', which carry the credential of the
   * connection they belong to.
   */
  connection?: Identifier | ActorConnections;
  paging?: Paging;
}

/**
 * A GraphQL request, sent by POST as the JSON body {query, variables}.
 */
export interface GraphqlRequest {
  /**
   * The GraphQL document, as text. What varies goes in 'variables'.
   */
  query: string;
  /**
   * The variables, as an expression answering an object.
   */
  variables?: Expression;
}

/**
 * One connection per actor, on a read or write endpoint's requests: a call
 * carries the credential of the connection named for the actor it is made as.
 * Names exactly the actors the endpoint's 'actors' declare. The member's
 * connection need not be named in 'requires': a call made as the member
 * requires the connection its requests name for the member.
 */
export interface ActorConnections {
  /**
   * An interactive connection, which a call made as the member carries: the
   * member's own account.
   */
  member?: Identifier;
  /**
   * A static connection, which a call made as the installation carries: the
   * community's own.
   */
  installation?: Identifier;
}

export interface RequestStep {
  /**
   * Unique among its steps. Later steps, the map and the predicates beside it
   * read this step's answer as 'steps.<name>'.
   */
  name: Identifier;
  request: VendorRequest;
}

/**
 * How a request reads more than one page, one member per method, told apart by
 * 'kind'. Every page is read before the answer is mapped: 'response.body' is
 * then every page's items appended in order, and the status and headers are the
 * last page's. 'max_pages' is how many pages may be read; finding more after
 * that many truncates or refuses, as 'on_limit' says, and a refusal answers
 * 'unavailable: range-too-large'.
 */
export type Paging = PageNumberPaging | LinkHeaderPaging | CursorPaging;

/**
 * Numbered pages from 1, read until one holds fewer than 'per_page' items. Both
 * parameters are added to the request's query.
 */
export interface PageNumberPaging {
  kind: "page_number";
  /**
   * The parameter carrying the page number.
   */
  page_param: QueryName;
  /**
   * The parameter carrying 'per_page'. Absent: the vendor's page size is fixed,
   * and 'per_page' says what it is.
   */
  per_page_param?: QueryName;
  per_page: number;
  items?: PageItems;
  max_pages: MaxPages;
  on_limit: PageLimit;
}

/**
 * The address in the Link header's rel="next", followed until there is none. It
 * must be https on one of the plug-in's hosts.
 */
export interface LinkHeaderPaging {
  kind: "link_header";
  items?: PageItems;
  max_pages: MaxPages;
  on_limit: PageLimit;
}

/**
 * A cursor read from each page and sent with the next, while 'more' holds.
 * Exactly one of 'param' and 'variable' says where it is sent.
 */
export interface CursorPaging {
  kind: "cursor";
  /**
   * The next page's cursor, from this page's 'response'.
   */
  next: Expression;
  /**
   * Whether there is a next page, from this page's 'response'.
   */
  more: Expression;
  /**
   * The query parameter the cursor is sent in.
   */
  param?: QueryName;
  /**
   * The GraphQL variable the cursor is sent in.
   */
  variable?: string;
  items?: PageItems;
  max_pages: MaxPages;
  on_limit: PageLimit;
}

/**
 * A page's items, from that page's 'response'. Absent: its body.
 */
export type PageItems = Expression;

export type MaxPages = number;

/**
 * An HTTP status: one code, or a range of a hundred ('4xx').
 */
export type StatusMatch = number | StatusRange;

/**
 * A vendor answer an endpoint gives its own meaning. Rules are tried in order
 * on every answer, a 2xx included, and the first that matches decides.
 */
export interface ErrorRule {
  status: StatusMatch;
  /**
   * Also required to hold, over the answer as 'response'. Absent: the status
   * alone matches.
   */
  when?: Expression;
  /**
   * What the call answers: one of the endpoint's 'unavailable' codes, one of
   * Initiative's own (invalid, mapping-failed, not-authorized, not-found,
   * range-too-large), or 'transient' for a passing failure such as a throttle,
   * which is answered as one to retry.
   */
  code: Identifier;
}

/**
 * A declarative plug-in's after_connect: a request, or up to 3 steps, made with
 * the access token just obtained, and the answers mapped to what the hook would
 * answer. 'params' holds the flow's own parameters, such as the installation_id
 * an install page returned.
 */
export interface AfterConnect {
  /**
   * The one call. Not beside 'steps'.
   */
  request?: VendorRequest;
  /**
   * Up to 3 calls made in order, each able to read the answers of the ones
   * before it. Not beside 'request'.
   */
  steps?: RequestStep[];
  /**
   * The connection's managed values and its account label, from 'response' (the
   * last call's answer) and 'steps': {"values": {…}, "account_label": "…"}; or
   * the accounts the person picks from, each such an answer: {"choices":
   * [{"values": {…}, "account_label": "…"}, …]}.
   */
  map: Expression;
  /**
   * Refuses the connection when it holds. It reads the map's answer as
   * 'result', beside 'response' and 'steps'.
   */
  refuse_when?: Expression;
  /**
   * What a refusal answers. Given exactly when 'refuse_when' is.
   */
  code?: Identifier;
}

/**
 * Declarative plug-ins: a request Initiative makes on an interval, with this
 * connection's credential, to learn whether the connection still works. A state
 * other than 'ok' is reported once two answers in a row give it.
 */
export interface ConnectionHealth {
  request: VendorRequest;
  /**
   * How often: a whole number of minutes ('15m') or hours ('6h'), at least 5
   * minutes and at most 1440 minutes.
   */
  every: string;
  /**
   * Tried in order; the first that matches gives the state. An answer none
   * matches is 'ok' when it is 2xx and 'unavailable' otherwise.
   */
  states: HealthState[];
}

/**
 * The answers one row matches, and the state they mean. A row naming neither
 * 'status' nor 'when' matches any answer.
 */
export interface HealthState {
  status?: StatusMatch;
  /**
   * Also required to hold, over the answer as 'response'.
   */
  when?: Expression;
  state: ConnectionState;
}

/**
 * What one kind of delivery does: emit an event, change the plug-in's values,
 * or both. It gives 'emit', 'write' or both, and 'map' exactly when it gives
 * 'emit'. Its expressions read 'headers' (names in lowercase), 'payload' (the
 * parsed body), 'connection' (the routed connection's non-secret fields),
 * 'now', 'settings' and 'aliases'.
 */
export interface WebhookEvent {
  /**
   * Whether this row applies.
   */
  when: Expression;
  /**
   * An emit endpoint this manifest declares.
   */
  emit?: NamespacedId;
  /**
   * The event's payload: an object of that endpoint's declared returns.
   */
  map?: Expression;
  /**
   * The changes Initiative makes to the plug-in's values, as the install: a
   * list of at most 100 targeted changes ('targetedChange'). Answering nothing
   * changes nothing.
   */
  write?: Expression;
}

/**
 * A delivery that says what state a connection is in, read as an event's
 * expressions are.
 */
export interface WebhookStatus {
  /**
   * Whether this row applies.
   */
  when: Expression;
  /**
   * A connection this plug-in declares.
   */
  connection: Identifier;
  /**
   * 'ok', 'suspended' or 'removed'.
   */
  state: ConnectionState;
}

/**
 * What a plug-in declares it can do. A plug-in is a container, which names its
 * `service` and answers Initiative's calls, or declarative, which names its
 * `hosts` and no service, and whose endpoints, connection checks, webhook
 * events, schedules and actions Initiative runs itself from the requests and
 * JSONata expressions written here, keeping the values they write on items; one
 * plug-in is never both. A tool plug-in is neither: it declares one tool in its
 * `tool` block, runs no code, and Initiative creates and serves the tool as it
 * does its own. This is the 'definition' field of the document served at
 * /.well-known/initiative-plugin.json, NOT that whole document: a registrar
 * also requires protocol_version, public_id and kind alongside it, and refuses
 * a definition served bare. Generated from the platform's own validator
 * vocabulary. A manifest that satisfies this schema is well-formed, not
 * necessarily acceptable. Cross-references (the endpoint a widget binds, a
 * requires term's connection, an endpoint's service prefix), the
 * direction-specific rules on an endpoint, the features/blocks cross-check in
 * both directions, UTF-8 byte-size caps, the rules tying a connection's flow
 * and token to its scope and fields, what a webhooks block names, what a vendor
 * setup writes to, whether every expression parses, what a declarative request
 * and its steps name, the bounds, ids and endpoints of schedules, which terms
 * each kind's schedules, actions, fields and webhook events take, the unique
 * keys and ids of fields, parts, actions and settings, the unique values of a
 * field's options, what a part's nodes, a field's element actions and an
 * action's endpoint and params name, the placeholders in a part's text, a
 * part's size and depth, what an automation step's fields and their sources
 * name and the languages its words are in, what a tool's checks and required
 * fields hold, the fields a tool's layouts name, the looks they draw them in,
 * the item tables they preview, the fields they tint and sort by, the kinds of
 * a table's lists, the slugs of their presets, and their size and depth are
 * enforced by the platform on publish and are not expressible here.
 */
export interface Manifest {
  /**
   * 'service' for a plug-in that serves or calls something, container or
   * declarative: a declarative plug-in is one with no 'service' block. 'tool'
   * for a tool plug-in, which declares one tool in its 'tool' block and runs no
   * code: beside the tool it carries only 'features' (['tool'], with
   * 'dashboards' when it declares them), 'dashboards', 'default_name',
   * 'min_plugin_api', 'minimum_age', 'availability' and 'help'.
   */
  plugin_kind: "service" | "tool";
  /**
   * A container plug-in's service, which Initiative calls. Absent for a
   * declarative plug-in, whose public id is its listing's.
   */
  service?: {
    /**
     * '<publisher>.<slug>'. The name the deployment's registration is matched
     * by, and the namespace this plug-in's events are emitted under.
     */
    public_id: string;
    protocol?: Protocol;
    /**
     * The scopes this plug-in asks a community to grant: what its installation
     * and member tokens act with. The fixed scopes; 'plugins:<public_id>' for
     * each plug-in this one uses, to call its public endpoints and read the
     * values it shows on items; and '<kind>:read' or '<kind>:write' for each
     * tool plug-in's tool it reaches (at most 24 of those two together). The
     * community grants some or all of them when it installs the plug-in, and a
     * token never carries more than was granted. Writing implies reading.
     * Absent means none.
     */
    scopes?: Array<Scope | PluginScope | ToolScope>;
    /**
     * This plug-in may act through any plug-in the community lets it use, not
     * only those its scopes name as 'plugins:<public_id>'. When a community
     * installs another plug-in, it is asked there whether this one may use it,
     * which grants 'plugins:<public_id>' for it. Absent: only the plug-ins its
     * scopes name.
     */
    calls_plugins?: boolean;
  };
  /**
   * A tool plug-in's tool, and nothing else's.
   */
  tool?: Tool;
  /**
   * What this plug-in contributes. Cross-checked against the blocks present in
   * both directions: a feature with no block, or a block with no feature, is
   * refused.
   */
  features: Feature[];
  default_name?: string;
  /**
   * How old somebody must be to use this plug-in, by where they are. Keys are
   * ISO 3166-1 alpha-2 country codes, upper case, and 'default' for every
   * country not listed: {"default": 16, "US": 13}. The age of digital consent
   * differs by country, inside the EU as well as outside it, which is why a
   * region is a country rather than a regime. Absent, or a country with no
   * entry and no 'default': the deployment's own minimum applies. A
   * declaration, not a gate: whether a deployment enforces it, and how it
   * learns somebody's age and country, are its decisions. At most 64 entries,
   * each from 13 to 21.
   */
  minimum_age?: Record<string, number>;
  /**
   * The oldest plug-in API contract this plug-in needs, as 'MAJOR.MINOR':
   * '4.1'. The contract is the plug-in API published with
   * initiative-plugin-sdk, versioned as that package is. A deployment serving
   * contract S can run it when S has the same major version and a minor version
   * at least this one's. Absent: any contract; the plug-in makes no claim.
   * Beside a listing's min_app_version, the oldest Initiative release it runs
   * on, this says what the plug-in calls rather than which release serves it.
   */
  min_plugin_api?: string;
  /**
   * Which communities may use this version of the plug-in: 'none', every
   * community; 'beta', only the communities the deployment's owner picks;
   * 'operations', only the deployment's operations community. Absent: 'none'.
   * Declared per version, as every field here is: a release that leaves it out
   * declares 'none'.
   */
  availability?: Availability;
  /**
   * Declarative plug-ins, which must name at least one: every host their
   * requests, paging and links may reach. A container plug-in names none.
   */
  hosts?: Host[];
  /**
   * Declarative plug-ins only.
   */
  auth?: VendorAuth;
  /**
   * Declarative plug-ins: the scopes this plug-in asks a community to grant,
   * all of them read scopes ('<resource>:read'). A declarative plug-in keeps
   * its own values on items it can read and does not call Initiative, and
   * Initiative keeps them only on items these scopes read. A container plug-in
   * declares its scopes in its service block.
   */
  scopes?: Array<Scope | PluginScope | ToolScope>;
  vendor?: Vendor;
  connections?: Connection[];
  webhooks?: Webhooks;
  /**
   * The plug-in takes email: a community that installs it can give the
   * installation an address, and Initiative posts each email one of its members
   * sends there, as received, to the plug-in's 'email' hook, naming the member.
   * An empty object. Container plug-ins only.
   */
  email?: Record<string, never>;
  /**
   * What Initiative runs on an interval for each community: a container
   * plug-in's schedule hook, or a declarative plug-in's read and the values it
   * writes from the answer. At most 8.
   */
  schedules?: Schedule[];
  endpoints?: Endpoint[];
  /**
   * A read endpoint whose declared returns describe this community's standing
   * with your service — what it has used, what it is allowed. A deployment may
   * render them on the community's own settings page, beside its own figures.
   * Whether it does is the deployment's decision and not this manifest's: a
   * plug-in the operator did not ship is declaring where it would like to
   * appear, which is not the same as appearing.
   */
  community_summary?: NamespacedId;
  widgets?: Widget[];
  pages?: Page[];
  /**
   * Sign in with Initiative: people may also open the plug-in at its own
   * address, full-window, signing in with their Initiative account through
   * OpenID Connect's authorization code flow. The sign-in reaches the person's
   * whole account: the ID token lists every community where they may open the
   * plug-in, each with its places, and renews against Initiative. Needs
   * 'pages'. Absent: the plug-in's pages open only inside Initiative.
   */
  sign_in?: {
    /**
     * The id of one of this plug-in's pages: the page somebody lands in after
     * signing in at the plug-in's own address. Who may open it is decided as
     * for that page inside Initiative: a sign-in reaches only the places where
     * the person could open it there.
     */
    page: Identifier;
    /**
     * Where Initiative sends somebody back with an authorization code: this
     * path on the origin the deployment serves the plug-in's pages from.
     * Matched exactly.
     */
    return_path: Path;
  };
  /**
   * Ready-made dashboards that come with this plug-in. Publishing the plug-in
   * publishes one ordinary dashboard listing per entry, offered to communities
   * that install the plug-in. A service plug-in's arrange its own widgets, fed
   * by its own read endpoints. A tool plug-in's are Initiative's built-in
   * widgets, each drawing a query over the plug-in's own tables.
   */
  dashboards?: BundledDashboard[];
  /**
   * How the plug-in's values on items are shown there. Any plug-in may keep
   * values on items: a container writes them with its installation token, and
   * for a declarative plug-in Initiative writes them from the plug-in's
   * expressions.
   */
  fields?: Field[];
  /**
   * Pieces of items' pages and views, built from Initiative's components and
   * bound to the plug-in's fields and actions.
   */
  parts?: Part[];
  /**
   * What a reader may run on an item: a container plug-in's write endpoints,
   * which its handlers answer, or a declarative plug-in's calls and changes to
   * its values, which Initiative makes.
   */
  actions?: Action[];
  automations?: Automations;
  /**
   * Values the community's admins set on the install, which the plug-in's
   * expressions and its parts' text read. At most 16.
   */
  settings?: Setting[];
  /**
   * What the community decides who may do with this plug-in, at most 16. Every
   * page, field, part, action and endpoint answers to one: the one it names, or
   * 'use' at its level. Absent: 'use' alone, at each level, which inside an
   * initiative members start without.
   */
  permissions?: Permission[];
  /**
   * Help with the plug-in, keyed by language tag: markdown of at most 2000
   * characters in each language. Initiative shows it behind a '?' where the
   * plug-in's connections are set up, on the last step of adding it and in its
   * settings, in the reader's language, or failing that in any.
   */
  help?: Record<string, string>;
}