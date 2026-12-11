"""Behavioral Fraud Intelligence V2 - synthetic educational POC.

Risk scores are heuristic indices, not calibrated fraud probabilities.
All customer and transaction data generated here are synthetic.
"""
from __future__ import annotations
import json, os, sqlite3, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
import numpy as np
import pandas as pd
import networkx as nx
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, precision_score, recall_score, f1_score, average_precision_score

DB = os.environ.get('FRAUD_DB', 'fraud_v3.db')
WEIGHTS = {'anomaly': .25, 'amount': .20, 'frequency': .15, 'context': .20, 'network': .20}


def history() -> pd.DataFrame:
    rng = np.random.default_rng(42); rows=[]
    for i in range(30):
        account=f'A{i:03}'
        for j in range(40):
            rows.append(dict(account=account, amount=round(float(rng.lognormal(7.45+(i%4)*.12,.32)),2),
                frequency=int(rng.integers(1,4)), device=f'D{i:03}', country='IN',
                ip=f'10.0.0.{i+1}', recipient=f'R{int(rng.integers(1,20)):03}', hour=int(rng.integers(7,23))))
    return pd.DataFrame(rows)

H = history()
BASE = H.groupby('account').amount.median().to_dict()
KNOWN_DEVICES = H.groupby('account').device.apply(set).to_dict()
FREQ = H.groupby('account').frequency.median().to_dict()
KNOWN_IPS = H.groupby('account').ip.apply(set).to_dict()
KNOWN_RECIPIENTS = H.groupby('account').recipient.apply(set).to_dict()
KNOWN_COUNTRIES = H.groupby('account').country.apply(set).to_dict()

SCENARIOS = {
 'Normal purchase': dict(account='A000', amount=BASE['A000']*1.05, frequency=2, device='D000', country='IN', ip='10.0.0.1', recipient='R001', hour=14),
 'Large legitimate purchase': dict(account='A000', amount=BASE['A000']*2.0, frequency=1, device='D000', country='IN', ip='10.0.0.1', recipient='R001', hour=15),
 'Travel abroad': dict(account='A000', amount=BASE['A000']*1.4, frequency=2, device='D000', country='US', ip='172.16.0.8', recipient='R002', hour=10),
 'Unusual spending burst': dict(account='A000', amount=BASE['A000']*3.5, frequency=10, device='D000', country='IN', ip='10.0.0.1', recipient='R003', hour=2),
 'Potential account takeover': dict(account='A000', amount=BASE['A000']*8, frequency=12, device='D999', country='US', ip='10.0.0.2', recipient='RISK001', hour=3),
 'Suspicious beneficiary': dict(account='A000', amount=BASE['A000']*4.5, frequency=5, device='D000', country='IN', ip='10.0.0.1', recipient='RISK001', hour=12),
 'Custom': dict(account='A000', amount=BASE['A000'], frequency=2, device='D000', country='IN', ip='10.0.0.1', recipient='R001', hour=14),
}

# Fit on historical behavioural features; training data is synthetic and benign.
def _feature_vector(t: dict) -> list[float]:
    acct=t['account']; baseline=BASE.get(acct, float('nan'))
    if not np.isfinite(baseline): raise ValueError('Unknown account. Choose an account with a synthetic history.')
    return [float(t['amount'])/baseline, float(t['frequency']), int(t['device'] not in KNOWN_DEVICES[acct]),
            int(t['country'] not in KNOWN_COUNTRIES[acct]), int(int(t.get('hour',14)) in range(0,6))]

TRAIN=[]
for rec in H.to_dict('records'):
    TRAIN.append([rec['amount']/BASE[rec['account']],rec['frequency'],0,0,int(rec['hour'] in range(0,6))])
MODEL=IsolationForest(n_estimators=160, contamination=.04, random_state=42).fit(np.asarray(TRAIN))
TRAIN_SCORES=-MODEL.score_samples(np.asarray(TRAIN))
SCORE_P50=float(np.quantile(TRAIN_SCORES,.50)); SCORE_P99=float(np.quantile(TRAIN_SCORES,.99))


def validate(t: dict) -> dict:
    required=['account','amount','frequency','device','country','ip','recipient']
    missing=[k for k in required if k not in t]
    if missing: raise ValueError('Missing fields: '+', '.join(missing))
    out=dict(t); out['amount']=float(out['amount']); out['frequency']=int(out['frequency']); out['hour']=int(out.get('hour',14))
    if not np.isfinite(out['amount']) or out['amount']<=0: raise ValueError('Amount must be a positive finite number.')
    if not 1<=out['frequency']<=1000: raise ValueError('Frequency must be between 1 and 1000.')
    if not 0<=out['hour']<=23: raise ValueError('Hour must be between 0 and 23.')
    if out['account'] not in BASE: raise ValueError('Unknown account; choose A000–A029.')
    for k in ['device','country','ip','recipient']:
        if not str(out[k]).strip() or len(str(out[k]))>64: raise ValueError(f'{k} must contain 1–64 characters.')
    out['country']=str(out['country']).upper()
    return out


