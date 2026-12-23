# The Independent Lens

*Think freely. Live authentically. Walk faithfully.*

An independent, static Progressive Web App with no advertising, accounts, analytics, paid APIs, hosting subscription, or purchased domain. The dropdown editions are Main (Political & Religious), Prospecting & Local Life, Faith & Recovery, Starting Over, and Practical Life. Each shows a continuous three-calendar-day edition, with search, category and author filters, dark mode, and local bookmarks. It sends readers to original publishers; nothing here unlocks access to paywalled content.

## Status and how it works

- `public/` is the only directory served. It includes the PWA manifest, home-screen icons, offline app shell and latest generated feed.
- `sources.json` records the contributor research, including sites that are not safe or suitable to use automatically. Confirming a publisher's site is different from approving a feed.
- `scripts/update_feed.py` uses Python 3's standard library. It checks public RSS, publisher access signals and robots guidance, and skips uncertain or inaccessible content. This errs toward fewer articles over filler. Publishers can change access after publication; automated checks cannot guarantee permanent access.
- `data/history.json` is the permanent deduplication ledger and active-state record. Keep the file and default branch history when migrating. An article first added Thursday Central time is active Thursday, Friday and Saturday, and drops Sunday. Bookmarks are snapshots in the browser, independent of the active feed; clearing site storage or using another device will not restore them.
- `data/seed.json` is the verified human-curated launch edition. The original editor’s reflection is shown for its own edition date. Future reflections need an editor-supplied free text; the build does not call an AI service or invent daily editorial copy.
- Artwork is original to the project. Publisher images are omitted unless permission for reuse and delivery can be established; a social sharing image is not presumed licensed.
- The runner must respect publisher terms and access rules. Editorial review is required before enabling a new automated source. Use a checked, permitted excerpt or a brief original description, never a full reprint.
- The site and source are public with GitHub Free. Bookmark data is never uploaded. No work information or personal data belongs in the repository.

## Run the preview

From this directory, use Python 3.10 or later and open the localhost URL:

```sh
python3 -m http.server 8000 --directory public
```

Check the interface logic:

```sh
node --test tests/browser-core.test.mjs
python3 -m unittest discover -s scripts -p 'test_*.py'
```

Prepare the editor-verified edition without network:

```sh
python3 scripts/update_feed.py --offline
```

Run the live collector with approved source access, then inspect the `health` block in `public/data/feed.json`:

```sh
python3 scripts/update_feed.py
```

## Publish on GitHub Pages for $0

