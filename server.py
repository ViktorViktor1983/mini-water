from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from pokerkit.analysis import calculate_equities
import re

app = Flask(__name__, static_folder='.')
CORS(app)

SEAT_ORDER = ['p1', 'p2', 'p3', 'p4', 'p5', 'me', 'p6', 'p7', 'p8']

# Диапазоны для разных действий (упрощенные, но близкие к GTO)
RAISE_RANGE = "TT+, AQs+, AKo"
CALL_RANGE = "22+, A2s+, K9s+, Q9s+, J9s+, T9s, ATo+, KJo+, QJo"
PREMIUM = "QQ+, AKs, AKo"

def get_my_position(data):
    bb_seat = data.get('bbSeat')
    sb_seat = data.get('sbSeat')
    active_seats = data.get('stacks', {})
    active_in_order = [s for s in SEAT_ORDER if s in active_seats]
    
    if 'me' not in active_in_order or bb_seat not in active_in_order:
        return "BTN"
    
    me_idx = active_in_order.index('me')
    bb_idx = active_in_order.index(bb_seat)
    sb_idx = active_in_order.index(sb_seat) if sb_seat in active_in_order else (bb_idx - 1) % len(active_in_order)
    btn_idx = (sb_idx - 1) % len(active_in_order)
    
    if me_idx == bb_idx: return "BB"
    elif me_idx == sb_idx: return "SB"
    elif me_idx == btn_idx: return "BTN"
    else:
        distance = (btn_idx - me_idx) % len(active_in_order)
        if distance == 1: return "CO"
        elif distance == 2: return "MP"
        else: return "UTG"

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/<path:path>')
def static_files(path):
    return send_from_directory('.', path)

@app.route('/api/advice', methods=['POST'])
def get_advice():
    data = request.json
    my_cards = data.get('myCards', [])
    to_call = data.get('toCall', 0)
    pot = data.get('pot', 0)
    history = data.get('history', [])
    
    if not my_cards or '?' in my_cards or len(my_cards) < 2:
        return jsonify({"action": "ОШИБКА", "reason": "Введите свои карты."})

    # Формируем строку для PokerKit (например, "ThTd" или "AhKh")
    try:
        my_hand_pk = my_cards[0] + my_cards[1]
        # Проверка на дубликат карты
        if my_cards[0] == my_cards[1]:
            return jsonify({"action": "ОШИБКА", "reason": "Две одинаковые карты невозможны."})
    except Exception as e:
        return jsonify({"action": "ОШИБКА", "reason": "Ошибка распознавания карт."})

    # Собираем диапазоны соперников из истории
    opponent_ranges = []
    for action in history:
        if "Raise" in action:
            opponent_ranges.append(RAISE_RANGE)
        elif "Call" in action:
            opponent_ranges.append(CALL_RANGE)
    
    # Если никто не входил в игру — добавляем "случайный" диапазон для BB/SB
    if not opponent_ranges:
        if to_call > 0:
            opponent_ranges.append(RAISE_RANGE)
        else:
            opponent_ranges.append("100%") # Все руки

    position = get_my_position(data)
    
    # --- РАСЧЕТ ЭКВИТИ ЧЕРЕЗ POKERKIT ---
    try:
        # Ограничиваем выборку до 500 для скорости
        equities = calculate_equities([my_hand_pk] + opponent_ranges, board_cards=0, sample_count=500)
        my_equity = equities[0] * 100  # В проценты
    except Exception as e:
        print(f"Ошибка PokerKit: {e}")
        return jsonify({"action": "ОШИБКА", "reason": f"Ошибка расчета эквити: {str(e)}"})

    # --- СРАВНЕНИЕ С ПОТ-ОДДСАМИ ---
    if to_call > 0:
        pot_odds = (to_call / (pot + to_call)) * 100
    else:
        pot_odds = 0

    # --- ЛОГИКА СОВЕТА ---
    if to_call == 0:
        # Нет ставки — можно открывать (RFI)
        if my_equity > 60:
            return jsonify({"action": "RAISE", "reason": f"Позиция: {position}. Эквити вашей руки {my_equity:.1f}% против диапазона соперников. Это очень сильная рука, делайте рейз."})
        elif my_equity > 45:
            return jsonify({"action": "CHECK", "reason": f"Позиция: {position}. Эквити {my_equity:.1f}%. Рука средняя, лучше прочекать."})
        else:
            return jsonify({"action": "FOLD", "reason": f"Позиция: {position}. Эквити всего {my_equity:.1f}%. Рука слабая, сброс."})
    else:
        # Есть ставка — сравниваем эквити с пот-оддсами
        if my_equity > pot_odds + 15:
            return jsonify({"action": "RAISE", "reason": f"Позиция: {position}. Ваше эквити {my_equity:.1f}% значительно выше цены колла {pot_odds:.1f}%. Делайте рейз!"})
        elif my_equity > pot_odds:
            return jsonify({"action": "CALL", "reason": f"Позиция: {position}. Эквити {my_equity:.1f}% > пот-оддсов {pot_odds:.1f}%. Колл математически оправдан."})
        else:
            return jsonify({"action": "FOLD", "reason": f"Позиция: {position}. Эквити {my_equity:.1f}% < пот-оддсов {pot_odds:.1f}%. Колл не окупается, фолд."})

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=8091)
