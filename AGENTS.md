# AGENTS.md — Loewe TV

Home Assistant custom integration (`custom_components/loewe`) for Loewe TVs over the TV's SOAP Remote API, installed through HACS. This repository started as a fork of [gadgetbazza/hass-loewetv-remoteapi](https://github.com/gadgetbazza/hass-loewetv-remoteapi) and is now a project of its own; the README's "About this project" credits the original and says what was added.

English everywhere: code, comments, commits, pull requests, specs and documentation. German appears only as real data from the TV (programme titles, channel names) in tests and examples.

## Specs and changes: OpenSpec

Behaviour is specified in `openspec/specs/<capability>/spec.md`; project context and artifact rules are in `openspec/config.yaml`. Every change to behaviour goes through an OpenSpec change (`/openspec-propose`, `/openspec-apply-change`, `/openspec-archive-change`; `/openspec-explore` to think a change through first).

- Specs grow with changes. Behaviour from the original integration gets a spec when a change touches it, not before.
- Archive the change in the same pull request as its implementation, so the specs on `main` match the code on `main`.
- The archived `design.md` is the decision record; there are no separate ADRs.
- Ideas and bugs are GitHub issues.

Run OpenSpec with telemetry off: `OPENSPEC_TELEMETRY=0 npx -y @fission-ai/openspec@2.4.2 validate --all --strict` (the version CI uses).

## Single source

Each rule lives in one place and everything else links to it:

| Topic | Owner |
| --- | --- |
| Behaviour | `openspec/specs/` |
| Project context for changes | `openspec/config.yaml` |
| User documentation (installation, options, features) | `README.md` |
| Attribution of external sources | `THIRD_PARTY_NOTICES.md` |
| What CI and releases run | `.github/workflows/` |
| Repository rules for agents | this file |

## Working rules

- Tests first: a failing test, then the fix. Tests stay offline (`aioclient_mock`); a test module names the spec it verifies in its docstring.
- Run the full suite before calling work done: `pip install -r requirements_test.txt`, once `python -m playwright install --only-shell chromium` (the dashboard card is tested in a real browser), then `python -m pytest -q`. A failed browser test leaves a screenshot in `test-results/`.
- CI has no TV. Behaviour that needs one is checked on a real Loewe TV by the maintainer and listed under "Manual checks" in the pull request.
- Licence notices: a file from the original integration that was changed here carries a `# Modified in <year> by quasipapa (based on gadgetbazza/hass-loewetv-remoteapi): <what>.` line at the top (extend it when changing the file again); a new file starts with `# Copyright <year> quasipapa` and `# SPDX-License-Identifier: Apache-2.0`.
- Keep the repository public-safe: no IP addresses, host names, tokens or other details of anyone's home or Home Assistant set-up. Logs and diagnostics from a real Home Assistant go into `logs/`, which git ignores.

## Git and releases

- One branch per OpenSpec change (`<kind>/<change-name>`, e.g. `feat/add-sleep-timer`), one pull request into `main`. The maintainer merges once the checks are green; history on `main` is only added to.
- `main` is protected on GitHub, for admins too: every change, a version bump included, reaches it through a pull request whose required checks (`pytest`, `hassfest`, `openspec`, `validate-hacs`) are green. Renaming one of these jobs in `.github/workflows/` needs the same rename in the branch protection, or pull requests wait for a check that never comes.
- Pull requests answer the questions in `.github/pull_request_template.md`.
- Issues, pull requests and code live in `quasipapa/hass-loewe-tv` only. Look into the original repository (gadgetbazza/hass-loewetv-remoteapi), or open an issue or pull request there, only when the maintainer asks for it.
- Release: raise `version` in `custom_components/loewe/manifest.json`, merge, then push the tag `v<version>`. The release workflow runs the tests and validation and publishes the GitHub release that HACS installs.

## Definition of done

1. `python -m pytest -q` passes.
2. `openspec validate --all --strict` passes, and the change is archived.
3. README updated when users see a difference.
4. Pull request template answered, including manual checks on a real TV where needed.
