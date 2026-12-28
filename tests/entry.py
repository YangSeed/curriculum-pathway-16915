import runpy, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
runpy.run_module('grade', run_name='__main__')