1. Create a free [GitHub account](https://github.com/signup) and verify your email. Use an address you control long-term. Do not enter payment details or start a trial.
2. Create a **public** repository named `independent-lens`. Extract the source ZIP. Commit the contents of the inner project folder at repository root, including the hidden `.github/workflows` folder. GitHub Desktop or Git works well for the initial upload. Do not upload the ZIP as a single file.
3. In the repository, open **Settings → Pages**. Under **Build and deployment → Source**, choose **GitHub Actions**.
4. Open **Actions** and run the deployment workflow on the default branch if it did not start on its own. Check that its deployment succeeds. Use the address shown by the deployment rather than assuming the repository name and site URL are identical.
5. Open that HTTPS address in a normal, signed-out browser. Confirm the edition loads, timestamps appear, original links open, search works, and saving remains private to the browser. Then open it in Chrome on Android. Tap the three-dot menu and choose **Install and create shortcut**, **Install app**, or **Add to Home screen**, depending on your Chrome version.
6. The automatic update is set to **6:00 a.m. America/Chicago** (including daylight saving). GitHub can delay or drop scheduled workflows, particularly at the top of the hour. Run it manually after a missed refresh. Inactive public repositories can have schedules disabled after 60 days.

Current product documentation: [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits), [publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site), [GitHub Actions schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule), and [Chrome on Android installation](https://support.google.com/chrome/answer/9658361?co=GENIE.Platform%3DAndroid&hl=en).

## Maintenance checklist

- After first deployment, verify one manual run and one real scheduled run, and compare the public timestamp with the Actions summary. Look there for source failures, lack of qualifying items, and any stories withdrawn after access changed.
- Treat missed editions, repeated source failures, and credible reader reports of paywalls as editorial issues to review. Do not re-enable a source whose terms disallow crawling. See `SOURCES.md` for details.
- Before substantial changes, agree on scope. Keep the daily workflow lightweight and stay on free public hosting. Do not activate paid minutes, subscriptions, domains, or tracking. Preserve the ledger across changes.

## Interest feeds

A separate curated edition can be commissioned in chat. Choose a name, focus, preferred writers or publications, and any exclusions. Add its entry to `data/interest-feeds.json` with a unique lowercase hyphenated `id`, `name`, optional `description`, and `sourceIds` from the reviewed registry. Optional arrays `topics`, `authors`, `include`, and `exclude` narrow the automated picks. Manually verified editorial selections live in `data/interest-editions/<id>.json` using the launch seed format. A manual pick may intentionally go beyond automatic keyword rules. The same access and copyright policy applies. Adding a source to a feed does not bypass its automated eligibility or access review.

Each curated edition has a separate permanent duplicate ledger, standalone three-day article list, and publishing timestamp. The publishing workflow builds these without adding the picks to the main edition. Readers find them in the **Reading feed** menu. They can also make local-only personal filters with **Personal filter**; these watch the main edition and do not add sources or change what is publicly published.


## Edition structure (Dec 23, 2026 rebuild)

- **Main edition — Political & Religious:** balanced independent political reporting, policy/culture, religious news, theology and faith in public life. Opinion/commentary is labeled; no Substack sources are used anywhere in The Independent Lens.
- **Prospecting & Local Life:** Lake and McHenry County local life with a big arts focus (galleries, theatre, music, art walks/festivals, classes/workshops, public art, local artists/makers) mixed with public prospecting signals (openings, construction, expansions, permits, relocations, venue changes). Public signals only — no private contacts, notes, pricing or follow-up details.
- **Faith & Recovery:** Celebrate Recovery, 12 steps, Christian discipleship, encouragement and practical next steps. Testimonies are human-reviewed links only and are never automated, respecting anonymity and consent.
- **Starting Over:** personal rebuilding — self-help, habits, mindset, recovery-adjacent encouragement, health/energy, and food that supports a rebuilt life (simple nourishing meals, cooking at home, budget-friendly eating).
- **Practical Life:** money, work, home systems, skills and broader practical how-tos. Food mainly about budget/home logistics lives here; food mainly about rebuilding/self-care lives in Starting Over.

Selection rules: larger intake pool, fuller daily targets, at most 2 active cards per author and per source in an edition, category caps, and cross-edition de-duplication. Each article has one primary home edition. Build order gives Prospecting & Local Life, Faith & Recovery, Starting Over and Practical Life first claim on their stories; Main runs last and skips canonical-URL, normalized-title and near-duplicate-title matches already active elsewhere, plus sources already used by another edition that day. Curated seed cards may carry an `expiresOn` up to 45 days for lead signals and manual links; automated sources keep editions populated after seeds expire.

## Article cards

Cards stay simple: a small thumbnail or quiet category motif, a fuller
2–3 sentence description, and a few information chips (edition, type,
stage/place or event date where known, read time, published date), with
"More about this" for why it is here, topics and source details.
Descriptions come from publisher meta/feed descriptions written for
sharing, or a brief extractive lead; robots `nosnippet`/`max-snippet`
directives are honoured and full text is never copied. Thumbnails are
small and hotlinked only from publisher-provided feed media or
`og:image` sharing previews, credited to the publisher, never
downloaded or used as hero art; a source can opt out with
`imagePolicy: "none"`, and `noimageindex` is honoured. Cards without a
suitable image get a quiet category motif instead of stock imagery.
