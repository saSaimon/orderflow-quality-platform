// Native startup probe: operates only on the isolated emulator selected by run.mjs.
// Does not tap/dismiss system ANRs or retry failed product cases.
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

export function classifyHierarchy(xml){
  const text=xml.replaceAll('&apos;',"'").replaceAll('&#39;',"'").replaceAll('&#x27;',"'");
  const dialog=/resource-id="android:id\/(?:aerr_close|aerr_wait)"/.test(text);
  if(dialog){
    // App/system dialogs can appear over underlying visible controls; check them first.
    const appAnr=/OrderFlow QA (?:isn't responding|keeps stopping)|io\.orderflow\.qa (?:isn't responding|keeps stopping)/i.test(text);
    return appAnr?'APP_STARTUP_FAILURE':'OS_DIALOG_BLOCKED';
  }
  const account=/\b(?:text="alpha-manager"|content-desc="account-alpha-manager")/.test(text);
  const login=/\b(?:text="Sign in"|content-desc="login")/.test(text);
  const choose=/\btext="Choose a synthetic account"/.test(text);
  return account&&login&&choose?'READY':'NOT_READY';
}
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
export async function nativeReadiness(adb,serial,outputDir,environment=process.env){
  if(!/^emulator-\d+$/.test(serial)||environment.ORDERFLOW_DISPOSABLE_EMULATOR!=='1')throw new Error('Readiness probe requires explicit disposable emulator.');
  const remote='/sdcard/orderflow-maestro-readiness.xml';
  const run=(args,timeout=10000)=>spawnSync(adb,['-s',serial,...args],{encoding:'utf8',timeout,maxBuffer:8*1024*1024,env:environment});
  const logs=[];
  const note=(operation,r)=>logs.push({operation,status:r.status,error:r.error?.message||null,stdout:(r.stdout||'').slice(0,3000),stderr:(r.stderr||'').slice(0,3000)});
  let xml='';let previousReady=false;
  let classification='NOT_READY';
  const started=Date.now();
  try{
    const stop=run(['shell','am','force-stop','io.orderflow.qa']);note('force-stop only synthetic app',stop);
    if(stop.status!==0||stop.error)throw new Error('Unable to stop synthetic app before readiness probe.');
    const launch=run(['shell','am','start','-W','-n','io.orderflow.qa/.MainActivity','--es','baseUrl','http://10.0.2.2:8775'],20000);note('start synthetic login screen',launch);
    if(launch.status!==0||launch.error||!/(?:Status:\s*ok|Activity:.*io\.orderflow\.qa)/i.test(launch.stdout||''))throw new Error('Unable to launch synthetic app for readiness probe.');
    // Two consecutive responsive login snapshots reduce startup races. This is an infrastructure gate,
    // not a second attempt at any application test. An observed ANR is preserved immediately.
    while(Date.now()-started<90000){
      const clear=run(['shell','rm','-f',remote],5000);note('remove prior snapshot',clear);
      if(clear.status!==0||clear.error){previousReady=false;await delay(1500);continue;}
      const dump=run(['shell','uiautomator','dump',remote],15000);note('uiautomator snapshot',dump);
      if(dump.status===0&&!dump.error){
        const cat=run(['shell','cat',remote],10000);note('read UI hierarchy', {...cat,stdout:''});
        if(cat.status===0&&!cat.error){xml=cat.stdout;classification=classifyHierarchy(xml);
          if(classification==='OS_DIALOG_BLOCKED'||classification==='APP_STARTUP_FAILURE')break;
          if(classification==='READY'&&previousReady)break;
          previousReady=classification==='READY';
        }else previousReady=false;
      }else previousReady=false;
      await delay(1500);
    }
    if(classification==='READY'&&!previousReady)classification='NOT_READY';
    if(classification==='READY'&&(!previousReady||Date.now()-started>=90000))classification='NOT_READY';
    return {classification,elapsed_ms:Date.now()-started};
  }catch(e){logs.push({error:e.message});return {classification:'NOT_READY',elapsed_ms:Date.now()-started,reason:e.message};}
  finally{
    fs.writeFileSync(path.join(outputDir,'native-readiness-log.json'),JSON.stringify(logs,null,2)+'\n');
    if(xml)fs.writeFileSync(path.join(outputDir,'native-readiness-hierarchy.xml'),xml);
    const screen=spawnSync(adb,['-s',serial,'exec-out','screencap','-p'],{timeout:10000,maxBuffer:8*1024*1024,env:environment});
    if(screen.status===0&&screen.stdout?.length)fs.writeFileSync(path.join(outputDir,'native-readiness.png'),screen.stdout);
    run(['shell','rm','-f',remote]);
  }
}
