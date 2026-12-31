"""Conservative routing for a single local assistant. No network or writes here."""
import re
from .session_text import once_per_question

# Excluir la petición completa antes de que un modelo pueda extraer el
# valor sin su etiqueta. La memoria y las consultas públicas comparten regla.
_SECRET_FIELDS=(
 r"""(?:api[_ -]?key|client[_ -]?secret|password|contrase[ñn]a|token de acceso|(?:access|refresh)[_ -]?token|bearer|authorization)["']?\s*[:=]\s*\S{4,}"""
 r"""|\btoken["']?\s*[:=]\s*["']?[^\s"']{8,}"""
 r'|gh[pousr]_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----')
_API_KEY=r'sk-[A-Za-z0-9_-]{20,}'
SECRET=re.compile(_SECRET_FIELDS+'|'+_API_KEY,re.I)
def contains_secret(text):
    # Cada alternativa de SECRET exige un separador y al menos uno de
    # estos fragmentos. La decisión positiva siempre usa el texto original.
    if len(text)>256:
        if not any(c in text for c in ':=_-'):return False
        folded=text.casefold()
        if not any(word in folded for word in ('key','secret','password','contrase','token','bearer','author','gh','-----','sk-')):return False
    return SECRET.search(text) is not None
# Mantén el filtro conservador del historial. En títulos y rutas públicas
# una palabra como «task-description-…» no comienza por el prefijo de clave.
WEB_SECRET=re.compile(_SECRET_FIELDS+'|(?<![a-z])'+_API_KEY,re.I)

MAX_OUTPUT=32768
CONTEXT_MARGIN=512
class ContextLimit(ValueError):
    """La solicitud no cabe en el perfil disponible."""

def output_budget(tokens,images,context,max_output=MAX_OUTPUT):
    if any(type(v) is not int for v in (tokens,images,context,max_output)) or min(tokens,images)<0 or context<2048 or max_output<256:raise ValueError("Presupuesto inválido.")
    remaining=context-tokens-4096*images-CONTEXT_MARGIN
    if remaining<256:raise ContextLimit("El contexto está casi lleno. Usa un perfil mayor o una tarea más pequeña.")
    return min(max_output,remaining)
def reasoning_reserve(effort):
    return {'low':4096,'medium':4096,'high':8192,'xhigh':16384}.get(effort,4096)

_MAXIMUM=r'(?:razonamiento m[aá]ximo|m[aá]ximo razonamiento|esfuerzo m[aá]ximo|xhigh)'
_ROUTINE=r'(?:define|traduce|resume|qu[eé] significa|cu[aá]nto es|cu[aá]nto son)'
ANSWER_ONLY=re.compile(r'\b(?:resp[oó]nde|cont[eé]sta|rep[ií]te|devu[eé]lve)(?:me)? (?:s[oó]lo|solamente|[uú]nicamente|exactamente)\b')
_LITERAL=re.compile(
    r' (?:con )?(?:(?:el|este) texto|(?:la|esta) (?:frase|palabra)|el c[oó]digo)'
    r'(?: (?:literal|entre comillas|sin (?:las )?comillas))?[: ,]+(?:«[^»]+»|"[^"]+"|[\w-]+)'
    r'(?: sin (?:las )?comillas)?[.! ]*(?:sin (?:internet|herramientas)[.! ]*)?')

