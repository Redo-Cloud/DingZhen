import os,sys,unittest,tempfile,json
from unittest.mock import patch,Mock
from pathlib import Path
sys.path.insert(0,os.getcwd())
import dz_updates as u

def manifest(v='1.0.7'):
 return dict(schema=1,releases={k:dict(version=v,sha256='a'*64,changes=['新增照片页的预览选项。','改进长文件名的显示。']) for k in u.PLATFORMS})

class Rules(unittest.TestCase):
 def setUp(self):
    d=tempfile.TemporaryDirectory()
    self.addCleanup(d.cleanup)
    self.folder=Path(d.name)
    self.delay=[]
 def call(self,m,v='1.0.6'):return u.check(self.folder,v,load=m,pause=self.delay.append)
 def test_success_same_day(self):
    m=Mock(return_value=manifest('1.0.6'))
    assert not self.call(m) and not self.call(m)
    m.assert_called_once()
 def test_cache_newer(self):
    m=Mock(return_value=manifest('1.0.10'))
    assert self.call(m)['version']==self.call(m)['version']=='1.0.10'
    assert not self.call(m,'1.0.10') and not self.call(m,'1.1.0')
    m.assert_called_once()
 def test_offline_reopen(self):
    m=Mock(side_effect=[OSError]*3+[manifest()])
    assert not self.call(m) and self.delay==[5,20] and m.call_count==3
    assert self.call(m) and m.call_count==4
 def test_second_attempt(self):
    m=Mock(side_effect=[TimeoutError,manifest()])
    assert self.call(m) and self.call(m) and m.call_count==2 and self.delay==[5]
 def test_third_attempt(self):
    m=Mock(side_effect=[{},ValueError,manifest()])
    assert self.call(m) and self.call(m) and m.call_count==3 and self.delay==[5,20]
 def test_next_day_failure(self):
    m=Mock(side_effect=[manifest()]+[OSError]*3+[manifest('1.1.1')])
    assert self.call(m)
    with patch.object(u,'today',return_value='2027-01-01'):
        assert not self.call(m)
        assert self.call(m)['version']=='1.1.1' and m.call_count==5
 def test_corrupted_cache(self):
    (self.folder/'updates.json').write_bytes(b'bad')
    assert self.call(manifest)
 def test_invalid_remote(self):
    for field,bad in [('changes',[]),('changes',['\n']),('changes',['好'*61]),('version','1.0.9-beta'),('sha256','?')]:
        doc=manifest();doc['releases'][u.target()][field]=bad
        assert not self.call(lambda:doc)
 def test_platform(self):
    doc=manifest()
    doc['releases']['Windows-x64']['version']='1.0.6'
    m=Mock(return_value=doc)
    for k in u.PLATFORMS:
        with patch.object(u,'target',return_value=k):
            assert bool(self.call(m))==(k!='Windows-x64')
            assert u.page()=='https://tingyunlai.top/?platform='+k+'#downloads'
 def test_https(self):
    with patch('http.client.HTTPSConnection') as c:
        res=c.return_value.getresponse.return_value
        res.status=200;res.read.return_value=json.dumps(manifest()).encode()
        assert u.fetch()==manifest()
        assert c.call_args.args==('tingyunlai.top',) and c.call_args.kwargs['context'].check_hostname
        assert c.return_value.request.call_args.args==('GET','/updates/latest.json')
        assert c.return_value.request.call_args.kwargs==dict(headers={'Accept':'application/json','Connection':'close'})
        res.status=302
        with self.assertRaises(ValueError):u.fetch()
        res.status=200;res.read.return_value=b' '*u.LIMIT+b'{}'
        with self.assertRaises(ValueError):u.fetch()
 def test_readonly(self):
    with patch.object(u,'save',side_effect=OSError): assert self.call(manifest)
 def test_parallel(self):
    with u.single_writer(self.folder/'updates.json') as owner:
        assert owner
        m=Mock()
        assert not self.call(m) and not m.called

 def test_manual_bypass(self):
    self.call(lambda:manifest('1.0.6'))
    newer=Mock(return_value=manifest('1.0.7'))
    self.assertEqual(u.check_now(self.folder,load=newer)['version'],'1.0.7')
    newer.assert_called_once()
    offline=Mock(side_effect=TimeoutError)
    self.assertEqual(self.call(offline)['version'],'1.0.7')
    offline.assert_not_called()
 def test_manual_error_preserves_good_cache(self):
    self.call(manifest)
    for bad in (Mock(side_effect=TimeoutError),Mock(return_value={})):
        with self.assertRaises((KeyError,TimeoutError)):
            u.check_now(self.folder,load=bad)
        bad.assert_called_once()
        self.assertEqual(self.call(bad)['version'],'1.0.7')
 def test_manual_lock(self):
    with u.single_writer(self.folder/'updates.json'):
        load=Mock()
        with self.assertRaises(u.CheckInProgress):
            u.check_now(self.folder,load=load)
        load.assert_not_called()
 def test_manual_platforms(self):
    doc=manifest()
    for i,k in enumerate(u.PLATFORMS):
        doc['releases'][k]['version']=f'1.0.{7+i}'
    for k in u.PLATFORMS:
        with patch.object(u,'target',return_value=k):
            self.assertEqual(u.check_now(self.folder,load=lambda:doc),doc['releases'][k])
 def test_manual_readonly(self):
    with patch.object(u,'save',side_effect=OSError):
        self.assertEqual(u.check_now(self.folder,load=manifest)['version'],'1.0.7')

if __name__=='__main__':unittest.main(verbosity=2)
