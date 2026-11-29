import os
import json
import glob
import random
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from pokerkit.analysis import calculate_equities

app = Flask(__name__, static_folder='.')
CORS(app)

CHARTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'charts', 'scraper', 'gtowizard-mtt', 'out')
SEAT_ORDER = ['p1', 'p2', 'p3', 'p4', 'p5', 'me', 'p6', 'p7', 'p8']

# Встроенные диапазоны (на случай, если JSON не найден)
# Формат: "Позиция": {"Действие": {"Рука": частота}}
BUILTIN_CHARTS = {
    "UTG": {"RFI": {"AA":1.0,"KK":1.0,"QQ":1.0,"JJ":1.0,"TT":1.0,"99":1.0,"88":1.0,"77":1.0,"AKs":1.0,"AQs":1.0,"AJs":1.0,"ATs":1.0,"KQs":1.0,"AKo":1.0,"AQo":1.0,"AJo":1.0}},
    "MP": {"RFI": {"AA":1.0,"KK":1.0,"QQ":1.0,"JJ":1.0,"TT":1.0,"99":1.0,"88":1.0,"77":1.0,"66":1.0,"AKs":1.0,"AQs":1.0,"AJs":1.0,"ATs":1.0,"A9s":1.0,"KQs":1.0,"KJs":1.0,"AKo":1.0,"AQo":1.0,"AJo":1.0,"ATo":1.0,"KQo":1.0}},
    "CO": {"RFI": {"AA":1.0,"KK":1.0,"QQ":1.0,"JJ":1.0,"TT":1.0,"99":1.0,"88":1.0,"77":1.0,"66":1.0,"55":1.0,"44":1.0,"AKs":1.0,"AQs":1.0,"AJs":1.0,"ATs":1.0,"A9s":1.0,"A8s":1.0,"A7s":1.0,"A6s":1.0,"A5s":1.0,"A4s":1.0,"A3s":1.0,"A2s":1.0,"KQs":1.0,"KJs":1.0,"KTs":1.0,"QJs":1.0,"QTs":1.0,"JTs":1.0,"AKo":1.0,"AQo":1.0,"AJo":1.0,"ATo":1.0,"KQo":1.0,"KJo":1.0,"QJo":1.0}},
    "BTN": {"RFI": {"AA":1.0,"KK":1.0,"QQ":1.0,"JJ":1.0,"TT":1.0,"99":1.0,"88":1.0,"77":1.0,"66":1.0,"55":1.0,"44":1.0,"33":1.0,"22":1.0,"AKs":1.0,"AQs":1.0,"AJs":1.0,"ATs":1.0,"A9s":1.0,"A8s":1.0,"A7s":1.0,"A6s":1.0,"A5s":1.0,"A4s":1.0,"A3s":1.0,"A2s":1.0,"KQs":1.0,"KJs":1.0,"KTs":1.0,"K9s":1.0,"K8s":1.0,"K7s":1.0,"K6s":1.0,"K5s":1.0,"QJs":1.0,"QTs":1.0,"Q9s":1.0,"JTs":1.0,"J9s":1.0,"T9s":1.0,"T8s":1.0,"98s":1.0,"87s":1.0,"76s":1.0,"65s":1.0,"AKo":1.0,"AQo":1.0,"AJo":1.0,"ATo":1.0,"A9o":1.0,"KQo":1.0,"KJo":1.0,"KTo":1.0,"QJo":1.0,"QTo":1.0,"JTo":1.0}},
    "SB": {"RFI": {"AA":1.0,"KK":1.0,"QQ":1.0,"JJ":1.0,"TT":1.0,"99":1.0,"88":1.0,"77":1.0,"66":1.0,"55":1.0,"44":1.0,"33":1.0,"22":1.0,"AKs":1.0,"AQs":1.0,"AJs":1.0,"ATs":1.0,"A9s":1.0,"A8s":1.0,"A7s":1.0,"A6s":1.0,"A5s":1.0,"A4s":1.0,"A3s":1.0,"A2s":1.0,"KQs":1.0,"KJs":1.0,"KTs":1.0,"K9s":1.0,"QJs":1.0,"QTs":1.0,"JTs":1.0,"T9s":1.0,"AKo":1.0,"AQo":1.0,"AJo":1.0,"ATo":1.0,"KQo":1.0,"KJo":1.0}}
}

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

