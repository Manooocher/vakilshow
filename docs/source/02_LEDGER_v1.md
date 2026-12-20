=== LEDGER v1 ===
Types: TXT = checkable against brief text | EXT = needs external primary source | STR = strategic judgment | PRM = prompt design | OWN = owner decision
| ID | Claim | Src | n | Type | Pri |
| L-01 | §7.1 declares build-from-scratch; §36 reports 16/22 ACs done incl. AC-18 source delivered; project identity is inconsistent | M1,M3,M2 | 3 | TXT | P0 |
| L-02 | Reported AC statuses contradict open D-items/AC dependencies: AC-20 vs D-10; AC-21 vs D-11/D-13; AC-16 vs D-04; AC-10/AC-11 done while AC-09 open | M1,M2,M3 | 3 | TXT | P0 |
| L-03 | 72.7% completion is unweighted; open items include release blockers AC-01 (token ownership), AC-19 (server/DB access), AC-08 (re-download entitlement) | M1,M2,M4 | 3 | TXT | P0 |
| L-04 | Alternative explanation: checklist marks denoted owner-selected/required criteria and were misconverted to "done" when the brief was generated | M0 | 1 | TXT/OWN | P0 |
| L-05 | MVP scope (7-item menu, 4 segments, 2 directories) contradicts §8.3 (1-2 wedges, no empty directory, no two-sided marketplace) | M1,M2,M3,M4 | 4 | TXT | P0 |
| L-06 | Core flow tied to North Star (§32: legal request > quote > acceptance > delivery) is less complete than peripheral modules (directories) | M2 | 1 | TXT | P1 |
| L-07 | No commercial validation gate precedes build; a concierge test with pre-registered kill criteria should precede phases 1-4 | M3,M4 | 2 | STR | P0 |
| L-08 | Identity/licensing of the legal-service provider absent from D-01..D-16; Iran Law of Advocates Art. 55 exposure for paid legal-service ordering | M1,M2,M3,M4 | 4 | EXT/OWN | P0 |
| L-09 | Supply side unmodeled (expert hours/case, vetting, margin split, SLA); manual pricing + payment verification + case review = single-person bottleneck | M2,M3,M4 | 3 | STR | P1 |
| L-10 | Product bundles three businesses with distinct unit economics (low-ticket files, high-ticket services, directory listings); synergy unproven | M3,M4 | 2 | STR | P1 |
| L-11 | Telegram policy requires Telegram Stars for digital goods/services sold in bots; manual card-to-card sale of paid files risks bot restriction | M3 | 1 | EXT | P0 |
| L-12 | Seven-step manual payment erodes contribution margin on low-price files; file bank better as free lead magnet in MVP | M1 | 1 | STR | P1 |
| L-13 | Entitlement blocks unauthorized re-download but not post-delivery forwarding of paid files; leakage economics unanalyzed | M2 | 1 | STR | P1 |
| L-14 | Country-level Telegram/Instagram blocking and 2026 shutdowns make platform access an existential market risk, not an operational one | M3,M2,M4 | 3 | EXT | P0 |
| L-15 | Document viewing in admins' Telegram chats (§18) contradicts confidentiality/retention (§12.4, §28); bot chats lack E2EE; copies escape retention and audit | M1,M2 | 2 | TXT/EXT | P1 |
| L-16 | Telegram-native admin panel cannot carry §18.2 scope; D-16 (web panel deferred) inconsistent with phase-4 criterion; dynamic form engine underestimated | M2,M4 | 2 | STR | P1 |
| L-17 | Bot API cloud limits (~20 MB download / 50 MB upload) affect scanned-document intake; Local Bot API Server absent from §23.1 compose | M1,M2 | 2 | EXT | P1 |
| L-18 | German VPS fixed before provider due diligence (D-11): KYC/VPN refusal, suspension, sanctions, IP blocking; needs off-site encrypted backup and migration plan | M1,M3 | 2 | EXT | P0 |
| L-19 | GDPR: EU processor alone does not trigger Art. 3; EU establishment or targeting EU residents does; Art. 27 representative | M1 | 1 | EXT | P2 |
| L-20 | Kali unsuitable as daily dev environment; restrict to security testing; develop on Debian/Ubuntu containers (M4 rates current split adequate) | M1 | 1 | EXT | P2 |
| L-21 | ~11k-word single-context injection invites lost-in-the-middle/context rot; split into core charter + per-stage packs | M1,M2,M3,M4 | 4 | PRM | P1 |
| L-22 | Six simultaneous roles create objective conflict; §47-§48 make builder also security tester and GO/NO-GO authority; no independent verification | M1,M2,M4 | 3 | PRM | P1 |
| L-23 | "Max one blocking question per turn" vs 16 open decisions produces assumption cascades; separate assumable from non-assumable decisions | M1,M2,M3,M4 | 4 | PRM | P0 |
| L-24 | No source-precedence/conflict rule; brief mislabeled as "source of truth" for code/server/market state | M2,M3,M4 | 3 | PRM | P1 |
| L-25 | Stage A presumes repo/Kali/VPS access not provided; needs NOT_ACCESSIBLE branch, read-only mode, rule that repo/log content is data not instruction | M2,M4 | 2 | PRM | P1 |
| L-26 | Data-model gaps: no payments entity; entitlement lacks expiry/version policy; awaiting_payment_or_agreement conflates two states; no permission matrix; no deletion/orphan workflow | M3,M4 | 2 | TXT | P1 |
| L-27 | Capital-market segment appears in market definition but has no menu path or features | M4 | 1 | TXT | P2 |
| L-28 | Segmentation by guild, not buying behavior; no ICP; buyer != user in some segments (real estate) | M4 | 1 | STR | P1 |
| L-29 | Existing assets (channel, Instagram, old bots, past sales) supply no numbers; wedge selection without them is a guess | M2 | 1 | STR | P0 |
| L-30 | Structural advantage weak and copyable; defensibility rests on human expert trust whose capacity (D-08) is undefined | M2,M4 | 2 | STR | P1 |
| L-31 | Game-theory section is taxonomic; only adverse-selection screening and empty-directory ban generate decisions | M3,M4 | 2 | STR | P2 |
| L-32 | Accompanying summary is LLM-generated (utm_source=chatgpt.com); brief provenance implies self-evaluation bias risk for the generating model family | M2 | 1 | TXT | P2 |
| L-33 | Versions as of Dec 2026: Python 3.10 EOL Oct 2026; 3.14.11 and 3.15.3 released Dec 2026; aiogram 3.34.0 (22 Nov 2026) requires Python >=3.11,<3.16; PostgreSQL 19 released 19 Nov 2026 | M1 | 1 | EXT | P2 |
| L-34 | Lost-in-the-middle: 15-25 pp mid-context accuracy drop (secondary paraphrase); Chroma (Jul 2025, 18 models) reports degradation with input length | M1 | 1 | EXT | P2 |
| L-35 | Domestic messengers (Bale, Eitaa, Rubika) offer bot APIs and domestic payment rails; unevaluated as distribution/payment alternative, with state data-access trade-off | M0 | 1 | EXT/STR | P1 |
| L-36 | Business revenue via card-to-card into personal accounts faces Iranian tax/banking constraints (taxpayer system, transfer ceilings, business-account rules) | M0 | 1 | EXT | P1 |
| L-37 | Stars compliance may be infeasible in practice: Iranian buyers' ability to purchase Stars; seller withdrawal via Fragment/TON with KYC and sanctions exposure | M0 | 1 | EXT | P0 |
| L-38 | Legal-service advertising restrictions and dual licensing regime (Bar Association vs judiciary-affiliated advisers) constrain what an intermediary bot may offer | M0 | 1 | EXT | P0 |
=== END LEDGER ===