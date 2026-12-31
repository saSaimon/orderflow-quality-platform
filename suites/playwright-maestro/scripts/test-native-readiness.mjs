import assert from 'node:assert/strict';
import {classifyHierarchy} from './native-readiness.mjs';
const login='<node text="Choose a synthetic account"/><node text="alpha-manager" content-desc="account-alpha-manager"/><node text="Sign in"/>';
assert.equal(classifyHierarchy(login),'READY');
assert.equal(classifyHierarchy('<node text="Loading"/>'),'NOT_READY');
assert.equal(classifyHierarchy(login+'<node text="Pixel Launcher isn&apos;t responding"/><node resource-id="android:id/aerr_close"/><node resource-id="android:id/aerr_wait"/>'),'OS_DIALOG_BLOCKED');
assert.equal(classifyHierarchy(login+'<node text="OrderFlow QA isn&apos;t responding"/><node resource-id="android:id/aerr_wait"/>'),'APP_STARTUP_FAILURE');
console.log('4/4 native readiness hierarchy classification checks passed (no emulator used).');
