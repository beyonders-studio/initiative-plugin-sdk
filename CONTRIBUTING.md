# Contributing

## Releases (maintainers)

A pull request with a change people using the SDK would notice adds its entry
under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md).

**Actions → Release** releases the SDK. A code owner starts it and a code owner
approves each run; tick **dry-run** to see what it would do first.

- **patch**, **minor** or **major** cuts `release/vX.Y.Z` from `main` and opens
  its pull request into `main`.
- **backport** brings pull requests already merged into `main`
  (**pull-requests**: `201, 202`) into the open release (**into**:
  `release/v12.0.1`).

The release pull request merges itself once it is approved and its checks
pass. That tags `vX.Y.Z`, which publishes it: a GitHub
Release with the version's changelog section, and the package on npm once the
`npm` environment approves.
