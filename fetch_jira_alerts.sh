#!/usr/bin/env bash
#
# Fetch every alert (workflow) in a Sentry org that has a Jira Cloud or
# Jira Data Center / Server action.
#
# API: GET /api/0/organizations/{org}/workflows/
#      https://docs.sentry.io/api/monitors/fetch-alerts/
#
# Action types matched:
#   jira         -> Jira Cloud
#   jira_server  -> Jira Data Center / Server
#
# Usage:
#   export SENTRY_AUTH_TOKEN=sntryu_...
#   ./fetch_jira_alerts.sh                # org "demo", summary table
#   ./fetch_jira_alerts.sh --json         # full JSON of the matching alerts
#   SENTRY_ORG=my-org ./fetch_jira_alerts.sh
#   SENTRY_BASE_URL=https://de.sentry.io ./fetch_jira_alerts.sh   # EU region
#
# Requires: curl, jq

set -euo pipefail

ORG="${SENTRY_ORG:-demo}"
BASE_URL="${SENTRY_BASE_URL:-https://sentry.io}"
PER_PAGE=100
OUTPUT="table"
[[ "${1:-}" == "--json" ]] && OUTPUT="json"

if [[ -z "${SENTRY_AUTH_TOKEN:-}" ]]; then
  echo "Error: set SENTRY_AUTH_TOKEN (needs alerts:read / org:read scope)." >&2
  exit 1
fi
for bin in curl jq; do
  command -v "$bin" >/dev/null || { echo "Error: $bin is required." >&2; exit 1; }
done

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT

# --- Fetch all pages (Sentry paginates with a Link header + cursor) ---------
url="${BASE_URL}/api/0/organizations/${ORG}/workflows/?per_page=${PER_PAGE}"
all="$tmp_dir/all.json"
echo '[]' > "$all"
page=0

while [[ -n "$url" ]]; do
  page=$((page + 1))
  status=$(curl -sS -w '%{http_code}' \
    -H "Authorization: Bearer ${SENTRY_AUTH_TOKEN}" \
    -D "$tmp_dir/headers" -o "$tmp_dir/body.json" "$url")

  if [[ "$status" != "200" ]]; then
    echo "Error: HTTP $status from $url" >&2
    cat "$tmp_dir/body.json" >&2; echo >&2
    exit 1
  fi

  jq -s '.[0] + .[1]' "$all" "$tmp_dir/body.json" > "$tmp_dir/merged.json"
  mv "$tmp_dir/merged.json" "$all"

  # Next page: the rel="next" link whose results="true"
  url=$(grep -i '^link:' "$tmp_dir/headers" \
    | tr ',' '\n' \
    | grep 'rel="next"' \
    | grep 'results="true"' \
    | sed -E 's/.*<([^>]+)>.*/\1/' || true)
done

total=$(jq 'length' "$all")
echo "Fetched ${total} alerts from org '${ORG}' (${page} page(s))." >&2

# --- Filter to alerts with a Jira Cloud / Jira DC action --------------------
# Actions can live under actionFilters[].actions and (defensively) triggers.actions.
jq '
  def jira_label:
    if .type == "jira" then "Jira Cloud"
    elif .type == "jira_server" then "Jira DC/Server"
    else empty end;

  [ .[]
    | . as $w
    | [ ($w.actionFilters // [])[].actions[]?, ($w.triggers.actions // [])[]? ]
      | map(select(.type == "jira" or .type == "jira_server"))
    | select(length > 0)
    | {
        id: $w.id,
        name: $w.name,
        enabled: $w.enabled,
        environment: $w.environment,
        detectorIds: $w.detectorIds,
        lastTriggered: $w.lastTriggered,
        jiraActions: map({
          id,
          type,
          kind: jira_label,
          integrationId,
          status,
          data,
          config
        })
      }
  ]
' "$all" > "$tmp_dir/jira.json"

matched=$(jq 'length' "$tmp_dir/jira.json")
echo "${matched} alert(s) have a Jira Cloud or Jira DC action." >&2

if [[ "$OUTPUT" == "json" ]]; then
  cat "$tmp_dir/jira.json"
else
  {
    printf 'ID\tNAME\tENABLED\tJIRA TYPES\tINTEGRATION IDS\tURL\n'
    jq -r --arg base "$BASE_URL" --arg org "$ORG" '
      .[] | [
        .id,
        .name,
        (.enabled | tostring),
        ([.jiraActions[].kind] | unique | join(", ")),
        ([.jiraActions[].integrationId | tostring] | unique | join(", ")),
        "\($base)/organizations/\($org)/monitors/alerts/\(.id)/"
      ] | @tsv
    ' "$tmp_dir/jira.json"
  } | column -t -s $'\t'
fi
