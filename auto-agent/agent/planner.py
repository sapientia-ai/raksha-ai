"""LLM function calling, with deterministic routing for exact case IDs and AIS queries."""
import re
import json
from tools.tool_registry import get_tools
from tools.tool_intent_guard import detect_intent

class Planner:
    def __init__(self, llm_factory=None):
        self.factory=llm_factory
        self.bound=None
    def __call__(self,state):
        q=state['original_question']; intent=detect_intent(q)
        if intent=='knowledge_search':
            return {'tool':'automotive_knowledge_search','arguments':{'question':q}}
        if re.fullmatch(r'(?:find|show|retrieve) local (?:investigation|case) INV-\d+\.?',q,re.I):
            return {'tool':'vehicle_issue_lookup','arguments':{'source':'local','local_query':{'case_id':re.search(r'INV-\d+',q,re.I).group().upper()}}}
        # Exact public lookup template: preserve explicitly supplied fields.
        match = re.fullmatch(
            r"(?:find|show|retrieve) NHTSA complaints for ([A-Za-z0-9-]+) ([A-Za-z0-9 .&'()/+-]+?) model year (\d{4}), limit (\d+)\.?",
            q, re.I
        )
        if intent == 'issue_lookup' and match:
            make, model, year, limit = match.groups()
            return {'tool': 'vehicle_issue_lookup', 'arguments': {
                'source': 'public', 'public_query': {
                    'make': make, 'model': model, 'model_year': int(year),
                    'limit': int(limit)}}}
        if intent=='unknown': return {'tool':None,'arguments':{}}
        if self.bound is None:
            if self.factory is None:
                from rag.llm_config import create_llm
                self.factory=create_llm
            self.bound=self.factory().bind_tools(get_tools())
        instruction=('Select exactly one registered tool, or none if information is missing. '
            'Never invent vehicle attributes or engineering text. Preserve exact user wording. '
            'For case creation use flat schema arguments, never approval credentials. '
            'For lookup use source local/public/both and only requested nested queries. '
            'Omit unused optional fields. Do not execute or approve anything.')
        feedback=[{'code':i.get('code'),'field':i.get('field')} for i in state.get('validation_issues',[]) if isinstance(i,dict)]
        result=self.bound.invoke([('system',instruction+' Previous validation feedback: '+json.dumps(feedback)),('human',q)])
        calls=getattr(result,'tool_calls',[])
        if len(calls)!=1: return {'tool':None,'arguments':{}}
        return {'tool':calls[0]['name'],'arguments':calls[0]['args']}
