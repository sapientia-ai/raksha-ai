import unittest
from unittest.mock import patch
from agent.conversational_response import conversational, validate_selection

class Tests(unittest.TestCase):
    def setUp(self):
        self.public={'workflow_status':'completed','tool':'vehicle_issue_lookup','result':{'status':'success','local':{'status':'success','total_matches':1,'results':[{'case_id':'INV-001','issue_title':'Braking','root_cause_status':'unknown'}]}}}
    @patch.dict('os.environ',{'CAPSTONE_CONVERSATIONAL_SYNTHESIS':'true'})
    def test_model(self):
        r=conversational(self.public,'Find case',lambda q,f:{'order':list(range(len(f))), 'intro':'overview'})
        self.assertEqual(r['mode'],'ollama_grounded'); self.assertIn('INV-001',str(r))
    @patch.dict('os.environ',{'CAPSTONE_CONVERSATIONAL_SYNTHESIS':'true'})
    def test_invalid(self):
        r=conversational(self.public,'Find case',lambda q,f:{'order':[999],'intro':'invented'})
        self.assertEqual(r['mode'],'deterministic_fallback')
    def test_blocked(self):
        self.public['result']['status']='blocked'; self.assertIsNone(conversational(self.public,'x'))
    def test_duplicate_ids(self):
        with self.assertRaises(ValueError): validate_selection({'order':[0,0],'intro':'findings'},2)
    def test_approval(self):
        self.public['tool']='create_investigation_case'; self.assertIsNone(conversational(self.public,'x'))
if __name__=='__main__': unittest.main(verbosity=2)
