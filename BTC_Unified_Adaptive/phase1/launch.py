import sys,traceback
class Tee:
 def write(self,s):
  log.write(s);log.flush();sys.__stdout__.write(s)
 def flush(self):log.flush()
with open('SAMPLE.log','a',encoding='utf8') as log:
 sys.stdout=Tee()
 try:
  import sample
  sample.main(sys.argv[1:])
 except Exception:
  traceback.print_exc(file=sys.stdout)
  sys.exit(1)
 finally:sys.stdout=sys.__stdout__
