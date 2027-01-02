/**
 * `initiative-plugin-sdk/manifest`: the contract as types, the plug-in's one
 * definition, and the rule for which plug-in API contract a manifest's
 * `min_plugin_api` runs on. Checking a manifest is in
 * `initiative-plugin-sdk/testing`: a running plug-in imports this, and the
 * check's schema and expression engine with it.
 */

export * from "./contract.js";

export {
  definePlugin,
  defineEndpoint,
  MANIFEST_PATH,
  type ActionDeclaration,
  type Actor,
  type AfterConnectAnswer,
  type AfterConnectCall,
  type AfterConnectChoice,
  type BackupCall,
  type BackupScope,
  type PluginContext,
  type PluginDefinition,
  type PluginDocument,
  type Call,
  type CallableEndpoint,
  type CommunityHook,
  type CommunityStatusCall,
  type EntitlementCall,
  type PluginStatus,
  type PluginStatusCall,
  COMMUNITY_HOOKS,
  type ConnectionDeclaration,
  type DashboardDeclaration,
  type DeclarativeScheduleDeclaration,
  type EmailCall,
  type EmittedEndpoint,
  type EndpointCall,
  type EndpointDeclaration,
  type Handoff,
  type Hooks,
  type ItemRef,
  type ListingDeclaration,
  type Outcome,
  type PageCall,
  type PageDeclaration,
  type Params,
  type ParamSpec,
  type ParamValue,
  type Result,
  type RestoreCall,
  type ReturnSpec,
  type RevokeCall,
  type RuntimeDeclaration,
  type RuntimeFact,
  type ScheduleCall,
  type ScheduleDeclaration,
  type SetupAnswer,
  type SetupCall,
  type SetupOption,
  type SetupQuestion,
  type SetupStep,
  type StepDeclaration,
  type WebhookCall,
  type WidgetDeclaration,
} from "./define.js";

export { pluginApiCompatible } from "./plugin-api.js";

export type { Jwks, PublicJwk } from "./keys.js";
