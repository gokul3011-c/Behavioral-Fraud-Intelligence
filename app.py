import json
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import networkx as nx
import engine as e

st.set_page_config(page_title='Behavioral Fraud Intelligence V3.1', page_icon='🛡️', layout='wide', initial_sidebar_state='expanded')

# Presentation-only styling. The fraud engine, calculations, persistence and workflows
# below remain unchanged from the supplied V3.1 source.
st.markdown("""<style>
:root { --bfi-bg:#071426; --bfi-panel:#0d2038; --bfi-panel-2:#102844; --bfi-border:#1d3b5c;
        --bfi-blue:#1687f8; --bfi-text:#e8f1fb; --bfi-muted:#9bb0c8; }
.stApp { background: radial-gradient(ellipse at 12% 0%, #102b4a 0%, #071426 48%, #050e1b 100%); color:var(--bfi-text); }
[data-testid="stHeader"] { background:rgba(5,14,27,.86); }
.block-container { max-width:1600px; padding-top:1.2rem; padding-bottom:2.4rem; }
[data-testid="stSidebar"] { background:linear-gradient(180deg,#0b1c31 0%,#071426 100%); border-right:1px solid #1b3653; }
[data-testid="stSidebar"] > div:first-child { padding-top:1.2rem; }
.hero { position:relative; overflow:hidden; padding:1.45rem 1.7rem; border:1px solid #24496f; border-radius:18px;
        background:linear-gradient(112deg,rgba(10,45,75,.98),rgba(19,39,83,.98));
        box-shadow:0 14px 40px rgba(0,0,0,.22); margin-bottom:1rem; }
.hero:after { content:""; position:absolute; width:280px; height:280px; right:-70px; top:-150px; border-radius:50%;
             background:rgba(22,135,248,.13); filter:blur(3px); }
.hero-kicker { color:#80c7ff; text-transform:uppercase; letter-spacing:.16em; font-size:.72rem; font-weight:750; }
.hero h1 { margin:.25rem 0 .25rem; color:#f7fbff; font-size:clamp(1.7rem,3vw,2.55rem); font-weight:800; letter-spacing:-.035em; }
.hero p { margin:0; color:#bfd1e5; font-size:.96rem; }
.hero-meta { display:flex; gap:.55rem; flex-wrap:wrap; margin-top:1rem; }
.hero-pill { border:1px solid #315b82; border-radius:999px; padding:.32rem .72rem; color:#d6eaff; background:rgba(5,20,37,.38); font-size:.78rem; }
.section-eyebrow { color:#71c5ff; font-size:.72rem; font-weight:750; letter-spacing:.13em; text-transform:uppercase; margin-bottom:.2rem; }
.small-muted { color:var(--bfi-muted); font-size:.85rem; }
[data-testid="stMetric"] { background:linear-gradient(145deg,#102b49,#0b1e34); border:1px solid #1d4569; border-radius:14px; padding:1rem 1.05rem; box-shadow:0 8px 22px rgba(0,0,0,.15); }
[data-testid="stMetricLabel"] { color:#a9c2dc; font-weight:600; }
[data-testid="stMetricValue"] { color:#f3f8ff; font-weight:800; }
[data-testid="stMetricDelta"] { color:#7dd3fc; }
.stTabs [data-baseweb="tab-list"] { gap:.35rem; background:#091a2d; border:1px solid #1b3857; border-radius:13px; padding:.35rem; }
.stTabs [data-baseweb="tab"] { border-radius:9px; color:#a9bfd6; padding:.55rem .9rem; }
.stTabs [aria-selected="true"] { background:#126fd0 !important; color:white !important; }
.stTabs [data-baseweb="tab-highlight"] { background:transparent; }
[data-testid="stVerticalBlockBorderWrapper"] { border-color:#1c3a59 !important; }
[data-testid="stDataFrame"], [data-testid="stTable"] { border:1px solid #1d3b5c; border-radius:11px; overflow:hidden; }
.stButton > button, .stDownloadButton > button { border-radius:10px; border:1px solid #2688e8; font-weight:700; min-height:2.65rem; }
.stButton > button[kind="primary"] { background:linear-gradient(100deg,#0878e8,#1760cf); color:white; box-shadow:0 6px 18px rgba(13,112,220,.22); }
.stButton > button:hover, .stDownloadButton > button:hover { border-color:#72c5ff; color:#fff; }
[data-baseweb="input"] input, [data-baseweb="select"] > div, [data-baseweb="textarea"] textarea { background:#0b1d32 !important; border-color:#294968 !important; }
[data-testid="stExpander"] { border:1px solid #244462; border-radius:12px; background:rgba(12,31,52,.55); }
[data-testid="stAlert"] { border-radius:11px; }
hr { border-color:#1b3857; }
@media (max-width: 800px) { .block-container { padding-left:1rem; padding-right:1rem; } .hero { padding:1.1rem; } }
</style>""", unsafe_allow_html=True)

