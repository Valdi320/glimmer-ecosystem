"""Finite exact reasoning protocol. No network or arbitrary code.
The model interprets language; Rust checks constraints; Python independently checks witnesses."""
import json,re,string,pathlib,subprocess
from .session_text import plain
ID=re.compile(r'[a-z][a-z0-9_]{0,39}\Z')
PLANNER="""Formaliza el acertijo, no resuelvas aún. 4–10 variables enteras con cotas, restricciones y citas literales breves. Cada/todos significa TODOS: igualdad, nunca solo <=. No confundas posesión con ubicación: un objeto puede estar dado y seguir dentro de un recipiente. Un conjunto fijo de objetos tiene un total y subconjuntos, nunca pueden existir más objetos entregados distintos que objetos iniciales. Para repartos/transferencias de objetos finitos incluye groups obligatoriamente para que el núcleo imponga conservación de cardinalidad. groups: [{"total":"variable total fijo","subsets":["variables de subconjuntos del MISMO conjunto"],"partitions":[["subconjuntos disjuntos y exhaustivos"]],"overlaps":[{"a":"subconjunto","b":"subconjunto","intersection":"variable de intersección"}],"evidence":"cita del enunciado"}]. Si dos atributos se solapan (entregado y aún dentro), usa la variable de intersección como objetivo. Para otros problemas groups puede ser []. No supongas que cada destinatario tiene una persona distinta si pueden compartirla. Si el usuario aclara el significado, respétalo; no conviertas su respuesta en premisa. Si dos lecturas cambian el resultado, hasta dos modelos; indica supuestos. Expr prefijo eq, ne, lt, le, gt, ge, add, sub, mul, neg, and, or, not, implies, distinct. Plantilla: frase NATURAL que explique qué ocurrió, incluye todos los objetivos {id}, sin números literales. No introducir la respuesta como dominio singular. Devuelve SOLO JSON compacto: {"models":[{"reading":"lectura","variables":[{"id":"x","min":0,"max":10,"label":"descripción"}],"constraints":[{"expr":["eq","x",3],"kind":"given","evidence":"cita exacta","why":"motivo corto"}],"groups":[],"targets":["x"],"template":"Resultado: {x}."}],"unsupported":""}. Si no es modelable con enteros finitos, models=[] e indica por qué."""
REVIEWER="""Eres un crítico independiente de la FORMALIZACIÓN, no un solucionador. Compara el texto original y el modelo JSON. Refuta cualquier traducción que omita una condición (cada/todos exige exactamente todos, no <=), confunda entidades, posesión con ubicación física, conjuntos solapados con disjuntos, cantidades totales con subconjuntos, introduzca como hecho la solución buscada, acote indebidamente dominios, use una hipótesis injustificada o afirme interpretación única cuando el texto admite otra relevante. El objetivo debe relacionarse con otras variables mediante condiciones, no fijarse por dominio. En grupos el compilador impondrá cada subconjunto <= total, particiones suma=total e intersecciones con cotas exactas de inclusión-exclusión. Comprueba que cada grupo representa el MISMO conjunto de objetos distintos y que no se inventan particiones; en transferencias debe existir grupo de conservación. Si los objetos cambian de propietario sin cambiar de ubicación, exige el objetivo de intersección. Una respuesta sugerida por el usuario no es evidencia salvo que aclare el significado de una premisa. Los objetivos y plantilla deben significar exactamente lo que expresan las variables; no aceptar etiquetas engañosas ni conclusiones no derivadas. Un supuesto razonable puede conservarse marcado como assumption, no como dato; la solución será condicional. Si existe lectura alternativa que cambia la respuesta, exige otro modelo. Si no encuentras contradicción concreta en esta formalización completa, acepta probarla: un solver exacto validará las restricciones, no tú. Devuelve SOLO JSON {"accept":true,"issues":[],"omitted":[]} o accept false con listas de objeciones concretas y condiciones omitidas. No introduzcas la solución del acertijo."""
PLANNER += """ Para cada lectura que cambie el objetivo, incluye su modelo distinto; registra como assumption la condición que la distingue. No completes palabras simples como cada, algún, ninguno o solo con una consecuencia que el texto no exige. Para cada cláusula cita sus límites, negación y excepciones, no solo el número. No supongas que una respuesta imposible significa que el enunciado entero sea contradictorio."""
REVIEWER += """ Antes de aceptar, busca una interpretación alternativa razonable que cambie la conclusión o su validez, y comprueba que las suposiciones que la distinguen están etiquetadas. Revisa expresamente cuantificadores, negaciones, disyunciones y excepciones, también si no llevan un número. Cuando una lectura hace inconsistente el modelo, no uses esa inconsistencia para descartar automáticamente otras lecturas. Una cita es un anclaje, no prueba de que la ecuación la represente. Si una disyunción, negación o excepción se cita pero no se traduce, devuélvela como objeción."""
QUANT = re.compile(r'(?<!\w)(?:cada|todos|todas|ningun[oa]?|al menos|a lo sumo|como maximo|como minimo|exactamente|no|solo|salvo|excepto|sin|a menos que)(?!\w)')
def covers_clause(clause, quotes):
    # La expresión debe estar citada en su cláusula, no reutilizada desde otra frase.
    matched = [q for q in quotes if len(q)>=3 and (q in clause or clause in q)]
    if not matched:return False
    spans=[]
    for q in matched:
        if clause in q: return True
        spans.extend(m.span() for m in re.finditer(re.escape(q),clause))
    return all(any(a<=m.start() and m.end()<=b for a,b in spans) for m in QUANT.finditer(clause))

