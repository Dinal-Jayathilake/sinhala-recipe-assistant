---
status: accepted
date: 2026-11-29
---
# Password for the sender, unguessable share link for the chef

## Context and Problem Statement
Creating recipes costs money, so it needs a simple password. The chef doesn't read English and opens links from WhatsApp, so a login screen would be a real barrier.

## Considered Options
* One password for everything
* Password on the sender's side (create, list); each recipe page reachable by an unguessable link (128-bit random id) with no password
* Per-user accounts

## Decision Outcome
Chosen option: "Password for the sender + unguessable recipe links", because the chef taps the WhatsApp link and is cooking straight away, while creating recipes (which costs money) stays behind the password.

### Consequences
* Good, because there is zero friction for the chef and spending stays protected.
* Bad, because anyone the link is forwarded to can view that one recipe and ask questions on it. Mitigation: rate-limit questions per recipe, and the sender can revoke a link.
