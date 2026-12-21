# Impossible (for now)

Tasks a model couldn't do yet. When a new model ships, rerun every open entry; a routine can do it (patrol-routine.md, IMPOSSIBLE.md rerun) [G-042]. When one passes, move it to Done with the date and the model.

Each entry is a `###` heading with the date, the exact model ID and effort, and the task in one line [G-040], then:

- **Prompt:** the exact prompt, or a path to it
- **Context:** what the session had (files, tools, data)
- **Failed check:** the command and its output
- **Session state ruled out:** `/model` (and any fallback notice in the transcript), `/effort`, `/context` [G-321]
- **Reruns:** date, model ID, effort, what changed in the input or the check, result [G-040]

On each rerun, try a better input and a better check, and delete instructions that only patched an old model's weaknesses [G-040].

## Open

## Done
