# Context7-ready variant (prepared 2026-12-31 morning, not yet swapped in)

Why: agent.py in the参赛包 still calls Jina rerank; the agreed route is now
Context7. This variant is ready so that after the password card, only
register -> free key -> add connector -> live gateway run remains.

Verified locally 2026-12-31:
- `python3 agent.py --offline --now 2026-12-31T09:00:00+08:00` OK
- Live anonymous direct call (NOT the connector) OK:
  library n8n (/n8n-io/n8n-docs, trust score 9.8), snippet "Gmail: Send a message"
- Gateway path in code: sprite-env connectors find context7, then
  GET <gateway_base_url>/api/v2/libs/search and /api/v2/context, no auth header.

Swap-in checklist (Hack-mas side chat, after user sets password):
1. Register Context7 (muse-binzhao@muse.ai), create free API key, Write access off.
2. Add context7 connector in Fly org muse-874, grant bounty-deadline-agent.
3. Replace agent.py/data.json in参赛包 and on the Sprite with this variant;
   update README.md + submission-drafts.md from Jina to Context7 wording.
4. Run once inside the Sprite, capture live gateway output as demo evidence.
5. Public code link, demo, X post, submission only after 赵斌 explicit approval.
Deadline 2027-01-02 16:00 CST. Free only, no card/phone/third-party login.
