"""Pure original lexical topics and conservative privacy view; no index or disk access."""
import re
from collections import Counter
from .session_text import plain as norm
from .router import contains_secret, CHAT_ONLY, MESSAGE_ONLY, THREAD_NOTE
STOP={'que','qué','como','cómo','para','por','con','del','las','los','una','uno','unos','unas','esto','esa','ese','esos','estas','sobre','dime','haz','quiero','puedes','tengo','tenemos','hacer','hecho','dije','dijiste','dijimos','antes','anterior','conversacion','conversación','recuerda','recuerdas','memoria','historial','todas','todos','mas','más','cuando','cuándo','donde','dónde','cual','cuál','fue','ser','esta','este','está','estaba','me','te','se','ha','hay','the','what','how','was','were','from','with','about'}
TERM_LIMIT=18
def terms(q):
 # Un espacio cierra la palabra. Sólo hace falta normalizar el resto
 # si aún faltan términos distintos. La privacidad se comprueba por separado.
 if len(q)>1024 and (end:=q.rfind(' ',0,1024))>0:
  head=terms(q[:end])
  if len(head)==TERM_LIMIT:return head
 return list(dict.fromkeys(x for x in re.findall(r'[\w-]+',norm(q)) if (len(x)>=3 or x.isdigit()) and x not in STOP))[:TERM_LIMIT]
def topic_map(messages,texts=None):
    # Deterministic labels from actual user questions, never inferred decisions.
    index=None;mapping={};last=None
    for i,m in enumerate(messages):
        if not isinstance(m,dict) or m.get('role')!='user':continue
        text=texts[i] if texts is not None else safe_message(m)
        if not text:continue
        ts=set(terms(text));best=None;score=0.0
        # Desde el segundo tema se cuentan sólo los candidatos con palabras comunes.
        if index is None:
            hits={last['index']:len(ts & last['terms'])} if last else {}
        else:
            postings=[index[word] for word in ts if word in index]
            hits=Counter(n for rows in postings for n in rows) if len(postings)>1 else {}
        for n,shared in hits.items():
            if shared<2:continue
            g=mapping[n]
            similar=shared/(len(ts)+len(g['terms'])-shared)
            if similar>score or (similar==score and n<best['index']):best=g;score=similar
        # Do not silently attach short unrelated questions to the last topic.
        if best is None or (len(ts)>2 and score<0.13):
            if last and index is None:index={w:[last['index']] for w in last['terms']}
            best={'index':i,'label':text[:90].replace('\n',' '),'terms':set()}
        if index is not None:
            for word in ts-best['terms']:index.setdefault(word,[]).append(best['index'])
        best['terms']|=ts
        mapping[i]=best;last=best
    return mapping

_NOTE=re.compile(
 r'^\s*(?:por favor[,\s]+)?(?:/recuerda|(?:recuerda|acu[eé]rdate)(?!\s+(?:de\s+)?(?:qué|cuándo|cómo|dónde|cuál|lo que)\b)'
 r'|memoriza|gu[aá]rda(?:me)?\s+(?:(?:una |esta |la )?nota|[^.!?;]{0,80}\ben (?:tu |mi |la )?memoria))\b',re.I)
_DENY=r'(?:no|nunca)\s+(?:quiero\s+que\s+)?(?:me\s+|te\s+)?(?:l[oa]s?\s+)?'
_NO_NOTE=re.compile(
 rf'\b(?:{_DENY}(?:guardes|memorices|anotes|recuerdes)'
 r'|sin (?:guardar|memorizar|anotar)(?:l[oa]s?)?)\b')
_NO_INDEX=re.compile(
 rf'\b(?:{_DENY}memorices|sin\s+memorizar(?:l[oa]s?)?'
 rf'|(?:{_DENY}(?:guardes|anotes|a[ñn]adas|agregues|se\s+guarde)|sin\s+(?:guardar|anotar|a[ñn]adir|agregar)(?:l[oa]s?)?)'
 r'\b[^.!?;]{0,80}\b(?:memoria|notas?|historial|recuerdos?|hilos?|chats?|conversaci[oó]n|fuera de aqu[ií]))\b',re.I)
def note_scope(text):
 if not _NOTE.match(text):return None
 if _NO_NOTE.search(' '.join(norm(text).split())) or _NO_INDEX.search(text) or CHAT_ONLY.search(text) or MESSAGE_ONLY.search(text):return 'local'
 return 'general'
def thread_note(text):
 if note_scope(text)=='local':return True
 # La cláusula final ocupa a lo sumo ocho palabras y su separador.
 # Basta con examinar esa parte de un anexo largo.
 tail=text.rstrip('.! \t\r\n').rsplit(None,10)
 return bool(THREAD_NOTE.search(' '.join(tail[-10:])))
# Portable English explicit no-memory directives and conservative private
# marker. This deliberately does not attempt semantic secret recognition.
_EN_PRIVATE=re.compile(r"\b(?:(?:do not|don't|never) (?:save|store|remember|record|index)\b[^.!?;]{0,80}(?:memory|history|this|that|outside)|(?:keep|save|remember) (?:this|that|it) (?:only )?(?:private|in this (?:thread|chat|session) only)|only (?:in|for) this (?:thread|chat|session))\b",re.I)
_ES_PRIVATE=re.compile(r"\b(?:no (?:quiero que )?(?:guardes|memorices|anotes|recuerdes|indices) (?:esto|eso)|(?:solo|solamente|exclusivamente) (?:en|dentro de) (?:este (?:hilo|chat)|esta (?:sesion|conversacion))|mant[eé]n(?:lo|la)? (?:en )?privado)\b",re.I)
# Common Spanish/Spanglish opt-out spelling, explicit target only.
_ES_NO_INDEX=re.compile(r"\b(?:no|nunca) (?:quiero que )?(?:indexes|indexes?lo|indexe|indexes?la|indices|indexar) (?:esto|eso|esta nota|esta conversacion|este texto|este mensaje|en el historial)\b")
def safe_message(msg):
 if not isinstance(msg,dict) or msg.get('role') not in ('user','assistant'):return None
 val=msg.get('content')
 if not isinstance(val,str) or not val.strip() or contains_secret(val):return None
 if msg['role']=='user' and (thread_note(val) or _NO_INDEX.search(val) or _EN_PRIVATE.search(val) or _ES_PRIVATE.search(norm(val)) or _ES_NO_INDEX.search(norm(val))):return None
 return val

def history_view(messages):
 # Una respuesta posterior puede repetir o parafrasear la nota local.
 # Filtrar sólo esta vista, incluso al consultar índices de versiones previas.
 visible=[];local=False
 for msg in messages:
  role=msg.get('role') if isinstance(msg,dict) else None
  value=None if local and role=='assistant' else safe_message(msg)
  if role=='user' and value is None and isinstance(msg.get('content'),str) and msg['content'].strip():
   local=True
  visible.append({'role':role,'content':value})
 return visible
