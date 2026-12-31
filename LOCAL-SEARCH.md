# Buscador local opcional: SearXNG
Utiliza un servicio SearXNG separado, configurado y controlado por el operador. Glimmer no lo instala, no intenta localizar servicios ni incorpora sus motores. La API JSON debe estar habilitada en ese servicio; consulta la [documentación oficial de búsqueda](https://docs.searxng.org/dev/search_api.html).

```sh
printf '%s\n' 'Rust official documentation' | glimmer local-search --endpoint http://127.0.0.1:8080 --confirm-public-query
```

La confirmación es importante: el servicio SearXNG puede remitir la consulta a los motores externos que el operador haya configurado. No envíes datos personales o consultas con secretos. Solo acepta HTTP numérico en loopback (127.0.0.1 o ::1), puerto explícito entre 1024 y 65535, sin usuario, contraseña, ruta adicional ni redirecciones. En la llamada no se usan proxies, cookies ni credenciales.

Envía una sola consulta de hasta 300 caracteres a /search con salida JSON y filtro de búsqueda moderado (el significado depende del motor). El límite exterior es de 12 segundos y la respuesta no puede superar 256 KiB. Devuelve hasta 12 candidatos con URL HTTPS compatible con el lector público, título y fragmento no confiables, identificación del motor si aparece y una huella de la respuesta. Las páginas no se abren automáticamente. No se verifica aquí el destino DNS ni el contenido de cada enlace: hay que seleccionarlo y autorizar explícitamente la lectura posterior.

No se afirma que la búsqueda sea exhaustiva ni que el contenido sea cierto. Una respuesta 403, redirección, formato incorrecto o error de conexión no se presenta como búsqueda completada. Los resultados vacíos se distinguen de los fallos de servicio. No se han certificado los resultados de una instalación externa de SearXNG en este bloque; se han comprobado el protocolo y las negativas mediante un servidor HTTP local ficticio real y pruebas de normalización.

English summary: optional operator-configured loopback SearXNG JSON adapter, explicit public-query acknowledgement because configured engines may receive it, one bounded request, no redirects/authentication or auto-fetch. Synthetic real local HTTP contract tests, not external provider certification.

## Explicit language, page and date hints (RC37)

Use one explicitly approved public query per invocation, for example:

```sh
printf '%s' 'DFlash ベンチマーク' | glimmer local-search --endpoint http://127.0.0.1:8080 --confirm-public-query --language ja --page 2 --time-range month
```

The optional language code is a lower-case two- or three-letter code, optionally with an upper-case region (for example `es`, `en`, `ja`, `zh-CN`, `pt-BR`), or `all`. One page in the range 1–5 may be requested; time range is day, month or year. The exact requested parameters are sent to the configured SearXNG; its engines or instance may not honor them. The response records requested filters, reported engine failure count if present, total returned candidate records, examined and unexamined count. At most twelve eligible candidates are retained, and no search completeness or date accuracy is certified. No automatic translation, query expansion, crawling, source retrieval or secret disclosure occurs.

SearXNG must have JSON output enabled in `search.formats`; otherwise the API may refuse the query even if the web interface works. Configure only an instance you control, bound to loopback. The configured upstream search engines may receive the exact public query. See the [official Search API](https://docs.searxng.org/dev/search_api.html) and [search settings](https://docs.searxng.org/admin/settings/settings_search.html).

Independent provider test: a disposable loopback SearXNG source installation at upstream commit `66aa12c6f5fa1a76d4be1918c6c1cd296f18a749` was run on a separate cloud host with JSON enabled. English and Japanese public queries on DFlash returned 10 eligible candidates each, 19 distinct public URLs overall, with no reported engine failures; returned candidates were attributed to DuckDuckGo. This demonstrates that the client can communicate with real SearXNG and request distinct search languages. It does not establish that all engines or languages were covered, that each result satisfied the date hint, or that any source claim was true. The provider was stopped after testing; there is no automatic service installation.
