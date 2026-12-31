"""Portable pure adaptation of the original intelligent planning classifier."""
import re
import unicodedata
from . import planner,router
from .planner import plan_intent_text,plan_design_only,plan_change_risk

class Plain:
    @staticmethod
    def plain(text):
        return "".join(c for c in unicodedata.normalize("NFKD",text.casefold()) if not unicodedata.combining(c))

def plan_intelligent_action(q,pc,router):
    """High-confidence work triage. It selects a workflow, never permissions.
    Direct is the default: normal routing still chooses tools and effort.
    """
    if not isinstance(q,str) or not q.strip() or q.lstrip().startswith('/') or router.project_pause(q):return None
    if router.repair_request(pc.plain(q)) is False:return None
    t=plan_intent_text(q,pc)
    # Questions, explanations and explicit non-execution must remain direct.
    if not t or re.match(r'^(?:no\b|sin\b|como\b|que\b|por que\b|cuando\b|donde\b|cuanto\b|cual\b|dime\b|explica\w*\b|hablame\b|ensename\b|muestrame\b|resume\w*\b|saber\b|ver\b)',t):return None
    if re.match(r'^(?:solo|unicamente)\s+(?:lee|leer|consulta|consultar|revisa|revisar|explica|explicar|busca|buscar|analiza|analizar|dime)\b',t):return None
    mutate=router.PROJECT_CHANGE
    readverb=router.PROJECT_REVIEW
    # A read-only audit is direct unless a concrete subsequent mutation is requested.
    work=re.match(r'^'+mutate+r'\b',t)
    if not work:
        if not re.match(r'^'+readverb+r'\b',t):return None
        m=re.search(r'(?:[.;]|\by\s+(?:(?:luego|despues|a continuacion)\s+)?)\s*('+mutate+r'\b.+)$',t)
        if not m:
            # A validation which explicitly crosses a persistent mutation boundary
            # needs a plan of controlled tests, not a live action.
            if re.search(r'\b(?:al|tras|despues de)\s+(?:aceptar|confirmar|comprar|cobrar|pagar|guardar)\b',t) and re.search(r'\b(?:economia|dinero|saldo|puntos|inventario|guardados?|partidas?)\b',t):return ('comprobación que cruza un cambio de estado persistente',False)
            return None
        t=m[1];work=re.match(r'^'+mutate+r'\b',t)
    if not work:return None

    # Report/media artifacts do not change the system they describe. A separately
    # requested mutation after the report is classified on its own target.
    deliverable=bool(re.match(r'^(?:haz|hacer|hagamos|cre\w*|prepar\w*|disen\w*)\s+(?:(?:un|una|el|la)\s+)?(?:resumen|informe|lista|tabla|comparativa|ranking|explicacion|analisis|diagnostico|ejemplo|captura|video|imagen|foto|icono|efecto de sonido)\b',t))
    if deliverable:
        m=re.search(r'(?:[.;]|\by\s+(?:(?:luego|despues|a continuacion)\s+)?)\s*('+mutate+r'\b.+)$',t)
        if not m:return None
        t=m[1]
    design_only=plan_design_only(t)
    if re.search(r'\b(?:brainstorming|refutacion|refutado|refutada|plan (?:de|para|refutado)|planificacion)\b',t):
        return ('brainstorming o planificación solicitada',design_only)
    # Local presentation-only changes are not system redesign.
    cosmetic=bool(re.match(rf'^(?:cambi\w*|{router.REPAIR_VERB}|elimin\w*|quit\w*|anad\w*|modific\w*|mejor\w*)\s+(?:solo\s+)?(?:(?:todas?|todos?|cada)\s+)?(?:(?:el|la|los|las|un|una)\s+)?(?:textos?|etiquetas?|titulos?|nombres?|colores?|iconos?|bordes?|tamanos?|margenes?|ortografia|erratas?|comas?|tipografia)\b',t))
    broad=bool(re.search(r'\b(?:integral|transversal|arquitectura|de principio a fin|de punta a punta|ciclo completo|desde cero|sistema completo|todos los modulos|toda la aplicacion|todo el sistema|reescritura|migracion|reescribir|migrar|migra|sustituir)\b',t))
    hard,game_state=plan_change_risk(t)
    # Avoid routing an isolated cosmetic label mentioning a risky system.
    if cosmetic and not hard and (not broad or re.search(r'\b(?:solo|unicamente|sin cambiar (?:comportamiento|logica|reglas))\b',t)):return None
    if re.match(r'^(?:borr\w*|elimin\w*)\b',t) and re.search(r'\b(?:todo|todos|todas|complet\w*|masiv\w*|recursiv\w*)\b',t):return ('eliminación de alcance amplio',design_only)
    if hard or game_state:return ('riesgo de datos, permisos o coherencia',design_only)
    new_system=bool(re.search(r'\b(?:sistema|motor|software|herramienta|aplicacion|app|videojuego|minijuego|juego|biblioteca|framework|compilador|servicio|api|protocolo|arquitectura|plataforma|supervisor|modo plan|mundo abierto|automatizacion|plugin)\b',t))
    construction=bool(re.match(r'^(?:constru\w*|cre\w*|desarroll\w*|disen\w*|implement\w*|program\w*|anad\w*|integr\w*|reescrib\w*|migr\w*|sustitu\w*|haz|hacer|hagamos|prepar\w*)\b',t))
    local_artifact=bool(re.match(r'^(?:cre\w*|haz|hacer|prepar\w*|program\w*|implement\w*|anad\w*)\s+(?:solo\s+)?(?:(?:un|una|el|la)\s+)?(?:archivo|fichero|carpeta|funcion|metodo|clase|icono|imagen|foto|captura|video|efecto de sonido|texto|boton|caso de prueba|test|prueba)\b',t))
    if local_artifact and not broad:
        if re.search(r'\b(?:casos limite|validaci\w*|varios formatos|varias entradas|errores y recuperacion|dependencias directas|distintos formatos|pruebas positivas y negativas)\b',t):return ('cambio local con casos límite',design_only)
        return None
    if construction and new_system:return ('nuevo sistema o arquitectura',design_only)
    if broad and (new_system or re.search(r'\b(?:codigo|proyecto|interfaz|modulos?|componentes?|glimmer)\b',t)):return ('cambio transversal o migración',design_only)
    if re.search(r'\binterfaz\b',t) and (re.search(r'\b(?:reglas|flujos?|navegacion|menus?|estados?|paneles?|usuarios?)\b',t) and re.search(r'\b(?:nuevo|nueva|completa|complejo|compleja|varios|varias|todos|todas|redisena|rediseno)\b',t)):return ('interfaz con varios flujos y reglas',design_only)
    if re.search(r'\b(?:entre|varios|varias|multiples)\s+(?:modulos?|componentes?|funciones?|pantallas?|flujos?)\b',t) and re.search(r'\b(?:local|acotad\w*|concret\w*|existente\w*)\b',t):return ('cambio acotado entre componentes',design_only)
    return None