st.markdown('''<div class="hero">
  <div class="hero-kicker">Team War Lords · Virtusa Jatayu Stage 2</div>
  <h1>🛡️ Behavioral Fraud Intelligence <span style="color:#79c6ff">V3.1</span></h1>
  <p>Behaviour-led transaction monitoring, explainable risk scoring and analyst-centred investigation.</p>
  <div class="hero-meta"><span class="hero-pill">● Synthetic-data proof of concept</span><span class="hero-pill">Human review in the loop</span><span class="hero-pill">SQLite case records</span></div>
</div>''', unsafe_allow_html=True)
st.caption("Risk scores are investigation-priority indicators, not probabilities of fraud. All customer histories and watchlist indicators in this POC are synthetic.")

with st.sidebar:
    st.markdown('### 🧪 Transaction simulator')
    st.caption('Create a synthetic transaction and inspect the evidence.')
    scenario=st.selectbox('Choose scenario',list(e.SCENARIOS))
    t=dict(e.SCENARIOS[scenario])
    with st.expander('Customize transaction',expanded=scenario=='Custom'):
        t['account']=st.selectbox('Customer account',sorted(e.BASE),index=sorted(e.BASE).index(t['account']))
        t['amount']=st.number_input('Amount (INR)',min_value=1.0,value=float(t['amount']),step=500.0)
        t['frequency']=st.number_input('Transactions in last hour',1,1000,int(t['frequency']), help='Count of transactions in the last 60 minutes. This field alone does not tell us their individual amounts.')
        t['device']=st.text_input('Device ID',str(t['device']))
        t['country']=st.text_input('Country code',str(t['country'])).upper()
        t['ip']=st.text_input('IP address',str(t['ip']))
        t['recipient']=st.text_input('Beneficiary ID',str(t['recipient']))
        t['hour']=st.slider('Transaction hour',0,23,int(t.get('hour',14)))
    st.caption('All accounts, history and watchlist indicators are synthetic.')
    if st.button('Analyze transaction',type='primary',use_container_width=True):
        try: st.session_state.selected=e.submit(t); st.session_state.pop('case_picker',None); st.success('Transaction analyzed and stored.')
        except Exception as ex: st.error(str(ex))

rows=e.cases()
if not rows:
    st.info('Choose a scenario in the sidebar and click **Analyze transaction** to populate the dashboard.')
    st.stop()
