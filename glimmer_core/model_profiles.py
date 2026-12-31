"""Declarative model/profile and packet validation. No registry or credential persistence."""
import pathlib,json,re,urllib.parse,os
DEFAULT={}

def name_ok(name):return isinstance(name,str) and bool(re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,40}',name))


def boolean(d,key,default): 
 v=d.get(key,default)
 if type(v) is not bool:raise ValueError('Indicador inválido: '+key)
 return v


def validate(name,d):
 if not name_ok(name) or name in DEFAULT or not isinstance(d,dict):raise ValueError('Nombre reservado o perfil inválido.')
 allowed={'label','model','kind','context','max_output','tools','vision','native','stream','reasoning','weights','endpoint','auth_env','mmproj'}
 if set(d)-allowed:raise ValueError('Campos de perfil no admitidos.')
 kind=d.get('kind')
 if kind not in ('local-api','llama','ninfer'):raise ValueError('Adaptador desconocido.')
 label=d.get('label',name);model=d.get('model',name)
 if not isinstance(label,str) or not re.fullmatch(r'[\w .+·()/-]{1,80}',label) or not isinstance(model,str) or not re.fullmatch(r'[\w.+:/-]{1,120}',model):raise ValueError('Etiqueta/modelo inválido.')
 context=d.get('context',8192);max_output=d.get('max_output',4096)
 if type(context)!=int or not 2048<=context<=131072 or type(max_output)!=int or not 256<=max_output<=min(32768,context-512):raise ValueError('Contexto/salida fuera de límites.')
 out={'name':name,'label':label,'model':model,'kind':kind,'context':context,'max_output':max_output,'tools':boolean(d,'tools',False),'vision':boolean(d,'vision',False),'native':boolean(d,'native',kind in ('llama','ninfer')),'stream':boolean(d,'stream',True),'reasoning':boolean(d,'reasoning',False)}
 if kind=='local-api':
  u=urllib.parse.urlsplit(d.get('endpoint',''))
  if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost','::1') or u.username or u.password or u.query or u.fragment or u.path not in ('','/','/v1','/v1/') or u.port is None:raise ValueError('Solo endpoints HTTP explícitos de loopback; no se envían datos a Internet.')
  # Normalize localhost to IPv4 to avoid DNS/redirect surprises; IPv6 remains explicit.
  host='[::1]' if u.hostname=='::1' else '127.0.0.1'
  out['endpoint']=f'http://{host}:{u.port}'
  auth=d.get('auth_env')
  if auth is not None and (not isinstance(auth,str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{2,63}',auth)):raise ValueError('Variable de autenticación inválida.')
  out['auth_env']=auth
 else:
  weights=pathlib.Path(d.get('weights','')).expanduser().resolve(strict=True)
  if not weights.is_file() or weights.suffix.lower()!=('.gguf' if kind=='llama' else '.ninfer'):raise ValueError('Formato de pesos no compatible con este motor.')
  out['weights']=str(weights)
  if out['vision']:
   if kind!='llama':raise ValueError('Visión genérica NInfer requiere un perfil validado; no se anuncia automáticamente.')
   mm=pathlib.Path(d.get('mmproj','')).expanduser().resolve(strict=True)
   if not mm.is_file() or mm.suffix.lower()!='.gguf':raise ValueError('mmproj GGUF requerido.')
   out['mmproj']=str(mm)
 return out


def transport(profile,payload):
 if payload is None:return None
 b=dict(payload)
 if 'messages' in b:
  b['messages']=[{k:v for k,v in m.items() if k!='file_rows'} if 'file_rows' in m else m for m in b['messages']]
 if 'model' in b:b['model']=profile['model']
 if 'max_tokens' in b:b['max_tokens']=min(profile['max_output'],b['max_tokens'])
 if profile['kind']!='glimmer':
  if not profile['reasoning']:b.pop('reasoning_effort',None);b.pop('chat_template_kwargs',None)
  elif b.get('reasoning_effort')=='xhigh':
   # Non-Glimmer adapters have not advertised this exact value; preserve their prior high mode.
   b['reasoning_effort']='high'
   if isinstance(b.get('chat_template_kwargs'),dict):b['chat_template_kwargs']=dict(b['chat_template_kwargs'],reasoning_effort='high')
  # Qwen Strata and generic OpenAI-compatible servers may not implement these optional extensions.
  if profile['kind'] in ('qwen-strata','local-api','llama'):
   b.pop('parallel_tool_calls',None);b.pop('stream_options',None)
  if not profile['stream']:b['stream']=False
 return b


def tool_probe(model):
 return {'model':model,'messages':[{'role':'user','content':'Call adapter_probe exactly once with value equal to 7. After receiving the tool result, reply exactly ADAPTER_OK and do not call any more tools.'}],'tools':[{'type':'function','function':{'name':'adapter_probe','description':'Checks the model interface, no real action.','parameters':{'type':'object','properties':{'value':{'type':'integer'}},'required':['value'],'additionalProperties':False}}}],'tool_choice':'auto','stream':False,'max_tokens':512,'temperature':0.0}


def completion_message(packet):
 """Shared validation of normal completions; no untrusted attribute access."""
 if not isinstance(packet,dict) or not isinstance(packet.get('choices'),list) or not packet['choices'] or not isinstance(packet['choices'][0],dict):raise ValueError('Respuesta del motor: choices inválido.')
 choice=packet['choices'][0];message=choice.get('message')
 if not isinstance(message,dict) or message.get('content') is not None and not isinstance(message['content'],str):raise ValueError('Respuesta del motor: mensaje inválido.')
 calls=message.get('tool_calls')
 if calls is None:calls=[]
 if not isinstance(calls,list):raise ValueError('Respuesta del motor: tool_calls inválido.')
 finish=choice.get('finish_reason')
 if finish is not None and not isinstance(finish,str):raise ValueError('Respuesta del motor: finish_reason inválido.')
 # Sólo una respuesta terminada puede proponer operaciones. Conservar
 # el motivo para que cada consumidor trate el corte por longitud.
 return choice,message,calls if finish in ('tool_calls','stop') else []


def stream_delta(packet):
 """An empty choices array is a normal usage event, not an empty response."""
 if not isinstance(packet,dict) or not isinstance(packet.get('choices'),list):raise ValueError('Evento del motor inválido.')
 if not packet['choices']:return None
 choice=packet['choices'][0]
 if not isinstance(choice,dict):raise ValueError('Evento del motor: choice inválido.')
 delta=choice.get('delta',{})
 if not isinstance(delta,dict):raise ValueError('Evento del motor: delta inválido.')
 if delta.get('tool_calls'):raise ValueError('Llamada de herramienta inesperada en el flujo de texto.')
 finish=choice.get('finish_reason')
 if finish is not None and not isinstance(finish,str):raise ValueError('Evento del motor: finish_reason inválido.')
 for k in ('content','reasoning_content','reasoning'):
  if delta.get(k) is not None and not isinstance(delta[k],str):raise ValueError('Evento del motor: '+k+' inválido.')
 return finish,delta


def tool_call(call,max_args=300000):
 if not isinstance(call,dict) or not isinstance(call.get('function'),dict):raise ValueError('Llamada de herramienta inválida.')
 f=call['function'];name=f.get('name');arg=f.get('arguments');cid=call.get('id')
 if not isinstance(name,str) or not re.fullmatch(r'[a-z_]{1,48}',name) or not isinstance(arg,str) or len(arg)>max_args or not isinstance(cid,str) or not re.fullmatch(r'[^\s\x00-\x1f\x7f]{1,128}',cid):raise ValueError('Nombre, ID o argumentos de herramienta inválidos.')
 return name,arg,cid


def parse_arguments(raw):
 if not isinstance(raw,str) or len(raw)>300000:raise ValueError('Argumentos inválidos.')
 # Bound nesting independently of the Python recursion limit and before
 # decoding. Brackets inside quoted code/text do not count.
 depth=0;quoted=False;escaped=False
 for c in raw:
  if quoted:
   if escaped:escaped=False
   elif c=='\\':escaped=True
   elif c=='"':quoted=False
   continue
  if c=='"':quoted=True
  elif c in '[{':
   depth+=1
   if depth>64:raise ValueError('JSON demasiado anidado.')
  elif c in ']}':depth-=1
 def unique(pairs):
  result={}
  for k,v in pairs:
   if k in result:raise ValueError('Clave JSON repetida: '+k)
   result[k]=v
  return result
 def invalid(value):raise ValueError('Constante JSON inválida: '+value)
 try:parsed=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid)
 except RecursionError as exc:raise ValueError('JSON demasiado anidado.') from exc
 if not isinstance(parsed,dict):raise ValueError('Argumentos no son objeto.')
 return parsed


def validate_arguments(value,schema,path='argumentos'):
 """Only the tiny JSON Schema subset actually advertised by Glimmer tools."""
 import math
 if 'anyOf' in schema:
  for option in schema['anyOf']:
   try:validate_arguments(value,option,path);return
   except ValueError:pass
  raise ValueError(path+': tipo no compatible.')
 kind=schema.get('type')
 valid=(kind=='object' and isinstance(value,dict) or kind=='array' and isinstance(value,list) or kind=='string' and isinstance(value,str) or kind=='integer' and type(value)==int or kind=='boolean' and type(value)==bool or kind=='null' and value is None or kind=='number' and (type(value)==int or type(value)==float and math.isfinite(value)))
 if kind is not None and not valid:raise ValueError(path+': se esperaba '+kind+'.')
 if 'enum' in schema and value not in schema['enum']:raise ValueError(path+': valor fuera de las opciones admitidas.')
 if kind=='object':
  props=schema.get('properties',{});missing=set(schema.get('required',[]))-set(value)
  if missing:raise ValueError(path+': faltan '+', '.join(sorted(missing))+'.')
  extra=set(value)-set(props)
  if extra and schema.get('additionalProperties') is False:raise ValueError(path+': campos no admitidos '+', '.join(sorted(extra))+'.')
  for key in value.keys()&props.keys():validate_arguments(value[key],props[key],path+'.'+key)
 elif kind=='array' and 'items' in schema:
  for i,item in enumerate(value):validate_arguments(item,schema['items'],path+'['+str(i)+']')


def probe_message(packet):
 _,m,calls=completion_message(packet)
 if len(calls)!=1:raise ValueError('No se recibió una llamada de herramienta válida.')
 name,arg,cid=tool_call(calls[0],1000)
 if name!='adapter_probe':raise ValueError('Herramienta de prueba incorrecta.')
 args=parse_arguments(arg);validate_arguments(args,tool_probe('probe')['tools'][0]['function']['parameters'])
 if args!={'value':7}:raise ValueError('Argumentos de prueba incorrectos.')
 return {'role':'assistant','content':m.get('content') or '', 'tool_calls':calls}, {'role':'tool','tool_call_id':cid,'name':'adapter_probe','content':'ADAPTER_OK'}


def normalize_packet(packet):
 # Leave malformed fields to the caller's existing validation/retry path.
 if not isinstance(packet,dict) or not isinstance(packet.get('choices'),list):return packet
 for choice in packet['choices']:
  if not isinstance(choice,dict) or not isinstance(choice.get('message'),dict):continue
  m=choice['message']
  if not isinstance(m.get('tool_calls'),list):continue
  for call in m['tool_calls']:
   if not isinstance(call,dict) or not isinstance(call.get('function'),dict):continue
   f=call['function']
   if isinstance(f.get('arguments'),dict):f['arguments']=json.dumps(f['arguments'],ensure_ascii=False)
 return packet

