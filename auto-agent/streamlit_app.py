"""Local synthetic-only capstone demonstration. Not an authentication system."""
import logging
import streamlit as st
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s", force=True)
logger = logging.getLogger("capstone.ui")
from agent.runtime import AgentRuntime
st.set_page_config(page_title='Automotive Investigation Agent',layout='wide')
st.title('Automotive Engineering Issue Investigation Agent')
st.caption('IIT Patna Agentic AI Capstone | LangGraph · MCP · Validated RAG · SQLite')
st.warning('Local demonstration only. Synthetic cases and public standards/complaints. Do not enter personal or company data. Reviewer role is simulated; approval writes to the local investigation database.')
with st.sidebar:
    st.header('Demo controls')
    role=st.selectbox('Simulated role',['engineer','reviewer','viewer'],disabled='runtime' in st.session_state)
    st.caption('Choose a role before your first question. Only reviewer can approve. Reset session to change role.')
    if st.button('Reset session (discard pending draft)'):
        old_runtime = st.session_state.get("runtime")
        if old_runtime is not None: old_runtime.close()
        for key in ['runtime','history','pending']: st.session_state.pop(key,None)
        st.rerun()
    st.markdown('**Example requests**')
    st.code('Find local investigation INV-001.',language=None)
    st.code('What are the speed requirements in AIS-150 clause C-2.2.4?',language=None)
    st.code('Find NHTSA complaints for Nissan Rogue model year 2019, limit 5.',language=None)
    st.code('Create a new investigation for Synthetic Motors Prototype A, model year 2025, vehicle_category M1. System ADAS, component AEBS. Title: Unexpected braking at tunnel exit. Description: Emergency braking occurs during a sudden lighting transition. Operating conditions: Simulated highway tunnel exit. Severity high.',language=None)
st.session_state.setdefault('history', [])
st.session_state.setdefault('pending', None)
runtime = st.session_state.get('runtime')

from agent.response_synthesis import synthesize, case_fields, val

def show_fields(fields):
    for key, value in fields.items():
        st.write(f"{key}: {val(value)}")

def render(result):
    conversation = result.get('conversation')
    if conversation:
        st.subheader(conversation['title'])
        for paragraph in conversation['paragraphs']:
            st.write(paragraph)
        for limitation in conversation['limitations']:
            st.caption(limitation)
        st.caption('Response mode: ' + conversation['mode'])
        with st.expander('Detailed engineering record'):
            for section in result.get('presentation') or synthesize(result):
                st.write(section['title'])
                if section['text']: st.write(section['text'])
                show_fields(section['fields'])
    else:
        for section in result.get('presentation') or synthesize(result):
            st.subheader(section['title'])
            if section['text']: st.write(section['text'])
            show_fields(section['fields'])
    st.caption('Regulatory compliance is not verified.')
    with st.expander('Technical details'):
        st.write('Workflow:', result.get('workflow_status'))
        st.write('Error code:', result.get('error_code'))
        st.json(result.get('result'))
    with st.expander('Workflow trace'): st.json(result.get('execution_trace',[]))

for entry in st.session_state.history:
    with st.chat_message(entry['role']):
        if entry['role']=='user': st.write(entry['content'])
        else: render(entry['content'])
if st.session_state.pending:
    st.subheader('Human review required')
    case=st.session_state.pending['case']
    st.subheader(case.get('issue_title','Investigation draft'))
    st.write(case.get('issue_description',''))
    show_fields(case_fields(case))
    for ref in case.get('standard_references',[]): show_fields(ref)
    with st.expander('Full draft'): st.json(case)
    st.caption('Review all fields. Approval creates a synthetic investigation; rejection does not write.')
    a,b=st.columns(2)
    approve=a.button('Approve and create',disabled=runtime.actor.role!='reviewer',type='primary')
    reject=b.button('Reject',disabled=runtime.actor.role!='reviewer')
    if approve or reject:
        st.session_state.pending=None
        try:
            with st.spinner('Processing decision...'): result=runtime.resume('approve' if approve else 'reject')
        except Exception:
            result={'workflow_status':'failed','error_code':'RESUME_OUTCOME_UNCERTAIN','message':'Inspect database before retrying.'}
        st.session_state.history.append({'role':'assistant','content':result}); st.rerun()
question=st.chat_input('Ask an automotive engineering question',disabled=bool(st.session_state.pending))
if question:
    logger.info("Request submitted | role=%s", role)
    with st.chat_message("user"): st.write(question)
    st.session_state.history.append({'role':'user','content':question})
    try:
        with st.spinner('Investigating... first RAG request may take several minutes.'):
            if runtime is None:
                logger.info("Initializing agent runtime")
                runtime = AgentRuntime(role)
                st.session_state.runtime = runtime
            result=runtime.start(question)
            logger.info("Workflow returned | status=%s", result.get("workflow_status"))
    except Exception as exc:
        logger.error("Workflow exception | type=%s", type(exc).__name__)
        result={'workflow_status':'failed','error_code':'WORKFLOW_FAILED','message':'Check terminal logs and local services.'}
    if result.get('workflow_status')=='awaiting_approval': st.session_state.pending=result
    else: st.session_state.history.append({'role':'assistant','content':result})
    st.rerun()
