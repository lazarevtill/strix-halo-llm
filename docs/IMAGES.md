---
layout: guide
order: 13
section: Operate
platform: Shared method
title: "Check image and video inputs"
description: "Verify media transport, companion files and frame order independently of text."
keywords: "media vision multimodal projector mmproj image video frames"
---

# Check image and video inputs

Test the direct server and the client route separately. The manual [coding examples](CLIENTS.md) declare text input. A passing server media test does not enable media in those clients.

## Before sending media

1. Confirm the server has the required companion files and the matching private launch options. Inspect startup errors locally.
2. Check the modalities reported by `/props` on the inference host. Verify any external decoder dependency in the launcher's environment.
3. Confirm that the selected provider and gateway accept the same input type. Use a disposable fixture without personal data.

## Acceptance checks

| Input | Expected observation | If it fails |
| --- | --- | --- |
| Text control | A short ordinary completion succeeds | Check routing and the base endpoint |
| Synthetic still | The reply identifies a known visible property | Inspect the companion, request encoding and image budget |
| Short synthetic clip | The reply reports two known changes in the correct order | Verify frame decoding and frame order |

Run one modality at a time before mixing requests. If you measure latency, use [Windows and ADLX monitoring](GPU-MONITORING.md). Record the file dimensions or clip duration, token budget and actual time privately.

Store source media, frames and generated output outside documentation.