def effort_for(q):
    q=q.casefold().strip()
    if maximum:=re.search(rf'\b{_MAXIMUM}\b',q):
        prefix=q[:maximum.start()].rstrip()
        request=re.search(r'(?:\b(?:usar?|uses|utilizar?|utilices|emplear?|emplees|aplica|activa|quiero)|[.!?] con)(?: el)?$',prefix)
        if not re.search(r'\b(?:sin|no (?:uses|utilices|emplees|quiero))(?: el)?$',prefix) and (request or not re.match(r'^(?:qu[eé]|¿|c[oó]mo)\b',q)):return 'xhigh'
    complex_=re.search(r'\b(?:arquitectura|concurrencia|deadlock|race condition|corrupción de datos|invariante|invariantes|prueba formal|algoritmo complejo)\b',q)
    review=re.search(r'\b(?:exhaustiv\w*|de ra[ií]z|refut\w*|demuestra|razona paso a paso|diagnostica|depura|casos l[ií]mite)\b',q)
    if not review and len(q)<280:
        if re.match(rf'(?:qu[eé] es|{_ROUTINE})\b',q.lstrip('¿')):return 'low'
        if (order:=ANSWER_ONLY.match(q)) and _LITERAL.fullmatch(q,order.end()):return 'low'
    deep=review or re.search(r'\b(?:profund\w*|demostraci[oó]n|seguridad)\b',q)
    if complex_ and deep:return 'xhigh'
    if complex_ or deep:return 'high'
    if len(q)<280 and re.search(rf'\b(?:{_ROUTINE}|r[aá]pid\w*|breve|resumen|sintaxis|responde exactamente|di s[oó]lo|respuesta corta|lista archivos|lee el archivo|mueve el archivo|copia el archivo|abre la carpeta|crea una carpeta)\b',q):return 'low'
    if len(q)<120 and re.fullmatch(r'\s*(hola|buenas|gracias|buenos días|buenas tardes|buenas noches)[.! ]*',q):return 'low'
    return 'medium'
class ToolReasoning:
    """Bounded escalation from actual test/compile failures, not generic tool errors."""
    def __init__(self,objective,override=None,autonomous=False):
        self.base=effort_for(objective);self.override=override if override in ('low','medium','high','xhigh') else None
        self.autonomous=autonomous;self.calls=0;self.failures=0;self.pending=None;self.max_used=False
    def next(self,final=False):
        self.calls+=1
        if self.override:return self.override
        if final:return 'low'  # summarization, never more tools
        if self.pending:
            level=self.pending;self.pending=None
            if level=='xhigh':self.max_used=True
            return level
        if self.calls==1:
            if self.base=='xhigh':self.max_used=True
            return self.base
        return 'low' if self.autonomous or self.base=='low' else 'medium'
    def observe(self,tool,result):
        if tool not in {'project_test','run_code','query_sql','quality_verify','benchmark_code','skill_run'} or not isinstance(result,dict):return
        status=result.get('status')
        if status=='pass' and not result.get('tests_failed',0):
            self.failures=0;self.pending=None;self.max_used=False
        elif status in {'compile_error','run_error','failed','failed_or_unconfirmed','incomplete_proof'} or result.get('tests_failed',0):
            self.failures+=1
            self.pending='xhigh' if self.failures>=2 and not self.max_used else 'high' if self.failures<=2 else 'medium'
def text_messages(msgs):
    result=[];images=0
    for m in msgs:
        c=m.get('content','')
        if isinstance(c,list):
            parts=[]
            for x in c:
                if x.get('type')=='text':parts.append(x.get('text',''))
                elif x.get('type')=='image_url':images+=1;parts.append('[imagen adjunta]')
            result.append(dict(m,content='\n'.join(parts)))
        else:result.append(m)
    return result,images
def pick_profile(tokens,images,effort,current='text'):
    if type(tokens) is not int or type(images) is not int or min(tokens,images)<0:raise ValueError('Recuento de tokens o imágenes inválido.')
    reserve=reasoning_reserve(effort)
    need=tokens+reserve+2048
    if images:
        if need+4096*images>32768:raise ContextLimit('El contexto con imágenes supera el perfil visual de 32K. Inicia otra conversación para conservar el texto anterior.')
        return 'vision'
    if need>131072:raise ContextLimit('Se supera el contexto de 128K. Inicia una conversación nueva con /nuevo o divide el texto.')
    if need>32768:return 'long'
    return 'long' if current=='long' else 'text'