def graph(t: dict) -> nx.Graph:
    g=nx.Graph()
    # Keep a small, relevant ego network instead of rendering the entire synthetic universe.
    acct=t['account']; g.add_node('account:'+acct, kind='account')
    relevant=H[(H.account==acct) | (H.device==t['device']) | (H.ip==t['ip']) | (H.recipient==t['recipient'])]
    records=relevant.to_dict('records')+[t]
    for rec in records:
        an='account:'+rec['account']; g.add_node(an,kind='account')
        for key in ['device','ip','recipient']:
            node=key+':'+str(rec[key]); g.add_node(node,kind=key); g.add_edge(an,node,relation='uses' if key!='recipient' else 'pays')
    return g


def score(transaction: dict) -> dict:
    t=validate(transaction); acct=t['account']; ratio=t['amount']/BASE[acct]
    new_device=int(t['device'] not in KNOWN_DEVICES[acct]); foreign=int(t['country'] not in KNOWN_COUNTRIES[acct]); night=int(t['hour']<6)
    linked=set()
    for key in ['device','ip']:
        linked.update('account:'+x for x in H.loc[H[key]==t[key],'account'].unique() if x!=acct)
    linked_accounts=sorted(n for n in linked if n.startswith('account:'))
    watchlist=t['recipient']=='RISK001'
    vector=_feature_vector(t); raw=float(-MODEL.score_samples([vector])[0])
    anomaly=float(np.clip((raw-SCORE_P50)/max(.001,SCORE_P99-SCORE_P50)*100,0,100))
    # Smooth, bounded signals avoid making every unusual example automatically 100.
    signals={
      'anomaly': anomaly,
      'amount': float(np.clip((ratio-1)*18,0,100)),
      'frequency': float(np.clip((t['frequency']/FREQ[acct]-1.5)*25,0,100)),
      'context': float(min(100,35*new_device+35*foreign+20*night)),
      'network': float(min(100,45*bool(linked_accounts)+65*watchlist)),
    }
    contributions={k:round(signals[k]*WEIGHTS[k],2) for k in WEIGHTS}
    base_risk=round(float(sum(contributions.values())),2)
    new_recipient=t['recipient'] not in KNOWN_RECIPIENTS[acct]
    new_ip=t['ip'] not in KNOWN_IPS[acct]
    frequency_ratio=t['frequency']/FREQ[acct]
    rules=[]
    if new_device and foreign and (new_recipient or new_ip):
        rules.append(('Potential account takeover',95 if ratio>=6 else 85))
    if frequency_ratio>=5 and t['frequency']>=10:
        rules.append(('Extreme reported transaction frequency',75))
    if ratio>=20:
        rules.append(('Extreme individual amount deviation',75))
    if watchlist:
        rules.append(('Synthetic beneficiary watchlist match',95))
    floor=max((v for _,v in rules),default=0)
    risk=max(base_risk,floor)
    level='Critical' if risk>=90 else 'High' if risk>=70 else 'Medium' if risk>=35 else 'Low'
    return dict(risk=risk,level=level,base_risk=base_risk,rule_floor=floor,rules=[{'reason':k,'floor':v} for k,v in rules],frequency_ratio=round(frequency_ratio,2),new_recipient=new_recipient,new_ip=new_ip,signals={k:round(v,2) for k,v in signals.items()},contributions=contributions,
      ratio=round(ratio,2),linked_accounts=linked_accounts,new_device=bool(new_device),foreign=bool(foreign),night_activity=bool(night),
      watchlist=bool(watchlist),baseline=round(BASE[acct],2),model='V3 hybrid risk index: weighted signals + escalation rules')


