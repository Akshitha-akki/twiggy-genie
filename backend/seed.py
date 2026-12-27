import json
from pathlib import Path
from core import db
base=Path(__file__).resolve().parent.parent/'dataset'
for filename,collection in [('restaurants.json',db.restaurants),('dishes.json',db.dishes)]:
    records=json.loads((base/filename).read_text(encoding='utf-8'))
    for record in records:collection.replace_one({'id':record['id']},record,upsert=True)
    print(f'Seeded {len(records)} records from {filename}')
