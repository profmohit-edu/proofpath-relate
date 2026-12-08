# ProofPath
A signed approval is not proof of authority. ProofPath uses an embedded Relate graph to show who was authorized, where, and when.

[Watch the 89-second walkthrough](https://www.youtube.com/watch?v=IwvZbr8D_AQ)

## Judge quickstart: see two opposite decisions
Prerequisites: Git and Python 3.9+ on a platform supported by the pinned Relate wheel. Install once, then run locally with no API key or separate database server.

```sh
git clone https://github.com/profmohit-edu/proofpath-relate.git
cd proofpath-relate
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python proofpath.py --test
python proofpath.py
```

On Windows, use `py -m venv .venv` and `.venv\Scripts\Activate.ps1` in PowerShell, then continue with the `python` commands above.

| Open locally | Expected result | Evidence |
| --- | --- | --- |
| [DEMO-01](http://127.0.0.1:8765/?ticket=DEMO-01) | **BLOCK** | Maya signed on December 5; grant G-101 ended on December 3. |
| [DEMO-02](http://127.0.0.1:8765/?ticket=DEMO-02) | **ALLOW** | Lee's delegation is active and scoped to the correct lab. [The JSON response](http://127.0.0.1:8765/api/audit?ticket=DEMO-02) returns grant G-102. |

**What the demo shows:** A signature-only check would allow all six signed requests in this eight-case fixture. ProofPath allows two and blocks the other four. This is a comparison on synthetic cases, not a real-world performance estimate.

## Why the graph matters
A synthetic campus workflow agent receives a signed lab request. Before it acts, it can ask ProofPath for evidence. Relate traverses the ticket to its scope and signer, the scope to the latest policy effective on the signing date, and the signer to scoped, time-limited grants. The required role can be reached directly or by a single delegation edge. Three parameterized Cypher queries return source identifiers and authority paths; a small Python evaluator applies the time and separation-of-duties checks. Missing or ambiguous evidence returns REVIEW. The demo never executes the approval or any external action.

```text
Ticket -> AT -> Scope <- GOVERNS <- Policy -> REQUIRES -> Role
Ticket -> SIGNED_BY -> Person -> HOLDS -> Grant -> ASSIGNS -> Role
Grant -> COVERS -> Scope                  Acting role -> DELEGATED_FROM -> Role
Ticket -> CITES -> Policy
```

## Reproduce the demo
- **DEMO-01, BLOCK:** Maya's grant expired before signing. The existence of a signature is not enough.
- **DEMO-02, ALLOW:** Lee's delegation is active at signing and scoped to the right lab. The JSON includes grant G-102 as evidence.
- **DEMO-07, ALLOW:** The same signer as DEMO-01 was within her authority under the older policy and date.
- The other cases cover wrong scope, self-approval, a premature policy reference, missing signature and conflicting policy versions.

## Inspect the store
`proofpath.rl` is a single-file Relate store containing only fictional records. The app opens it read-only. To regenerate a missing store, run `python proofpath.py --seed`; it refuses to overwrite an existing store. The JSON response at `/api/audit?ticket=DEMO-02` gives an agent the verdict, reason, source IDs and matching grant. The UI and API use the same live Cypher evidence. A production system would need trusted, versioned source ingestion, authenticated requesters, validated timestamps and stronger policy conflict rules. This prototype assumes its signed records are trusted; it does not verify cryptographic signatures.

## Tool disclosure
Relate Python client and embedded engine, Cypher, Python standard library, and HTML/CSS. ChatGPT was used materially to brainstorm, implement, test, document and prepare the demo. No existing project source was reused. No runtime generative AI call. No affiliation with or endorsement by Neo4j or a university is implied.
