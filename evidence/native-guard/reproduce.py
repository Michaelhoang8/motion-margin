import json, pathlib, struct, subprocess, time
root=pathlib.Path('/out')
subprocess.run(['clang++','-std=c++17','-O2','-pthread','/out/before.cpp','-o','/out/before'],check=True,timeout=60)
p=root/'tiny.bin'; label=b'revised:test'
p.write_bytes(b'MARGIN01'+struct.pack('<I',1)+struct.pack('<H',len(label))+label+struct.pack('<BBI',4,1,1)+struct.pack('<IQQ',0,0x3f800000,0))
results=[]
for owned in [False,True]:
    with (root/('owned.json' if owned else 'plain.json')).open('wb') as out:
        c=subprocess.Popen(['/out/before',str(p)]+(['--owned'] if owned else []),stdin=subprocess.PIPE,stdout=out,stderr=subprocess.PIPE)
        start=time.monotonic()
        try:
            c.wait(timeout=2); outcome='exited'
        except subprocess.TimeoutExpired:
            outcome='timed_out'; c.kill(); c.wait(timeout=2)
        finally: c.stdin.close()
        results.append({'owned':owned,'outcome':outcome,'exit':c.returncode,'elapsed':time.monotonic()-start,'stderr':c.stderr.read().decode()});c.stderr.close()
(root/'before-result.json').write_text(json.dumps(results,indent=2)+'\n')
print(json.dumps(results))
