import importlib.util, pathlib, tempfile, unittest
spec=importlib.util.spec_from_file_location("director",pathlib.Path(__file__).with_name("story-director.py"))
d=importlib.util.module_from_spec(spec);spec.loader.exec_module(d)
def result(**kw):
 r={"say":"A civilian charter. Three seats and five bags.","reason":"Answers capacity.","relationship":"engaged","commitments":[],"action":"none","hostage":""};r.update(kw);return r
class TestDirector(unittest.TestCase):
 def test_atomic_rejection(self):
  state=d.initial()
  with self.assertRaises(ValueError):d.apply(state,"Release Mary",result(action="release_hostage",hostage="Mary"))
  self.assertEqual(state,d.initial())
 def test_unquoted_commitment_rejected(self):
  with self.assertRaises(ValueError):d.apply(d.initial(),"I cannot promise that",result(commitments=[{"quote":"I promise a helicopter","meaning":"escape"}]))
 def test_single_release_and_no_repeated_release(self):
  s=d.apply(d.initial(),"Who needs help?",result())
  s=d.apply(s,"Send Mary out to the medics",result(action="release_hostage",hostage="Mary"))
  self.assertEqual(s["hostages"],["Omar","Elise"])
  with self.assertRaises(ValueError):d.apply(s,"Send Mary out",result(action="release_hostage",hostage="Mary"))
 def test_surrender_ends_scene(self):
  s=d.apply(d.initial(),"We need to talk",result())
  s=d.apply(s,"Put down the weapon and walk out with empty hands",result(action="surrender"))
  self.assertEqual(s["ending"],"surrender");self.assertEqual(len(s["released"]),3)
  with self.assertRaises(ValueError):d.apply(s,"Hello",result())
 def test_retry_and_restart_are_idempotent(self):
  with tempfile.TemporaryDirectory() as root:
   p=str(pathlib.Path(root)/"db.sqlite");store=d.Store(p);sid,_=store.create();calls=[]
   def run(s,t):calls.append(t);return d.apply(s,t,result())
   one=store.turn(sid,"request-001","What kind?",run)
   store=d.Store(p)
   self.assertEqual(store.turn(sid,"request-001","What kind?",run),one)
   self.assertEqual(len(calls),1);self.assertEqual(store.get(sid),one)
   with self.assertRaises(ValueError):store.turn(sid,"request-001","Different input",run)
if __name__=="__main__":unittest.main()
