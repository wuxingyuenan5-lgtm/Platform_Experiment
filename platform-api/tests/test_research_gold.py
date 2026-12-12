import json
import os
import sqlite3
from datetime import UTC, datetime, timedelta
import pytest
from app.research_gold import analyst_page, read_gold
from app.research_provider_errors import ResearchProviderError


def test_monthly_gold_uses_weekly_source_age_separately_from_report_month(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    path = tmp_path / "public/v1/commodity/central-bank-monthly.json"
    path.parent.mkdir(parents=True)
    now = datetime.now(UTC)
    for days, expected_status in [(6, "ready"), (9, "stale")]:
        path.write_text(json.dumps({
            "schemaVersion": "1.0", "status": "ready", "referenceMonth": "2024-01",
            "retrievedAt": (now - timedelta(days=days)).isoformat(),
        }), encoding="utf-8")
        assert read_gold("central-bank-monthly")["status"] == expected_status


@pytest.mark.parametrize('name', ['gold-factor-model', 'gold-options'])
def test_gold_driver_artifacts_preserve_unavailable_and_age(tmp_path, monkeypatch, name):
    monkeypatch.setenv('HEDGE_BOARD_DATA_ROOT', str(tmp_path))
    folder=tmp_path/'public/v1/commodity'; folder.mkdir(parents=True)
    path=folder/f'{name}.json'
    path.write_text(json.dumps(dict(schemaVersion='1.0',status='unavailable',error='upstream timeout')))
    assert read_gold(name)['status']=='unavailable'
    original_stat = path.stat()
    path.write_text(json.dumps(dict(schemaVersion='1.0',status='ready',retrievedAt='2020-01-01T00:00:00Z',rows=[{'date':'2019-12-31'}])))
    os.utime(path, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
    result=read_gold(name)
    assert result['status']=='stale' and result['rows'][0]['date']=='2019-12-31'


def make_store(tmp_path, monkeypatch):
    monkeypatch.setenv('HEDGE_BOARD_DATA_ROOT', str(tmp_path))
    folder = tmp_path / 'research'; folder.mkdir()
    db = sqlite3.connect(folder / 'analyst_views.sqlite3')
    db.executescript('CREATE TABLE articles(id TEXT, analyst_id TEXT,published_at TEXT, search_text TEXT, stances TEXT,payload_json TEXT); CREATE TABLE analysts(payload_json TEXT); CREATE TABLE sources(analyst_id TEXT,last_success TEXT,last_attempt TEXT,error TEXT,active INTEGER NOT NULL DEFAULT 1);')
    for aid, author, title, stance in [('1','a','Gold outlook','bull'),('2','b','Silver 10%','unspecified'),('3','a','Gold risk','bear')]:
        db.execute('INSERT INTO articles VALUES(?,?,?,?,?,?)',(aid,author,'2020-01-01',title.lower(),stance,json.dumps(dict(id=aid,analystId=author,title=title))))
    db.execute('INSERT INTO sources(analyst_id,last_success,last_attempt,error) VALUES(?,?,?,NULL)',('a','2020-01-01T00:00:00+00:00','2020-01-01T00:00:00+00:00'))
    db.commit(); db.close()


def test_filter_pagination_and_missing_stance(tmp_path, monkeypatch):
    make_store(tmp_path, monkeypatch)
    assert analyst_page(author='a', query='gold outlook')['total'] == 1
    assert analyst_page(stance='unspecified')['articles'][0]['id'] == '2'
    assert analyst_page(stance='neutral')['total'] == 0
    assert analyst_page(page=2, page_size=2)['articles'][0]['id'] == '3'
    assert analyst_page()['status'] == 'stale'
    assert analyst_page(query='%')['total'] == 1
    assert analyst_page(query='_')['total'] == 0
    assert analyst_page(author="a' OR 1=1 --")['total'] == 0
    assert analyst_page(page=-1,page_size=999)['pageSize'] == 100
    with pytest.raises(ResearchProviderError): read_gold('../invalid')


def test_only_retired_sources_are_excluded_from_health(tmp_path, monkeypatch):
    from datetime import datetime, UTC
    make_store(tmp_path, monkeypatch)
    now=datetime.now(UTC).isoformat()
    with sqlite3.connect(tmp_path/'research/analyst_views.sqlite3') as db:
        db.execute('UPDATE sources SET last_success=?,last_attempt=?',(now,now))
        db.execute('INSERT INTO sources VALUES(?,?,?,?,?)',('b',now,now,'HTTP 500',0))
    assert analyst_page()['status']=='ready'
    with sqlite3.connect(tmp_path/'research/analyst_views.sqlite3') as db:
        db.execute('UPDATE sources SET active=1 WHERE analyst_id=?',('b',))
    assert analyst_page()['status']=='partial'


def test_initial_unavailable_analysts_are_not_empty_search_results(tmp_path, monkeypatch):
    monkeypatch.setenv('HEDGE_BOARD_DATA_ROOT', str(tmp_path))
    folder = tmp_path/'public/v1/commodity'; folder.mkdir(parents=True)
    (folder/'analyst-views.json').write_text(json.dumps(dict(schemaVersion='1.0', status='ready',articles=[{'id':'legacy'}])))
    with pytest.raises(ResearchProviderError, match='analyst_views_unavailable'):
        analyst_page()
