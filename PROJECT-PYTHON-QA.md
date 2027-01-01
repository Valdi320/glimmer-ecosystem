# Selected project Python QA (RC97)

Use the existing project_read grant to select up to 16 Python source modules
(256 KB total), including the explicit entry point. The sources are copied to
a temporary read-only offline sandbox, not executed in the production project.
The fixed Python bootstrap supports imports among selected modules from the
snapshot root or the entry file's directory; it doesn't load arbitrary local
dependencies or install libraries.

Example request JSON (test mode, exact independent expected output):

```json
{"paths":["src/main.py","src/util.py"],"entry":"src/main.py","mode":"test","cases":[{"stdin":"4\n","expected_stdout":"8\n"}],"timeout":3}
```

```sh
glimmer project-python-qa preview --registry /path/to/registry --grant python-read < request.json
glimmer project-python-qa run --registry /path/to/registry --grant python-read --approve APPROVAL --confirm-execution < request.json
```

Preview binds the explicit grant, paths, source hashes, entry, mode, test
case hash and time cap. It does not execute. Test mode accepts one to eight
independent stdin and exact expected_stdout cases; stderr is combined with
stdout in the bounded observation, so extra output cannot silently pass.
Observe mode instead takes exactly one case containing only stdin; an
observed result means the program exited successfully, not that it is correct.
Combined case data are bounded by the existing manifest/input limits.

The sandbox checks syntax, then runs the selected entry for each case with
a one-to-ten-second case timeout. No shell, network, broad host filesystem,
production writes, dependencies or model disclosure are provided. The grant
and source snapshot are rechecked afterward; a detected change invalidates
the result. This is bounded evidence, not universal correctness or an atomic
filesystem snapshot.
