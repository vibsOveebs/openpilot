#!/usr/bin/env bash
# Supply SDK platform android.jar, a build-tools directory and a private signing key.
set -eu
cd "$(dirname "$0")"
: "${JAR:?Set JAR to platform android.jar}" "${BT:?Set BT to build-tools directory}"
: "${KS:?Set KS to a local .jks signing key}" "${ES_SIGN_PASS:?Provide signing password locally}"
DEST="${DEST:-$PWD/ES-Clips.apk}"
D=$(mktemp -d)
trap 'rm -rf -- "$D"' EXIT
mkdir "$D/classes"
"$BT/aapt2" link --manifest AndroidManifest.xml -I "$JAR" -o "$D/base.apk"
javac -source 11 -target 11 -encoding UTF-8 -classpath "$JAR" -d "$D/classes" Receiver.java
"$BT/d8" --lib "$JAR" --min-api 30 --output "$D" "$D"/classes/io/es3x/clips/*.class
(cd "$D" && jar uf base.apk classes.dex)
"$BT/zipalign" -f 4 "$D/base.apk" "$D/aligned.apk"
"$BT/apksigner" sign --ks "$KS" --ks-pass env:ES_SIGN_PASS --out "$DEST" "$D/aligned.apk"
"$BT/apksigner" verify --verbose "$DEST"
"$BT/aapt" dump permissions "$DEST"
sha256sum "$DEST"
