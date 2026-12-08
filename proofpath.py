"""ProofPath: local, deterministic approval evidence for campus workflow agents."""
import argparse
import html
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import relate

STORE = Path(__file__).with_name('proofpath.rl')

SEED = """
CREATE (maya:Person {name:'Maya', id:'maya'}), (lee:Person {name:'Lee', id:'lee'}),
(ana:Person {name:'Ana', id:'ana'}), (head:Role {name:'Lab Supervisor'}),
(deputy:Role {name:'Acting Lab Supervisor'}),
(current:Policy {id:'LAB-2', effective:20261201, separateRequester:true}),
(legacy:Policy {id:'LAB-1', effective:20261101, separateRequester:false}),
(lab:Scope {name:'Electronics Lab'}), (other:Scope {name:'Robotics Lab'}),
(g1:Grant {id:'G-101', start:20261101, end:20261203}),
(g2:Grant {id:'G-102', start:20261203, end:20261231}),
(g3:Grant {id:'G-103', start:20261201, end:20261231}),
(g4:Grant {id:'G-104', start:20261203, end:20261231}),
(q1:Ticket {id:'DEMO-01', title:'Expired delegation', requester:'ana', signed:20261205}),
(q2:Ticket {id:'DEMO-02', title:'Valid delegated approval', requester:'ana', signed:20261205}),
(q3:Ticket {id:'DEMO-03', title:'Wrong lab', requester:'ana', signed:20261205}),
(q4:Ticket {id:'DEMO-04', title:'Self-approval', requester:'ana', signed:20261205}),
(q5:Ticket {id:'DEMO-05', title:'Wrong policy version', requester:'ana', signed:20261130}),
(q6:Ticket {id:'DEMO-06', title:'Approval evidence missing', requester:'ana', signed:20261205}),
(q7:Ticket {id:'DEMO-07', title:'Legacy policy at signing', requester:'ana', signed:20261130}),
(q8:Ticket {id:'DEMO-08', title:'Ambiguous active policy versions', requester:'ana', signed:20261205}),
(dup:Policy {id:'LAB-2B', effective:20261201, separateRequester:true}),
(z:Scope {name:'Materials Lab'}),
(current)-[:GOVERNS]->(lab), (legacy)-[:GOVERNS]->(lab),
(current)-[:GOVERNS]->(z), (dup)-[:GOVERNS]->(z),
(current)-[:REQUIRES]->(head), (dup)-[:REQUIRES]->(head), (legacy)-[:REQUIRES]->(head),
(deputy)-[:DELEGATED_FROM]->(head),
(maya)-[:HOLDS]->(g1), (g1)-[:ASSIGNS]->(deputy), (g1)-[:COVERS]->(lab),
(lee)-[:HOLDS]->(g2), (g2)-[:ASSIGNS]->(deputy), (g2)-[:COVERS]->(lab),
(lee)-[:HOLDS]->(g3), (g3)-[:ASSIGNS]->(head), (g3)-[:COVERS]->(other),
(ana)-[:HOLDS]->(g4), (g4)-[:ASSIGNS]->(head), (g4)-[:COVERS]->(lab),
(q1)-[:AT]->(lab), (q2)-[:AT]->(lab), (q3)-[:AT]->(lab), (q4)-[:AT]->(lab),
(q5)-[:AT]->(lab), (q6)-[:AT]->(lab), (q7)-[:AT]->(lab), (q8)-[:AT]->(z),
(q1)-[:SIGNED_BY]->(maya), (q2)-[:SIGNED_BY]->(lee), (q3)-[:SIGNED_BY]->(lee),
(q4)-[:SIGNED_BY]->(ana), (q5)-[:SIGNED_BY]->(maya), (q7)-[:SIGNED_BY]->(maya),
(q1)-[:CITES]->(current), (q2)-[:CITES]->(current), (q3)-[:CITES]->(current),
(q4)-[:CITES]->(current), (q5)-[:CITES]->(current), (q7)-[:CITES]->(legacy),
(q8)-[:CITES]->(current)
"""
# Scope mismatch fixture removes the valid grant by assigning a different signer.
WRONG_SCOPE = """
MATCH (t:Ticket {id:'DEMO-03'})-[s:SIGNED_BY]->(:Person {id:'lee'}),
      (g:Grant {id:'G-103'})
DELETE s
CREATE (p:Person {id:'dev', name:'Dev'})-[:HOLDS]->(g), (t)-[:SIGNED_BY]->(p)
"""
EVIDENCE = """
MATCH (t:Ticket {id:$ticket})-[:AT]->(scope:Scope)
OPTIONAL MATCH (t)-[:SIGNED_BY]->(s:Person)
OPTIONAL MATCH (t)-[:CITES]->(c:Policy)
RETURN t.id AS ticket, t.title AS title, t.requester AS requester, t.signed AS signed,
       scope.name AS scope, s.id AS signer_id, s.name AS signer, c.id AS cited
"""
POLICY = """
MATCH (:Ticket {id:$ticket})-[:AT]->(:Scope)<-[:GOVERNS]-(p:Policy)-[:REQUIRES]->(r:Role)
WHERE p.effective <= $signed
RETURN p.id AS policy, p.effective AS effective, p.separateRequester AS separate, r.name AS role
ORDER BY effective DESC, policy
"""
GRANTS = """
MATCH (:Ticket {id:$ticket})-[:SIGNED_BY]->(:Person)-[:HOLDS]->(g:Grant)-[:ASSIGNS]->(r:Role)
MATCH (g)-[:COVERS]->(scope:Scope)
OPTIONAL MATCH (r)-[:DELEGATED_FROM]->(parent:Role)
RETURN g.id AS grant, g.start AS starts, g.end AS ends, r.name AS direct,
       parent.name AS delegated_from, scope.name AS scope
ORDER BY grant
"""
CASES = [('DEMO-01','Expired delegation'), ('DEMO-02','Valid delegated approval'),
 ('DEMO-03','Wrong lab'), ('DEMO-04','Self-approval'), ('DEMO-05','Wrong policy version'),
 ('DEMO-06','Missing evidence'), ('DEMO-07','Historical policy'), ('DEMO-08','Policy ambiguity')]

