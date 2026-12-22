# Living Relationships — design and evidence

## Research basis

* Park et al., [Generative Agents: Interactive Simulacra of Human Behavior](https://arxiv.org/abs/2304.03442) (UIST 2023), describe observation streams, retrieval using recency/importance/relevance, reflection, and planning. Their 25-agent sandbox evaluation found that all three architectural ingredients contributed to believability; errors included missing relevant memories and invented embellishments. This is human-perceived believability evidence, not proof of simulation truth.
* [inZOI June 2026 development update](https://forum.playinzoi.com/t/topic/14367/1) emphasizes linked family relationships, memories, emotions and autonomy. [December 2026 patch notes](https://playinzoi.com/en/news/11409) document memory records and trait-based autonomous actions.
* [Paralives October 2026 update](https://www.paralives.com/news/development-update-october-2026) describes relationship-level gameplay unlocks and more personality-driven decisions.
* [The Sims 4 Neighborhood Stories](https://www.ea.com/games/the-sims/the-sims-4/news/introducing-neighborhood-stories) links autonomous relationship changes to sentiments and consequences.
* [BitLife's developer listing](https://apps.apple.com/us/app/bitlife-life-simulator/id1374403536) describes annual choices. [One recent player discussion](https://www.reddit.com/r/BitLifeApp/comments/1xdq148/sad_to_see_bitlife_stagnate_is_there_any_way/) describes repetition; individual forum posts are not representative market surveys.

## Adaptation, not imitation

AetherWeave already has an authoritative directed graph, seeded simulation, memories, NPC beliefs, and multigenerational history. The new mode uses those records rather than giving a language model authority to fabricate a life. It ranks witnessed shared events by recency, importance and topic overlap; it labels parent-generation experiences explicitly. Reflections report recorded commitment outcomes, not asserted hidden mental states. Fictional replies are templates conditioned on traits and existing relationship state, and available actions are grounded in actual state. A conversational model may narrate these results but must not replace them.

- Read-only contact list and relationship scene with topic-filtered memory evidence, directional trust, personality and existing NPC beliefs.
- Explicitly choose appreciation, apology for a recorded broken/missed promise, next-year time commitment, keeping or breaking a commitment, or a bounded fictional financial gift when eligible.
- One consequential action per contact/year. Time commitments are due in the next year; missing the deadline records a trust loss. Death closes impossible promises without a penalty.
- Exact event-index provenance connects consequences to commitments. NPC memory stores references; an apology does not delete the original record. A gifted $50 moves from the adult player's existing fictional savings into the NPC's existing balance.
- The same engine function serves local ChatGPT MCP and native Sites MCP/browser clients. Each mutating request requires current revision, eligible target, offered action and exact evidence ID; no year is advanced. In-memory conversation reads do not change state.
- Existing saves are loaded without schema migration. New features are compatible with the prior event and relationship schemas, and legacy annual transitions remain exact for reference cases.

## Limits and acceptance

This is a bounded playtest, not a claim of superior subjective entertainment to commercial games or a model of real humans. There is no fully free-form autonomous conversation agent, no invented causal account, no external API or real-world financial transfer. Intent is expressed through explicit supported actions; free-form queries retrieve recorded memories. The event query cap is 20,000, at most six presented memories, twelve contact suggestions and eight unresolved commitments. The responsive browser is basic. Cross-account Site plugin installation is separately unqualified.

Acceptance covers save round trips, deterministic effects, read purity, duplicate/stale/forged evidence refusal, missed/kept/broken commitment consequences, death cancellation, parent-generation provenance, balance conservation and native browser/MCP parity. Original private saves are excluded from public source and test data.

Final local regression: **1,526 passed**, one dependency deprecation warning, no skips. Native Worker and simulated ChatGPT host tests passed; a private hosted synthetic promise-and-memory fixture also passed without changing the actual player checkpoint. Cross-account plugin installation and public-scale hosting still require separate qualification.
