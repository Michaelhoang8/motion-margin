import json,os,pathlib,shutil,subprocess,sys,time
source=pathlib.Path('/source'); out=pathlib.Path('/out'); work=out/'workspace';work.mkdir(exist_ok=True)
for name in ['motion','cpp','tests','scripts','sources','requirements.txt','web']:
    item=source/name
    if item.is_dir(): shutil.copytree(item,work/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
    elif item.exists(): shutil.copy2(item,work/name)
(work/'.runtime/bin').mkdir(parents=True,exist_ok=True)
shutil.copy2('/native/after',work/'.runtime/bin/margin-scan');os.chmod(work/'.runtime/bin/margin-scan',0o755)
shutil.copy2('/native/build.json',work/'.runtime/build.json')
subprocess.run([sys.executable,'-m','pip','install','--disable-pip-version-check','-r',str(work/'requirements.txt')],check=True,timeout=120)
results=[]
for name,command in [('python-core',[sys.executable,'-m','unittest','discover','-s','tests','-v']),('qualification',[sys.executable,'scripts/qualify.py','--output','/out/qualification'])]:
    start=time.monotonic()
    with (out/(name+'.log')).open('wb') as log:
        result=subprocess.run(command,cwd=work,stdout=log,stderr=subprocess.STDOUT,timeout=180)
    results.append({'name':name,'exit_code':result.returncode,'elapsed_seconds':time.monotonic()-start})
    print(name,result.returncode,flush=True)
    if result.returncode: print((out/(name+'.log')).read_text());break
(out/'result.json').write_text(json.dumps({'schema':1,'python':sys.version,'results':results},indent=2)+'\n')
raise SystemExit(any(r['exit_code'] for r in results))