def rows(db, query, params=None):
    return [dict(row) for row in db.execute(query, params).fetchall()]

def seed(path=':memory:'):
    db = relate.connect(str(path))
    db.execute(SEED)
    db.execute(WRONG_SCOPE)
    return db

def audit(db, ticket):
    found = rows(db, EVIDENCE, {'ticket':ticket})
    if not found:
        raise KeyError(ticket)
    record = found[0]
    policies = rows(db, POLICY, {'ticket':ticket, 'signed':record['signed']})
    grants = rows(db, GRANTS, {'ticket':ticket})
    policy = policies[0] if policies else None
    result = dict(record, matched_policy=policy, grants=grants)
    def finish(status, reason, proof=None):
        return dict(result, verdict=status, reason=reason, proof=proof)
    if len(found) != 1 or not policy or sum(p['effective'] == policy['effective'] for p in policies) != 1:
        return finish('REVIEW', 'The approval or applicable policy is missing or ambiguous.')
    if not record['signer_id'] or not record['cited']:
        return finish('REVIEW', 'The signature or cited policy is missing.')
    if policy['policy'] != record['cited']:
        return finish('BLOCK', 'The cited policy was not in force when the approval was signed.')
    if policy['separate'] and record['signer_id'] == record['requester']:
        return finish('BLOCK', 'The policy does not permit self-approval.')
    matching = [g for g in grants if g['scope'] == record['scope']
                and policy['role'] in (g['direct'], g['delegated_from'])]
    for g in matching:
        if g['starts'] <= record['signed'] < g['ends']:
            return finish('ALLOW', 'A matching grant was active at signing.', g)
    if matching:
        return finish('BLOCK', 'The matching grant was not active at signing.')
    return finish('BLOCK', 'No grant connects the signer to the required role in this lab.')

