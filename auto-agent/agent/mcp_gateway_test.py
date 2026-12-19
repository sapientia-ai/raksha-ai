import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from agent.mcp_gateway import PersistentMCPGateway

class GatewayTest(unittest.TestCase):
    def test_reuse_and_close(self):
        events=[]
        class Session:
            async def call_tool(self, tool, args):
                events.append((tool,args))
                return SimpleNamespace(isError=False,structuredContent={'status':'completed'})
        @asynccontextmanager
        async def factory():
            events.append('open')
            try: yield Session(), None
            finally: events.append('close')
        gateway=PersistentMCPGateway(session_factory=factory)
        try:
            gateway('vehicle_issue_lookup',{},'first')
            gateway('create_investigation_case',{'x':1},'second')
            self.assertEqual(events.count('open'),1)
            self.assertEqual(events[2][1],{'case':{'x':1},'original_question':'second'})
        finally: gateway.close()
        self.assertEqual(events.count('close'),1)

if __name__=='__main__': unittest.main()
