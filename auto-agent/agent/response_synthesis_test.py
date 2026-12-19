import unittest
from agent.response_synthesis import synthesize
class Tests(unittest.TestCase):
    def test_local(self):
        r=synthesize({'workflow_status':'completed','result':{'local':{'status':'success','total_matches':1,'results':[{'case_id':'INV-001','issue_title':'Braking','root_cause':None}]}}})
        self.assertIn('INV-001',str(r)); self.assertIn('Root cause',str(r))
    def test_blocked(self):
        r=synthesize({'workflow_status':'completed','result':{'status':'blocked','response':{'summary':'SECRET'}}}); self.assertNotIn('SECRET',str(r))
    def test_approval(self):
        self.assertIn('INV-051',str(synthesize({'workflow_status':'completed','result':{'status':'created','case_created':True,'case_id':'INV-051'}})))
    def test_rejected(self):
        self.assertIn('role',str(synthesize({'workflow_status':'rejected','error_code':'PREPARATION_NOT_AUTHORIZED'})))
    def test_public(self):
        r=synthesize({'workflow_status':'completed','result':{'public':{'status':'partial','total_matches':10,'results':[{'complaint_id':'NHTSA-1','summary':'SECRET'}]}}}); self.assertIn('NHTSA-1',str(r)); self.assertNotIn('SECRET',str(r))
if __name__=='__main__': unittest.main(verbosity=2)
