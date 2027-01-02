---
layout: guide
order: 18
section: Reference
platform: Platform independent
title: "Review a public change"
description: "Keep credentials, model details and evaluation fixtures out of shared material."
keywords: "privacy publishing PR sensitive secrets release review"
---

# Review a public change

Model identities and usage are private. Do not include installed, tested, selected or retired model names, filenames, sources, hashes, defaults or per-model measurements in documentation. This rule supersedes older publication guidance.

## What belongs where

| Destination | Suitable content |
| --- | --- |
| Source and documentation | Generic examples, engine flags, client field names, measurement methods and aggregate storage accounting |
| Private configuration | Actual routes, storage locations, artifact identities, file verification records and credentials |
| Local experiment directory | Prompts, answers, detailed diagnostics, process records, raw traces and private evaluation inputs |

Apply these rules to historical material, generated pages, image tooling, agent instructions and screenshots. A private file on disk or an earlier commit does not grant permission to republish its contents. Review source and configuration independently before changing repository visibility.

Use `MODEL_ID` for manual client examples. The public example suite exercises the evaluation machinery. Hidden tasks, tests, references and transcripts stay private.

## Review before sharing

1. Inspect the staged files and their actual diff, including generated pages, links, metadata and filenames.
2. Check for identifying paths, credentials, deployment presets, pasted outputs, screenshots and hidden fixtures. Inspect archive contents separately.
3. Confirm relative paths resolve in the committed tree. Check code examples against the intended shell and version.
4. Verify the destination and visibility. GitHub Pages publishes changes to the docs directory on the main branch.

Documentation edits must leave inference services alone. Do not start or stop a service to check prose. Removing text from the current revision leaves earlier commits, caches and external copies intact. Handle any exposed credential separately, including revocation or rotation.

See [contributing](https://github.com/lazarevtill/strix-halo-llm/blob/main/CONTRIBUTING.md), [storage layout](LAYOUT.md) and [experiment decisions](RESULTS.md).
