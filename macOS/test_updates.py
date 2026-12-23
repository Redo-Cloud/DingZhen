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

 def test_manual_updates_with_warm_cache(self):
    path=self.folder/'updates.json'
    u.save(path,manifest('1.0.6'))
    for current,latest in [('1.0.6','1.0.7'),('1.0.7','1.0.8')]:
        doc=manifest('1.0.6')
        doc['releases'][u.target()]['version']=latest
        with patch('http.client.HTTPSConnection') as c:
            response=c.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=json.dumps(doc).encode()
            self.assertEqual(u.check_manual(self.folder,current)['version'],latest)
            self.assertEqual(u.cached(path),doc)
            self.assertEqual(u.check(self.folder,current)['version'],latest)
            c.assert_called_once()
            c.return_value.request.assert_called_once()
 def test_manual_failure_preserves_cache(self):
    path=self.folder/'updates.json'
    u.save(path,manifest('1.0.8'))
    before=path.read_bytes()
    for failure in (TimeoutError, OSError, ValueError, {}):
        load=Mock(side_effect=[failure])
        with self.assertRaises((OSError,ValueError,KeyError)):
            u.check_manual(self.folder,'1.0.7',load=load)
        load.assert_called_once()
        self.assertEqual(path.read_bytes(),before)
 def test_manual_lock(self):
    with u.single_writer(self.folder/'updates.json') as owner:
        self.assertTrue(owner)
        load=Mock()
        with self.assertRaises(BlockingIOError):
            u.check_manual(self.folder,'1.0.7',load=load)
        load.assert_not_called()
 def test_manual_equal_or_older(self):
    for v in ('1.0.6','1.0.7'):
        load=Mock(return_value=manifest(v))
        self.assertIsNone(u.check_manual(self.folder,'1.0.7',load=load))
        load.assert_called_once()
        self.assertEqual(u.cached(self.folder/'updates.json'),manifest(v))

if __name__=='__main__':unittest.main(verbosity=2)
