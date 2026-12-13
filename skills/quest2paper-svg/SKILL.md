---
name: quest2paper-svg
description: Reconstruct an approved graphical abstract as editable SVG and verify its publication derivatives.
---

# Editable scientific artwork

1. Check the current approved raster hash, review decisions, claim ledger, permitted source assets and final dimensions. Stop on missing approval or a changed source. Request clarification for ambiguous arrows, units or labels.
2. Map each claim to a named group. Record its source, whether it is a measurement or a schematic, and each arrow’s meaning. Recreate plots from accepted data and analysis scripts. Never estimate values from pixels.
3. Write a deterministic project-local script that lays out the viewBox in publication units. Use stable group IDs, paths for geometry and real text for labels. Keep the semantic palette and distinguish groups by shape or line style too. Exclude linked resources, scripts in SVG, embedded bitmaps and outlined text.
4. Produce SVG, vector PDF and a 300 dpi inspection PNG with Quest2Paper’s pipeline.rendering.export_svg. Compare all three at final size against the approved reference. Inspect clipping, reading order, symbols, fonts and evidence links. Record discrepancies and fix the generating script within the attempt budget.
5. Hand the script, ledger, files, hashes and inspection notes to independent reviewers. A successful render alone cannot certify scientific or visual fidelity. Return unresolved issues to the coordinator. Keep the previous approved version intact.
