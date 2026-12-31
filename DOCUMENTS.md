# Documents / documentos

The native basic editable document generators are now portable. DOCX and XLSX use the Python standard library. Optional PDF creation runs in a separate offline process and requires trusted system Cairo and Pango bindings and installed fonts; PDF text extraction requires trusted Poppler and the existing Linux isolated CPU prerequisites. Only a new path is created, never an existing file replaced.

```sh
printf '%s' '{"title":"Example","paragraphs":["A paragraph of text."]}' | ./glimmer documents create --path /absolute/existing/lab/example.docx --confirm-create
printf '%s' '{"rows":[["Item","Value"],["Example",12.5]]}' | ./glimmer documents create --path /absolute/existing/lab/example.xlsx --confirm-create
printf '%s' '{"title":"Example","paragraphs":["A paragraph of text."]}' | ./glimmer documents create --path /absolute/existing/lab/example.pdf --confirm-create
./glimmer documents read --path /absolute/existing/lab/example.pdf --confirm-read
```

All spreadsheet strings, even those beginning with `=`, are literal cells, never executable formulas. Numeric integers are limited to 15 digits to avoid silent spreadsheet precision loss; use a string for longer identifiers. The reader does not evaluate formulas or fetch linked content. Office XML is restricted to bounded UTF-8 data, with duplicate ZIP entries and DTD/entity declarations refused. Encrypted/oversized input is refused. PDF extraction runs in the offline CPU sandbox and reports partial output when more than ten pages or the output cap is present. No OCR is provided. Office spreadsheet reading is capped at five sheets, 100 rows/sheet and 50 columns/row.

En español: crea documentos editables, hojas sencillas y PDF desde texto. Puede leer texto de esos archivos, sin ejecutar fórmulas, macros ni enlaces. La lectura puede ser parcial; se indica. No es una suite de maquetación avanzada, no incluye OCR ni garantiza el aspecto visual.


## Select PDF pages (RC78)

For long PDF files, explicitly request the needed one-based inclusive range:

```sh
glimmer documents read --path /ABSOLUTE/approved-document.pdf --confirm-read --page-start 24 --page-end 25
```

Both numbers are required and no more than ten pages can be selected. Bounds
beyond the verified PDF page count, ranges supplied for office files, and
creation requests with page options are refused. The existing offline
Poppler sandbox and input/output limits remain unchanged. The result includes
`pdf_pages`, `pdf_range`, `selected_range_complete`, and `partial`:
`partial` means the full document was not read or the output was capped;
`selected_range_complete` says whether the requested extraction avoided the
output cap. It does not certify that all printed text was extractable (e.g.
scanned pages still require OCR, which is not included). Without page options
the reader still returns the first ten pages at most.

En español: se pueden leer páginas posteriores de un PDF largo sin
procesarlo entero. La salida aclara si el tramo seleccionado está completo,
aunque el documento completo esté leído solo parcialmente.
