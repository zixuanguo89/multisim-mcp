---
name: multisim-reference-routing
description: Recreate or audit a Multisim schematic from a reference image, retaining the requested component symbols, pin connectivity, right-angle routing, junctions, and interactive behavior. Use for native Multisim projects and reference-style exports, not for circuit redesign unless requested.
---

# Multisim reference-image routing

Treat the reference image, any imported project, and the target project as separate evidence. Match layout and behavior independently; a netlist check does not prove visual fidelity, and a screenshot does not prove connectivity.

## Trace before editing

- Record component references, exact library part/variant, orientation, pin identifiers, power, visible switch states and output polarity. Crop and enlarge critical areas. Trace every net to all of its endpoints; mark crossings without junctions, real junctions, and incomplete or unreadable runs. Distinguish unused live pins from physical no-connect pins.
- If given an existing project, read its pin-level netlist before editing. Compare against the **image-derived** net list, not against a second export of the same baseline. Resolve disagreements with the actual symbol pinout or user evidence; never guess a consequential connection from a crossing or coincident line. Keep unresolved ambiguities explicit.
- Check power and resets separately: visually aligned segments can be different nets. Keep VCC and GND distinct. If a two-terminal source is replaced with native single-terminal VCC, preserve the ground return and verify the global digital supply and explicit power pins.

## Build the native project

1. Discover the available Multisim MCP tools and installed native capabilities. Work in a new project or a named copy; keep the original untouched. Save a recoverable checkpoint before bulk routing. Use documented operations rather than assuming internal model formats or machine-local paths.
2. Place and orient stock parts first, then wire controls and supplies, main signal trunks, and local pin stubs. Prefer the reference's orthogonal routes, lane order, elbow direction, and tee positions. Do not route through component bodies or obscure pin labels. Make a junction only when endpoints belong to the same net. Review crowded crossings before proceeding.
3. Match stock visual behavior when present: for the single-terminal logic supply use `Sources > POWER_SOURCES > VCC`, not a two-terminal battery; for one-output logic toggles use `Sources > DIGITAL_SOURCES > INTERACTIVE_DIGITAL_CONSTANT`, not a passive switch. Match each control's initial value, label, orientation, and key legend. Hide unwanted pin text with component display settings without deleting its electrical terminal. Match shortcuts if required; toggle individually when shared shortcuts would affect multiple controls.
4. For existing wires with exact waypoints, prefer `native_preview_reference_routing` if exposed. Pass `routes` as a map from **native wire ID** to `[[x,y], ...]`, ordered source to target in native sheet units and starting/ending at current connector coordinates. Reference-image pixels are not sheet units: calibrate against installed part terminals. This tool keeps current endpoints and junction positions; it does not add missing branches. Review the preview and any blocking findings, then call `native_apply_layout_plan` with its `plan_id` on the same copy if offered. A preview does not edit the project, and apply does not save it.
5. Keep optional geometry-only changes isolated. If a specifically authorized workflow touches a textual native model, preserve its original encoding and line endings (including CRLF); verify the change is confined to intended geometry and has not changed model semantics, connectivity, or annotations. Do not edit unknown serialized formats or treat successful loading as proof of equivalence.

## Verify and report

- Compare exact endpoint groups in the actual saved design against the image-derived groups. Check for unintended joins, splits, missing or ambiguous terminals, extra terminals on critical nets, and reset/supply separation. Confirm that bend placement has not substituted an accidental bridge for a nonjoining crossing.
- Reopen the saved copy in Multisim. Start interactive simulation, verify **simulation time advances** and that circuit state actually responds (for example, toggle an input while preserving other inputs and observe a counter, lamp, or probe). Test reset and functional edge cases appropriate to the circuit. A returned `running` flag or red display pixels alone are not evidence. Restore the requested defaults before saving.
- Inspect the live schematic and the exported image against the original. If a `fit_content` export shows a missing wire, phantom gap, or odd clipping, reopen and inspect the GUI at that location and compare another export scale before rewiring. An export defect and a disconnected net require different fixes.
- Deliver the native project and requested preview; say what was checked statically, what was tested in Multisim, and what remains ambiguous or visually different. Don't promise pixel identity or label unmeasured behavior as observed.

NI references: [native digital power](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA00Z000000P8j5SAC&l=en-US), [Interactive Digital Constant](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA00Z000000P7e9SAC).
