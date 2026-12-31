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
