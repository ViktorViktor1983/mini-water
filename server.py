from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder='.')
CORS(app)

SEAT_ORDER = ['p1', 'p2', 'p3', 'p4', 'p5', 'me', 'p6', 'p7', 'p8']

# --- ТОЧНЫЕ ДИАПАЗОНЫ (БЕЗ ОШИБОК GITHUB) ---

# Открытие (RFI)
UTG_OPEN = ["AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "AKs", "AQs", "AJs", "ATs", "KQs", "AKo", "AQo", "AJo"]
MP_OPEN = ["AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "AKs", "AQs", "AJs", "ATs", "A9s", "KQs", "KJs", "AKo", "AQo", "AJo", "ATo", "KQo"]
CO_OPEN = ["AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "55", "44", "AKs", "AQs", "AJs", "ATs", "A9s", "A8s", "A7s", "A6s", "A5s", "A4s", "A3s", "A2s", "KQs", "KJs", "KTs", "QJs", "QTs", "JTs", "AKo", "AQo", "AJo", "ATo", "KQo", "KJo", "QJo"]
BTN_OPEN = ["AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "55", "44", "33", "22", "AKs", "AQs", "AJs", "ATs", "A9s", "A8s", "A7s", "A6s", "A5s", "A4s", "A3s", "A2s", "KQs", "KJs", "KTs", "K9s", "K8s", "K7s", "K6s", "K5s", "QJs", "QTs", "Q9s", "JTs", "J9s", "T9s", "T8s", "98s", "87s", "76s", "65s", "AKo", "AQo", "AJo", "ATo", "A9o", "KQo", "KJo", "KTo", "QJo", "QTo", "JTo"]
SB_OPEN = ["AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "55", "44", "33", "22", "AKs", "AQs", "AJs", "ATs", "A9s", "A8s", "A7s", "A6s", "A5s", "A4s", "A3s", "A2s", "KQs", "KJs", "KTs", "K9s", "QJs", "QTs", "JTs", "T9s", "AKo", "AQo", "AJo", "ATo", "KQo", "KJo"]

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

def get_my_zone(data):
    stacks = data.get('stacks', {})
    me_stack = stacks.get('me', '100')
    if '-' in str(me_stack) or '+' in str(me_stack): return str(me_stack)
    try:
        val = float(me_stack)
        if val < 15: return "0-15"
        elif val < 25: return "15-25"
        elif val < 40: return "25-40"
        elif val < 100: return "40-100"
        else: return "100+"
    except: return "100+"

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
    
    if not my_cards or '?' in my_cards or len(my_cards) < 2:
        return jsonify({"action": "ОШИБКА", "reason": "Введите свои карты (нажмите на слоты ?)"})

    try:
        card1, card2 = my_cards[0], my_cards[1]
        rank1, suit1 = card1[0], card1[1]
        rank2, suit2 = card2[0], card2[1]
        ranks = "23456789TJQKA"
        r1_idx = ranks.index(rank1)
        r2_idx = ranks.index(rank2)
        is_pair = rank1 == rank2
        is_suited = suit1 == suit2
        high_rank = rank1 if r1_idx > r2_idx else rank2
        low_rank = rank2 if r1_idx > r2_idx else rank1
        
        if is_pair: hand_str = high_rank + low_rank
        elif is_suited: hand_str = high_rank + low_rank + "s"
        else: hand_str = high_rank + low_rank + "o"
    except Exception as e:
        return jsonify({"action": "ОШИБКА", "reason": "Ошибка распознавания карт."})

    position = get_my_position(data)
    zone = get_my_zone(data)
    
    # Короткий стек (0-15) - режим Push/Fold
    if zone == "0-15":
        is_push = hand_str in ["AA", "KK", "QQ", "JJ", "TT", "99", "AKs", "AKo", "AQs", "AJs", "KQs"] or (position in ["BTN", "CO", "SB"] and hand_str in ["88", "77", "66", "55", "44", "33", "22", "ATs", "KJs", "KTs", "QJs", "JTs", "AJo", "KQo"])
        if is_push:
            return jsonify({"action": "ALL-IN", "reason": f"Позиция: {position}. Зона стека: {zone}bb (Push/Fold). {hand_str} — сильная рука для пуша. Идите олл-ин."})
        else:
            return jsonify({"action": "FOLD", "reason": f"Позиция: {position}. Зона стека: {zone}bb (Push/Fold). С {hand_str} в этой зоне лучше сбросить."})
    
    # Если была ставка
    if to_call > 0:
        if hand_str in ["AA", "KK", "QQ", "JJ", "AKs", "AKo"]:
            return jsonify({"action": "RAISE", "reason": f"Позиция: {position}. У вас премиум-рука {hand_str}. Делайте 3-бет."})
        elif hand_str in ["TT", "99", "AQs", "AJs", "KQs", "AQo"] and position in ["BTN", "CO", "BB"]:
            return jsonify({"action": "CALL", "reason": f"Позиция: {position}. У вас {hand_str} — сильная рука. Позиция позволяет заколировать {to_call}bb."})
        elif position == "BB" and hand_str in ["22", "33", "44", "55", "66", "77", "88", "JTs", "T9s", "98s", "87s", "76s", "65s", "A2s", "A3s", "A4s", "A5s", "KTs", "K9s", "QTs", "QJs"]:
             return jsonify({"action": "CALL", "reason": f"Позиция: {position}. У вас {hand_str}. На BB у вас отличные шансы заколировать."})
        else:
            if position in ["UTG", "MP"]:
                return jsonify({"action": "FOLD", "reason": f"Позиция: {position}. С {hand_str} из ранней позиции против рейза {to_call}bb играть не стоит. Фолд."})
            else:
                return jsonify({"action": "FOLD", "reason": f"Позиция: {position}. С {hand_str} против {to_call}bb эта рука не окупается. Фолд."})
    
    # Если ставок нет (Open Raise)
    else:
        is_open = False
        if position == "UTG": is_open = hand_str in UTG_OPEN
        elif position == "MP": is_open = hand_str in MP_OPEN
        elif position == "CO": is_open = hand_str in CO_OPEN
        elif position == "BTN": is_open = hand_str in BTN_OPEN
        elif position == "SB": is_open = hand_str in SB_OPEN
        
        if is_open:
            return jsonify({"action": "RAISE", "reason": f"Позиция: {position}. У вас {hand_str} — рука из вашего диапазона открытия. Делайте рейз."})
        elif position == "BB":
            return jsonify({"action": "CHECK", "reason": f"Позиция: {position}. С {hand_str} можно прочекать."})
        else:
            return jsonify({"action": "FOLD", "reason": f"Позиция: {position}. С {hand_str} лучше сбросить, эта рука слишком слабая для открытия с этой позиции."})

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=8091)