parsed=[(x,json.loads(x['transaction_json']),json.loads(x['result_json']),json.loads(x['report_json'])) for x in rows]
df=pd.DataFrame([{'Case ID':x['id'],'Account':t['account'],'Amount (INR)':t['amount'],'Risk':r['risk'],'Level':r['level'],'Status':x['status'],'Created':x['created']} for x,t,r,_ in parsed])
selected=st.session_state.get('selected',rows[0]['id'])
if selected not in [x['id'] for x in rows]: selected=rows[0]['id']
tabs=st.tabs(['Overview','Transactions & simulation','Investigation','Network intelligence','Transaction burst analysis','Model evaluation','Case management'])
with tabs[0]:
    c1,c2,c3,c4=st.columns(4)
    c1.metric('Transactions',len(rows)); c2.metric('High-risk cases',int(df.Level.isin(['High','Critical']).sum())); c3.metric('Pending review',int((df.Status=='Pending').sum())); c4.metric('Reviewed',int((df.Status!='Pending').sum()))
    left,right=st.columns([1.4,1])
    with left:
        st.subheader('📊 Risk distribution'); counts=df.Level.value_counts().reindex(['Low','Medium','High','Critical'],fill_value=0).rename_axis('Risk level').reset_index(name='Cases')
        st.plotly_chart(px.bar(counts,x='Risk level',y='Cases',color='Risk level',color_discrete_map={'Low':'#16a34a','Medium':'#d97706','High':'#dc2626'}),use_container_width=True)
    with right:
        st.subheader('🗂️ Case status'); status=df.Status.value_counts().rename_axis('Status').reset_index(name='Cases')
        st.plotly_chart(px.pie(status,names='Status',values='Cases',hole=.55),use_container_width=True)
    st.subheader('🧾 Recent transactions'); st.dataframe(df.head(10),use_container_width=True,hide_index=True)
with tabs[1]:
    st.subheader('🔎 Transaction monitoring')
    level=st.multiselect('Filter risk level',['Low','Medium','High','Critical'],default=['Low','Medium','High','Critical'])
    status_filter=st.multiselect('Filter status',sorted(df.Status.unique()),default=sorted(df.Status.unique()))
    st.dataframe(df[df.Level.isin(level)&df.Status.isin(status_filter)],use_container_width=True,hide_index=True)
    selected=st.selectbox('Select a case to inspect',[x['id'] for x in rows],index=[x['id'] for x in rows].index(selected),key='case_picker')
    st.session_state.selected=selected
    x=next(x for x in rows if x['id']==selected); t=json.loads(x['transaction_json']); r=json.loads(x['result_json'])
    a,b=st.columns([1,1.4])
    with a:
        st.metric('Risk score',f"{r['risk']:.1f}/100"); st.write('Risk level: **'+r['level']+'**')
        fig=go.Figure(go.Indicator(mode='gauge+number',value=r['risk'],gauge={'axis':{'range':[0,100]},'bar':{'color':'#dc2626' if r['risk']>=70 else '#d97706' if r['risk']>=35 else '#16a34a'},'steps':[{'range':[0,35],'color':'#dcfce7'},{'range':[35,70],'color':'#fef3c7'},{'range':[70,100],'color':'#fee2e2'}]})); fig.update_layout(height=260,margin=dict(t=25,b=5,l=15,r=15)); st.plotly_chart(fig,use_container_width=True)
    with b:
        st.subheader('🧠 Explainable risk contributions')
        contrib=pd.DataFrame({'Signal':list(r['contributions']),'Weighted points':list(r['contributions'].values()),'Raw signal (0–100)':[r['signals'][k] for k in r['contributions']]})
        st.dataframe(contrib,use_container_width=True,hide_index=True)
        st.write(f"Base score: {r['base_risk']:.2f} · Rule minimum: {r['rule_floor']} · Final: {r['risk']:.2f}")
        for rule in r['rules']: st.warning(f"{rule['reason']} — minimum {rule['floor']}")
        st.caption('Final = maximum of base score and applicable rule minimum. Not a fraud probability.')
        st.json(t)
    st.subheader('📈 Customer historical spending')
    hist=e.H[e.H.account==t['account']].reset_index(drop=True).copy(); hist['Transaction number']=hist.index+1
    chart=px.line(hist,x='Transaction number',y='amount',labels={'amount':'Amount (INR)'})
    chart.add_hline(y=r['baseline'],line_dash='dash',annotation_text='Historical median')
    chart.add_hline(y=t['amount'],line_color='red',annotation_text='Current transaction')
    st.plotly_chart(chart,use_container_width=True)
