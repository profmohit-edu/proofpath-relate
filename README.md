# ProofPath
A signed approval is not proof of authority. ProofPath traces authority at the time of signing using an embedded Relate graph.

## Try it
Use Python 3.9+ on a platform supported by the pinned Relate wheel.
```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python proofpath.py --test
python proofpath.py
```
On Windows, activate with `.venv\Scripts\activate` if available. Open http://127.0.0.1:8765. No model, API key, separate database server, or internet connection is needed once the dependency is installed. To regenerate a missing store, use `python proofpath.py --seed`. The command refuses to overwrite an existing store.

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
- Compare the synthetic signature-only baseline: six cases have a signature, but only two have sufficient evidence to allow; the other four require a block or review. This is a fixture comparison, not a real-world performance estimate.

## Inspect the store
`proofpath.rl` is a single-file Relate store containing only fictional records. The app opens it read-only. The JSON response at `/api/audit?ticket=DEMO-02` gives an agent the verdict, reason, source IDs and matching grant. The UI and API use the same live Cypher evidence. A production system would need trusted, versioned source ingestion, authenticated requesters, validated timestamps and stronger policy conflict rules. This prototype assumes its signed records are trusted; it does not verify cryptographic signatures.

## Tool disclosure
Relate Python client and embedded engine, Cypher, Python standard library, and HTML/CSS. ChatGPT was used materially to brainstorm, implement, test, document and prepare the demo. No existing project source was reused. No runtime generative AI call. No affiliation with or endorsement by Neo4j or a university is implied.
