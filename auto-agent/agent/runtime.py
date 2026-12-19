"""One isolated application runtime per Streamlit session. Never share via cache_resource."""
import os
from pathlib import Path
from threading import RLock
from uuid import uuid4
from dotenv import load_dotenv
from langgraph.types import Command
from agent.agent_config import REVIEWER_ID, RECURSION_LIMIT
from agent.agent_state import create_initial_state
from agent.graph_builder import build_graph
from agent.planner import Planner
from agent.mcp_gateway import PersistentMCPGateway
from agent.audit import audit
from services.approval_registry import ApprovalRegistry
from services.approval_schemas import ActorContext
from services.case_creation_service import AutomotiveCaseCreationService
from mcp_integration.case_proposal_bridge import CaseProposalBridge
from tools.tool_intent_guard import AutomotiveToolIntentGuard
from tools.tool_registry import get_tool

class AgentRuntime:
    def __init__(self, role='reviewer'):
        load_dotenv(Path(__file__).resolve().parents[1]/'.env',override=False)
        # Tracing is explicitly opt-in; never enable for real or confidential data.
        enabled=os.getenv('CAPSTONE_ENABLE_TRACING','false').lower()=='true'
        os.environ['LANGSMITH_TRACING']='true' if enabled else 'false'
        os.environ['LANGCHAIN_TRACING_V2']='true' if enabled else 'false'
        self.actor=ActorContext(actor_id=REVIEWER_ID if role=='reviewer' else 'demo_'+role,session_id='SESSION-'+uuid4().hex,role=role)
        self.service=AutomotiveCaseCreationService(approval_registry=ApprovalRegistry(authorized_reviewers={REVIEWER_ID},expiry_seconds=900))
        self.bridge=CaseProposalBridge(self.service)
        self.lock=RLock(); self.active=None
        self.gateway=PersistentMCPGateway()
        self.graph=build_graph(Planner(),self.gateway,AutomotiveToolIntentGuard(),lambda name:get_tool(name).args_schema,self.bridge.prepare_review,self._decision,self.actor,audit)
    def close(self):
        self.gateway.close()
    def _decision(self,decision,draft_id,draft_hash,actor):
        if actor!=self.actor or actor.role!='reviewer': raise PermissionError('Reviewer required')
        method=self.service.approve_case if decision=='approve' else self.service.reject_case
        return method(draft_id=draft_id,draft_hash=draft_hash,reviewer_id=actor.actor_id)
    def _config(self,thread):
        return {'configurable':{'thread_id':thread},'recursion_limit':RECURSION_LIMIT,'tags':['capstone','synthetic-only']}
    def start(self,question):
        with self.lock:
            if self.active: raise RuntimeError('Resolve pending review first.')
            state=create_initial_state(question,self.actor.session_id)
            thread=state['request_id']; cfg=self._config(thread)
            result=self.graph.invoke(state,cfg)
            if self.graph.get_state(cfg).next: self.active=thread
            return self.project(result)
    def resume(self,decision):
        with self.lock:
            if not self.active: raise RuntimeError('No pending review.')
            if decision not in {'approve','reject'}: raise ValueError('Invalid decision')
            thread=self.active
            # Never automatically retry a resume with uncertain write outcome.
            self.active=None
            result=self.graph.invoke(Command(resume=decision),self._config(thread))
            return self.project(result)
    @staticmethod
    def project(result):
        if result.get('workflow_status')=='awaiting_approval' and not result.get('final_response'):
            return {'workflow_status':'awaiting_approval','case':result['draft']['case'],'execution_trace':result.get('execution_trace',[])}
        return {**(result.get('final_response') or {'workflow_status':'failed','error_code':'NO_FINAL_RESPONSE'}),'execution_trace':result.get('execution_trace',[])}
