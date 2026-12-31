#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$HOME/Library/Android/sdk}}"
PLATFORM="${ANDROID_PLATFORM:-android-36}"
BT="${ANDROID_BUILD_TOOLS:-36.0.0}"
TOOLS="$SDK/build-tools/$BT"
JAR="$SDK/platforms/$PLATFORM/android.jar"
JAVAC="${JAVA_HOME:+$JAVA_HOME/bin/}javac"
KEYTOOL="${JAVA_HOME:+$JAVA_HOME/bin/}keytool"
command -v "$JAVAC" >/dev/null
test -f "$JAR"
mkdir -p build/classes build/dex
rm -rf build/classes build/dex
mkdir build/classes build/dex
"$TOOLS/aapt2" link -I "$JAR" --manifest AndroidManifest.xml -o build/unsigned.apk
"$JAVAC" --release 8 -encoding UTF-8 -classpath "$JAR" -d build/classes src/io/orderflow/qa/MainActivity.java
"$TOOLS/d8" --lib "$JAR" --min-api 26 --output build/dex build/classes/io/orderflow/qa/*.class
(cd build/dex && zip -q -j ../unsigned.apk classes.dex)
"$TOOLS/zipalign" -f 4 build/unsigned.apk build/aligned.apk
if [ ! -f build/test-only.keystore ]; then
 "$KEYTOOL" -genkeypair -noprompt -keystore build/test-only.keystore -storepass android -keypass android -alias orderflow-test -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=OrderFlow local synthetic test"
fi
"$TOOLS/apksigner" sign --ks build/test-only.keystore --ks-pass pass:android --key-pass pass:android --out build/orderflow-debug.apk build/aligned.apk
"$TOOLS/apksigner" verify build/orderflow-debug.apk
echo "APK: $(pwd)/build/orderflow-debug.apk (test-only local APK)"
