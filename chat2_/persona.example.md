# Persona (example only)

Copy this file to `persona.md` (or `persona.txt`) and put your real
system prompt there. The whole file is sent to the model as the system prompt.

The app loads `persona.md` first, then `persona.txt` if `.md` is missing.
It is re-read on every message, so edits apply without restarting.
