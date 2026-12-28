# Mail record checker

Paste your SPF and DMARC records and see what a receiving mail server makes of them: what passes, what is too permissive, and what will quietly get your mail rejected.

Built for small-business IT. One HTML file, no build step, no dependencies, no network requests. Everything you paste stays in the browser tab; nothing is sent or stored.

## What it checks

**SPF**

- The record starts with `v=spf1`
- A closing `all`, and which qualifier it uses (`-all`, `~all`, `?all`, `+all`)
- Mechanisms placed after `all`, which receivers never reach
- The number of DNS-querying terms (`include`, `a`, `mx`, `ptr`, `exists`, `redirect`) against the specification's limit of 10
- Deprecated `ptr`, duplicate terms, `redirect` that can never run
- `ip4`/`ip6` address and prefix validity, `a:`/`mx:`/`exists:` arguments
- A record that includes its own domain, which is a loop
- Records longer than one 255-character DNS text string

**DMARC**

- `v=DMARC1` as the first tag, duplicate tags, unknown tags
- `p=` present and valid, and a warning when the policy is `none`
- `rua`/`ruf` addresses, `pct`, `sp`, `adkim`, `aspf`, `fo`, `ri`
- The combination of an SPF soft fail with a monitor-only policy

## What it cannot see

- Whether the record is actually published in DNS. It reads what you paste.
- What your includes contain. Each one can add DNS lookups and address ranges of its own.
- DKIM, MTA-STS and TLS reporting. This tool covers SPF and DMARC only.

It is a reading aid for records you already have, not a deliverability guarantee.

## Live

https://m2sp-ca.github.io/mailrecordcheck/

## Run it locally

Open `index.html` in a browser. That is the whole application.

## Tests

The page is driven in headless Chromium with Playwright: real clicks and typed records, assertions on the rendered results, no console or page errors, no network requests, desktop and mobile viewports, and no horizontal overflow.

```
python3 -m pip install playwright && python3 -m playwright install chromium
python3 tests/qa.py
```

Screenshots of each viewport are written to `qa/`.

## Licence

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
