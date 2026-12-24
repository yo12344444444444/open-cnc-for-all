# Research (2026-12-24)
**Nothing below has been confirmed against the live sites yet.** They were blocked from the build environment. This is general knowledge of the software; confirm each line on the first live run.

- **Discourse** `/t/{id}.json` lists post IDs in `post_stream.stream`. For anonymous readers deleted posts are left out of that list, so the list alone does not reveal them. Holes in `post_number` do. Moved posts and staff notes leave holes too.
- **Edit history** `/posts/{id}/revisions/latest.json`, then follow `previous_revision`. Public only if the forum allows it. Edits within a few minutes of posting are normally not recorded.
- **Wayback CDX** `matchType=prefix` lists `/t/<slug>/<id>`, page and post variants. `id_` after the timestamp returns the original bytes.
- **archive.today** `/timemap/<url>` lists snapshots; it often shows automated clients a challenge.
- **Google and Bing cache** were shut down in 2024; not queried.
- **Rate limits:** the real caps are unknown. The tool waits 2 s (Discourse), 5 s (Wayback), 10 s (archive.today), obeys Retry-After, and drops a host that keeps refusing.
