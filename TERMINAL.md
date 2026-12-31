# Interactive terminal

The existing local assistant now has a human-readable terminal presentation when
both standard input and output are terminals. No extra GUI dependencies or GPU
resources are required by the presentation itself.

```sh
./glimmer assistant --interactive --endpoint http://127.0.0.1:8080 --model YOUR_LOCAL_MODEL
```

Substitute the explicitly configured local server and model. Use `--store` and
`--session` as described in CHAT.md if you want durable conversation storage.

- `/ayuda`: available planning modes and commands; `/estado`: current plan mode.
- `/plan`: one deep design for the next prompt; `/plan salir`: cancel.
- `/planinteligente on/off`: adaptive planning; `/modoplan on/off`: constant deep planning.
- `/salir`: exit. End of input also ends the session.
- The display reports measured elapsed time per completed local API call and
  overall turn. Completion tokens are shown only when the server declares a
  valid count. These are not estimates of hidden reasoning or throughput.
- Plans are designs, not executed changes. No new tool rights are granted.
- `NO_COLOR=1` or `TERM=dumb` disables color.
- `assistant --interactive --json` preserves machine output; piped input or
  redirected output already uses the prior non-TTY interface. Single-turn
  commands remain JSON.
- Control sequences and bidirectional overrides are stripped from displayed
  text, and the existing model response validation is retained.

The interface does not stream internal thought or pretend that plans have been
executed. It is intentionally simpler than the private native UI.

## En español

En una terminal normal, el asistente muestra colores, el modo de planificación,
las consultas al modelo y tiempos medidos. Los planes se marcan como diseños
que no se han ejecutado. Para scripts sigue disponible `--json`; el color se
desactiva con `NO_COLOR=1`. No incluye un modelo ni un motor de inferencia.