_LOCAL_ONLY=r'(?:s[oó]lo|solamente|[uú]nicamente|exclusivamente)'
_LOCAL_SOURCE=r'(?:fuentes? local(?:es)?|informaci[oó]n local|datos locales|archivos locales)'
_NEGATION=r'(?:no|nunca) (?:quiero que )?(?:me |te )?(?:l[oa]s? )?'
CURRENT_CHAT=r'(?:esta (?:misma )?(?:conversaci[oó]n|sesi[oó]n)|este (?:mismo )?(?:chat|hilo)|(?:(?:el|la) )?(?:hilo|chat|sesi[oó]n|conversaci[oó]n) actual)'
# La indicación final sobre dónde guardar el resultado no forma parte de
# la consulta. Sólo se separa si identifica una orden de conservación entera.
THREAD_NOTE=re.compile(
    (r'(?:^|[.!?;]\s+|\sy\s+)(?:(?:recuerda|guarda|anota|memoriza|conserva) (?:el resultado|la respuesta|este dato)'
     rf'|(?:recu[eé]rda|gu[aá]rda|an[oó]ta|memor[ií]za|cons[eé]rva)l[oa]) {_LOCAL_ONLY} (?:en {CURRENT_CHAT}|aqu[ií])'
    ).replace(' ',r'\s+')+r'[.!\s]*$',re.I)
CHAT_ONLY=re.compile(
    rf'\b(?:{_LOCAL_ONLY} (?:(?:con|en|dentro de|seg[uú]n|usando) )?'
    rf'(?:(?:lo que (?:dice|hay en|dijimos en|consta en)|la informaci[oó]n de|los datos de) )?'
    rf'(?:{CURRENT_CHAT}|aqu[ií]|mi (?:[uú]ltimo )?mensaje|lo que acabas de leer)'
    rf'|{CURRENT_CHAT} {_LOCAL_ONLY}'
    rf'|(?:lim[ií]tate|c[ií][nñ]ete|restr[ií]ngete|limita la b[uú]squeda) (?:a|al) {CURRENT_CHAT}'
    rf'|(?:sin salir|sin (?:buscar|consultar|mirar) fuera|{_NEGATION}(?:busques|consultes|mires) fuera) '
    rf'(?:del? (?:chat|hilo)|de la (?:conversaci[oó]n|sesi[oó]n)|de {CURRENT_CHAT}|de aqu[ií]))\b',re.I)
# Una fuente exclusiva para responder excluye también otras lecturas. Una
# petición de transformar el mensaje en un archivo conserva esa operación.
MESSAGE_ONLY=re.compile(
    rf'(?:(?:\b(?:contesta|responde|usa|utiliza|b[aá]sate)(?: usando| utilizando)? |^|(?<=[.!?:;] )){_LOCAL_ONLY} '
    r'(?:(?:con|en|usando|seg[uú]n|a partir de) )?(?:lo que (?:dice|hay en) '
    r'|(?:el contenido|el texto|los datos|la informaci[oó]n) (?:de |que te (?:doy|he dado) en ))?'
    r'|\b(?:lim[ií]tate|c[ií][nñ]ete|restr[ií]ngete) (?:a|al) )'
    r'(?:este (?:mismo )?mensaje|esta (?:misma )?(?:pregunta|petici[oó]n)|(?:el )?mensaje actual)\b',re.I)
_NO_TOOLS=re.compile(
    rf'\b(?:contesta|responde) {_LOCAL_ONLY} con (?:los datos|la informaci[oó]n) que te (?:doy|he dado) aqu[ií]\b|'
    r'\b(?:sin (?:usar|utilizar|emplear|ejecutar|activar|invocar|recurrir a|llamar a)'
    r'|(?:^|(?<=[.,;:!?] ))sin|sin(?= [^.;:!?]{0,40}\bherramientas?(?:$|[.,;:!?]| (?:ni|y|con)\b))'
    rf'|{_NEGATION}(?:uses|utilices|emplees|ejecutes|actives|invoques|recurras a|llames a))'
    r'(?: (?:internet|la web|la red) ni(?: (?:usar|utilizar|ejecutar|uses|utilices|ejecutes))?)?'
    r' (?:(?:ninguna|una sola|las|tus) )?herramientas?\b'
    r'(?!\.\w| (?:de|del|web|externas?|locales?|adicionales?|que|como|el[eé]ctricas?|manuales?)\b)',re.I)