def norm(q):return ' '.join(plain(q).split())
def intent(q):
    v=norm(q)
    if v.startswith('/logica '):return True
    if not 16<=len(v)<=3000 or v.startswith('/') or re.search(r'\b(?:adopta|instala|compila|ejecuta|descarga|archivo|internet|hacienda|nomina|medicamento|precio actual|ayudas|pension|salario|contrato|impuesto|seguridad social|dosis|medicacion|ley vigente)\b',v):return False
    if re.search(r'\b(?:acertijo|problema de logica|problema matematico|resuelve el problema|enigma matematico)\b',v):return True
    if re.search(r'\b(?:habitantes|poblacion|actualmente|estadisticas|recomiendame|merece la pena|mejor opcion|deberia|es legal|normativa|articulo de la ley|precio)\b',v):return False
    number=re.search(r'\b(?:\d+|un[oa]?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|veinte|treinta|cien)\b',v)
    question=re.search(r'\b(?:cuant[oa]s?|que ocurrio|que paso|quien|como (?:es posible|puede ser)|cual es|cuantos quedan)\b',v)
    condition=re.search(r'\b(?:cada|todos|todas|exactamente|ninguno|al menos|al final|sigue habiendo|queda[n]?|repart[ei]|recibe[n]?|herman[oa]s?|hijos|padres|total|suma|diferencia|tres cajas|tiene[n]?)\b',v)
    return bool(number and question and condition)
def follow_up(q):
    v=norm(q)
    return len(v)<700 and bool(re.match(r'^(?:no\b|casi\b|me refiero\b|en realidad\b|quiero decir\b|pero\b|son\b|\d+\s+(?:personas|amigos|hijos|hermanos|objetos|manzanas|cajas)\b)',v))
def load_json(s):
    if not isinstance(s,str) or len(s)>40000:raise ValueError('JSON excesivo o inválido.')
    s=s.strip();f=chr(96)*3
    if s.startswith(f+'json') and s.endswith(f):s=s[7:-3].strip()
    elif s.startswith(f) and s.endswith(f):s=s[3:-3].strip()
    return json.loads(s)
def text(v,n):
    if not isinstance(v,str) or not v.strip() or len(v)>n or '\0' in v:raise ValueError('Campo de texto inválido.')
    return v
def expr_post(e,variables,depth=0):
    if depth>20:raise ValueError('Expresión demasiado profunda.')
    if type(e)==int:
        if not -1_000_000<=e<=1_000_000:raise ValueError('Constante fuera de límite.')
        return ['i'+str(e)],'int'
    if isinstance(e,str):
        if e not in variables:raise ValueError('Variable desconocida: '+e[:40])
        return ['v'+str(variables.index(e))],'int'
    if not isinstance(e,list) or not 2<=len(e)<=26 or not isinstance(e[0],str):raise ValueError('Expresión inválida.')
    op=e[0];args=e[1:];parts=[expr_post(a,variables,depth+1) for a in args];ts=[t for _,t in parts]
    if op=='distinct':
        if not 2<=len(args)<=8 or ts!=['int']*len(args):raise ValueError('distinct requiere 2–8 enteros.')
        comparisons=[['ne',args[i],args[j]] for i in range(len(args)) for j in range(i+1,len(args))]
        result=[]
        for i,c in enumerate(comparisons):
            p,_=expr_post(c,variables,depth+1);result+=p+(['and'] if i else [])
        return result,'bool'
    if op in {'add','and','or'} and len(args)>=2:
        expected='int' if op=='add' else 'bool'
        if any(t!=expected for t in ts):raise ValueError('Tipos incompatibles.')
        result=list(parts[0][0])
        for p,_ in parts[1:]:result+=p+[op]
        return result,expected
    if op in ('neg','not'):
        if len(args)!=1 or ts!=['int' if op=='neg' else 'bool']:raise ValueError('Operador unario inválido.')
        return parts[0][0]+[op],ts[0]
    if len(args)!=2:raise ValueError('Operador binario inválido.')
    if op in {'sub','mul','lt','le','gt','ge'}:
        if ts!=['int','int']:raise ValueError('Tipos numéricos requeridos.')
        kind='int' if op in {'sub','mul'} else 'bool'
    elif op in {'eq','ne'}:
        if ts[0]!=ts[1]:raise ValueError('Tipos incompatibles.')
        kind='bool'
    elif op=='implies':
        if ts!=['bool','bool']:raise ValueError('Tipos booleanos requeridos.')
        kind='bool'
    else:raise ValueError('Operador no admitido: '+op[:30])
    return parts[0][0]+parts[1][0]+[op],kind
def premise_clauses(problem):
    main=problem.split('Aclaración más reciente del usuario:',1)[0]
    clauses=[]
    for clause in re.split(r'[\n.!?;¿¡]+',norm(main).replace(' ¿','\n¿')):
        clause=clause.strip()
        if not clause or re.match(r'^(?:cuant[oa]s?|que ocurrio|que paso|quien|cual es|como es posible|es posible)\b',clause):continue
        if re.search(r'\b(?:\d+|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|cada|todos|todas|ninguno|exactamente|queda|quedan|sigue habiendo|salvo|excepto|sin|solo|no|al menos|a lo sumo)\b',clause):clauses.append(clause)
    return clauses[:20]
def premise_anchors(problem):
    anchors=[]
    for clause in premise_clauses(problem):
        for m in re.finditer(r'\b(?:\d+|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|veinte|treinta|cien)\s+[a-z][a-z0-9_]*\b',clause):
            if m.group(0) not in anchors:anchors.append(m.group(0))
    return anchors[:20]
def transfer_problem(problem):
    v=norm(problem)
    return bool(re.search(r'\b(?:regal\w*|repart\w*|entreg\w*|distribu\w*|transfier\w*|traslad\w*)\b',v) and re.search(r'\b(?:\d+|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\b',v))
