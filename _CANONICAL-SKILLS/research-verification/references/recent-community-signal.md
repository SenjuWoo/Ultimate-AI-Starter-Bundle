# Recent community signal

Use when the question is "what are people saying about X lately": reception of a
release, a tool's reputation, whether a problem is widespread, which
alternatives are trending. Community posts are discovery, not evidence: the
sweep finds claims and where to look; the primary-source rules in `SKILL.md`
decide what is true.

## 1. Fix the window and the terms

- Window: default the last 30 days; 7 for a release that just shipped; 90 for
  a slow-moving topic. State it in the answer.
- Terms: the exact product name plus one or two common variants. Exclude
  homonyms by reading titles, not by trusting totals.
- Timestamps: Unix seconds for Hacker News, `YYYY-MM-DD` for GitHub.
  PowerShell: `[DateTimeOffset]::UtcNow.AddDays(-30).ToUnixTimeSeconds()` and
  `(Get-Date).ToUniversalTime().AddDays(-30).ToString('yyyy-MM-dd')`.
  Bash: `$(( $(date +%s) - 30*86400 ))` and `date -u -d '30 days ago' +%Y-%m-%d`.

## 2. Sweep (no API key)

Request shapes below returned usable data from a keyless client on 2026-12-15.

**Hacker News (Algolia search API)**

```
https://hn.algolia.com/api/v1/search?query=<terms>&tags=story&numericFilters=created_at_i>SINCE&hitsPerPage=50
https://hn.algolia.com/api/v1/search?query=<terms>&tags=comment&numericFilters=created_at_i>SINCE&hitsPerPage=50
https://hn.algolia.com/api/v1/search_by_date?query=<terms>&tags=story&numericFilters=created_at_i>SINCE,points>5
https://hn.algolia.com/api/v1/items/<objectID>
```

- `search` orders by relevance, not by score, even with a `points>` filter;
  fetch a page and sort it yourself. `search_by_date` orders newest first.
- Story hits carry `title`, `url`, `points`, `num_comments`, `created_at` and
  `objectID`; comment hits carry `comment_text` (HTML-escaped) and `story_id`.
  `items/<objectID>` returns the thread with its comment tree.
- Thread permalink: `https://news.ycombinator.com/item?id=<objectID>`.
- Search comments as well as stories: an older story can carry new discussion.

**GitHub search (REST)**

```
gh api -X GET search/issues -f q="<terms> in:title created:>DATE" -f sort=reactions -f order=desc -f per_page=20
gh api -X GET search/repositories -f q="<terms> pushed:>DATE stars:>50" -f sort=stars -f order=desc -f per_page=20
https://api.github.com/search/repositories?q=<terms>+pushed:%3EDATE+stars:%3E50&sort=stars&order=desc&per_page=20
```

- `gh api` uses the existing `gh` login (search limit read from
  `gh api rate_limit`: 30 requests per minute). The plain HTTPS form needs no
  login and reported `X-RateLimit-Limit: 10` per minute; send
  `Accept: application/vnd.github+json`.
- Without `in:title`, issue search matches body text loosely and totals balloon;
  read the returned titles before counting anything.
- Issue items carry `reactions.total_count`, `comments`, `created_at`,
  `html_url`; repositories carry `stargazers_count` and `pushed_at`. Stars are
  lifetime totals, so they show what is established, not what is new.

**Not usable keyless from this machine:** Reddit's public JSON
(`/search.json`, subreddit `top.json`, `api.reddit.com`) returned HTTP 403 to a
plain client on 2026-12-15. Do not report Reddit sentiment from a keyless sweep;
say it was not covered.

## 3. Rank

- Hacker News: points plus comments; GitHub issues: reactions plus comments;
  repositories: recent push plus stars.
- Keep the top 5 to 10 per source, then read them (titles, top comments, issue
  bodies). Counts rank attention, not agreement: a heated thread can be
  mostly disagreement.
- Group what you read into recurring claims (praise, complaints, workarounds,
  alternatives named) and note how many independent threads carry each.

## 4. Verify

Apply the main workflow to every load-bearing claim before repeating it:
release notes, changelog, the issue thread with maintainer replies, the code,
or running it. Report each claim as verified, contradicted, or unverified
community opinion, with the link and date.

## Limits to state in the answer

- Coverage is Hacker News and GitHub only; Reddit, Discord, Slack, X,
  Mastodon, forums, video and paywalled sources are not seen. Both covered
  audiences skew toward developers.
- Engagement is not representativeness, and deleted or edited posts are
  invisible.
- Rate limits: GitHub search 10 per minute anonymous, 30 authenticated
  (observed); the Hacker News API's limit was not checked, so keep requests
  few. A 403 or 429 is a gap to report, not a result of zero.
- Window filters use creation time; long-running issues with fresh comments
  need the comment search or the item thread.

## Done when

The answer names the window, the sources swept and those not covered, lists the
recurring claims with thread counts and links, and marks each load-bearing claim
verified, contradicted or opinion.
