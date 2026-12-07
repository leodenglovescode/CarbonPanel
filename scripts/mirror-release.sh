#!/usr/bin/env bash
set -euo pipefail

: "${GH_REPO:?Set the GitHub source repository}"

workspace=$(mktemp -d)
trap 'rm -rf -- "$workspace"' EXIT
cd "$workspace"

# Resolve this inside the serialized job so retrying an old Android build
# cannot roll back the mirror. Only GitHub's latest stable release is eligible.
gh api "repos/$GH_REPO/releases/latest" > github.json
tag=$(jq -er '.tag_name' github.json)
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
apk="carbonpanel-$tag.apk"
source_archive="carbonpanel-$tag.tar.gz"
prefix="releases/$tag"
gh release download "$tag" --repo "$GH_REPO" \
    --pattern "$apk" --pattern carbonpanel-version.json
jq -e --arg tag "$tag" '.tag == $tag and .versionName == ($tag | ltrimstr("v"))' \
    carbonpanel-version.json >/dev/null
expected=$(jq -er --arg apk "$apk" '.assets[] | select(.name == $apk) | .digest' github.json)
[[ "$expected" == "sha256:$(sha256sum "$apk" | cut -d' ' -f1)" ]]
gh api "repos/$GH_REPO/tarball/$tag" > "$source_archive"
tar -xOzf "$source_archive" --wildcards '*/scripts/install-carbonpanel.sh' > install.sh
bash -n install.sh
sha256sum "$apk" "$source_archive" carbonpanel-version.json install.sh > SHA256SUMS

jq --arg path "/$prefix" --arg apk "$apk" --arg source "$source_archive" \
    '. + {apk: ($path + "/" + $apk), source: ($path + "/" + $source), checksums: ($path + "/SHA256SUMS")}' \
    carbonpanel-version.json > latest.json
cat > index.html <<HTML
<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CarbonPanel downloads</title>
<h1>CarbonPanel $tag</h1>
<ul>
  <li><a href="/$prefix/$apk">Android APK</a></li>
  <li><a href="/$prefix/$source_archive">Source for this APK</a></li>
  <li><a href="/$prefix/SHA256SUMS">SHA-256 checksums</a></li>
  <li><a href="/panel/index.html">Latest server installer and source</a></li>
</ul>
</html>
HTML

if [[ "${1:-}" == --prepare-only ]]; then
    sha256sum --check SHA256SUMS
    if [[ -n "${2:-}" ]]; then
        [[ "$2" == /* && -d "$2" ]]
        cp "$apk" "$source_archive" carbonpanel-version.json install.sh SHA256SUMS latest.json index.html "$2/"
    fi
    printf 'Validated mirror files for %s\n' "$tag"
    exit
fi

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

asset_cache='public, max-age=300'
upload "$prefix/$apk" "$apk" application/vnd.android.package-archive "$asset_cache"
upload "$prefix/$source_archive" "$source_archive" application/gzip "$asset_cache"
upload "$prefix/install.sh" install.sh text/plain "$asset_cache"
upload "$prefix/carbonpanel-version.json" carbonpanel-version.json application/json "$asset_cache"
upload "$prefix/SHA256SUMS" SHA256SUMS text/plain "$asset_cache"

# Check public reachability before handing readers the new paths.
for file in "$apk" "$source_archive" install.sh carbonpanel-version.json SHA256SUMS; do
    curl -fsSI --retry 3 --max-time 20 "${R2_PUBLIC_URL%/}/$prefix/$file" > /dev/null
done
upload latest.json latest.json application/json no-store
upload index.html index.html 'text/html; charset=utf-8' no-store
curl -fsS --retry 3 --max-time 20 "${R2_PUBLIC_URL%/}/latest.json" \
    | jq -e --arg tag "$tag" '.tag == $tag' > /dev/null
curl -fsS --retry 3 --max-time 20 "${R2_PUBLIC_URL%/}/index.html" \
    | grep -F "href=\"/$prefix/$apk\"" > /dev/null

# Only remove files in this mirror's release layout after the new release is
# available. A failed upload leaves the previous downloads available.
"${aws_r2[@]}" list-objects-v2 --bucket "$R2_RELEASE_BUCKET" --prefix releases/ > objects.json
jq -r --arg prefix "$prefix/" '
    .Contents[]?.Key
    | select(test("^releases/v[0-9]+\\.[0-9]+\\.[0-9]+/(carbonpanel-v[0-9]+\\.[0-9]+\\.[0-9]+\\.(apk|tar\\.gz)|install\\.sh|carbonpanel-version\\.json|SHA256SUMS)$"))
    | select(startswith($prefix) | not)
' objects.json > obsolete.txt
while IFS= read -r key; do
    "${aws_r2[@]}" delete-object --bucket "$R2_RELEASE_BUCKET" --key "$key" > /dev/null
    printf 'Removed %s\n' "$key"
done < obsolete.txt
printf 'Mirrored %s to %s\n' "$tag" "$R2_PUBLIC_URL"
