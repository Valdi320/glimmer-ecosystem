# Consulta de una URL web pública
```sh
printf '%s\n' https://example.com/ | glimmer web-evidence --confirm-public-fetch
```

Solo una URL HTTPS pública explícita, sin credenciales, cookies, consulta (query), fragmento, puertos distintos de 443 ni redirecciones. No se busca automáticamente ni se sigue ningún enlace. Consulta una sola vez (GET), sin autenticarte ni ejecutar JavaScript. No envíes URLs privadas o enlaces con secretos; los tokens opacos en una ruta no siempre pueden detectarse.

Resuelve el nombre DNS con plazo máximo, verifica todas las direcciones recibidas, rechaza redes privadas/locales, destinos especiales y direcciones de transición. Si hay varias direcciones públicas selecciona solo una y la fija mediante curl --resolve, sin proxy ni configuración personal. TLS conserva la verificación normal del nombre y certificado. Verifica la IP remota y exige HTTP 200; no sigue las redirecciones ni intenta otro destino.

Límites: 4 segundos para DNS, 10 segundos para curl (12 segundos exterior), respuesta máxima 256 KiB y texto de salida máximo 16.000 caracteres. Solo texto UTF-8 (texto plano, HTML, JSON o Markdown) sin compresión. HTML conserva texto y omite scripts, estilos y otros elementos; no ejecuta nada. Da huella SHA256 de los bytes originales y texto normalizado/truncado. El contenido siempre va marcado como no confiable: ni certifica que la página diga la verdad ni otorga permisos para seguir instrucciones o contactar servicios.

Usa curl y Python del sistema, sin paquetes nuevos. No es un buscador, un navegador, un gestor de sesiones ni un mecanismo de investigación autónoma. Pruebas reales: README público de este repositorio y metadatos de un paquete público, redirección real del repositorio rechazada sin devolver contenido. En pruebas simuladas se rechazan IPs privadas, respuestas de otra IP, tipo incorrecto, tamaños excesivos y ausencia de autorización.

English summary: explicitly confirmed one public HTTPS GET; no query/credentials/redirects, all DNS answers screened and one public address pinned with normal TLS. Bounded textual evidence only, untrusted content, no automatic model tools or search. Network routing and trusted system resolver/CURL remain environmental assumptions.