def investigate(t: dict, r: dict) -> dict:
    """Bounded tool-planning workflow. This is not an LLM agent; tools are selected by explicit policy."""
    tools=['customer_history','risk_breakdown']; steps=[{'tool':'customer_history','status':'completed','purpose':'Compare transaction with account baseline'}]
    evidence=[f"Amount is {r['ratio']}× the account historical median of INR {r['baseline']:,.2f}.",
              f"Reported transaction frequency: {t['frequency']} per hour."]
    if r['new_device'] or r['foreign'] or r['night_activity']:
        tools.append('device_location_check'); steps.append({'tool':'device_location_check','status':'completed','purpose':'Check device, country and transaction timing'})
        evidence.append(f"New device: {r['new_device']}; unfamiliar country: {r['foreign']}; night-time activity: {r['night_activity']}.")
    if r['linked_accounts'] or r['watchlist']:
        tools.append('network_lookup'); steps.append({'tool':'network_lookup','status':'completed','purpose':'Find connected accounts and beneficiary indicators'})
        evidence.append(f"Linked accounts: {', '.join(r['linked_accounts']) or 'none identified'}; synthetic watchlist match: {r['watchlist']}.")
    steps.append({'tool':'risk_breakdown','status':'completed','purpose':'Explain weighted risk contributions'})
    top=max(r['contributions'],key=r['contributions'].get)
    evidence.append('Largest weighted risk contribution: '+top+'.')
    evidence.extend(f"Escalation: {rule['reason']} (minimum {rule['floor']})." for rule in r['rules'])
    evidence.append(f"Reported frequency is {r['frequency_ratio']}× historical median. New IP: {r['new_ip']}; new beneficiary: {r['new_recipient']}.")
    recommendation='Prioritize analyst investigation' if r['level'] in ('High','Critical') else 'Request contextual review' if r['level']=='Medium' else 'Continue monitoring'
    return dict(tools=tools,steps=steps,evidence=evidence,recommendation=recommendation,
      limitation='Synthetic evidence. A risk score is not proof of fraud. Final decisions require human review.')



def analyze_burst(transactions: list[dict], baseline_count: float, baseline_total: float) -> dict:
    """Analyze a sequence of transactions in a time window. Amounts may differ.

    Returns transparent behavioural indicators, not a fraud probability.
    Each transaction requires amount and beneficiary; optional minute (0..59).
    """
    if not transactions:
        raise ValueError('Add at least one transaction to analyze.')
    if len(transactions) > 500:
        raise ValueError('Analyze at most 500 transactions per window in this demo.')
    if not np.isfinite([baseline_count,baseline_total]).all() or baseline_count < 0 or baseline_total < 0:
        raise ValueError('Historical baselines cannot be negative.')
    clean=[]
    for i, item in enumerate(transactions, 1):
        try: amount=float(item['amount']); minute=int(item.get('minute', 0)); beneficiary=str(item.get('beneficiary','')).strip()
        except (KeyError, TypeError, ValueError): raise ValueError(f'Transaction {i}: enter a valid amount, minute and beneficiary.')
        if not np.isfinite(amount) or amount <= 0: raise ValueError(f'Transaction {i}: amount must be positive.')
        if not 0 <= minute <= 59: raise ValueError(f'Transaction {i}: minute must be 0–59.')
        if beneficiary.lower() in ('','nan','none','<na>') or len(beneficiary)>64: raise ValueError(f'Transaction {i}: beneficiary must contain 1–64 characters.')
        clean.append({'amount':amount,'minute':minute,'beneficiary':beneficiary})
    amounts=np.asarray([x['amount'] for x in clean],dtype=float)
    total=float(amounts.sum()); count=len(clean); unique_beneficiaries=len({x['beneficiary'] for x in clean})
    mean=float(amounts.mean()); median=float(np.median(amounts)); cv=float(amounts.std()/mean) if mean else 0.0
    sorted_minutes=sorted(x['minute'] for x in clean)
    max_5m=max((sum(1 for m in sorted_minutes if start <= m < start+5) for start in range(0,60)),default=0)
    frequency_ratio=(count/baseline_count) if baseline_count>0 else None
    total_ratio=(total/baseline_total) if baseline_total>0 else None
    repeated_amount_share=float(max(np.unique(amounts,return_counts=True)[1])/count)
    flags=[]
    if frequency_ratio is not None and frequency_ratio >= 3: flags.append("Transaction count is at least 3x the customer hourly baseline.")
    if total_ratio is not None and total_ratio >= 3: flags.append("Total transferred is at least 3x the customer hourly baseline.")
    if max_5m >= 5: flags.append('At least five transactions occurred within a five-minute window.')
    if unique_beneficiaries >= max(4, int(np.ceil(count*.7))): flags.append('Transfers are spread across many beneficiaries.')
    if repeated_amount_share >= .8 and count >= 5: flags.append('Most transfers repeat the same amount.')
    if not flags: flags.append('No configured burst rule was triggered; continue comparing with customer history.')
    # Simple transparent severity label based on number of independent triggered rules.
    severity='High' if len(flags)>=3 else 'Review' if len(flags)>=2 else 'Watch' if len(flags)==1 and not flags[0].startswith('No configured') else 'No alert'
    burst_floor=80 if frequency_ratio is not None and total_ratio is not None and frequency_ratio>=3 and total_ratio>=3 else 70 if frequency_ratio is not None and frequency_ratio>=5 else 0
    if burst_floor: severity='High'
    max_15m=max(sum(start<=m<start+15 for m in sorted_minutes) for start in range(60))
    return {'risk_floor':burst_floor,'max_transactions_in_15m':max_15m,'count':count,'total':round(total,2),'average_amount':round(mean,2),'median_amount':round(median,2),
      'amount_cv':round(cv,3),'unique_beneficiaries':unique_beneficiaries,'max_transactions_in_5m':max_5m,
      'repeated_amount_share':round(repeated_amount_share,3),'frequency_ratio':round(frequency_ratio,2) if frequency_ratio is not None else None,
      'total_ratio':round(total_ratio,2) if total_ratio is not None else None,'severity':severity,'flags':flags,
      'note':'Rule-based behavioural indicators for a synthetic POC. Different amounts are fully supported. A flag is not proof of fraud.'}


