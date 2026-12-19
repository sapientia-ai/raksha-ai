from typing import TypedDict, Annotated, Any
from operator import add
from uuid import uuid4
from datetime import datetime, timezone
from langchain_core.messages import HumanMessage, BaseMessage
from langgraph.graph.message import add_messages
STATE_VERSION = '1.0.0'
class AutomotiveAgentState(TypedDict, total=False):
    state_version: str
    request_id: str
    session_id: str
    started_at: str
    messages: Annotated[list[BaseMessage], add_messages]
    original_question: str
    detected_intent: str | None
    selected_tool: str | None
    tool_arguments: dict
    tool_call_id: str | None
    security_status: str
    intent_validated: bool
    validation_status: str
    validation_issues: list[dict]
    execution_status: str
    tool_result: dict | None
    retry_count: int
    tool_call_count: int
    error_code: str | None
    error_message: str | None
    clarification_required: bool
    clarification_questions: list[str]
    requires_human_review: bool
    approval_status: str
    pending_draft_id: str | None
    pending_draft_hash: str | None
    final_response: dict | None
    workflow_status: str
    execution_trace: Annotated[list[dict], add]
    route: str
    draft: dict | None
    decision: str | None
    approval_result: dict | None

def utc_timestamp():
    return datetime.now(timezone.utc).isoformat()

def create_trace_event(node, status, latency_ms=0.0, error_code=None):
    return dict(node=node,status=status,timestamp=utc_timestamp(),latency_ms=round(latency_ms,3),error_code=error_code)

def create_initial_state(question, session_id=None):
    if not isinstance(question,str): raise TypeError('Question must be a string.')
    if not question.strip(): raise ValueError('Question cannot be empty.')
    if session_id is not None and (not isinstance(session_id,str) or not session_id.strip()): raise ValueError('Invalid session ID.')
    question=question.strip()
    return AutomotiveAgentState(state_version=STATE_VERSION,request_id='REQ-'+uuid4().hex,session_id=session_id or 'SESSION-'+uuid4().hex,started_at=utc_timestamp(),messages=[HumanMessage(content=question)],original_question=question,detected_intent=None,selected_tool=None,tool_arguments={},tool_call_id=None,security_status='not_checked',intent_validated=False,validation_status='not_started',validation_issues=[],execution_status='not_started',tool_result=None,retry_count=0,tool_call_count=0,error_code=None,error_message=None,clarification_required=False,clarification_questions=[],requires_human_review=False,approval_status='not_required',pending_draft_id=None,pending_draft_hash=None,final_response=None,workflow_status='initialized',execution_trace=[],draft=None,decision=None,approval_result=None)
