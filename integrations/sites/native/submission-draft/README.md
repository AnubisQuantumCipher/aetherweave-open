# Public directory submission preparation (not an installable ZIP)

A public, shareable AetherWeave browser Site and a publicly distributable ChatGPT plugin are separate products. OpenAI's [Sites plugin hosting guide](https://help.openai.com/en/articles/20001547-hosting-a-plugin-with-chatgpt-sites) presently excludes direct sharing of personal-account/Pro Site plugins with other ChatGPT users via invites or a link. The owner can publish and install their own plugin; Business/Enterprise workspace sharing has separate prerequisites. Sharing the web Site alone does not distribute its plugin.

This folder is deliberately **not a submission package**. It contains reviewed draft listing copy, an onboarding skill and five positive/three negative review scenarios. It is not evidence of public directory approval, a second-account plugin install, reviewer execution, or OAuth validation. Do not rename the draft manifest or upload it as-is.

The draft cases assume a writable review sandbox. A read-only connection cannot
satisfy those write cases. Check the actual catalog first. For the annual case,
the second message must name a plan from the first response. Record both turns.
Keep an existing synthetic story for the resume test and a separate empty slot
or isolated fixture for first start. Never clear a player's save for a test.

## Complete only after actual public distribution infrastructure is qualified

Refer to the official [plugin packaging guide](https://developers.openai.com/plugins/build/plugins), [upload and submission guide](https://developers.openai.com/plugins/deploy/submission), and the current plugin guidelines linked there.

- Select the verified publisher's organization/project and developer identity; use its real publisher name and approved business/support information. Choose supported category and country availability. Replace draft version with the qualified release.
- Provide accessible website, support, privacy and terms URLs identifying that same publisher. The app's in-page help is preliminary product information, not a legal-policy approval. Final privacy notice must reflect the actual retention/deletion process and platform handling.
- Include real brand assets per the current directory field requirements.
- Supply a stable HTTPS MCP server URL with qualified authentication. The existing Site-managed identity boundary has not been validated as a standalone public OAuth service. Do **not** mark it anonymous, embed a fixed header, use an API key or guess OAuth endpoints. If using OAuth, provide actual HTTPS authorization/token endpoints and an actually supported registration/client mode. Perform the required domain challenge and connect/scan the server in the portal. No secrets in a ZIP.
- Assemble the portable package with root `plugin.json`, root `mcp.json`, `skills/get-started/SKILL.md` and approved assets. No local desktop hooks or private registered-plugin mappings. Use the format and field reference at the official guides.
- Use a dedicated, empty synthetic test account for reviewers; never use the developer's personal life. Run the included positive/negative scripts *on that account* first. Record accessible demonstration footage; provide the video URL and release notes. Reviewer credentials belong only in the review portal.
- Complete required validation, review and attestations, then publish the approved version only with separate owner authorization. Confirm a second signed-in user's installation and fresh save. No claims of approval or public ChatGPT distribution until observed.

## Self-hosting remains independent

Each eligible player may deploy the native Worker under a fresh Site project, then install their generated personal plugin. Follow the [native setup guide](../README.md). Never ship an owner's Site identifiers, private keys or a saved world.
