# Verification Runbook for project sandbox setup

Unexecuted integration checks for `docker-sandboxes-setup`. They use a fresh
isolated app, a disposable project, and the `shell` agent so no model-provider
credential is needed. Prerequisites: standalone `sbx` v0.56.0 or later, Git,
a supported local runtime, and a Docker account.

Run from one shell. Keep every command on the same `--app-name`. A fresh
`--app-name` has isolated daemon state and does not inherit the default app's
Docker login; step 1 therefore requires an app-scoped `sbx login`. Do not run
against the default daemon, a real project, or real credentials. Negative
checks intentionally fail; clean up only names created here.

## 1. Create the isolated project and app

```bash
APP="s-$(date +%s)-$$"  # unique suffix, at most 20 characters
WORK=$(mktemp -d)
PROJECT="$WORK/project"
mkdir -p "$PROJECT"
printf 'sandbox setup check\n' > "$PROJECT/README.md"
git init -q -b main "$PROJECT"
git -C "$PROJECT" -c user.name=Test -c user.email=test@example.invalid add README.md
git -C "$PROJECT" -c user.name=Test -c user.email=test@example.invalid commit -q -m initial
sbx --app-name "$APP" version
sbx --app-name "$APP" policy init balanced
# Human step: complete Docker sign-in for THIS isolated app.
# Interactive: sbx --app-name "$APP" login
# Headless: the user supplies a PAT from their own secret store:
#   sbx --app-name "$APP" login --username "$DOCKER_USERNAME" --password-stdin
sbx --app-name "$APP" diagnose --format json > "$WORK/login-check.json"
```

Pass: the version prints and the isolated global policy initializes. The
`authentication` check must pass before create/exec. If the app already has a
policy, stop rather than resetting it; use a fresh `APP`. If login fails, do
not proceed to sandbox creation.

## 2. Check diagnostic IDs, not display text

```bash
sbx --app-name "$APP" diagnose --format json > "$WORK/diagnose.json"
python3 - "$WORK/diagnose.json" <<'PY'
import json, sys
report = json.load(open(sys.argv[1]))
checks = {c["id"]: c for c in report["checks"]}
for required in ("authentication", "global-network-policy"):
    assert required in checks, (required, sorted(checks))
assert checks["global-network-policy"]["status"] == "pass", checks["global-network-policy"]
print("diagnose check IDs present")
PY
```

Pass: the required IDs exist; policy passes. On a host that is not signed in
to Docker, `authentication` may not pass — perform the user login step and
rerun rather than changing the assertion to a display-name match.

## 3. Create and verify a bind-mounted project sandbox

```bash
sbx --app-name "$APP" create --name setup-bind shell "$PROJECT"
sbx --app-name "$APP" ls --json > "$WORK/ls.json"
python3 - "$WORK/ls.json" <<'PY'
import json, sys
rows = json.load(open(sys.argv[1]))
match = [r for r in rows if r.get("name") == "setup-bind"]
assert len(match) == 1, rows
print("setup-bind listed")
PY
sbx --app-name "$APP" exec setup-bind sh -c 'test -f README.md && grep -q "sandbox setup check" README.md && printf verified'
```

Pass: the sandbox is listed and `verified` prints from the mounted project.

## 4. Verify clone-mode preconditions and fetch-back

```bash
sbx --app-name "$APP" create --clone --name setup-clone shell "$PROJECT"
git -C "$PROJECT" remote -v | grep sandbox-setup-clone
sbx --app-name "$APP" exec setup-clone sh -c 'test -f README.md && printf clone-visible'
git -C "$PROJECT" fetch sandbox-setup-clone
```

Pass: the clone sees the project and the fetch succeeds. Do not remove the
clone-mode sandbox until any work has been fetched.

## 5. Confirm missing-policy behavior is not destructive

```bash
sbx --app-name "$APP" policy ls --json > "$WORK/policy.json"
```

Pass: policy inspection works without changing it. Static review must
confirm this runbook contains no `sbx policy reset`, `sbx reset`,
`sbx rm --all`, or `sbx prune` command; policy and cleanup are never used
as setup shortcuts.

## 6. Clean up only this disposable app

```bash
sbx --app-name "$APP" rm --force setup-bind setup-clone
sbx --app-name "$APP" ls --json
sbx --app-name "$APP" daemon stop
rm -rf "$WORK"
```

Pass: both named test sandboxes are gone and the isolated daemon stops. The
project directory is disposable; no host project was mounted.