def groups_constraints(problem,m,names):
    groups=m.get('groups',[])
    if not isinstance(groups,list) or len(groups)>3:raise ValueError('Grupos de conservación inválidos.')
    if transfer_problem(problem) and not groups:raise ValueError('El reparto de un conjunto fijo exige grupo de conservación de cardinalidad.')
    generated=[]
    def add(expr,g,why):generated.append({'expr':expr,'kind':'derived','evidence':g['evidence'],'why':why})
    for g in groups:
        if not isinstance(g,dict) or set(g)!={'total','subsets','partitions','overlaps','evidence'}:raise ValueError('Grupo de conservación incompleto.')
        text(g['evidence'],500)
        if norm(g['evidence']) not in norm(problem):raise ValueError('Cita del conjunto fijo no encontrada.')
        t=g['total'];subs=g['subsets']
        if not isinstance(t,str) or t not in names or not isinstance(subs,list) or not 1<=len(subs)<=12 or any(not isinstance(x,str) or x not in names or x==t for x in subs) or len(set(subs))!=len(subs):raise ValueError('Total/subconjuntos inválidos.')
        add(['ge',t,0],g,'cardinalidad no negativa')
        for x in subs:
            add(['ge',x,0],g,'cardinalidad no negativa');add(['le',x,t],g,'un subconjunto no puede contener más elementos que su universo')
        for parts in g['partitions']:
            if not isinstance(parts,list) or not 2<=len(parts)<=12 or any(x not in subs for x in parts) or len(set(parts))!=len(parts):raise ValueError('Partición inválida.')
            add(['eq',['add',*parts],t],g,'una partición disjunta y exhaustiva conserva el total')
        for o in g['overlaps']:
            if not isinstance(o,dict) or set(o)!={'a','b','intersection'} or len(set(o.values()))!=3 or any(x not in subs for x in o.values()):raise ValueError('Intersección inválida.')
            a,b,c=o['a'],o['b'],o['intersection']
            add(['le',c,a],g,'intersección contenida en ambos subconjuntos');add(['le',c,b],g,'intersección contenida en ambos subconjuntos')
            add(['ge',c,['sub',['add',a,b],t]],g,'inclusión-exclusión: la unión no supera el universo')
    if len(generated)>48:raise ValueError('Demasiadas relaciones de conservación.')
    return generated
def expr_variables(e):
    if isinstance(e,str):return {e}
    if isinstance(e,list):return set().union(*(expr_variables(v) for v in e[1:]))
    return set()
def validate(problem,raw):
    data=load_json(raw) if isinstance(raw,str) else raw
    if not isinstance(data,dict) or set(data)!={'models','unsupported'} or not isinstance(data['models'],list) or len(data['models'])>3 or not isinstance(data['unsupported'],str):raise ValueError('Formato de modelos inválido.')
    if not data['models']:
        if not data['unsupported']:raise ValueError('Sin modelo ni causa.')
        return []
    if data['unsupported']:raise ValueError('Modelo y bloqueo incompatibles.')
    models=[]
    for m in data['models']:
        if not isinstance(m,dict) or not {'reading','variables','constraints','targets','template'}<=set(m)<= {'reading','variables','constraints','targets','template','groups'}:raise ValueError('Modelo incompleto.')
        text(m['reading'],300);text(m['template'],500)
        variables=m['variables']
        if not isinstance(variables,list) or not 1<=len(variables)<=24:raise ValueError('1–24 variables.')
        names=[]
        for v in variables:
            if not isinstance(v,dict) or set(v)!={'id','min','max','label'} or not isinstance(v['id'],str) or not ID.fullmatch(v['id']) or v['id'] in names:raise ValueError('Identificador de variable inválido.')
            if type(v['min'])!=int or type(v['max'])!=int or not -1_000_000<=v['min']<=v['max']<=1_000_000 or v['max']-v['min']>1000:raise ValueError('Dominio fuera de límite.')
            text(v['label'],120);names.append(v['id'])
        targets=m['targets']
        if not isinstance(targets,list) or not 1<=len(targets)<=16 or any(not isinstance(x,str) or x not in names for x in targets) or len(set(targets))!=len(targets):raise ValueError('Objetivos inválidos.')
        fields=[]
        for literal,field,spec,conversion in string.Formatter().parse(m['template']):
            if re.search(r'\d',literal):raise ValueError('Los números de respuesta deben ser objetivos, no texto literal.')
            if field is not None:
                if field not in targets or spec or conversion:raise ValueError('Plantilla con campo no autorizado.')
                fields.append(field)
        if set(fields)!=set(targets):raise ValueError('Plantilla no incluye todos los objetivos.')
        original=m['constraints']
        if not isinstance(original,list) or not 1<=len(original)<=32:raise ValueError('1–32 restricciones declaradas.')
        extra=groups_constraints(problem,m,names)
        constraints=original+extra
        if len(constraints)>64:raise ValueError('Máximo 64 restricciones totales.')
        m=dict(m,constraints=constraints)
        packet=[]
        for c in constraints:
            if not isinstance(c,dict) or set(c)!={'expr','kind','evidence','why'} or c['kind'] not in {'given','derived','assumption'}:raise ValueError('Restricción incompleta.')
            text(c['why'],300);text(c['evidence'],500)
            if c['kind']!='assumption' and norm(c['evidence']) not in norm(problem):raise ValueError('Cita no encontrada literalmente en el enunciado: '+c['evidence'][:200])
            tokens,kind=expr_post(c['expr'],names)
            if kind!='bool' or len(tokens)>160:raise ValueError('Restricción inválida o demasiado larga.')
            packet.append(' '.join(tokens))
        if not any(c['kind']=='given' for c in constraints):raise ValueError('Faltan premisas textuales.')
        used=set().union(*(expr_variables(c['expr']) for c in constraints))
        if any(not expr_variables(c['expr']) for c in constraints):raise ValueError('Cada condición debe restringir al menos una variable, no una tautología de constantes.')
        if any(t not in used for t in targets):raise ValueError('Objetivo sin restricciones.')
        if any(v['id'] in targets and v['min']==v['max'] for v in variables):raise ValueError('No fijes un objetivo con un dominio singular: expresa la condición que lo determina.')
        cited=' '.join(norm(c['evidence']) for c in constraints if c['kind'] in {'given','derived'})
        missing=[x for x in premise_anchors(problem) if x not in cited]
        if missing:raise ValueError('Faltan citas de estos datos cuantitativos explícitos: '+', '.join(missing))
        quotes=[norm(c['evidence']) for c in constraints if c['kind'] in {'given','derived'}]
        omitted=[x for x in premise_clauses(problem) if not covers_clause(x,quotes)]
        if omitted:raise ValueError('Faltan citas de estas premisas: '+', '.join(omitted)[:500])

        wire='\n'.join([str(len(names)),*[str(v['min'])+' '+str(v['max']) for v in variables],' '.join(str(names.index(x)) for x in targets),str(len(packet)),*packet])+'\n'
        if len(wire)>64000:raise ValueError('Modelo demasiado grande.')
        models.append((m,names,wire))
    return models
