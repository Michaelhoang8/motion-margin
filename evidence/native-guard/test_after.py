import hashlib,importlib.util,json,pathlib,subprocess,unittest
root=pathlib.Path('/out')
source=pathlib.Path('/source/cpp/scan.cpp')
flags=['-std=c++17','-O2','-ffp-contract=off','-Wall','-Wextra','-Werror','-pthread']
subprocess.run(['clang++',*flags,str(source),'-o','/out/after'],check=True,timeout=60)
module_spec=importlib.util.spec_from_file_location('test_native','/source/tests/test_native.py')
module=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(module);module.BINARY=root/'after'
with (root/'native-tests.log').open('w') as log:
    result=unittest.TextTestRunner(stream=log,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(module))
report={'schema':1,'compiler':subprocess.check_output(['clang++','--version'],text=True).splitlines()[0],'flags':flags,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'binary_sha256':hashlib.sha256((root/'after').read_bytes()).hexdigest()}
(root/'build.json').write_text(json.dumps(report,indent=2)+'\n')
print((root/'native-tests.log').read_text());raise SystemExit(not result.wasSuccessful())
