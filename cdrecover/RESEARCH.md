# Research (2026-12-24)
**Confirmed on Chief Delphi (live run):** anonymous JSON works; edit history is public (27 revisions on 20 posts, none refused); the thread has 653 visible posts, highest number 666, and 13 holes: 10, 165, 218, 365, 378, 640-647. Post 648 is a moderator notice that leaks and related conversation get removed, which probably explains 640-647. A full first read took 2 min 20 s at 2 s per request with no rate limiting. 42 same-thread quotes exist; none quote a missing post.

**Not confirmed:** everything about Wayback and archive.today. They can't be reached from the cloud environment, so those lines are general knowledge.

- **Discourse** `/t/{id}.json` lists post IDs in `post_stream.stream`. For anonymous readers deleted posts are left out of that list, so the list alone does not reveal them. Holes in `post_number` do. Moved posts and staff notes leave holes too.
- **Edit history** `/posts/{id}/revisions/latest.json`, then follow `previous_revision`. Public only if the forum allows it. Edits within a few minutes of posting are normally not recorded.
- **Wayback CDX** `matchType=prefix` lists `/t/<slug>/<id>`, page and post variants. `id_` after the timestamp returns the original bytes.
- **archive.today** `/timemap/<url>` lists snapshots; it often shows automated clients a challenge.
- **Google and Bing cache** were shut down in 2024; not queried.
- **Rate limits:** the exact caps are unknown. The tool waits 2 s (Discourse), 5 s (Wayback), 10 s (archive.today), obeys Retry-After, and drops a host that keeps refusing.

**Second hunt for the 13 missing posts (2026-12-24), nothing found:** 8 related Chief Delphi threads (562 posts) hold no quote of a missing post; no thread started 18-20 December looks like a new home for posts moved out of 640-647; the thread data lists no hidden gaps; Common Crawl refuses anonymous bucket access. Posting windows: 10 on 2 May, 165 on 9 May, 218 on 8-9 June, 365 on 28 August, 378 on 8 September, 640-647 on 19 December between 14:06 and 19:26 UTC.