NO_TOOLS_NOTICE='La orden excluye herramientas. Sin operaciones nuevas en el proyecto.'
@once_per_question
def tools_forbidden(q):
    text=' '.join(q.split())
    return bool(_NO_TOOLS.search(text) or MESSAGE_ONLY.search(text))

# Sólo se admiten palabras de enlace entre una negativa y su destino.
# «No uses el archivo, consulta la web» conserva ambas indicaciones.
_NO_WEB=re.compile(
    r'\b(?:sin|(?:sin|no se puede) (?:usar|buscar|consultar|acceder|utilizar|mirar|investigar|comprobar|hacer|realizar|salir|conectar|ir)(?:l[oa]s?|se|te)?'
    rf'|{_NEGATION}(?:uses|busques|consultes|accedas|utilices|ejecutes|emplees|mires|investigues|compruebes|hagas|realices|salgas|conectes|vayas))'
    r'(?: (?:nada|ning[uú]na?|ni|en|a|por|para|las?|el|los|una?|conexi[oó]n|acceso|b[uú]squedas?|consultas?|fuentes?|servicios?|herramientas?(?: de)?)){0,6} '
    r'(?:web|internet|red(?! social\b)|online|en l[ií]nea|p[aá]ginas? web|buscador(?:es)?|extern[oa]s?|fuera del (?:pc|equipo|ordenador))\b'
    rf'|\b(?:sin conexi[oó]n|{_NEGATION}(?:navegues|conectes)|sin navegar|(?:modo|trabaja|responde|hazlo) offline)\b'
    rf'|\b(?:{_LOCAL_ONLY} (?:en local|(?:con )?(?:una |las |los )?{_LOCAL_SOURCE})|{_LOCAL_SOURCE} {_LOCAL_ONLY})\b',re.I)
def web_restriction(q):
    if WEB_SECRET.search(q):return 'Posible credencial en la petición. Se mantiene en local.'
    text=' '.join(q.split())
    if _NO_WEB.search(text) or tools_forbidden(q) or CHAT_ONLY.search(THREAD_NOTE.sub('',text) or text):
        return 'La orden excluye Internet. No se ha enviado ninguna solicitud.'
    return None

def web_forbidden(q):
    return web_restriction(q) is not None

_WEB_VERB=(r'(?:(?:usa|utiliza|emplea|b[uú]sca|consulta|invest[ií]ga|mira|comprueba|contrasta|verifica|accede|navega|lee|abre)'
           r'(?:r|me|l[oa]s?|mel[oa]s?)?|consultes|busques|investigues|compruebes|verifiques|contrastes)')
_PUBLIC_TARGET=re.compile(
    rf'\b(?:{_WEB_VERB}|en|por|desde|via|con|accede a) '
    r'(?:(?:el|la) )?(?:(?:pagina|sitio) )?(?:web|internet|online)\b'
    r'(?!\.\w| (?:local|interna|del proyecto)\b)|https://\S+')
def web_action(text):
    # Texto normalizado. Una aplicación web o un fichero web.html no son una
    # petición de consulta en línea. El verbo y el destino deben ir juntos.
    if web_forbidden(text):return False
    for clause in re.split(r'[,;.!?]\s+|\s+(?:pero|sino)\s+',text):
        if re.search(r'\b(?:no|sin)\s+(?:busc|us|consult|acced|naveg|utiliz|conect)',clause):continue
        if re.search(rf'\b{_WEB_VERB}\b',clause) and _PUBLIC_TARGET.search(' '.join(clause.split())):return True
    return False

def web_query(q):
    q=THREAD_NOTE.sub('',q)
    m=re.match(r'^\s*(?:busca|buscar|búscame|buscame|investiga|investígame|investigame|consulta|comprueba)\s+(?:por |en |el )?(?:internet|la web|web)\s*[: ,]+(.+)$',q,re.I)
    if not m:m=re.match(r'^\s*(?:busca|buscar|búscame|buscame|investiga|investígame|investigame|consulta|comprueba)\s+(.+?)\s+(?:por|en)\s+(?:internet|la web|web)[.!? ]*$',q,re.I)
    if not m or not web_action(q.casefold()):return None
    t=m.group(1).strip()
    if len(t)>300 or '\n' in t:return None
    return t
