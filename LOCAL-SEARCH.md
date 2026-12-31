# Buscador local opcional: SearXNG
Utiliza un servicio SearXNG separado, configurado y controlado por el operador. Glimmer no lo instala, no intenta localizar servicios ni incorpora sus motores. La API JSON debe estar habilitada en ese servicio; consulta la [documentación oficial de búsqueda](https://docs.searxng.org/dev/search_api.html).

```sh
printf '%s\n' 'Rust official documentation' | glimmer local-search --endpoint http://127.0.0.1:8080 --confirm-public-query
```

La confirmación es importante: el servicio SearXNG puede remitir la consulta a los motores externos que el operador haya configurado. No envíes datos personales o consultas con secretos. Solo acepta HTTP numérico en loopback (127.0.0.1 o ::1), puerto explícito entre 1024 y 65535, sin usuario, contraseña, ruta adicional ni redirecciones. En la llamada no se usan proxies, cookies ni credenciales.

Envía una sola consulta de hasta 300 caracteres a /search con salida JSON y filtro de búsqueda moderado (el significado depende del motor). El límite exterior es de 12 segundos y la respuesta no puede superar 256 KiB. Devuelve hasta 12 candidatos con URL HTTPS compatible con el lector público, título y fragmento no confiables, identificación del motor si aparece y una huella de la respuesta. Las páginas no se abren automáticamente. No se verifica aquí el destino DNS ni el contenido de cada enlace: hay que seleccionarlo y autorizar explícitamente la lectura posterior.

No se afirma que la búsqueda sea exhaustiva ni que el contenido sea cierto. Una respuesta 403, redirección, formato incorrecto o error de conexión no se presenta como búsqueda completada. Los resultados vacíos se distinguen de los fallos de servicio. No se han certificado los resultados de una instalación externa de SearXNG en este bloque; se han comprobado el protocolo y las negativas mediante un servidor HTTP local ficticio real y pruebas de normalización.

English summary: optional operator-configured loopback SearXNG JSON adapter, explicit public-query acknowledgement because configured engines may receive it, one bounded request, no redirects/authentication or auto-fetch. Synthetic real local HTTP contract tests, not external provider certification.