def ground(e,vals):
    if type(e)==int:return e
    if isinstance(e,str):return vals[e]
    op=e[0];a=[ground(x,vals) for x in e[1:]]
    if op=='add':return sum(a)
    if op=='sub':return a[0]-a[1]
    if op=='mul':return a[0]*a[1]
    if op=='neg':return -a[0]
    if op=='eq':return a[0]==a[1]
    if op=='ne':return a[0]!=a[1]
    if op=='lt':return a[0]<a[1]
    if op=='le':return a[0]<=a[1]
    if op=='gt':return a[0]>a[1]
    if op=='ge':return a[0]>=a[1]
    if op=='and':return all(a)
    if op=='or':return any(a)
    if op=='not':return not a[0]
    if op=='implies':return not a[0] or a[1]
    if op=='distinct':return len(set(a))==len(a)
    raise ValueError('Operador no permitido.')
def check_witness(m,names,witness):
    if not isinstance(witness,list) or len(witness)!=len(names) or any(type(x)!=int for x in witness):raise ValueError('Testigo inválido.')
    vals=dict(zip(names,witness))
    if any(not v['min']<=vals[v['id']]<=v['max'] for v in m['variables']):raise ValueError('Testigo fuera de dominio.')
    if any(ground(c['expr'],vals) is not True for c in m['constraints']):raise ValueError('El testigo contradice una condición matemática.')
    return vals
def solve(problem,model,solver):
    m,names,wire=model;result=solver(wire)
    if not isinstance(result,dict) or set(result)!={'status','witness','alternative','unique_target','complete','nodes'} or result['status'] not in {'sat','unsat','unknown'} or type(result['complete'])!=bool or type(result['nodes'])!=int:raise ValueError('Respuesta del núcleo inválida.')
    if result['unique_target'] is not None and type(result['unique_target']) is not bool:raise ValueError('Indicador de unicidad inválido.')
    if result['status']!='sat' and result['unique_target'] is not None:raise ValueError('Unicidad incoherente sin solución.')
    if result['status']=='sat':
        vals=check_witness(m,names,result['witness'])
        alt=check_witness(m,names,result['alternative']) if result['alternative'] is not None else None
        if alt and all(vals[t]==alt[t] for t in m['targets']):raise ValueError('La alternativa no cambia el objetivo.')
        if result['unique_target'] is True and (alt or not result['complete']):raise ValueError('Unicidad no demostrada.')
        if result['unique_target'] is False and not alt:raise ValueError('Alternativa ausente.')
        return result,vals,alt
    if result['witness'] is not None or result['alternative'] is not None or (result['status']=='unsat' and not result['complete']):raise ValueError('Estado matemático inconsistente.')
    return result,None,None
def rust_solver(wire,executable=None):
    if executable is None:raise ValueError('Specify a trusted constraint solver executable explicitly.')
    path=pathlib.Path(executable).resolve(strict=True)
    p=subprocess.run([str(path),'restricciones'],input=wire,text=True,capture_output=True,timeout=6,check=False)
    if p.returncode!=0:raise ValueError('Núcleo matemático: '+p.stderr.strip()[:400])
    return json.loads(p.stdout)
def render(model,result,vals,alt):
    m=model[0];prefix='Si se interpreta como '+m['reading'].rstrip('.')+': '
    if result['status']=='unknown':return prefix+'No se pudo completar la comprobación dentro del límite.'
    if result['status']=='unsat':return prefix+'Las condiciones formalizadas son incompatibles.'
    ans=prefix+m['template'].format_map(vals)
    if alt is not None:ans+=' Otra solución compatible: '+m['template'].format_map(alt)
    elif result['unique_target'] is None:ans+=' No se ha demostrado que sea la única solución.'
    assumptions=[c['why'] for c in m['constraints'] if c['kind']=='assumption']
    if assumptions:ans+=' Supuesto explícito: '+'; '.join(dict.fromkeys(assumptions))[:450]+'.'
    certificate=', '.join(v['label']+'='+str(vals[v['id']]) for v in m['variables'] if v['id'] in m['targets'])
    return ans+' [Valores comprobados: '+certificate+']'

