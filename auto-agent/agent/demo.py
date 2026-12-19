import argparse,json
from agent.runtime import AgentRuntime
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('question',nargs='?',default='Find local investigation INV-001.'); args=p.parse_args()
    result=AgentRuntime().start(args.question)
    print(json.dumps(result,indent=2,ensure_ascii=False))
    if result.get('workflow_status')=='awaiting_approval': print('CLI demo does not approve writes; use Streamlit.')
