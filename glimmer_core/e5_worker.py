"""Solo inferencia ONNX en CPU. Sin red, entrada JSON estricta, sin acceso a sesiones."""
import sys,json,pathlib,base64,time
sys.path.insert(0,'/opt/e5-packages')
import numpy as np,onnxruntime as ort
from tokenizers import Tokenizer
D=pathlib.Path('/opt/e5')
def compute(queries,passages):
 t=time.monotonic();s=ort.SessionOptions();s.intra_op_num_threads=1;s.inter_op_num_threads=1;s.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL;s.enable_mem_pattern=False
 model=ort.InferenceSession(str(D/'model.onnx'),sess_options=s,providers=['CPUExecutionProvider'])
 if model.get_providers()!=['CPUExecutionProvider']:raise RuntimeError('No CPU-only')
 tok=Tokenizer.from_file(str(D/'tokenizer.json'));tok.enable_truncation(max_length=384);tok.enable_padding()
 texts=['query: '+x for x in queries]+['passage: '+x for x in passages]
 out=[]
 for a in range(0,len(texts),8):
  tt=tok.encode_batch(texts[a:a+8]);inputs={'input_ids':np.array([x.ids for x in tt],dtype=np.int64),'attention_mask':np.array([x.attention_mask for x in tt],dtype=np.int64),'token_type_ids':np.array([x.type_ids for x in tt],dtype=np.int64)}
  mask=inputs['attention_mask']
  inputs={i.name:inputs[i.name] for i in model.get_inputs()}
  y=model.run(None,inputs)[0];m=y.astype(np.float32)
  if m.ndim!=3:raise RuntimeError('Salida incompatible para mean pooling')
  m=(m*mask[:,:,None]).sum(1)/np.maximum(mask.sum(1,keepdims=True),1)
  m=(m/np.maximum(np.linalg.norm(m,axis=1,keepdims=True),1e-8)).astype('<f4')
  if m.shape[1]!=384 or not np.isfinite(m).all():raise RuntimeError('Vector incompatible')
  out.extend([base64.b64encode(x.tobytes()).decode() for x in m])
 return {'vectors':out,'dims':384,'provider':'CPUExecutionProvider','elapsed_s':time.monotonic()-t}
if __name__=='__main__':
 raw=sys.stdin.buffer.read(900001)
 if len(raw)>900000:raise SystemExit('Entrada demasiado grande')
 z=json.loads(raw)
 q=z.get('queries',[]);p=z.get('passages',[])
 if not isinstance(q,list) or not isinstance(p,list) or len(q)+len(p)>12 or not all(isinstance(t,str) and len(t)<=2400 for t in q+p):raise SystemExit('Petición inválida')
 print(json.dumps(compute(q,p),separators=(',',':')))