# Certified grammar fast path for a FAMILY of ordinary finite-set problems. No hardcoded quantities.
NUMBERS={'un':1,'uno':1,'una':1,'dos':2,'tres':3,'cuatro':4,'cinco':5,'seis':6,'siete':7,'ocho':8,'nueve':9,'diez':10,'once':11,'doce':12,'trece':13,'catorce':14,'quince':15,'dieciseis':16,'diecisiete':17,'dieciocho':18,'diecinueve':19,'veinte':20,'treinta':30,'cuarenta':40,'cincuenta':50,'cien':100}
NUM=r'(?:\d{1,3}|'+ '|'.join(sorted(NUMBERS,key=len,reverse=True))+r')'
def number(x):return int(x) if x.isdigit() else NUMBERS[x]
def variable(i,maxv,label):return {'id':i,'min':0,'max':maxv,'label':label}
def constraint(expr,kind,evidence,why):return {'expr':expr,'kind':kind,'evidence':evidence,'why':why}
def render_transfer_fast(problem,solver):
    v=norm(problem)
    # Strict full-match is intentional: any extra condition goes through general interpretation.
    pattern=(r'^(?:tienes|tengo) (?:un|una) (?P<container>canasta|cesta|caja|bolsa|recipiente|saco|bandeja) (?:de|con) (?P<n>'+NUM+r') (?P<item>[a-z]+),? y (?:estas con|estoy con|hay|tienes|tengo) (?P<people>'+NUM+r') (?P<person>amigos|personas|companeros|ninos|receptores|invitados)[.,;]?\s*'
    r'(?P<eachphrase>a cada (?:persona|amigo|companero|nino|receptor|invitado) (?:le )?(?:regalas|regalo|das|doy|entregas|entrego) (?P<each>'+NUM+r'))[.,;]?\s*'
    r'pero (?:(?:al mirar|cuando miras|cuando miro) (?:la|el) (?P=container) )?(?P<insidephrase>(?:sigue habiendo|queda|quedan) (?P<inside>'+NUM+r')(?: ahi| dentro| dentro de (?:la|el) (?P=container)| en (?:la|el) (?P=container))?)[.!]?\s*'
    r'(?:¿?(?:que ocurrio|que paso|como es posible|como puede ser)\??)?$')
    m=re.fullmatch(pattern,v)
    if not m:return None
    n,p,e,r=map(number,(m['n'],m['people'],m['each'],m['inside']))
    maxv=max(n,p*e,r,p+1)+2
    if maxv>1000:return None
    vs=[variable(x,maxv,label) for x,label in [('total','objetos iniciales'),('people','destinatarios'),('each','cantidad por destinatario'),('given','objetos entregados distintos'),('inside','objetos dentro del recipiente'),('outside','objetos fuera del recipiente'),('overlap','objetos entregados que siguen dentro')]]
    base=[constraint(['eq','total',n],'given',m['n']+' '+m['item'],'total inicial'),constraint(['eq','people',p],'given',m['people']+' '+m['person'],'destinatarios'),constraint(['eq','each',e],'given',m['eachphrase'],'cantidad dada a cada destinatario'),constraint(['eq','given',['mul','people','each']],'derived',m['eachphrase'],'cada uno recibe la cantidad declarada'),constraint(['eq','inside',r],'given',m['insidephrase'],'ubicación física indicada')]
    # All object counts live in the same fixed initial population. Disjoint physical locations are independent from ownership.
    model={'reading':'Reparto entre los destinatarios mencionados','variables':vs,'constraints':base,'groups':[{'total':'total','subsets':['given','inside','outside','overlap'],'partitions':[['inside','outside']],'overlaps':[{'a':'given','b':'inside','intersection':'overlap'}],'evidence':m['n']+' '+m['item']}],'targets':['given','inside','outside','overlap'],'template':'Entregados: {given}; dentro: {inside}; fuera: {outside}; entregados que siguen dentro: {overlap}.'}
    validated=validate(problem,{'models':[model],'unsupported':''})[0]
    result,vals,alt=solve(problem,validated,solver)
    if result['status']=='unsat':return 'Con esos números no es posible el reparto: las cantidades son incompatibles. Comprobación exacta de las condiciones.'
    if result['status']!='sat':return None
    # The numeric certificate is exact. Handing over the container is a compatible scenario only if every recipient can own its contents.
    if vals['overlap']==1 and r==1 and e>=1 and vals['given']==n:
        description='Una forma compatible es entregar el recipiente al último destinatario con el objeto que permanece dentro.'
        article='la' if m['container'] in ('canasta','cesta','caja','bolsa','bandeja') else 'el'
        description=f'Una forma compatible es entregar {article} {m["container"]} al último destinatario con el objeto que permanece dentro.'
    elif vals['overlap']>0:description=f'Hay {vals["overlap"]} objetos entregados que siguen físicamente dentro del recipiente.'
    else:description='Los objetos que permanecen dentro pueden ser los no entregados.'
    certificate=f'Se entregan {vals["given"]}; {"queda" if vals["inside"]==1 else "quedan"} {vals["inside"]} dentro, de los que {vals["overlap"]} ya pertenecen a los destinatarios.'
    return description+'\n'+certificate+' Comprobación exacta de cardinalidad y ubicación; el relato concreto no es único.'
