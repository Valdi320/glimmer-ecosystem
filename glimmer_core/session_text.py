"""Pure per-question text transformations; no session store."""
import unicodedata
from contextvars import ContextVar
from functools import wraps
_question=ContextVar("pregunta",default=None)

def active_question(text=None):
    _question.set((text,{}) if text else None)


def once_per_question(analyze):
    @wraps(analyze)
    def cached(*args,**kwargs):
        state=_question.get()
        if state is None or kwargs or len(args)!=1 or args[0] is not state[0]:
            return analyze(*args,**kwargs)
        results=state[1]
        if analyze not in results:results[analyze]=analyze(*args)
        return results[analyze]
    return cached


@once_per_question
def plain(text):
    folded=text.casefold()
    if folded.isascii():return folded
    text=unicodedata.normalize('NFKD',folded)
    # En texto corriente se repiten pocas marcas. Evita recorrerlo en Python
    # por cada carácter y conserva un coste lineal con alfabetos muy variados.
    marks=[c for c in set(text) if unicodedata.combining(c)]
    if len(marks)>8:return ''.join(c for c in text if not unicodedata.combining(c))
    for c in marks:text=text.replace(c,'')
    return text

