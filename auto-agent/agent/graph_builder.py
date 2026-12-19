"""Sequential, bounded LangGraph workflow. Dependencies injectable for offline tests."""
import logging
from functools import wraps
import re
import time
from uuid import uuid4
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from langgraph.checkpoint.memory import MemorySaver
from agent.agent_state import AutomotiveAgentState, create_trace_event
from agent.agent_config import MAX_RETRIES, MAX_TOOL_CALLS, MAX_QUESTION_LENGTH, TOOLS

logger = logging.getLogger("capstone.graph")

def build_graph(planner, gateway, guard, schema_lookup, prepare, approve, actor, audit=None, checkpointer=None):
    def update(node, route, **kw):
        return dict(route=route,execution_trace=[create_trace_event(node,route,error_code=kw.get('error_code'))],**kw)
    def screen(s):
        from tools.tool_intent_guard import contains_prompt_injection
        q=s['original_question']
        if len(q)>MAX_QUESTION_LENGTH or any(ord(c)<32 and c not in '\n\t' for c in q) or contains_prompt_injection(q) or re.search(r'\b[A-HJ-NPR-Z0-9]{17}\b|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\b(?:\+91[ -]?)?[6-9]\d{9}\b',q,re.I):
            return update('screen','finish',security_status='rejected',workflow_status='rejected',error_code='INPUT_SECURITY_REJECTED',error_message='Request blocked by input policy.')
        return update('screen','plan',security_status='passed',workflow_status='running')
    def plan(s):
        try:
            p=planner(s)
            if p.get('tool') not in TOOLS:
                return update('plan','finish',clarification_required=True,clarification_questions=['Specify the automotive standard, local/public lookup filters, or complete synthetic case details.'],workflow_status='clarification_required')
            return update('plan','validate',selected_tool=p['tool'],tool_arguments=p['arguments'],tool_call_id=uuid4().hex,error_code=None,error_message=None)
        except Exception as exc:
            logger.error("Node operation failed | type=%s", type(exc).__name__)
            return update('plan','finish',workflow_status='failed',error_code='PLANNER_FAILED',error_message='Check local model availability and configuration.')
    def validate(s):
        name=s['selected_tool']; args=s['tool_arguments']
        if name=='create_investigation_case' and actor.role not in {'engineer','reviewer'}:
            return update('validate','finish',workflow_status='rejected',error_code='PREPARATION_NOT_AUTHORIZED')
        try:
            # Keep original argument shape for grounding; schema validates defaults independently.
            schema_lookup(name).model_validate(args)
        except Exception:
            issues=[{'code':'INVALID_ARGUMENTS'}]
        else:
            try:
                report=guard.validate(original_question=s['original_question'],tool_name=name,arguments=args)
                if report.get('allowed') is True:
                    return update('validate','execute',intent_validated=True,validation_status='passed',validation_issues=[])
                issues=report.get('issues') or [{'code':'INTENT_REJECTED'}]
            except Exception:
                return update('validate','finish',workflow_status='failed',error_code='INTENT_VALIDATION_ERROR')
        logger.warning("Validation issues | tool=%s | codes=%s", name, [i.get("code") for i in issues if isinstance(i,dict)])
        codes={i.get('code','') for i in issues if isinstance(i,dict)}
        # Retry only schema/grounding problems; never retry policy denials or internal failures.
        repairable=all(c.startswith(('UNGROUNDED','INVALID_ARGUMENT','INVALID_CASE_ARGUMENT','AIS_CODE_MISMATCH','CLAUSE_MISMATCH','VEHICLE_CATEGORY_MISMATCH')) for c in codes) and bool(codes)
        if repairable and s['retry_count']<MAX_RETRIES:
            return update('validate','plan',retry_count=s['retry_count']+1,validation_status='rejected',validation_issues=issues,intent_validated=False)
        return update('validate','finish',validation_status='rejected',validation_issues=issues,intent_validated=False,workflow_status='clarification_required' if repairable else 'rejected',clarification_required=repairable,clarification_questions=['Please provide or confirm the missing or mismatched engineering fields.'] if repairable else [],error_code='TOOL_INTENT_REJECTED')
    def execute(s):
        if not s['intent_validated'] or s['tool_call_count']>=MAX_TOOL_CALLS:
            return update('execute','finish',workflow_status='failed',error_code='EXECUTION_POLICY_BLOCKED')
        count=s['tool_call_count']+1
        try:
            raw=gateway(s['selected_tool'],s['tool_arguments'],s['original_question'])
            if not isinstance(raw,dict): raise ValueError('Invalid result')
            result=raw.get('result',raw)
            if not isinstance(result,dict): raise ValueError('Invalid result')
            if raw.get('execution_status','completed')!='completed' or result.get('status')=='error':
                return update('execute','finish',tool_call_count=count,execution_status='failed',workflow_status='failed',error_code=result.get('error_code','TOOL_FAILED'))
            if s['selected_tool']=='create_investigation_case':
                if result.get('case_created') is not False:
                    return update('execute','finish',tool_call_count=count,workflow_status='failed',error_code='UNEXPECTED_WRITE_OUTCOME')
                if result.get('status')=='proposal_ready':
                    draft_result=prepare(result,s['original_question'],actor)
                    if draft_result.get('status')=='approval_required' and draft_result.get('case_created') is False:
                        d=draft_result['draft']
                        return update('execute','review',tool_call_count=count,execution_status='completed',draft=d,pending_draft_id=d['draft_id'],pending_draft_hash=d['draft_hash'],requires_human_review=True,approval_status='pending',workflow_status='awaiting_approval')
                    result=draft_result
                if result.get('status')!='duplicate_detected':
                    return update('execute','finish',tool_call_count=count,workflow_status='failed',error_code=result.get('error_code','PREPARATION_FAILED'))
            return update('execute','finish',tool_call_count=count,execution_status='completed',tool_result=result,workflow_status='completed')
        except Exception as exc:
            logger.error("Node operation failed | type=%s", type(exc).__name__)
            return update('execute','finish',tool_call_count=count,execution_status='failed',workflow_status='failed',error_code='MCP_OR_PREPARATION_FAILED',error_message='No automatic retry; inspect local logs.')
    def review(s):
        # No side effects before interrupt; resume replays this node.
        decision=interrupt({'type':'case_review','case':s['draft']['case'],'request_id':s['request_id']})
        if decision not in ('approve','reject') or actor.role!='reviewer' or actor.session_id!=s['session_id']:
            return update('review','finish',workflow_status='rejected',approval_status='rejected',error_code='APPROVAL_NOT_AUTHORIZED')
        return update('review','commit',decision=decision)
    def commit(s):
        try:
            r=approve(s['decision'],s['pending_draft_id'],s['pending_draft_hash'],actor)
            status=r.get('status'); ok=status in {'created','rejected','duplicate_detected'}
            return update('commit','finish',approval_result=r,approval_status='approved' if status=='created' else 'rejected' if status=='rejected' else 'failed',workflow_status='completed' if ok else 'failed',error_code=r.get('error_code'))
        except Exception as exc:
            logger.error("Node operation failed | type=%s", type(exc).__name__)
            return update('commit','finish',workflow_status='failed',approval_status='failed',error_code='WRITE_OUTCOME_UNCERTAIN')
    def finish(s):
        # Grounded conversational synthesis for read-only issue results.
        result=s.get('approval_result') or s.get('tool_result')
        public={'workflow_status':s['workflow_status'],'tool':s.get('selected_tool'),'error_code':s.get('error_code'),'message':s.get('error_message'),'clarification_questions':s.get('clarification_questions',[]),'result':result,'regulatory_compliance_verified':False}
        from agent.response_synthesis import synthesize
        public["presentation"] = synthesize(public)
        from agent.conversational_response import conversational
        public["conversation"] = conversational(public, s["original_question"])
        if audit:
            try: audit(s,'workflow_finished',s['workflow_status'])
            except OSError: public['audit_warning']='Audit write failed.'
        return {'final_response':public,'execution_trace':[create_trace_event('finish',s['workflow_status'])]}
    b=StateGraph(AutomotiveAgentState)
    nodes={'screen':screen,'plan':plan,'validate':validate,'execute':execute,'review':review,'commit':commit,'finish':finish}
    def instrument(name, fn):
        @wraps(fn)
        def wrapped(s):
            start=time.perf_counter()
            logger.info("START node=%s request=%s tool=%s retry=%s", name, s.get('request_id'), s.get('selected_tool'), s.get('retry_count'))
            try:
                result=fn(s)
            except Exception as exc:
                logger.info("EXIT node=%s exception=%s elapsed=%.2fs", name, type(exc).__name__, time.perf_counter()-start)
                raise
            elapsed=time.perf_counter()-start
            for event in result.get('execution_trace', []):
                event['latency_ms']=round(elapsed*1000,3)
            logger.info("END node=%s route=%s tool=%s error=%s elapsed=%.2fs", name, result.get('route'), result.get('selected_tool',s.get('selected_tool')), result.get('error_code'), elapsed)
            return result
        return wrapped
    for name,fn in nodes.items(): b.add_node(name,instrument(name,fn))
    b.add_edge(START,'screen')
    for name,targets in {'screen':['plan','finish'],'plan':['validate','finish'],'validate':['plan','execute','finish'],'execute':['review','finish'],'review':['commit','finish'],'commit':['finish']}.items():
        b.add_conditional_edges(name,lambda s:s['route'],{x:x for x in targets})
    b.add_edge('finish',END)
    return b.compile(checkpointer=checkpointer or MemorySaver())
