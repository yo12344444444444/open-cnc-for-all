# Decisions
- Own `cdrecover/` folder: the repo is an unrelated CNC project.
- No pandas: nothing needs it.
- No claim without a readable live thread. If the live read is partial, posts that might only be unread are left out.
- Filtered archive URLs never prove a post was absent.
- Identical archive captures are downloaded once, but every timestamp is used to tighten dates.
- Each complete run saves the live thread, so later deletions are recovered with high confidence.
- Refused edit history is respected, not worked around.
- auto-resume: starts fresh sessions instead of `-c` (fewer tokens); reads limits only from Claude Code's own message, since this project's output mentions rate limits; understands "3pm" and dates; stops after 3 runs without progress; blocks sleep only while running instead of changing `powercfg`.
- Test fixtures are synthetic until real pages can be saved.
