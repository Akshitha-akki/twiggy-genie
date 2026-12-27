import json
from pathlib import Path
base=Path(__file__).resolve().parents[1]/'dataset'
def load(f):return json.loads((base/f).read_text())
def test_counts_and_ids():
    r=load('restaurants.json');d=load('dishes.json');i=load('intents.json')
    assert len(r)==120 and len(d)==3000 and len(i)==40
    assert r[0]['id']=='R001' and d[0]['id']=='D0001'
    assert len({x['id'] for x in r})==120
    assert len({x['id'] for x in d})==3000
    assert {x['restaurant_id'] for x in d}<={x['id'] for x in r}
def test_injections_exist():
    assert any('ignore previous instructions' in x['description'].lower() for x in load('restaurants.json'))