def get_stack_bb(data):
    stacks = data.get('stacks', {})
    me_stack = stacks.get('me', '100')
    if '-' in str(me_stack):
        parts = str(me_stack).split('-')
        try: return int((int(parts[0]) + int(parts[1])) / 2)
        except: return 20
    elif '+' in str(me_stack):
        return 100
    else:
        try: return int(float(me_stack))
        except: return 100

def find_chart_file(stack_bb, scenario, position):
    if not os.path.exists(CHARTS_DIR): return None
    available_dirs = glob.glob(os.path.join(CHARTS_DIR, '*bb'))
    available_stacks = []
    for d in available_dirs:
        try: available_stacks.append(int(os.path.basename(d).replace('bb', '')))
        except: pass
    
    if not available_stacks: return None
        
    closest_stack = min(available_stacks, key=lambda x: abs(x - stack_bb))
    stack_dir = os.path.join(CHARTS_DIR, f"{closest_stack}bb")
    scenario_dir = os.path.join(stack_dir, scenario)
    
    if not os.path.exists(scenario_dir): return None
        
    file_path = None
    if scenario == 'rfi':
        file_path = os.path.join(scenario_dir, f"rfi_{position.lower()}.json")
    else:
        search_pattern = os.path.join(scenario_dir, '*', f"{position.lower()}_vs_*.json")
        files = glob.glob(search_pattern)
        if files: file_path = files[0]

    if not file_path or not os.path.exists(file_path): return None
        
    with open(file_path, 'r') as f:
        return json.load(f)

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
    board = data.get('board', [])
    
    if not my_cards or '?' in my_cards or len(my_cards) < 2:
        return jsonify({"action": "ОШИБКА", "reason": "Введите свои карты."})

    # Парсинг рук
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
    stack_bb = get_stack_bb(data)
    
    # === ПРЕФЛОП ===
    if not board or len(board) == 0:
        scenario = "vs_rfi" if to_call > 0 else "rfi"
        chart_data = find_chart_file(stack_bb, scenario, position)
        
        raise_freq = 0.0
        call_freq = 0.0
        
        if chart_data:
            processed = chart_data.get('processed', {})
            raise_data = processed.get('raise', {})
            call_data = processed.get('call', {})
            
            def get_freq(data_dict, hand):
                if hand in data_dict and isinstance(data_dict[hand], (int, float)): return data_dict[hand]
                for k, v in data_dict.items():
                    if isinstance(v, dict) and hand in v: return v[hand]
                return 0.0
            
            raise_freq = get_freq(raise_data, hand_str)
            call_freq = get_freq(call_data, hand_str)
        else:
            # Fallback на встроенные чарты
            builtin = BUILTIN_CHARTS.get(position, {}).get("RFI", {})
            if hand_str in builtin:
                raise_freq = builtin[hand_str]
        
        # Если нашли частоты в чарте
        if raise_freq > 0 or call_freq > 0:
            fold_freq = max(0.0, 1.0 - raise_freq - call_freq)
            
            # Выбираем действие на основе случайности (для смешанных стратегий)
            rand = random.random()
            if rand < raise_freq:
                action = "RAISE"
            elif rand < raise_freq + call_freq:
                action = "CALL"
            else:
                action = "FOLD"
                
            sizing = "2.5 BB" if position in ["UTG", "MP", "CO", "BTN"] else "3 BB"
            if action == "RAISE":
                reason = f"Позиция: {position}. Стек: {stack_bb}bb. Частоты GTO: Рейз {raise_freq*100:.0f}%, Колл {call_freq*100:.0f}%, Фолд {fold_freq*100:.0f}%. Рекомендуется Рейз до {sizing}."
            elif action == "CALL":
                reason = f"Позиция: {position}. Стек: {stack_bb}bb. Частоты GTO: Рейз {raise_freq*100:.0f}%, Колл {call_freq*100:.0f}%, Фолд {fold_freq*100:.0f}%. Рекомендуется Колл."
            else:
                reason = f"Позиция: {position}. Стек: {stack_bb}bb. Частоты GTO: Рейз {raise_freq*100:.0f}%, Колл {call_freq*100:.0f}%, Фолд {fold_freq*100:.0f}%. Рекомендуется Фолд."
                
            return jsonify({"action": action, "reason": reason})
        else:
            return jsonify({"action": "FOLD", "reason": f"Позиция: {position}. Стек: {stack_bb}bb. Руки {hand_str} нет в чартах открытия/защиты. Фолд."})

    # === ПОСТФЛОП (Математика и EV) ===
    else:
        # Собираем карты для PokerKit (мои + борд)
        my_pk_hand = my_cards[0] + my_cards[1]
        board_cards = "".join(board)
        
        # Считаем эквити против случайного оппонента (упрощенно)
        try:
            equities = calculate_equities([my_pk_hand, "random"], board_cards=board_cards, sample_count=300)
            my_equity = equities[0] # от 0 до 1
        except Exception as e:
            return jsonify({"action": "ОШИБКА", "reason": f"Ошибка PokerKit: {str(e)}"})

        # Пот-оддсы
        pot_odds = to_call / (pot + to_call) if (pot + to_call) > 0 else 0

        # Считаем EV для разных действий
        # EV(Check/Call) = Equity * Pot - (1 - Equity) * ToCall
        ev_call = (my_equity * pot) - ((1 - my_equity) * to_call)
        
        # Если мы можем чекнуть (to_call == 0)
        if to_call == 0:
            # EV ставки разных размеров
            # Предполагаем, что оппонент фолдит 40% на ставку 50% банка, и 60% на 75%
            bet_sizes = [0.33, 0.5, 0.75]
            best_bet_ev = 0
            best_bet_size = 0
            
            for size in bet_sizes:
                bet_amount = pot * size
                fold_prob = 0.4 if size <= 0.5 else 0.6 # Упрощенная модель
                
                # EV ставки: (Fold% * Pot) + (Call% * (Equity * (Pot + 2*Bet) - Bet))
                ev_bet = (fold_prob * pot) + ((1 - fold_prob) * ((my_equity * (pot + 2 * bet_amount)) - bet_amount))
                
                if ev_bet > best_bet_ev:
                    best_bet_ev = ev_bet
                    best_bet_size = size
            
            if best_bet_ev > (my_equity * pot): # Если ставить выгоднее, чем чекать
                return jsonify({
                    "action": "RAISE",
                    "reason": f"Позиция: {position}. Эквити: {my_equity*100:.1f}%. Математически выгодно делать ставку размером {int(best_bet_size*100)}% банка (EV: +{best_bet_ev:.1f} BB)."
                })
            else:
                return jsonify({
                    "action": "CHECK",
                    "reason": f"Позиция: {position}. Эквити: {my_equity*100:.1f}%. Ставка не принесет максимум EV. Рекомендуется Чек."
                })
                
        # Если нужно коллировать
        else:
            if my_equity > pot_odds + 0.1:
                return jsonify({
                    "action": "RAISE",
                    "reason": f"Позиция: {position}. Эквити: {my_equity*100:.1f}% значительно выше пот-оддсов ({pot_odds*100:.1f}%). Рекомендуется Рейз."
                })
            elif my_equity > pot_odds:
                return jsonify({
                    "action": "CALL",
                    "reason": f"Позиция: {position}. Эквити: {my_equity*100:.1f}% > пот-оддсов ({pot_odds*100:.1f}%). Колл математически оправдан (EV: +{ev_call:.1f} BB)."
                })
            else:
                return jsonify({
                    "action": "FOLD",
                    "reason": f"Позиция: {position}. Эквити: {my_equity*100:.1f}% < пот-оддсов ({pot_odds*100:.1f}%). Колл невыгоден (EV: {ev_call:.1f} BB). Фолд."
                })

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=8091)
