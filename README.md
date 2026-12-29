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

## Worked example

Two fictional records for `example.com`. The address is from the reserved documentation range and the domain is the one reserved for examples, so this is safe to paste.

```
SPF     v=spf1 include:_spf.google.com ip4:203.0.113.25 ~all
DMARC   v=DMARC1; p=none; rua=mailto:dmarc@example.com; pct=50
```

The checker answers **Works, with 3 warnings**, and lists exactly this:

| Result | Finding |
| --- | --- |
| Note | The record ends in ~all |
| OK | 1 DNS-querying term, within the limit of 10 |
| Warning | The policy is p=none |
| OK | Report addresses look valid |
| Warning | The policy only applies to 50% of mail |
| Warning | Soft fail plus a monitor-only policy |

Nothing here is invalid. What the example shows is a record that is still in its safe-copy phase: `~all` marks unlisted senders as a soft fail rather than rejecting them, the DMARC policy only asks for reports, and `pct=50` applies that policy to half the mail. The two together are the combination worth knowing about, because spoofed mail is likely to land in an inbox rather than the junk folder. The path out is to finish the sender list, switch `~all` to `-all`, raise `pct` to 100 and move `p` from `none` to `quarantine` and then `reject`.

## What a mail record cannot prove

- **That it is published.** The checker reads the text you paste. It never queries DNS, so it cannot tell you whether the record is live, or whether two SPF records are competing on the same name.
- **Who is really sending.** SPF and DMARC describe who is authorised to send as your domain. They do not detect a compromised mailbox, a rogue employee, or a lookalike domain.
- **What your includes contain.** Each include can add DNS lookups and sending ranges of its own. Only a live DNS check sees those.
- **That receivers will honour it.** Forwarding breaks SPF, alignment depends on DKIM, and each receiver applies its own policy.
- **That mail will land in an inbox.** Authentication is one input. Reputation, content and blocklists decide placement.
- **Anything about DKIM, MTA-STS or TLS reporting.** This tool covers SPF and DMARC only.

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