with tabs[2]:
    x=next(x for x in rows if x['id']==selected); t=json.loads(x['transaction_json']); r=json.loads(x['result_json']); report=json.loads(x['report_json'])
    st.subheader('🕵️ Investigation workspace')
    st.info('This version uses a bounded, rule-driven tool planner. It is not yet an LLM-powered autonomous agent.')
    st.write('**Selected tools:** '+', '.join(report['tools']))
    for i,step in enumerate(report['steps'],1):
        st.markdown(f"**{i}. {step['tool']}** — {step['purpose']}  ")
        st.caption('Status: '+step['status'])
    st.subheader('Evidence collected')
    for item in report['evidence']: st.markdown('- '+item)
    st.success('Recommendation: '+report['recommendation'])
    st.caption(report['limitation'])
    payload={'case_id':selected,'transaction':t,'risk_result':r,'investigation':report,'current_status':x['status']}
    st.download_button('Download investigation JSON',json.dumps(payload,indent=2),file_name=f'investigation_{selected}.json',mime='application/json')
with tabs[3]:
    x=next(x for x in rows if x['id']==selected); t=json.loads(x['transaction_json']); g=e.graph(t)
    st.subheader('🕸️ Focused account relationship graph')
    st.caption('Showing entities connected to the selected account, device, IP and beneficiary. Shared entities are indicators, not proof of wrongdoing.')
    pos=nx.spring_layout(g,seed=42,k=0.9); edge_x=[]; edge_y=[]
    for u,v in g.edges: edge_x += [pos[u][0],pos[v][0],None]; edge_y += [pos[u][1],pos[v][1],None]
    edge=go.Scatter(x=edge_x,y=edge_y,mode='lines',line=dict(width=1.5,color='#64748b'),hoverinfo='none')
    colors={'account':'#2563eb','device':'#d97706','ip':'#0d9488','recipient':'#dc2626'}
    node_x=[]; node_y=[]; labels=[]; node_colors=[]; sizes=[]
    for n in g.nodes:
        kind=g.nodes[n].get('kind','account'); node_x.append(pos[n][0]); node_y.append(pos[n][1]); labels.append(n.replace(':','\n'))
        node_colors.append(colors.get(kind,'#64748b')); sizes.append(25 if n=='account:'+t['account'] else 17)
    nodes=go.Scatter(x=node_x,y=node_y,mode='markers+text',text=labels,textposition='top center',hovertext=list(g.nodes),hoverinfo='text',marker=dict(size=sizes,color=node_colors,line=dict(width=1,color='white')))
    fig=go.Figure([edge,nodes]); fig.update_layout(height=550,showlegend=False,margin=dict(l=10,r=10,t=20,b=10),xaxis=dict(visible=False),yaxis=dict(visible=False))
    st.plotly_chart(fig,use_container_width=True)
    st.write('**Connected accounts:**',', '.join(json.loads(x['result_json'])['linked_accounts']) or 'No linked accounts identified')
