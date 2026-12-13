# Final sharing ZIP for new full Quest2Paper runs

At initialization the sharing contract is enabled for full runs. Set the YAML boolean instructions.share_word to true only when the author or venue requests Word. With the default false, omit all Word files and previews and skip their tools and checks. Legacy manifests keep their recorded requirements.

During submission_package prepare output/sharing-inventory.json, hash it as a stage artifact and include it in the independent review. Final acceptance generates the combined reading PDF, then the sharing ZIP before marking the run complete. Return direct links to the main, supplementary and combined PDFs, ZIP and applicable venue package. The ZIP is in output/sharing/<run-id>/. A release failure is a packaging blocker. Preserve the accepted science.

Inventory schema (each FILE below is a JSON object with project-relative forward-slash path and sha256 of its bytes):

    {
      "readme": FILE, "environment": FILE, "metadata": [FILE],
      "non_raw_inputs": ["manuscript/main.tex"],
      "extra_files": [FILE], "synthetic_outputs": [FILE],
      "derived_metadata": [FILE with redistribution_authorized=true],
      "datasets": [
        {"name":"dataset name", "version":"release identifier",
         "rights":"license or terms", "access":"redistributable",
         "files":[{"path":"data/raw.tsv","sha256":"..."}]}
      ]
    }

List every raw dataset used, including raw sources upstream of preprocessed reproduction inputs. Reconcile this list against input provenance in independent review. Classify every non-raw input listed in the accepted reproduction record explicitly under non_raw_inputs. For a paper without raw data use an empty datasets list. Each dataset is one logical, versioned release; splitting a dataset across files does not change its size category. Up to and including 100,000,000 uncompressed bytes, include redistributable raw files. Above that limit use a verified separate download. Controlled data always require the authorized access route. Never place restricted or external raw bytes, including repackaged copies, in extra files, metadata, ZIPs, the author submission archive, or GitHub.

For each separate file include a credential-free stable HTTPS url, instructions (access, version, retrieval, unpacking and destination path), and retrieval_receipt: FILE. Before acceptance actually retrieve the file into an independent authorized copy. The reviewed receipt JSON records url, retrieved_at, method, bytes, sha256 and retrieved_file: FILE. Hash unpacked analysis-ready raw bytes; record archive/member mapping where applicable. Never infer downloadability from a landing page or existing project file. Preserve review evidence for the retrieval. If access cannot be verified, record the blocker. The sharing ZIP contains the public or controlled-access instructions, exact version, byte counts and checksums. Confidential records and signed URLs stay outside it.

Prepare READ_ME_FIRST.md for a recipient. Give working relative paths, installation and version-pinned environment instructions and a runnable command to rebuild the article, figures and numerical results on a fresh machine. List separate data acquisition steps and hash verification, expected outputs and tolerances. Include data dictionaries and project-appropriate metadata, using BIDS-style organization where relevant. The main manuscript's Data and Code Availability section must identify data locations, access terms and code repository. Use the independently verified repository record from submission production. Include the repo URL, commit, visibility and access terms in the handoff, or its documented restricted/inapplicable status.

The packager takes the accepted PDFs and combined PDF, editable TeX, bibliography, figures, reviewed reproduction code/specification and hashed inputs. Use extra_files to include any further build assets or workflow instructions. Review every additional file for permission, secrets and subject-identifying content. Do not include internal review files or private credentials. Each input keeps its project-relative path under Reproducibility. SHA256SUMS.json inventories all payloads except itself. The packager extracts the ZIP, checks its contents, restores separately retrieved data to the specified local paths and reruns the accepted Quest2Paper reproduction command in a fresh workspace. Acceptance requires real output hashes or declared numerical expectations. A successful command alone does not suffice. For computational papers this includes accepted analysis outputs as well as document builds.

When Word is requested, add word with the three keys main, supplement and combined. Each contains docx: FILE and preview: FILE. Create editable single-column DOCX files from the accepted sources and render each corresponding PDF preview from its DOCX. Independently compare text, values, tables, equations, captions, references and scope and inspect rendered pages before approving the inventory. Do not use page screenshots as editable prose. The ZIP stores these under Word_single_column and Word_single_column/PDF_previews.

The full ZIP uses PDF, GitHub, Data and Reproducibility folders, optional Word_single_column, READ_ME_FIRST.md and SHA256SUMS.json. Inspect the main code entry point on a clean recipient-style environment during independent reproduction. The final automated replay uses the current qualified runtime with fresh files. Its success is evidence for that environment only.

## Minimum reproduction and separate derived metadata

Classify by origin before applying any size rule. Synthetic or simulated data generated by analysis code are never distributed as payloads, regardless of size. Ship the generator, parameters, seeds and required environment. List generated datasets in synthetic_outputs and the accepted reproduction specification outputs, never as raw datasets, precomputed inputs, fixtures in the distribution, or attachments. The extracted-code run must regenerate and verify them. A purely synthetic project has no raw dataset to download.

Separate metadata produced by analysis of raw observations from the instructions and schemas needed to run the code. Put distributable derived metadata only in derived_metadata. Each path retains its relative layout and has a reviewed hash and explicit redistribution authorization. Deliver the resulting sibling <project>-DERIVED-METADATA.zip separately and link it beside the primary ZIP. Do not nest it, include these files in the journal or author package, or commit them to the code repository. If a calculation needs a derived table, regenerate it from the raw inputs in the primary replay. The primary ZIP must pass reproduction with the sidecar absent. Reader-facing results reported in the article remain in the article. Minimal data locators, checksums, licenses, environment definitions and hand-authored schemas needed to reproduce it belong in the primary ZIP. If there is no derived metadata, create no sidecar. If disclosure is prohibited, omit those artifacts from all deliveries and record the restriction. Audit the repository tree, submission archive, Word attachments, extra files and renamed copies for excluded payloads before accepting release.