def classify(prompt,mode="smart"):
    """Suggest design effort only; never grant permissions or execute a plan."""
    normalized=Plain.plain(prompt).strip()
    if not normalized:raise ValueError("Empty request.")
    if router.contains_secret(prompt):
        return {"kind":"blocked","reason":"Potentially sensitive request."}
    if not router.web_forbidden(prompt) and (router.web_action(prompt.casefold()) or re.search(r"\b(?:ultima version|latest version|latest release|novedades de hoy|noticias de hoy|current price|precio actual)\b",normalized)):
        return {"kind":"external_evidence_required","reason":"This offline edition cannot research the web; provide relevant verified sources."}
    if re.fullmatch(r"(?:mejora|arregla|revisa|implementa) (?:el |la )?(?:sistema|proyecto|aplicacion|codigo)|(?:hazlo|continua|sigue|do it|improve the system|fix the project)",normalized.rstrip(".?!")):
        return {"kind":"clarification_required","reason":"Which concrete target and outcome should be addressed?"}
    if mode=="off":return {"kind":"direct","depth":"directo","rounds":0,"effort":router.effort_for(prompt)}
    if mode in ("individual","constant"):
        return {"kind":"plan","depth":"profundo","rounds":12,"effort":"xhigh","reason":"Explicit full-depth planning mode."}
    selected=plan_intelligent_action(prompt,Plain(),router)
    if selected:
        reason,_=selected
        depth=planner.plan_intelligent_depth(prompt,Plain(),reason)
    else:
        # Limited English counterpart and explicit local validation request;
        # normal questions and text-only cosmetic edits remain direct.
        if re.match(r"^(?:design|build|create|implement|develop|refactor|migrate|rewrite|plan)\b",normalized):
            if re.search(r"\b(?:architecture|from scratch|database|security|authentication|migration|concurrency|entire system|full system|open world|persistence)\b",normalized):depth="profundo"
            elif re.search(r"\b(?:small utility|prototype|component|workflow|validation|edge cases)\b",normalized):depth="focalizado"
            elif re.search(r"\b(?:plan|architecture|application|system|engine)\b",normalized):depth="profundo"
            else:depth="directo"
            reason="Portable English action classification."
        elif re.match(r"^(?:anade|agrega|implementa|incorpora) (?:una |la )?validacion\b",normalized):
            depth="breve";reason="Local validation with boundary cases."
        else:depth="directo";reason="No material construction intent detected."
    if depth=="directo":return {"kind":"direct","depth":depth,"rounds":0,"reason":reason,"effort":router.effort_for(prompt)}
    return {"kind":"plan","depth":depth,"rounds":{"breve":3,"focalizado":6,"profundo":12}[depth],
            "effort":"medium" if depth=="breve" else planner.plan_effort(True,depth),"reason":reason}
