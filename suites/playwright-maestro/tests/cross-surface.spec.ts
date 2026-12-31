import { test, expect, type TestInfo } from '@playwright/test';
import { OrderPage, assertState } from './helpers.js';
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

function requireMobile() {
  if (process.env.ORDERFLOW_MODE !== 'cross-surface' ||
      process.env.ORDERFLOW_DISPOSABLE_EMULATOR !== '1' ||
      !/^emulator-\d+$/.test(process.env.ORDERFLOW_ANDROID_SERIAL || '')) {
    throw new Error('Cross-surface flow requires the isolated emulator preflight in npm run test:cross.');
  }
}
async function nativeFlow(flow: string, id: string, info: TestInfo) {
  requireMobile();
  const out = info.outputPath(flow);
  fs.mkdirSync(out,{recursive:true});
  const bin = process.env.MAESTRO_BIN || 'maestro';
  const serial = process.env.ORDERFLOW_ANDROID_SERIAL!;
  const args = [
    '--device='+serial,'test',
    '--format=JUNIT','--output='+path.join(out,'maestro-junit.xml'),
    '--debug-output='+path.join(out,'debug'),
    '--test-output-dir='+path.join(out,'screenshots'),
    '-e','ORDER_ID='+id,'-e','BASE_URL=http://10.0.2.2:8775',
    path.resolve('flows',flow+'.yaml'),
  ];
  const result = spawnSync(bin,args,{encoding:'utf8',timeout:100_000,maxBuffer:12*1024*1024,env:{...process.env,MAESTRO_DISABLE_ANALYTICS:'true',MAESTRO_CLI_NO_ANALYTICS:'true'}});
  const consoleOutput = (result.stdout || '') + (result.stderr || '');
  const logfile = path.join(out,'maestro-console.log');
  fs.writeFileSync(logfile, consoleOutput);
  await info.attach(flow+'-console',{path:logfile,contentType:'text/plain'});
  const junit = path.join(out,'maestro-junit.xml');
  if (fs.existsSync(junit)) await info.attach(flow+'-junit',{path:junit,contentType:'application/xml'});
  if (result.error || result.status !== 0) throw new Error('Maestro '+flow+' failed: '+(result.error?.message || consoleOutput.slice(-2000)));
  expect(fs.existsSync(junit),'a passing mobile flow must have actual JUnit evidence').toBe(true);
  // Direct screenshot is only captured on the test-owned emulator selected by the runner.
  const screenshot = spawnSync(process.env.ORDERFLOW_ADB || 'adb',['-s', serial,'exec-out','screencap','-p'],{timeout:10_000,maxBuffer:8*1024*1024});
  if (screenshot.status === 0 && screenshot.stdout.length) {
    await info.attach(flow+'-native',{body:screenshot.stdout,contentType:'image/png'});
  }
}

test('Cross-surface: Playwright web creates, native Android Maestro dismisses then cancels, API and browser reconcile', async ({page,request}, info) => {
  requireMobile();
  const customer = 'Cross-surface fixture';
  const ui = new OrderPage(page);
  let id = '';
  await test.step('Browser creates an actual order; API confirms independent state and one audit event', async () => {
    await ui.login('alpha-manager');
    id = await ui.create(customer);
    await assertState(request,id,'processing',customer,['created'],info,'cross-before-mobile');
    await info.attach('web-created',{body:await page.screenshot(),contentType:'image/png'});
  });
  await test.step('Maestro (native Android) locates the exact web-created order and dismisses confirmation', async () => {
    await nativeFlow('dismiss-web-order',id,info);
    await assertState(request,id,'processing',customer,['created'],info,'cross-after-mobile-dismiss');
  });
  await test.step('Maestro (native Android) confirms cancellation for that same order', async () => {
    await nativeFlow('cancel-web-order',id,info);
    await assertState(request,id,'cancelled',customer,['created','cancelled'],info,'cross-after-mobile-cancel');
  });
  await test.step('Playwright re-fetches the browser list and reconciles the updated order status', async () => {
    await ui.search(customer);
    await ui.expectStatus(id,'cancelled');
    await expect(page.locator('[data-testid="order-row"][data-order-id="'+id+'"]').getByTestId('cancel-order')).toHaveCount(0);
    await info.attach('web-reconciled',{body:await page.screenshot(),contentType:'image/png'});
  });
});