@contextmanager
def connect():
    c = sqlite3.connect(DB, timeout=30)
    try:
        c.row_factory = sqlite3.Row
        c.execute('CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, created TEXT, transaction_json TEXT, result_json TEXT, report_json TEXT, status TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS reviews (id INTEGER PRIMARY KEY, case_id TEXT, created TEXT, decision TEXT, note TEXT)')
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def submit(t):
    t=validate(t); r=score(t); report=investigate(t,r); cid=str(uuid.uuid4())[:12]
    with connect() as c: c.execute('INSERT INTO cases VALUES (?,?,?,?,?,?)',(cid,datetime.now(timezone.utc).isoformat(),json.dumps(t),json.dumps(r),json.dumps(report),'Pending'))
    return cid

def cases():
    with connect() as c: return [dict(x) for x in c.execute('SELECT * FROM cases ORDER BY created DESC')]

def review(cid,decision,note):
    if decision not in ['Confirmed','Dismissed','Escalated']: raise ValueError('Invalid decision')
    with connect() as c:
        if c.execute('UPDATE cases SET status=? WHERE id=?',(decision,cid)).rowcount!=1: raise ValueError('Unknown case')
        c.execute('INSERT INTO reviews(case_id,created,decision,note) VALUES (?,?,?,?)',(cid,datetime.now(timezone.utc).isoformat(),decision,str(note)[:2000]))

def audit():
    with connect() as c: return pd.read_sql_query('SELECT * FROM reviews ORDER BY id DESC',c)

def evaluation() -> dict:
    """Evaluate on a deterministic synthetic labelled holdout; not real-world performance."""
    samples=[]; labels=[]
    rng=np.random.default_rng(7)
    for _ in range(180):
        acct=f'A{int(rng.integers(0,30)):03}'
        if rng.random()<.5:
            t=dict(account=acct,amount=BASE[acct]*float(rng.uniform(.6,2.2)),frequency=int(rng.integers(1,5)),device=acct.replace('A','D'),country='IN',ip=f'10.0.0.{int(acct[1:])+1}',recipient='R003',hour=int(rng.integers(7,23))); label=0
        else:
            t=dict(account=acct,amount=BASE[acct]*float(rng.uniform(3.2,9)),frequency=int(rng.integers(7,16)),device='D999',country='US',ip='172.16.0.8',recipient='RISK001',hour=int(rng.integers(0,6))); label=1
        if _%5==0:
            t.update(device=acct.replace('A','D'),country='IN',ip=f'10.0.0.{int(acct[1:])+1}',recipient='R003',hour=14)
            t.update(amount=BASE[acct]*float(rng.uniform(1,2.5)),frequency=int(rng.integers(8,24)) if label else int(rng.integers(1,5)))
        elif _%5==1:
            t.update(recipient='R999',ip='203.0.113.50')
            if not label: t.update(country='US',frequency=2)
        samples.append(score(t)['risk']); labels.append(label)
    pred=[int(s>=70) for s in samples]
    return dict(precision=precision_score(labels,pred,zero_division=0),recall=recall_score(labels,pred,zero_division=0),
      f1=f1_score(labels,pred,zero_division=0),average_precision=average_precision_score(labels,samples),
      confusion=confusion_matrix(labels,pred).tolist(),n=len(labels),note='Synthetic labelled holdout generated from predefined scenarios; not evidence of production performance.')
