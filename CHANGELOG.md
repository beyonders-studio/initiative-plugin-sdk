# Changelog

All notable changes to initiative-plugin-sdk will be documented in this file.
Releases up to 12.0.0 have their notes on
[GitHub Releases](https://github.com/beyonders-studio/initiative-plugin-sdk/releases).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `suffix` on a setting: text Initiative shows after its box, such as `.myshopify.com` after a store's name.

### Changed

- **Breaking.** A tag holds a value and belongs to the community or one initiative, and an initiative's own fields are its tags. Every create and update takes `tags`, each `{ tag_id, value }`, in place of `tag_ids`; a read's tags carry each tag's type and value; `set_tags` (`PUT /tags/values/{target}/{entity_id}`) sets one thing's, in place of `set_tool_tags`.
- **Breaking.** A property names its owner as `owner` and `owner_id`, in place of `project_id` and `collection_id`: a project's, a collection's, a calendar's, a wiki's or a tool plug-in's tool's.
- **Breaking.** A plug-in's values are its properties, as Initiative names them: `client.metadata` is `client.properties` (in Python `properties`, `set_properties` and `find_properties`) on `/plugin-platform/installation/properties`, and the contract's caps are `propertyKey`, `propertyValueBytes` and the rest. A collection's are `file_properties`, its files' `collection_properties`, set on `/collections/{id}/files/{file_id}/properties`, and a change to them is reported under the facet `properties`.

### Removed

- **Breaking.** The `properties:read` and `properties:write` scopes. A tool's properties take the tool's own scopes, and tags `tags:read` and `tags:write`.
- **Breaking.** The `tagged_with` relationship type: a tag on a thing is a value of the tag.