def render_family_fast(problem,solver):
    v=norm(problem)
    initial,_,clarification=v.partition('aclaracion mas reciente del usuario:')
    pattern=(r'^una familia (?:se compone por|se compone de|esta compuesta por|tiene) (?P<p>'+NUM+r') padres y (?P<n>'+NUM+r') hijos(?P<male> varones| hombres)?[.,;]?\s*(?:ademas,? )?cada hijo tiene (?P<s>'+NUM+r') hermana(?:s)?[.!]?\s*¿?cuantas personas hay\??\s*$')
    m=re.fullmatch(pattern,initial.strip())
    if not m:return None
    p,n,k=map(number,(m['p'],m['n'],m['s']))
    maxv=p+n+k+3
    if maxv>1000:return None
    male=bool(m['male']) or bool(clarification and re.search(r'\b(?:varones|hombres)\b',clarification))
    readings=[]
    # 'Hijos' can be all children, or sons. The family has a shared sibling set.
    if not male:
        variables=[variable('parents',maxv,'padres'),variable('children',maxv,'descendientes'),variable('total',maxv,'personas totales')]
        cs=[constraint(['eq','parents',p],'given',m['p']+' padres','padres'),constraint(['eq','children',n],'given',m['n']+' hijos','descendientes totales'),constraint(['eq','total',['add','parents','children']],'derived',m['n']+' hijos','padres e hijos son conjuntos disjuntos')]
        # A family with a shared set of sisters is feasible if there are enough descendants.
        if n>k:readings.append({'reading':'Si hijos incluye a todos los descendientes','variables':variables,'constraints':cs,'groups':[],'targets':['total'],'template':'Son {total} personas.'})
    variables=[variable('parents',maxv,'padres'),variable('sons',maxv,'varones'),variable('sisters',maxv,'hermanas'),variable('total',maxv,'personas totales')]
    cs=[constraint(['eq','parents',p],'given',m['p']+' padres','padres'),constraint(['eq','sons',n],'given',m['n']+' hijos','lectura masculina de hijos'),constraint(['eq','sisters',k],'assumption',m['s']+' hermana','comparten la misma cantidad de hermanas en la familia'),constraint(['eq','total',['add','parents','sons','sisters']],'derived',m['n']+' hijos','padres, varones y hermanas distintos')]
    readings.append({'reading':'Si hijos significa varones y comparten la hermana indicada','variables':variables,'constraints':cs,'groups':[],'targets':['total'],'template':'Son {total} personas.'})
    # Explicit alternate reading already described; no additional hidden people are invented.
    results=[]
    for model in readings:
        # Validate grammar-derived assertions directly using exact typed expressions, not lexical cite heuristic for model output.
        names=[x['id'] for x in model['variables']]
        packet=[' '.join(expr_post(x['expr'],names)[0]) for x in model['constraints']]
        wire='\n'.join([str(len(names)),*[str(x['min'])+' '+str(x['max']) for x in model['variables']],str(names.index('total')),str(len(packet)),*packet])+'\n'
        r,vals,alt=solve(problem,(model,names,wire),solver)
        if r['status']=='sat':results.append(model['reading']+': '+model['template'].format_map(vals))
    if not results:return None
    return '\n'.join(results)+'\nComprobación exacta del recuento; el significado de «hijos» determina la lectura.'

def render_allocation_fast(problem,solver):
    v=norm(problem)
    m=re.fullmatch(r'hay (?P<n>'+NUM+r') (?P<holders>[a-z]+) y (?:solo |solamente )?(?P<total>'+NUM+r') (?P<items>[a-z]+)[.,;]?\s*cada (?P<holder>[a-z]+) tiene exactamente (?P<per>'+NUM+r') (?P<item>[a-z]+) (?:propia|propio|propias|propios|distinta|distinto|distintas|distintos)[.!]?\s*¿?es posible\??',v)
    if not m:return None
    n,t,e=map(number,(m['n'],m['total'],m['per']))
    bound=max(n,t,e,n*e)+1
    if bound>1000:return None
    # Exclusive allocation: all receivers need distinct objects; no invented overlap.
    vars=[variable('holders',bound,'receptores'),variable('total',bound,'objetos disponibles'),variable('per',bound,'objetos por receptor'),variable('needed',bound,'objetos necesarios')]
    cs=[constraint(['eq','holders',n],'given',m['n']+' '+m['holders'],'receptores'),constraint(['eq','total',t],'given',m['total']+' '+m['items'],'total disponible'),constraint(['eq','per',e],'given','exactamente '+m['per']+' '+m['item'],'objetos exclusivos por receptor'),constraint(['eq','needed',['mul','holders','per']],'derived','exactamente '+m['per']+' '+m['item'],'cantidad necesaria')]
    names=[x['id'] for x in vars];base=[expr_post(c['expr'],names)[0] for c in cs]
    # First independently calculate the required cardinality, then test feasibility.
    wire='\n'.join([str(len(names)),*[str(x['min'])+' '+str(x['max']) for x in vars],'3',str(len(base)),*[' '.join(x) for x in base]])+'\n'
    model={'variables':vars,'constraints':cs,'targets':['needed']}
    result,vals,_=solve(problem,(model,names,wire),solver)
    if result['status']!='sat':return None
    cond=constraint(['le','needed','total'],'derived',m['total']+' '+m['items'],'no hay más objetos propios distintos que disponibles')
    model=dict(model,constraints=cs+[cond])
    constrained=base+[expr_post(cond['expr'],names)[0]]
    wire='\n'.join([str(len(names)),*[str(x['min'])+' '+str(x['max']) for x in vars],'3',str(len(constrained)),*[' '.join(x) for x in constrained]])+'\n'
    result2,_,_=solve(problem,(model,names,wire),solver)
    if result2['status']=='unknown':return None
    return ('Sí, es posible.' if result2['status']=='sat' else 'No, es imposible.')+f' Se necesitan {vals["needed"]} objetos distintos y hay {vals["total"]}. Comprobación exacta de asignación exclusiva.'
def fast_reason(problem,solver=rust_solver):
    for compiler in (render_transfer_fast,render_family_fast,render_allocation_fast):
        try:exact=compiler(problem,solver)
        except (ValueError,TypeError,KeyError,IndexError,OSError,RuntimeError,subprocess.TimeoutExpired):exact=None
        if exact:return exact
    return None
