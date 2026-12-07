#!/usr/bin/env bash
set -euo pipefail

commit=$(git rev-parse HEAD)
commit_time=$(git show -s --format=%ct "$commit")
workspace=$(mktemp -d)
trap 'rm -rf -- "$workspace"' EXIT
git archive --format=tar "$commit" | gzip -n > "$workspace/carbonpanel.tar.gz"
git show "$commit:scripts/install-carbonpanel.sh" > "$workspace/install.sh"
bash -n "$workspace/install.sh"
cd "$workspace"
digest=$(sha256sum carbonpanel.tar.gz | cut -d ' ' -f 1)
jq -n --arg commit "$commit" --arg sha256 "$digest" --argjson commit_time "$commit_time" \
    '{branch:"master",$commit,$sha256,$commit_time}' > latest.json
prefix="panel/releases/$commit"
cat > index.html <<HTML
<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CarbonPanel server downloads</title>
<h1>CarbonPanel server</h1>
<p>Latest master revision <code>${commit:0:12}</code></p>
<ul>
  <li><a href="/install.sh">Installer</a></li>
  <li><a href="/$prefix/carbonpanel.tar.gz">Source archive</a></li>
  <li><a href="/panel/latest.json">Release metadata and SHA-256</a></li>
</ul>
</html>
HTML

: "${R2_ACCOUNT_ID:?Set the Cloudflare account ID}"
: "${R2_RELEASE_BUCKET:?Set the dedicated R2 bucket name}"
: "${R2_PUBLIC_URL:?Set the public HTTPS download origin}"
: "${AWS_ACCESS_KEY_ID:?Set the bucket-scoped R2 access key}"
: "${AWS_SECRET_ACCESS_KEY:?Set the bucket-scoped R2 secret key}"
[[ "$R2_PUBLIC_URL" == https://* ]]
export AWS_DEFAULT_REGION=auto
export AWS_REQUEST_CHECKSUM_CALCULATION=when_required
export AWS_RESPONSE_CHECKSUM_VALIDATION=when_required
aws_r2=(aws --endpoint-url "https://$R2_ACCOUNT_ID.r2.cloudflarestorage.com" s3api)

upload() {
    "${aws_r2[@]}" put-object --bucket "$R2_RELEASE_BUCKET" --key "$1" \
        --body "$2" --content-type "$3" --cache-control "$4" > /dev/null
}

upload "$prefix/carbonpanel.tar.gz" carbonpanel.tar.gz application/gzip 'public, max-age=300'
curl -fsSI --retry 3 --max-time 20 "${R2_PUBLIC_URL%/}/$prefix/carbonpanel.tar.gz" > /dev/null
upload panel/latest.json latest.json application/json no-store
upload install.sh install.sh text/plain no-store
upload panel/index.html index.html 'text/html; charset=utf-8' no-store
curl -fsS --retry 3 --max-time 20 "${R2_PUBLIC_URL%/}/panel/latest.json" \
    | jq -e --arg commit "$commit" '.commit == $commit' > /dev/null
curl -fsS --retry 3 --max-time 20 "${R2_PUBLIC_URL%/}/install.sh" -o public-install.sh
cmp install.sh public-install.sh
curl -fsS --retry 3 --max-time 20 "${R2_PUBLIC_URL%/}/panel/index.html" -o public-index.html
cmp index.html public-index.html

# Only this channel's previous source snapshots belong to this cleanup.
"${aws_r2[@]}" list-objects-v2 --bucket "$R2_RELEASE_BUCKET" --prefix panel/releases/ > objects.json
jq -r --arg current "$prefix/carbonpanel.tar.gz" '
    .Contents[]?.Key
    | select(test("^panel/releases/[0-9a-f]{40}/carbonpanel\\.tar\\.gz$") and . != $current)
' objects.json > obsolete.txt
while IFS= read -r key; do
    "${aws_r2[@]}" delete-object --bucket "$R2_RELEASE_BUCKET" --key "$key" > /dev/null
    printf 'Removed %s\n' "$key"
done < obsolete.txt
printf 'Mirrored panel master at %s to %s\n' "$commit" "$R2_PUBLIC_URL"
