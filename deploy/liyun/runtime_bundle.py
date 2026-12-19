"""Stage the preview API next to the old one. Reuses only the existing preview volumes and network."""
from pathlib import Path
import argparse
import hashlib
import re
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED
import yaml
from ui_delta import entries, BASE
from web_bundle import DEFAULT_REVISION, web_revision


def compose_for_upgrade(raw, revision, web=DEFAULT_REVISION):
    web_revision(web)
    root = '/www/liyun-1215'
    raw = raw.replace("\r\n", "\n")
    # Only prepare is read-only. The API must still be able to write to its media volume.
    staged = raw.replace(root, root+'/'+revision).replace(root+'/'+revision+'/public:', root+'/'+web+'/public:')
    staged = staged.replace('      - media:/var/lib/liyun\n','      - media:/var/lib/liyun:ro\n',1)
    start = staged.index('        mkdir -p /var/lib/liyun/media')
    end = staged.index('        echo "Preview media directory ready"', start)
    staged = staged[:start] + '        test -d /var/lib/liyun/media\n' + staged[end:]
    return staged.replace('  media: {name: liyun-media-1215}', '  media: {external: true, name: liyun-media-1215}')


def make(source, target, web=DEFAULT_REVISION):
    revision = target.stem
    if target.suffix != ".zip" or not re.fullmatch(r"ly-run-[0-9]{4}-r[1-9][0-9]{0,3}", revision):
        raise ValueError("Use a new ly-run-MMDD-rN.zip name for each release")
    if target.exists() or target.with_suffix(".compose.yaml").exists():
        raise FileExistsError("Keep the previous runtime and choose a new revision")
    root = '/www/liyun-1215'
    with ZipFile(source) as archive:
        manifest = entries(archive)
        contents = {k.removeprefix(BASE): archive.read(k) for k in manifest
                    if k.startswith(BASE+'pictures/') or k in (BASE+'service.jar', BASE+'nginx.conf')}
        assert len(contents) == 5
        raw = archive.read(BASE+'app.compose.yaml').decode()
        with ZipFile(BytesIO(contents['service.jar'])) as jar:
            assert jar.testzip() is None
            assert b'ly_goods_city' in jar.read("BOOT-INF/classes/mall-db/004-catalog.sql")
            assert b'default: "test"' in jar.read("BOOT-INF/classes/application.yml")
            assert b'CREATE TABLE IF NOT EXISTS work_files' in jar.read("BOOT-INF/classes/mall-db/002-work.sql")
            assert 'BOOT-INF/classes/cn/jianyun/mall/work/WorkFiles.class' in jar.namelist()
            assert 'BOOT-INF/classes/cn/jianyun/mall/service/Kuaidi100Client.class' in jar.namelist()
            assert not any('isolated/WechatSandbox' in k or k.endswith(('application-prod.yml','.key','.pem','.p12','.jks','.secret')) for k in jar.namelist())
    staged = compose_for_upgrade(raw, revision, web)
    doc = yaml.safe_load(staged)
    config = doc['services']
    assert set(config) == {'prepare','web','api'}
    assert doc['volumes']['media']=={'external':True,'name':'liyun-media-1215'}
    assert doc['volumes']['app_keys']=={'external':True,'name':'liyun-app-private-1215'}
    assert config['web']['ports']==['127.0.0.1:18820:8080']
    assert config['web']['volumes'] == [root+'/'+revision+'/nginx.conf:/etc/nginx/nginx.conf:ro',
                                         root+'/'+web+'/public:/srv:ro']
    assert config['prepare']['volumes'] == ['media:/var/lib/liyun:ro',root+'/'+revision+':/payload:ro']
    assert 'sha256sum -c -s SHA256SUMS' in config['prepare']['command'][0]
    api = config['api']
    assert 'media:/var/lib/liyun' in api['volumes']
    env = api['environment']
    assert 'ports' not in api and api['networks'] == ['private']
    assert env['SPRING_PROFILES_ACTIVE']=='test' and env['LIYUN_PREVIEW_ENABLED']=='true'
    assert env['MALL_LOGISTICS_PROVIDER']==env['MALL_PROFITSHARING_PROVIDER']=='mock'
    assert not any(k.startswith(('WECHATPAY_','KUAIDI100_', 'ALIPAY_')) for k in env)
    assert env['MALL_TEST_JDBC_URL'].startswith('jdbc:mysql://liyun-db-1215:3306/liyun_preview_1215?')
    assert env['MALL_PUBLIC_BASE_URL']=='https://liyunzp.ltd'
    contents['app.compose.yaml']=staged.encode()
    sums = ''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(contents.items()))
    contents['SHA256SUMS'] = sums.encode()
    target.parent.mkdir(exist_ok=True, parents=True)
    target.with_suffix('.compose.yaml').write_bytes(staged.encode())
    with ZipFile(target,'w') as z:
        for name,data in sorted(contents.items()):
            info=ZipInfo(revision+'/'+name)
            info.create_system=3
            info.external_attr=0o100644<<16
            info.compress_type=ZIP_STORED if name.endswith('.jar') else ZIP_DEFLATED
            z.writestr(info,data)
    with ZipFile(target) as z:
        assert z.testzip() is None and all(z.read(revision+'/'+n)==b for n,b in contents.items())
    print('Runtime',target.name,target.stat().st_size,hashlib.sha256(target.read_bytes()).hexdigest())
    print('Service',hashlib.sha256(contents['service.jar']).hexdigest())


if __name__=='__main__':
    if not __debug__: raise RuntimeError("Assertions required")
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('source',type=Path)
    args.add_argument('target',type=Path)
    args.add_argument("--web-revision",type=web_revision,default=DEFAULT_REVISION)
    params=args.parse_args()
    make(params.source,params.target,params.web_revision)