def project_pause(q):
    return bool(re.match(r'^\s*(?:por favor[, ]+)?(?:para(?:\s+(?:un momento|por ahora|el trabajo|la tarea))?(?:[.! ]*$)|detente\b|pausa\b|no sigas\b|deja de trabajar\b|no trabajes\b)',q,re.I))
# Vocabulario de enrutamiento. La autorización se evalúa sobre la petición original.
REPAIR_NOW=r'(?:corrige|arregla|repara)'
REPAIR_VERB=rf'(?:{REPAIR_NOW}|corregir|corrij(?:as|amos)|(?:arregl|repar)(?:ar|es|emos))'
PROJECT_EDIT=rf'(?:constru(?:ye|ir|yas|yamos)|cre(?:a|ar|es|emos)|desarroll(?:a|ar|es|emos)|disen(?:a|ar|es|emos)|implement(?:a|ar|es|emos)|program(?:a|ar|es|emos)|anad(?:e|ir|as|amos)|integr(?:a|ar|es|emos)|reescrib(?:e|ir|as|amos)|migr(?:a|ar|es|emos)|cambi(?:a|ar|es|emos)|modific(?:a|ar|es|emos)|mejor(?:a|ar|es|emos)|optimiz(?:a|ar|es|emos)|{REPAIR_VERB}|simplific(?:a|ar|es|emos)|elimin(?:a|ar|es|emos)|borr(?:a|ar|es|emos)|sustitu(?:ye|ir|yas|yamos)|actualiz(?:a|ar|es|emos)|adapt(?:a|ar|es|emos)|solucion(?:a|ar|es|emos)|resuelv(?:e|as)|resolver|trabaj(?:a|ar|emos))'
PROJECT_CHANGE=rf'(?:{PROJECT_EDIT}|haz|hacer|hagamos|prepar(?:a|ar|es|emos))'
PROJECT_REVIEW=r'(?:investig\w*|revis\w*|audita\w*|analiz\w*|busc\w*|comprueb\w*|comprob\w*|verific\w*|diagnostic\w*|prob\w*|prueb\w*)'
def repair_request(text):
    """True para una corrección concreta, False para una pregunta o referencia,
    None si el mensaje no comienza con una petición de corrección."""
    v=' '.join(text.casefold().split()).strip('¿¡?!. ')
    m=re.match(rf'^(?:(?:por favor|ahora|vale|bien|oye|pues|bueno|venga|perfecto|de acuerdo)[, ]+)*'
               rf'((?:me )?(?:puedes|podrias|podemos) |(?:quiero|necesito|me gustaria) (?:que )?|hay que |vamos a )?'
               rf'(?:{REPAIR_VERB}|{REPAIR_NOW}(?:lo|la|los|las))\b',v)
    if not m:return None
    if not m[1] and text.rstrip().endswith('?'):return False
    target=re.sub(r'[, ]+por favor$','',v[m.end():]).strip(' ,')
    return target not in ('','esto','eso','lo anterior','lo de antes')

def work_lead(q):
    """Conservar el comienzo de la acción, sin buscar verbos en citas o ejemplos."""
    v=' '.join(q.casefold().split()).lstrip('¿¡')
    return re.sub(r'^(?:/pc )?(?:(?:glimmer|ahora|oye|por favor|vale|perfecto|bien|de acuerdo|solo|unicamente)[, ]+)*'
                  r'(?:(?:(?:me )?(?:puedes|podrias)|quiero(?: que)?|necesito(?: que)?|me gustaria(?: que)?) )?'
                  r'(?:(?:empieza|ponte|comienza|vuelve|dedicate) a )?', '',v).lstrip('¿¡')
