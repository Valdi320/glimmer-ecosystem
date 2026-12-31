"""Select few schemas per inference; activating a new skill replaces the previous one."""
import re
from . import router
GROUPS={
'archivos':{'read_file','write_file','search_replace','list_dir','find_files','make_directory','copy_file','move_file','find_latest_image'},
'documentos':{'read_document','write_document','write_sheet','write_png','read_file','find_latest_image','view_image'},
'codigo':{'run_code','query_sql','run_python','benchmark_code','read_file','write_file','search_replace','rust_docs','tool_docs'},
'verificacion':{'quality_verify','tool_docs','read_file','run_code','benchmark_code'},
'proyecto':{'git_status','git_commit','job_start','job_status','project_test','structural_search','lsp_lookup','project_search','read_file','write_file','search_replace','rust_docs','tool_docs'},
'pc':{'run_shell','gpu_status','system_status','job_status','notify','remember','list_dir','find_files'},
'web':{'web_search','read_web_clean','tool_docs'},
'conocimiento':{'tool_docs','rust_docs','history_search','history_read'},
}
def group_tools(skill):
    # The registered-project-only schema is filtered by pc_tools.schemas.
    tools=GROUPS[skill] | {'specialist_catalog'}
    if skill in {'documentos','proyecto','codigo'}:tools.update(('specialist_label_image','specialist_bob'))
    if skill in {'codigo','proyecto'}:tools.add('run_project_python')
    return tools
def choose(text,project,plain,library):
 q=plain(text)
 if re.search(r'\b(?:pasa|mueve|traslada|lleva|copia)(?:me|lo|la|los|las)?\b',q) and re.search(r'\b(?:archivo|imagen|fichero|documento|descargas|escritorio|documentos)\b',q):return 'archivos'
 known=library.should_lookup(q)
 if known and re.search(r'\b(?:que es|hablame de|explica|como funciona|disponibilidad|tengo compilador|que hace|como contribuir)\b',q) and not re.search(r'\b(?:ejecuta|compila|verifica|comprueba|prueba|implementa)\b',q):return 'conocimiento'
 if re.search(r'\b(?:kani|verus|kverus|proptest|criterion|lean4|lean 4|idris2|idris 2|roc|flix|koka|coka|bend 2|bend2|bend|lobster)\b',q) and re.search(r'\b(?:prueba|comprueba|verifica|compila|ejecuta|demuestra|test|proof|check|programa|escribe|crea)\w*',q):return 'verificacion'
 if re.search(r'\b(?:pdf|docx|xlsx|excel|png|imagen(?:es)?|documento|hoja de calculo)\b',q):return 'documentos'
 if router.web_action(q):return 'web'
 if project and re.search(r'\b(?:proyecto|repositorio|referencias|definicion|git|diagnosticos|ast-grep|ripgrep|cargo)\b',q):return 'proyecto'
 if known and not re.search(r'\b(?:compila|ejecuta|programa|implementa|crea|prueba|comprueba|verifica)',q):return 'conocimiento'
 if re.search(r'\b(?:compila|ejecuta|programa|implementa|benchmark|hyperfine|sql|python|rust|csharp|typescript|javascript|golang)\w*|c\+\+|c#',q):return 'codigo'
 if re.search(r'\b(?:ram|vram|gpu|cpu|recursos|procesos|disco|notifica|recuerda|trabajo local)\b',q):return 'pc'
 if known:return 'conocimiento'
 return 'archivos'
