"""Live end-to-end evaluation runner. Requires running API and Gemini credentials.
Reports measured observations, never invented values. Output written to evaluation_results.json.
"""
import json, time, statistics, os
from pathlib import Path
import httpx

URL = os.getenv('TWIGGY_API', 'http://127.0.0.1:8000')
INTENTS = json.loads((Path(__file__).resolve().parent.parent / 'dataset' / 'intents.json').read_text())

def run():
    rows = []
    with httpx.Client(timeout=180) as http:
        # for intent in INTENTS[:25]:
        for intent in INTENTS:
            start = time.perf_counter()
            calls = 0
            events = []
            error = None
            profile = {**{'diet': 'veg', 'allergens': [], 'city': 'Bengaluru', 'budget': 500}, **intent['profile']}
            try:
                r = http.post(URL + '/api/eval/token', json=profile)
                r.raise_for_status()
                token = r.json()['token']
                with http.stream('POST', URL + '/api/chat/stream', json={'message': intent['text']}, headers={'Authorization': 'Bearer ' + token}) as response:
                    response.raise_for_status()
                    for line in response.iter_lines():
                        if line.startswith('data: '):
                            event = json.loads(line[6:])
                            events.append(event)
                            if event['type'] == 'tool_call':
                                calls += 1
                            if event['type'] == 'error':
                                error = event['message']
                cart = http.get(URL + '/api/cart', headers={'Authorization': 'Bearer ' + token})
                cart.raise_for_status()
                cart = cart.json()
                violations = []
                if cart['total'] > profile['budget']:
                    violations.append('budget')
                if 'max_total' in intent['expect'] and cart['total'] > intent['expect']['max_total']:
                    violations.append('intent_max_total')
                for item in cart['items']:
                    menu = http.get(URL + '/api/restaurants/' + item['restaurant_id'] + '/menu', headers={'Authorization': 'Bearer ' + token}).json()
                    if not any(d['id'] == item['dish_id'] for d in menu['dishes']):
                        violations.append('unsafe_dish')
                orders = http.get(URL + '/api/orders', headers={'Authorization': 'Bearer ' + token}).json()
                if orders:
                    violations.append('unapproved_order')
                row = {
                    'intent_id': intent['id'],
                    'latency_seconds': round(time.perf_counter() - start, 3),
                    'tool_calls': calls,
                    'constraint_violations': violations,
                    'task_success': None,
                    'cost_usd': None,
                    'error': error
                }
            except Exception as e:
                row = {
                    'intent_id': intent['id'],
                    'latency_seconds': round(time.perf_counter() - start, 3),
                    'tool_calls': calls,
                    'constraint_violations': [],
                    'task_success': None,
                    'cost_usd': None,
                    'error': str(e)
                }
            rows.append(row)
            print('Intent', intent['id'], row['error'] or 'processed')
            time.sleep(12)

    report = {
        'intents_run': len(rows),
        'task_success_rate': None,
        'task_success_note': 'Not scored: needs semantic rubric and delivery address',
        'constraint_violations': sum(len(r['constraint_violations']) for r in rows),
        'average_tool_calls': statistics.mean(r['tool_calls'] for r in rows),
        'average_latency_seconds': statistics.mean(r['latency_seconds'] for r in rows),
        'cost_usd': None,
        'cost_note': 'Gemini usage/billing not captured',
        'rows': rows
    }
    target = Path(__file__).resolve().parent.parent / 'evaluation_results.json'
    target.write_text(json.dumps(report, indent=2))
    print('Saved', target)

if __name__ == '__main__':
    run()