with tabs[4]:
    st.subheader('⚡ Transaction velocity & pattern analysis')
    st.caption('Use this when a customer makes several transfers in a short period. Different amounts and different beneficiaries are supported.')
    st.info('The transaction simulator frequency field is only a count. To detect patterns across different amounts, enter the individual transactions below.')
    default_rows=pd.DataFrame([
      {'Minute':2,'Amount (INR)':1700.0,'Beneficiary':'R001'},
      {'Minute':7,'Amount (INR)':2300.0,'Beneficiary':'R002'},
      {'Minute':12,'Amount (INR)':4500.0,'Beneficiary':'R001'},
      {'Minute':19,'Amount (INR)':1250.0,'Beneficiary':'R003'},
      {'Minute':25,'Amount (INR)':8000.0,'Beneficiary':'R004'},
      {'Minute':39,'Amount (INR)':3700.0,'Beneficiary':'R002'},
      {'Minute':51,'Amount (INR)':6500.0,'Beneficiary':'R005'},
    ])
    st.write("**Enter the customer transactions in one 60-minute window**")
    edited=st.data_editor(default_rows,num_rows='dynamic',use_container_width=True,key='burst_editor',column_config={
      'Minute':st.column_config.NumberColumn('Minute in window',min_value=0,max_value=59,step=1,help='0 to 59'),
      'Amount (INR)':st.column_config.NumberColumn('Amount (INR)',min_value=0.01,format='₹%.2f'),
      'Beneficiary':st.column_config.TextColumn('Beneficiary ID')})
    c1,c2=st.columns(2)
    with c1: baseline_count=st.number_input('Customer usual transactions/hour',min_value=0.0,value=3.0,step=1.0,help="Use the customer historical hourly average.")
    with c2: baseline_total=st.number_input('Customer usual total/hour (INR)',min_value=0.0,value=6000.0,step=500.0,help="Use the customer historical hourly total.")
    if st.button('Analyze transaction pattern',type='primary'):
      st.session_state.pop('burst_result',None)
      try:
        records=[{'minute':int(row['Minute']),'amount':float(row['Amount (INR)']),'beneficiary':str(row['Beneficiary'])} for _,row in edited.iterrows()]
        burst=e.analyze_burst(records,baseline_count,baseline_total)
        st.session_state.burst_result=burst
      except Exception as ex: st.error(str(ex))
    if st.session_state.get('burst_result'):
      b=st.session_state.burst_result
      color='error' if b['severity']=='High' else 'warning' if b['severity'] in ('Review','Watch') else 'success'
      getattr(st,color)(f"Pattern assessment: {b['severity']}")
      m1,m2,m3,m4=st.columns(4)
      m1.metric('Transactions',b['count']); m2.metric('Total transferred',f"₹{b['total']:,.2f}")
      m3.metric('Unique beneficiaries',b['unique_beneficiaries']); m4.metric('Most in 5 minutes',b['max_transactions_in_5m'])
      m1,m2,m3=st.columns(3)
      m1.metric('Count vs usual',f"{b['frequency_ratio']}×" if b['frequency_ratio'] is not None else 'Baseline unavailable')
      m2.metric('Total vs usual',f"{b['total_ratio']}×" if b['total_ratio'] is not None else 'Baseline unavailable')
      m3.metric('Amount variation (CV)',f"{b['amount_cv']:.2f}")
      st.write(f"Peak 15-minute count: {b['max_transactions_in_15m']} · Pattern escalation floor: {b['risk_floor']} (separate from individual case score)")
      st.write('**Why it was flagged**')
      for flag in b['flags']: st.markdown('- '+flag)
      st.caption(b['note'])
      st.download_button('Download pattern analysis JSON',json.dumps(b,indent=2),file_name='transaction_pattern_analysis.json',mime='application/json')

with tabs[5]:
    st.subheader('🧪 Synthetic holdout evaluation')
    ev=st.cache_data(e.evaluation)(); a,b,c,d=st.columns(4)
    a.metric('Precision',f"{ev['precision']:.3f}"); b.metric('Recall',f"{ev['recall']:.3f}"); c.metric('F1-score',f"{ev['f1']:.3f}"); d.metric('PR-AUC',f"{ev['average_precision']:.3f}")
    cm=pd.DataFrame(ev['confusion'],index=['Actual legitimate','Actual suspicious'],columns=['Predicted legitimate','Predicted suspicious'])
    st.subheader('Confusion matrix'); st.dataframe(cm,use_container_width=True)
    st.caption(f"{ev['n']} synthetic labelled examples. {ev['note']}")
with tabs[6]:
    st.subheader('📋 Case management and human review')
    st.dataframe(df,use_container_width=True,hide_index=True)
    x=next(x for x in rows if x['id']==selected)
    with st.form('review_form'):
        decision=st.selectbox('Analyst decision',['Confirmed','Dismissed','Escalated'])
        note=st.text_area('Review notes',placeholder='Explain the evidence considered and reason for the decision...')
        if st.form_submit_button('Save analyst decision',type='primary'):
            try: e.review(selected,decision,note); st.success('Decision saved to audit trail.'); st.rerun()
            except Exception as ex: st.error(str(ex))
    audit=e.audit(); st.subheader('Review audit trail')
    if audit.empty: st.info('No analyst decisions recorded yet.')
    else: st.dataframe(audit,use_container_width=True,hide_index=True)
    st.download_button('Export cases CSV',df.to_csv(index=False),file_name='fraud_cases.csv',mime='text/csv')