SECOND_PLANNER=PLANNER+""" Segunda formalización independiente. No ves el primer modelo. Busca primero las dos interpretaciones materialmente más distintas que sigan todo el enunciado; si solo puedes justificar una, entrega esa. Nombra con precisión la magnitud de cada objetivo, la unidad y las condiciones distintivas de cada lectura. No inventes una segunda lectura para cumplir el formato; si no puedes formalizar, usa unsupported."""
CARE_ERRORS=(ValueError,TypeError,KeyError,IndexError,RuntimeError,OSError,subprocess.TimeoutExpired)
def compare_signature(f):
    m=f[0]
    labels={v['id']:norm(v['label']) for v in m['variables']}
    ts=tuple(labels[k] for k in m['targets'])
    if len(set(ts))!=len(ts):return None
    semantic_template=m['template'].format_map({k:'['+labels[k]+']' for k in m['targets']})
    def semantic_expr(e):
        if isinstance(e,list):return [e[0],*(semantic_expr(x) for x in e[1:])]
        return labels.get(e,e) if isinstance(e,str) else e
    assumptions=tuple(sorted((norm(q['why']),norm(q['evidence']),json.dumps(semantic_expr(q['expr']),ensure_ascii=False)) for q in m['constraints'] if q['kind']=='assumption'))
    return norm(m['reading']).strip(' .:'),norm(semantic_template).strip(' .:'),tuple(sorted(ts)),assumptions
def compare_verdict(f,r):
    m=f[0]; status=r[0]['status']
    if status=='unsat':return ('unsat',)
    if status!='sat' or r[0]['unique_target'] is not True or not r[0]['complete']:return None
    labels={v['id']:norm(v['label']) for v in m['variables']}
    return 'unique',tuple(sorted((labels[k],r[1][k]) for k in m['targets']))
def independently_check(problem,ask,solver,models,results):
    try:
        # Intencionalmente sin diálogos previos ni acceso a la primera salida.
        raw=ask([{'role':'system','content':SECOND_PLANNER},{'role':'user','content':'Enunciado literal:\n'+problem}])
        other=validate(problem,load_json(raw))
        if not other:return 'La segunda formalización no se pudo completar; no hay certeza global.'
        checks=[solve(problem,m,solver) for m in other]
    except CARE_ERRORS:
        return 'La segunda formalización no se pudo verificar; no hay certeza global.'
    def map_unique(fs,rs):
        z={}
        for f,r in zip(fs,rs):
            sig=compare_signature(f)
            if sig is None or sig in z:return None
            z[sig]=(f,r,compare_verdict(f,r))
        return z
    a,b=map_unique(models,results),map_unique(other,checks)
    if a is None or b is None:return 'No se pudieron emparejar los objetivos sin ambigüedad; no hay certeza global.'
    issues=[]
    for k in a.keys() & b.keys():
        x,y=a[k][2],b[k][2]
        if x is None or y is None:issues.append('Una lectura comparable sigue indeterminada o sin verificar: '+k[0]+'.')
        elif x!=y:issues.append('Las formalizaciones independientes discrepan en '+k[0]+'. El segundo modelo propuso lo siguiente, sin revisión semántica adicional: '+render(b[k][0],*b[k][1]))
    for k in b.keys()-a.keys():
        issues.append('Segunda lectura no cubierta o no equiparable por objetivos/unidades/condiciones. Propuesta del segundo modelo, sin revisión semántica adicional: '+render(b[k][0],*b[k][1]))
    if a.keys()-b.keys():issues.append('La segunda formalización no corroboró todas las lecturas iniciales.')
    if issues:return '\n'.join(sorted(issues))+'\nNo hay conclusión global.'
    return 'Las dos formalizaciones coincidieron en resultados o incompatibilidad para las lecturas comparables. La certeza sigue condicionada al enunciado formalizado.'

def reason(problem,ask,solver=rust_solver):
    fast=fast_reason(problem,solver)
    if fast:return fast
    feedback='';previous='';partial=None
    for attempt in range(2):
        try:
            raw=ask([{'role':'system','content':PLANNER},{'role':'user','content':'Enunciado literal:\n'+problem+'\nAnclas cuantitativas que deben quedar citadas: '+json.dumps(premise_anchors(problem),ensure_ascii=False)+('\nModelo anterior a corregir (datos): '+previous[:5000]+'\nRevisión anterior: '+feedback if feedback else '')}])
            data=load_json(raw);previous=json.dumps(data,ensure_ascii=False,separators=(',',':'));models=validate(problem,data)
            if not models:feedback=data['unsupported'];continue
            reviewed=load_json(ask([{'role':'system','content':REVIEWER},{'role':'user','content':'Enunciado:\n'+problem+'\nFormalización a refutar:\n'+json.dumps(data,ensure_ascii=False,separators=(',',':'))}]))
            if not isinstance(reviewed,dict) or set(reviewed)!={'accept','issues','omitted'} or type(reviewed['accept'])!=bool or any(not isinstance(reviewed[k],list) or len(reviewed[k])>12 or any(not isinstance(v,str) or len(v)>400 for v in reviewed[k]) for k in ('issues','omitted')):raise ValueError('Revisión de interpretación no válida.')
            if not reviewed['accept'] or reviewed['issues'] or reviewed['omitted']:
                feedback='; '.join(reviewed['issues']+reviewed['omitted']) or 'Revisor detectó un problema de formalización.';continue
            results=[solve(problem,m,solver) for m in models]
            if any(r[0]['status']=='unknown' for r in results):
                if any(r[0]['status']=='sat' for r in results):partial='\n'.join(render(m,*r) for m,r in zip(models,results))
                feedback='El solucionador no terminó: reduce dominios sin excluir casos posibles o agrega variables equivalentes.';continue
            output=[render(m,*r) for m,r in zip(models,results)]
            if not any(r[0]['status']=='sat' for r in results):
                feedback='Todas las lecturas resultaron incompatibles. Revisa si asumiste erróneamente una condición; no elimines premisas.'
                if attempt==0:continue
            if not any(r[0]['status']=='sat' for r in results):
                return '\n'.join(output)+'\nNo se encontró solución en las lecturas comprobadas. Esto no demuestra una contradicción en todas las posibles interpretaciones del texto.\n'+independently_check(problem,ask,solver,models,results)
            return '\n'.join(output)+'\nResultado condicionado a estas lecturas y dominios; el cálculo no demuestra que la interpretación del texto sea única.\n'+independently_check(problem,ask,solver,models,results)
        except (ValueError,TypeError,KeyError,IndexError,RuntimeError,OSError,subprocess.TimeoutExpired) as exc:feedback=str(exc)[:700]
    if partial:return partial+'\nNo hay conclusión global: quedó una lectura sin verificar.'
    return 'No he podido certificar una solución con todas las premisas. '+(feedback or 'La formalización quedó incompleta.')+' No presentaré una respuesta matemática como verificada.'
