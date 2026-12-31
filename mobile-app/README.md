# OrderFlow native Android target
A clean-room Java Activity implementing the fictional OrderFlow HTTP API. The APK uses real native radio buttons, text inputs, buttons, scroll views and status labels (not WebView screenshots or mocked test responses). It is intentionally bound only to the loopback synthetic server.

## Build
Requires Android SDK Platform 36, Build Tools 36.0.0, JDK 17 and zip.
```sh
export ANDROID_HOME="$HOME/Library/Android/sdk"
./mobile-app/build.sh
```
Produces a test-signed `mobile-app/build/orderflow-debug.apk`. No original APK or keystore is versioned. The test keystore is local, generated on demand and **not** for release signing.

## Dedicated synthetic emulator
Do not use a physical phone, an existing work AVD, or an employer app.
```sh
export ANDROID_HOME="$HOME/Library/Android/sdk"
export ANDROID_AVD_HOME="$PWD/mobile-app/build/avd"
mkdir -p "$ANDROID_AVD_HOME"
# On a supported host choose the installed Google APIs system image/ABI.
printf 'no\n' | "$ANDROID_HOME/cmdline-tools/latest/bin/avdmanager" create avd -n orderflow_synthetic_api36 -k 'system-images;android-36;google_apis;arm64-v8a' --device pixel_5
"$ANDROID_HOME/emulator/emulator" -avd orderflow_synthetic_api36 -port 5580 -no-window -no-audio -no-snapshot-save
```
Start a fresh OrderFlow backend at 127.0.0.1:8774 (see docs/CONTRACT.md). From the emulator, the host is 10.0.2.2:8774. To change port, launch the Activity with an explicit local baseUrl:
```sh
adb -s emulator-5580 install -r mobile-app/build/orderflow-debug.apk
adb -s emulator-5580 shell am start -n io.orderflow.qa/.MainActivity --es baseUrl http://10.0.2.2:8774
```
Activity only accepts local/emulator URLs; no company hosts or real credentials. Package is `io.orderflow.qa`. Select a fixture account and sign in. Manager can create and cancel; viewer cannot write. Each actual API call updates the visible native UI. Read-only products are shown by fixed contract SKU labels; the order list reflects returned API records.

## Accessibility test contract
Account selection: `account-alpha-manager`, `account-alpha-viewer`, `account-beta-manager`, `account-beta-viewer`; `login`, `identity`, `logout`, `refresh`.
Manager form: `product-LAMP`, `product-MUG`, `product-CABLE`, `quantity`, `customer`, `create-order`.
Orders: `orders-scroll`, `order-<id>`, `details-<id>`, `status-<id>`, `cancel-<id>`, `confirm-cancel`, `dismiss-cancel`, `message`.
These are Android content descriptions, not web test IDs. Native status and order data are checked against the real web and HTTP/SQLite application by the suite.
