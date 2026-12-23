# Editorial source registry

`sources.json` records the 50 requested contributors and the two approved publications. It separates the official outlet, written archive, newsletter entry point, feed verification, and eligibility for automated ingestion. A newsletter link identifies an official outlet; it is not an invitation to subscribe, pay, or use login-only work.

## Checks performed on November 26, 2026

- Publisher pages were inspected on their original host or a publisher-verified outlet. Candidate RSS and Atom endpoints were requested directly and parsed as XML. A valid XML file does not imply that its contents are eligible.
- An enabled source returned populated XML, had a permissive robots result for the sampled paths, and supplied samples of public written content; a candidate article must still pass the updater's own checks. Robots evidence is not a reuse license. Sources with an explicit restriction on automated access are not enabled for article-page fetching.
- For mixed-media, intermittent, paywall-prone, or multi-author sources, use human review when necessary. Confirm the actual byline, substantive written body, original date, and direct link. Do not count a teaser, audio feed, or optional signup offer as evidence of full-text access. Never submit forms or follow authentication flows.
- Use only independently written summaries or approved, attributed excerpts. No publisher-wide text or image rights are assumed. A site's feature image or an RSS enclosure is not proof of permission.
- Dallas Willard and Timothy Keller are manually curated archive sources. Keep the original date if it is available and note the archive status even when their publisher adds an old piece to a new issue.

## Useful publisher policies

- [The Creative Independent newsletter and RSS](https://thecreativeindependent.com/subscribe/) confirms its RSS. The [site terms](https://thecreativeindependent.com/terms/) prohibit crawling the service; use manual reading and original links.
- [Cal Newport's site terms](https://calnewport.com/terms-of-service/) link to a policy that prohibits automated access and monitoring. Human-reviewed links only.
- [Cory Doctorow's sample colophon](https://pluralistic.net/2026/11/25/empire-state-strikes-back/#colophon) states CC BY 4.0 for his own qualifying prose, excluding fiction, quotations, and images. Do not apply that exception blindly to feed descriptions.
- [Reasons to be Cheerful's republishing policy](https://reasonstobecheerful.world/about/) says most, not all, stories are Creative Commons and notes that picture rights vary. Use per-item review for any rights beyond original commentary and a link.
- [Celebrate Recovery's Testimonies](https://celebraterecovery.com/testimonies/) is a human-reviewed source. Its [ministry guidance](https://celebraterecovery.com/dna/) emphasizes anonymity, confidentiality, and consent. Do not automate publication of testimonies.

Recurring editorial targets do not override either access checks or quality. Small editions are preferable to filler.


## Dec 23, 2026 edition rebuild

Sources are assigned one primary edition in `sources.json` (`primaryEdition` / `editions`). Only sources with `enabled: true` and `accessReviewed: true` are polled; the fetcher still honors robots.txt, publisher access signals and paywall checks, and skips uncertain items. No Substack feed is enabled or used. Paywalled, robots-uncertain, podcast-only and manual-only sources remain listed but disabled. Celebrate Recovery and I Am Second testimonies are manual, human-reviewed links only. Local arts sources without a verified RSS feed (ArtsLink North, Visit Lake County, Naturally McHenry County, Grayslake Village Center, Adler Arts Center, CLC Arts, Raue Center) are manual seed sources until a feed is verified in a live browser; do not scrape around robot challenges or guess feed URLs.

Card descriptions/images: brief publisher sharing descriptions or short
extractive leads only (robots snippet directives honoured); small
hotlinked thumbnails only from feed media or og:image sharing previews,
credited, with per-source opt-out via `imagePolicy: "none"`. No
Substack sources are enabled.
