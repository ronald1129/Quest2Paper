# Analyst handoff

Use a fresh rpp_v3_figures context. OPEN actual selected images and the certified
paper. Provide schema_version, version, agent_id, context_id, draft_hash and
packet_hash, examples[], reference_asset_hashes and requirement_ledger[].

Each example includes reference_id,image_path,sha256,source_url,figure_type,
dimensions_px,inspection_evidence,limitations,visible_observations,
author_statements,interpretation,objects,panel_roles,reading_order,arrow_semantics,
encoding,transferable,nontransferable. Include axes/units/coordinates, uncertainty,
quantitative versus schematic content and color/font/spacing observations under
encoding; unknown details stay null with reasons. Distinguish formal graphical
abstracts from method, overview, architecture and results figures.

Ledger rows include element_id,classification,reason,claim_id,evidence_location,
representation,required_labels,arrow_semantics,data_source,uncertainty,
acceptance_check. Classifications are observed,necessary,optional,nontransferable.
An observation never makes an element necessary without target-paper evidence.
Declare reference_asset_hashes mapping relative image path to actual SHA256.
Three to six examples is a discovery starting point, not a mandated quota.

Any field-specific map, anatomy, coordinate axis or device needs appropriate study evidence and justified units/anchors. Abstract motifs cannot imply a mechanism or domain result that was not established. Mathematical elements retain domains/operators/metrics/assumptions instead of unrelated decorative imagery.