def selftest():
    p='Dos cantidades suman 10. Una vale 4. ¿Cuánto vale la otra?'
    m={'reading':'Cantidades','variables':[{'id':'x','min':0,'max':10,'label':'otra'},{'id':'y','min':0,'max':10,'label':'conocida'}],'constraints':[{'expr':['eq',['add','x','y'],10],'kind':'given','evidence':'Dos cantidades suman 10','why':'suma'},{'expr':['eq','y',4],'kind':'given','evidence':'Una vale 4','why':'cantidad conocida'}],'targets':['x'],'template':'La otra vale {x}.'}
    data={'models':[m],'unsupported':''};v=validate(p,data)[0]
    good={'status':'sat','witness':[6,4],'alternative':None,'unique_target':True,'complete':True,'nodes':10}
    assert solve(p,v,lambda _:good)[1]['x']==6
    try:solve(p,v,lambda _:dict(good,witness=[5,4]))
    except ValueError:pass
    else:raise AssertionError('aceptó contradicción')
    bad=json.loads(json.dumps(data));bad['models'][0]['constraints'][0]['evidence']='premisa no presente'
    try:validate(p,bad)
    except ValueError:pass
    else:raise AssertionError('aceptó cita inventada')
    bad=json.loads(json.dumps(data));bad['models'][0]['template']='Hay 17 y {x}'
    try:validate(p,bad)
    except ValueError:pass
    else:raise AssertionError('aceptó número no verificado')
    for mutate in ('free_target','singleton','constant'):
        bad=json.loads(json.dumps(data));bm=bad['models'][0]
        if mutate=='free_target':bm['targets']=['z'];bm['variables'].append({'id':'z','min':0,'max':10,'label':'sin relación'});bm['template']='{z}'
        elif mutate=='singleton':bm['variables'][0]['min']=6;bm['variables'][0]['max']=6
        else:bm['constraints'][0]['expr']=['eq',10,10]
        try:validate(p,bad)
        except ValueError:pass
        else:raise AssertionError('aceptó '+mutate)
    bad=json.loads(json.dumps(data));bad['models'][0]['constraints'].pop()
    try:validate(p,bad)
    except ValueError:pass
    else:raise AssertionError('aceptó condición cuantitativa omitida')
    # Generic set conservation, independent of the model's declared equations.
    transfer='Se reparten 4 fichas. Se entregan todas. Una queda en la caja. ¿Qué ocurrió?'
    model={'reading':'Distribución','variables':[{'id':'total','min':0,'max':6,'label':'fichas'},{'id':'given','min':0,'max':6,'label':'entregadas'},{'id':'inside','min':0,'max':6,'label':'dentro'},{'id':'overlap','min':0,'max':6,'label':'entregadas dentro'}],'constraints':[{'expr':['eq','total',4],'kind':'given','evidence':'Se reparten 4 fichas','why':'total'},{'expr':['eq','given','total'],'kind':'given','evidence':'Se entregan todas','why':'entrega total'},{'expr':['eq','inside',1],'kind':'given','evidence':'Una queda en la caja','why':'ubicación'}],'groups':[{'total':'total','subsets':['given','inside','overlap'],'partitions':[],'overlaps':[{'a':'given','b':'inside','intersection':'overlap'}],'evidence':'Se reparten 4 fichas'}],'targets':['overlap'],'template':'Entregadas dentro: {overlap}.'}
    validated=validate(transfer,{'models':[model],'unsupported':''})[0]
    check_witness(validated[0],validated[1],[4,4,1,1])
    for wrong in ([4,5,1,1],[4,4,1,0]):
        try:check_witness(validated[0],validated[1],wrong)
        except ValueError:pass
        else:raise AssertionError('aceptó violación de conservación')
    try:validate(transfer,{'models':[dict(model,groups=[])],'unsupported':''})
    except ValueError:pass
    else:raise AssertionError('aceptó transferencia sin grupo')
    calls=[]
    def ask(_):
        calls.append(1)
        return json.dumps(data if len(calls) in (1,3) else {'accept':True,'issues':[],'omitted':[]})
    output=reason(p,ask,lambda _:good);assert 'vale 6' in output and len(calls)==3 and 'coincidieron' in output,output
    assert intent('Tienes una canasta de 7 manzanas y estás con 7 amigos. A cada persona le regalas una pero queda una. ¿Qué ocurrió?')
    assert intent('Una familia se compone por dos padres y 6 hijos. Además, cada hijo tiene una hermana. ¿Cuántas personas hay?')
    assert not intent('Busca por internet cuántos habitantes tiene Zaragoza')
    assert not intent('Ejecuta este código en Rust')
    assert not intent('Crea 2 imágenes en Descargas')
    assert follow_up('9 personas. La mamá, el papá y los 6 varones')
    print('LOGICA_ADAPTADOR_QA_OK')
