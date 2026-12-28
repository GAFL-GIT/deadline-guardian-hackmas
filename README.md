# Deadline Guardian

An evidence-first personal planning agent for Fly.io Hack-mas, built in December 2026. Deadline Guardian turns scattered text documents into an actionable day plan: it recognizes explicit obligations, dates and estimated effort; deduplicates matching tasks; and flags ambiguous or conflicting dates instead of inventing answers. A read-only dashboard shows the focus plan and the original source evidence.

## Why it matters

Deadline commitments can be buried in messages, calendars and project documents. Missing them can cost time and money. Deadline Guardian builds a prioritized list within a daily time budget and preserves the supporting text so a person can verify each item.

## How to run locally

Python 3.10+; no dependencies.

```bash
python3 -m unittest discover -s tests -v
python3 guardian.py demo --today 2026-12-27 --state state.json
python3 guardian.py serve --state state.json
```

Open http://127.0.0.1:8080. The bundled fixtures represent fictional projects. The fixed demonstration date makes outcomes reproducible: three files, ten obligations, one overdue, four due within three days, and three verification warnings.

## Box and Fly Sprites

The Box integration discovers the authorized connector via the Sprite's environment, reads a specified dedicated Box folder through the gateway, and downloads its text files. It does not attach credentials to requests or modify Box content. The Python server on the Sprite exposes only a fixed dashboard and the generated read-only state.

The public demonstration scan requires **all three Box documents to match the bundled synthetic fixtures exactly**, with no skipped files. It refuses to serve a private scan by default. No private files, API secrets or real customer data belong in the demo.

For your own reproduction, make a dedicated Box demo folder containing the bundled files, authorize the Box connector for the intended Sprite, and use a short-lived narrowly scoped Sprites token. The manually dispatched workflow needs repository secrets `SPRITE_TOKEN`, `FLY_ORG` and `BOX_FOLDER_ID`. First create exactly one private Sprite with auto-idle and a monthly spend cap through authorized Fly account tools. The workflow tests the code, checks the real synthetic Box state, registers the service and verifies its private HTTP response; the owner can publish the demo URL in the dashboard only after the safety checks pass. Review the provider's available credits and pricing before running it; do not use real personal documents for public demos.

## Limitations and AI disclosure

The planning engine is deterministic: it recognizes English text with explicit dates and rejects ambiguous numerical or relative dates. Time estimates default to 60 minutes where unspecified; the UI marks those estimates accordingly. It does not handle PDFs, natural-language calendar synchronization, or general-purpose LLM inference. AI assistance was used to build and test the project; the input fixtures are fictional. The public dashboard is read-only and refreshing it fetches the stored scan, not a new Box scan.

## References

- [Fly.io Hack-mas](https://fly.io/hackmas/)
- [Fly Sprites](https://docs.fly.io/sprites/quickstart)
- [Box connectors](https://docs.fly.io/sprites/sprites-2/connectors)
