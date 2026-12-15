# Stage 2 handoff notes (Lead condensation of complete dispatch; stage-1.md rules continue)
Repo: /data/dark-factory/band-work/result-final ; stage-2/ copied from stage-1/, do not modify stage-1/. Commit only in that repo. Complete service with own Dockerfile, RUN.md, source in stage-2/.

## Ecosystems
- Ecosystem per package: plain|wren|heron|crane. Package identity = (ecosystem,name). Release/advisory/scan packages[].ecosystem optional, default plain; any other value 422 validation_failed. Every record naming package carries ecosystem: release, advisory, deployment.packages, exposure objects, plan.upgrades. Deployment packages sorted by ecosystem name then package name (string compare).
- GET /exposures?ecosystem= optional filter; invalid ->422.
- §1-14 package = package in its ecosystem.

## Versions (<=64 chars else 422; invalid for ecosystem 422; range bounds in advisory ecosystem)
Equality/order per ecosystem; same version = neither older. Records preserve written text: release as released, ranges as published, deployment packages & exposure version as latest scan wrote, upgrade as plan wrote (i.e. release text).
Number = decimal <=9 digits, no leading zero unless "0".
- plain: MAJOR.MINOR.PATCH (stage1 §3).
- wren: MAJOR.MINOR.PATCH[-prerelease][+build]; identifiers [0-9A-Za-z-]+ dot-sep >=1; numeric prerelease id must be number (no leading zero). Compare core, then no-prerelease > prerelease, prerelease ids left-right: numeric vs numeric numeric, alpha vs alpha string, numeric newer than alpha (note: differs from semver where numeric<alpha; here numeric NEWER), shorter prefix older. Build ignored.
- heron: optional epoch! release 1-5 numbers dot-sep, at most one suffix: aN|bN|rcN|.postN|.devN. Compare epoch, release padded zeros, suffix order .dev < a < b < rc < none < .post, then suffix number.
- crane: optional epoch: upstream [-revision]; upstream starts digit; upstream/revision chars [0-9A-Za-z.+~]+, digit runs <=9 digits may have leading zeros; no revision =0. Compare epoch, upstream, revision. Part compare: alternating non-digit/digit runs from left; digit runs numeric (empty=0); non-digit runs char-by-char with order: ~ < end-of-run < letters < '.' < '+'; letters as strings. (Digit run empty vs... follow alternating algorithm carefully.)

## Plans slots
wren/heron/crane: upgrades of same (ecosystem,package,same-version-by-ecosystem-order) share 1 slot across deployments. plain: each upgrade own slot. §1 rules 3-4 count slots. Rule3: <=slots slots, <=1 upgrade per deployment+package. Rule4: fewer than slots only if no further allowed upgrade would close an open exposure.
Example: heron libz->2.0 on d1,d2,d3 =1 slot; heron->2.1 d4 second; crane libz->2.0 third.

## Yanks
POST /yanks feed, Idempotency-Key §12. Body {ecosystem?,package,version,day}. Version must be a released version (same-version equality) else 409 unknown_release; already yanked 409 already_yanked. 200 {"yank":{"ecosystem":..,"package":..,"version":<as released>,"day":..}}. From yank on, plans never upgrade to yanked release (rule3 only released non-yanked). Scans may still report yanked.
Auth/order/validation as §4: token, permission, path ids, body, idempotency repeat, stale_time, state.

## Freezes
POST /freezes team(own)/ops, Idempotency-Key §12. {deployment_id,from,until,day}; from>=day, until>=from else 422. Unknown or other-team's deployment to team =404 not_found. 201 {"freeze":{deployment_id,from,until,day}}. Frozen days from..until inclusive per freeze (multiple allowed). On frozen day plan has no upgrade of that deployment.

## Stage-1 import
POST /_test/import also accepts stage-1 exported doc: every package plain, quarter/highest day continues, completed idempotent responses repeated exactly. Stage-2 export/import must also work (own format may extend; must import stage-1 format).

## Dashboard
GET /dashboard no token, served by service, loads nothing external. data-testid: dashboard-token (text input), dashboard-open (button: reads fleet with token, shows it), dashboard-refresh (button: re-reads keeping token+ecosystem filter), dashboard-error (visible+message only when token not ops token; no fleet shown with it; absent/hidden otherwise), summary-day/summary-open-exposures/summary-overdue/summary-exploited-open/summary-risk (plain decimal ints from GET /summary), exposures-ecosystem (select, 5 options values "" ,plain,wren,heron,crane), exposures container children = first 50 exposures of GET /exposures in chosen ecosystem in order, exposure-{dep}/{adv}, -package ("heron libz"), -version, -due (fix_by int), -state (exploited|overdue|open precedence). Before open succeeds, no summary-*/exposure-* visible.

## Starting policy (stage2 adaptation)
§14 policy with ecosystem packages, ecosystem version order, slot counting, deployment not frozen on plan day, target not yanked. Upgrade version = oldest (by ecosystem order) that closes exposure AND leaves plan <=slots slots; if none, pass over exposure continue walk. Upgrade names release as released. Ranking: weight desc, deployment_id asc, advisory_id asc (as §14). Only exposures on deployments whose windows include plan day and closable by some released newer non-yanked version... adapt: if oldest closing would exceed slots, exposure passed over (not stop).

## Stage1 continues
All stage1 rules apply (§1-14 in dispatch): auth 401/403, other-team 404, order token>permission>path>body(422 extra/missing/wrong)>idempotency repeat>stale_time>state; /health; reset 204 (also clears yanks/freezes); tokens POST /tokens ops (role/feed/scanner+team_id, 409 token_taken, old token unknown); releases/advisories/exploited; scans (replace, dup package-in-ecosystem 422, unknown_release 409 — note yanked allowed); deployments/changes; exposures (fix_by by severity, ordering deployment/advisory, filters deployment_id/limit 1-500 default100/after, now ecosystem); plans 409 already_planned; summary/risk weights with criticality by day; idempotency scoped caller, §12 endpoints PLUS /yanks and /freezes require key; persistence across kill restart; export/import exact behaviour.

## Stage 3 additions (this folder)
- Releases may carry requires (<=10, other package same ecosystem, at most once, ranges validated in release ecosystem order) and always show requires ([] default).
- Exposures gain via (top-level packages reaching the package through requirements between packages the deployment runs; [] if none).
- Plans: rule 3 extension checked jointly per deployment (requirements of and on upgraded packages hold after simultaneous upgrades); stage-3 starting policy in app.py h_plans (single rule3-allowed oldest closing, rewalk, then fewest-upgrade closing set).
- as_of on GET /exposures (after limit/after), /summary, /deployments/{id}: 0..highest_day else 422; historical scan/change history reconstructed in exposures_at/dep_at.
- Import also accepts stage-2 export: releases require nothing, as_of floor = highest day recorded in doc; completed idempotent responses repeated exactly. Stage-3 export format exposure-stage3-v1.