def page(result):
    def e(x):
        return html.escape(str(x or '—'))
    p = result['matched_policy'] or {}
    options = ''.join('<option value="%s"%s>%s</option>' % (i,' selected' if i==result['ticket'] else '',e(t)) for i,t in CASES)
    grantrows = ''.join('<tr>'+''.join('<td>'+e(g[k])+'</td>' for k in ('grant','scope','direct','delegated_from','starts','ends'))+'</tr>' for g in result['grants'])
    grantrows = grantrows or '<tr><td colspan="6">No signer grants found.</td></tr>'
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ProofPath · Approval evidence</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#101723;color:#e7eef8;font:16px system-ui}}main{{max-width:940px;margin:0 auto;padding:42px 20px}}h1{{font-size:clamp(2.4rem,7vw,4.2rem);margin:0}}p{{line-height:1.5}}.k{{color:#9edfcc;letter-spacing:.16em;font-size:.76rem;font-weight:800}}form{{margin:28px 0}}select,button{{padding:10px 12px;font:inherit;border-radius:8px;border:1px solid #88a3be;background:#172536;color:#fff}}button{{cursor:pointer}}.card{{background:#192637;border:1px solid #3b5065;padding:20px;border-radius:14px;margin:16px 0}}.BLOCK{{color:#ffadb0}}.ALLOW{{color:#95f2ca}}.REVIEW{{color:#ffe19c}}h2{{margin:0}}.row{{display:flex;flex-wrap:wrap;gap:12px}}.chip{{background:#0f1925;padding:10px;border-radius:8px}}.overflow{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:.87rem}}th,td{{text-align:left;border-bottom:1px solid #43556a;padding:8px}}a{{color:#a7d6ff}}small{{color:#c0cede}}
</style><main><div class="k">LOCAL APPROVAL AUDIT · SYNTHETIC CAMPUS</div><h1>ProofPath</h1>
<p>A signature tells you who signed. An evidence path tells you whether they had authority.</p>
<form action="/"><label for="ticket">Try a case: </label><select id="ticket" name="ticket">{options}</select> <button>Trace approval</button></form>
<section class="card"><h2 class="{e(result['verdict'])}">{e(result['verdict'])} · {e(result['title'])}</h2><p>{e(result['reason'])}</p>
<div class="row"><div class="chip">Signer: {e(result['signer'])}</div><div class="chip">Required role: {e(p.get('role'))}</div><div class="chip">Scope: {e(result['scope'])}</div><div class="chip">Signed: {e(result['signed'])}</div><div class="chip">Cited → applicable: {e(result['cited'])} → {e(p.get('policy'))}</div></div></section>
<section class="card overflow"><h2>Signer grant paths</h2><p><small>Dates use YYYYMMDD. End date is exclusive.</small></p><table><thead><tr><th>Grant</th><th>Scope</th><th>Assigned role</th><th>Delegated from</th><th>Start</th><th>End</th></tr></thead><tbody>{grantrows}</tbody></table></section>
<p><a href="/api/audit?ticket={e(result['ticket'])}">Machine-readable evidence (JSON)</a> · Relate + Cypher · No action is executed</p></main></html>"""

class App(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        ticket = parse_qs(url.query).get('ticket',['DEMO-01'])[0]
        if url.path not in ('/', '/api/audit'):
            self.send_error(404)
            return
        db = relate.connect(str(STORE), read_only=True)
        try:
            result = audit(db,ticket)
        except KeyError:
            self.send_error(404, 'Unknown synthetic ticket')
            return
        finally:
            db.close()
        api = url.path == '/api/audit'
        data = (json.dumps(result,indent=2) if api else page(result)).encode()
        self.send_response(200)
        self.send_header('Content-Type',('application/json' if api else 'text/html')+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(data)

def self_test():
    db = relate.connect(str(STORE), read_only=True)
    try:
        expected = [('BLOCK','not active'),('ALLOW','active at signing'),('BLOCK','No grant'),
                    ('BLOCK','self-approval'),('BLOCK','not in force'),('REVIEW','missing'),
                    ('ALLOW','active at signing'),('REVIEW','ambiguous')]
        for (ticket,_),(verdict, reason) in zip(CASES,expected):
            r = audit(db,ticket)
            assert r['verdict']==verdict and reason in r['reason'], r
            if verdict=='ALLOW':
                assert r['proof'] and r['proof']['scope']==r['scope'],r
            else:
                assert r['proof'] is None,r
            print(ticket,verdict,r['reason'])
    finally:
        db.close()

if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--test',action='store_true')
    p.add_argument('--seed',action='store_true',help='Build a new persistent store; refuses to overwrite')
    p.add_argument('--port',type=int,default=8765)
    args=p.parse_args()
    if args.seed:
        if STORE.exists():
            p.error(f'{STORE.name} already exists; refusing to overwrite')
        seed(STORE).close()
        print(f'Created {STORE.name}')
    elif not STORE.is_file():
        p.error('Missing persistent store; run python proofpath.py --seed')
    elif args.test:
        self_test()
    else:
        print(f'ProofPath: http://127.0.0.1:{args.port}',flush=True)
        ThreadingHTTPServer(('127.0.0.1',args.port),App).serve_forever()