def project_work_intent(q,active=False,goal=''):
    """Follow-up actions are scoped to a selected project, not general conversation."""
    if not active or not isinstance(q,str) or project_pause(q):return False
    v=work_lead(q)
    repair=repair_request(q)
    if repair is not None:return repair
    if re.match(r'^(?:no\s|¿|como\b|cómo\b|que\s+(?:es|significa)|qué\s+(?:es|significa)|explica\b)',v):return False
    if re.match(r'^(?:trabaja(?:r)?|trabajes|programa|elige|mejora|optimiza|implementa|resuelve|ataca|refuta|prueba|verifica|compila|instala|cierra(?:lo)?|ci[eé]rralo)\b',v):return True
    return bool(goal and re.match(r'^(?:empieza|contin[uú]a|sigue|dale|hazlo|adelante|vete a ello|ve a ello|a ello|siguiente|seguimos|pasa a lo siguiente)\b',v))
def resume_work_intent(q,active=False,goal=''):
    if not active or not goal:return False
    v=work_lead(q).rstrip('.!')
    return bool(re.fullmatch(r'(?:empieza|dale|hazlo|adelante|vete a ello|ve a ello|a ello|siguiente(?: bloque)?|seguimos|pasa a lo siguiente|'
                             r'(?:sigue|contin[uú]a)(?: trabajando)?(?: en (?:esta copia|este proyecto|el proyecto|el proyecto actual))?)',v))
def new_work_goal(q):
    # Esto habilita trabajo autónomo en una copia. «Mi compañero trabaja
    # en ...» o una pregunta de capacidad no autorizan cambiar el encargo.
    if q.lstrip().startswith('¿') or q.rstrip().endswith('?'):return False
    v=work_lead(q)
    if re.search(r'\b(?:como|a modo de) ejemplo\b',v):return False
    if re.match(r'^trabaj(?:a|ar|es) en \S',v):return True
    if re.match(r'^(?:actua|trabaja|trabajar|trabajes) (?:de (?:forma|manera) )?proactiv\w*\b',v):return True
    return bool(re.match(r'^(?:elige|haz|ataca|resuelve) (?:lo (?:que\b|de\b|mas importante\b)|(?:la |el )?(?:tarea|bloque|accion|objetivo|cambio|mejora)\b)',v)
                and re.search(r'\b(?:(?:mayor|mauor|alto|maximo) retorno|pasa a lo siguiente|resuelvelo)\b',v))
def project_intent(q):
    return bool(re.search(r'\b(?:proyecto|repositorio|archivo|código fuente|implementación|crate)\b',q,re.I) and re.search(r'\b(?:revisa|analiza|lee|busca|localiza|encuentra|investiga|inspecciona|explica|comprueba)\b',q,re.I))
def cargo_intent(q):
    # Conservar el resto de la orden. Un prefijo no autoriza toda la suite.
    return re.match(r'^\s*(?:ejecuta|lanza|pasa|corre|haz|compila)\s+(?:las\s+|los\s+)?(?:pruebas\s+de\s+cargo|cargo test|tests\s+del\s+proyecto|pruebas\s+del\s+proyecto)\b',q,re.I)
def selftest():
    assert effort_for('Hola')=='low' and effort_for('Analiza la concurrencia a fondo')=='high'
    assert effort_for('Escribe una función Rust para ordenar')=='medium'
    assert pick_profile(1000,0,'medium')=='text'
    assert pick_profile(30000,0,'medium')=='long'
    assert pick_profile(1000,1,'medium')=='vision'
    assert pick_profile(1000,0,'medium','long')=='long'
    try:pick_profile(30000,1,'medium')
    except ValueError:pass
    else:raise AssertionError()
    assert web_query('Busca por internet Rust 1.99 release')=='Rust 1.99 release'
    assert web_query('No busques por internet') is None
    assert web_forbidden('Consulta sólo en este hilo.')
    assert web_query('Busca en internet Rust. Guarda la respuesta sólo aquí.')=='Rust'
    assert project_intent('Revisa el código fuente del proyecto')
    assert cargo_intent('Ejecuta cargo test')
    assert not cargo_intent('¿Qué significa cargo test?')
    assert text_messages([{'role':'user','content':[{'type':'image_url','image_url':{'url':'data:secret'}},{'type':'text','text':'hola'}]}])[1]==1
    print('SELFTEST_ROUTER_OK')
if __name__=='__main__':selftest()
