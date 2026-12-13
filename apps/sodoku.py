"""
apps/sodoku.py -- SCS app, 1050 x 700, multiplayer Sudoku race over Match.

Model: extensions.match, generic. Controller: onAppStart, onMousePress,
onKeyPress, async flows here. View: redrawAll here, and only here.

Race rules: same puzzle for both players, first to finish wins,
3 mistakes loses. A wrong digit counts as a mistake and is not
placed, so a published board never contains a wrong digit.

GAME_STATE_SCHEMA is the authoritative schema, declared by the
first connecting client for this game_id. It carries the full
game state for one player: puzzle, board, notes, mistakes,
filled, finished, resigned, elapsed, round, difficulty, seed,
name, color, selected. Each client publishes its own game state
with publish_game_state, and receives the opponent exact game
state on the stream. Each player therefore knows the exact
state of both games: own board locally, opponent board from
the stream.

Boards are strings, like viper missiles: puzzle and board are
81-char strings, notes are a 729-char string (81 cells x 9
digits, 1 means the note is set). That fits the schema string
type and the 8192 byte state limit.

Puzzle sharing: the puzzle is derived from room_id + round +
difficulty, so both clients generate the same puzzle
independently. The puzzle string is also published, and a
non-synchronizer with no moves yet adopts an opponent puzzle
for the same round if it differs, so the exact puzzle is
guaranteed even if room seeds ever diverge.

Run: http://localhost:8000/?app=sodoku
"""

from scs import *
from browser import aio
from extensions.match import MatchClient
import random

APP_WIDTH = 1050
APP_HEIGHT = 700

ENVIRONMENT_NAME = 'sodoku-race'
GAME_ID = 'sodoku-race'
GAME_MODE = 'default'
DISCONNECTION_TIME_SEC = 60
EMPTY_GAME_TTL_SEC = 300
HEARTBEAT_STEPS = 600

GAME_STATE_SCHEMA = {
    'version': 1,
    'fields': {
        'puzzle': {'type': 'string', 'authority': 'client',
                   'min': 81, 'max': 81},
        'board': {'type': 'string', 'authority': 'client',
                  'min': 81, 'max': 81},
        'notes': {'type': 'string', 'authority': 'client',
                  'max': 729},
        'mistakes': {'type': 'int', 'authority': 'client',
                     'min': 0, 'max': 3, 'default': 0},
        'filled': {'type': 'int', 'authority': 'client',
                   'min': 0, 'max': 81, 'default': 0},
        'finished': {'type': 'int', 'authority': 'client',
                     'min': 0, 'max': 1, 'default': 0},
        'resigned': {'type': 'int', 'authority': 'client',
                     'min': 0, 'max': 1, 'default': 0},
        'elapsed': {'type': 'int', 'authority': 'client',
                    'min': 0, 'default': 0},
        'round': {'type': 'int', 'authority': 'client',
                  'min': 1, 'default': 1},
        'difficulty': {'type': 'string', 'authority': 'client',
                       'default': 'medium'},
        'seed': {'type': 'int', 'authority': 'client',
                 'min': 0, 'default': 0},
        'name': {'type': 'string', 'authority': 'client'},
        'color': {'type': 'string', 'authority': 'client'},
        'selected': {'type': 'int', 'authority': 'client',
                     'min': -1, 'max': 80, 'default': -1},
    },
}

NAME_RECT = (20, 18, 200, 32)
JOIN_RECT = (230, 18, 90, 32)
LEAVE_RECT = (330, 18, 90, 32)
NEW_RECT = (430, 18, 110, 32)
REMATCH_RECT = (550, 18, 110, 32)
EASY_RECT = (670, 18, 70, 32)
MED_RECT = (745, 18, 80, 32)
HARD_RECT = (830, 18, 70, 32)
RECONNECT_RECT = (910, 18, 120, 32)

OWN_BOARD_X = 20
OWN_BOARD_Y = 88
OWN_CELL = 52
OWN_BOARD_W = 468
OWN_BOARD_H = 468

OPP_BOARD_X = 520
OPP_BOARD_Y = 88
OPP_CELL = 28
OPP_BOARD_W = 252
OPP_BOARD_H = 252

OPP_PANEL_X = 800
OPP_PANEL_Y = 88
OPP_PANEL_W = 230
OPP_PANEL_H = 252

NUM_PAD_Y = 570
NOTES_RECT = (20, 620, 100, 32)
ERASE_RECT = (130, 620, 90, 32)
HINT_RECT = (230, 620, 90, 32)
UNDO_RECT = (330, 620, 90, 32)
RESIGN_RECT = (430, 620, 90, 32)

LOG_X = 520
LOG_Y = 360
LOG_W = 510
LOG_H = 290

# [STRIPPED 75 bytes]
# Sudoku engine: generator + solver, seeded, unique-solution check.
# [STRIPPED 75 bytes]

def _candidates(board, idx):
    row = idx // 9
    col = idx % 9
    br = (row // 3) * 3
    bc = (col // 3) * 3
    used = set()
    for i in range(9):
        used.add(board[row * 9 + i])
        used.add(board[i * 9 + col])
    for r in range(3):
        for c in range(3):
            used.add(board[(br + r) * 9 + bc + c])
    out = []
    for d in range(1, 10):
        if d not in used:
            out.append(d)
    return out

def _solve_count(board, limit):
    best = -1
    best_cands = None
    for i in range(81):
        if board[i] == 0:
            cands = _candidates(board, i)
            if len(cands) == 0:
                return 0
            if best_cands is None or len(cands) < len(best_cands):
                best = i
                best_cands = cands
                if len(cands) == 1:
                    break
    if best == -1:
        return 1
    count = 0
    for d in best_cands:
        board[best] = d
        count = count + _solve_count(board, limit - count)
        board[best] = 0
        if count >= limit:
            break
    return count

def _solve_one_rec(board):
    best = -1
    best_cands = None
    for i in range(81):
        if board[i] == 0:
            cands = _candidates(board, i)
            if len(cands) == 0:
                return False
            if best_cands is None or len(cands) < len(best_cands):
                best = i
                best_cands = cands
                if len(cands) == 1:
                    break
    if best == -1:
        return True
    for d in best_cands:
        board[best] = d
        if _solve_one_rec(board):
            return True
        board[best] = 0
    return False

def _solve_one(board):
    b = list(board)
    if _solve_one_rec(b):
        return b
    return None

def _generate_full(rng):
    board = [0] * 81

    def rec(b):
        best = -1
        best_cands = None
        for i in range(81):
            if b[i] == 0:
                cands = _candidates(b, i)
                rng.shuffle(cands)
                if len(cands) == 0:
                    return False
                if best_cands is None or len(cands) < len(best_cands):
                    best = i
                    best_cands = cands
                    if len(cands) == 1:
                        break
        if best == -1:
            return True
        for d in best_cands:
            b[best] = d
            if rec(b):
                return True
            b[best] = 0
        return False

    rec(board)
    return board

def _generate_puzzle(seed, difficulty):
    rng = random.Random(seed)
    solution = _generate_full(rng)
    puzzle = list(solution)
    if difficulty == 'easy':
        target = 44
    elif difficulty == 'hard':
        target = 28
    else:
        target = 36
    order = list(range(81))
    rng.shuffle(order)
    for idx in order:
        givens = 0
        for v in puzzle:
            if v != 0:
                givens = givens + 1
        if givens <= target:
            break
        saved = puzzle[idx]
        if saved == 0:
            continue
        puzzle[idx] = 0
        test = list(puzzle)
        cnt = _solve_count(test, 2)
        if cnt != 1:
            puzzle[idx] = saved
    return puzzle, solution

def _seed_for(room_id, round_num, difficulty):
    s = str(room_id or 'offline') + '|' + str(round_num) + '|' + str(difficulty)
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xffffffff
    return h

def _board_to_str(board):
    out = ''
    for v in board:
        out = out + str(v)
    return out

def _str_to_board(s):
    if not isinstance(s, str) or len(s) != 81:
        return None
    out = []
    for ch in s:
        if ch < '0' or ch > '9':
            return None
        out.append(int(ch))
    return out

def _notes_to_str(notes):
    out = ''
    for cell in notes:
        for d in range(1, 10):
            if d in cell:
                out = out + '1'
            else:
                out = out + '0'
    return out

def _empty_notes():
    out = []
    for _ in range(81):
        out.append(set())
    return out

def _str_to_notes(s):
    if not isinstance(s, str) or len(s) != 729:
        return _empty_notes()
    out = []
    pos = 0
    for i in range(81):
        st = set()
        for d in range(1, 10):
            if s[pos] == '1':
                st.add(d)
            pos = pos + 1
        out.append(st)
    return out

def _filled_count(board):
    n = 0
    for v in board:
        if v != 0:
            n = n + 1
    return n

# [STRIPPED 75 bytes]
# Small helpers.
# [STRIPPED 75 bytes]

def _inside(x, y, rect):
    return rect[0] <= x <= rect[0] + rect[2] and rect[1] <= y <= rect[1] + rect[3]

def _shorten(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit] + '...'

def add_log(app, message):
    app.log.append(_shorten(str(message), 72))
    if len(app.log) > 6:
        app.log = app.log[-6:]

def _sync_from_client(app):
    try:
        app.client_id = app.client.client_id
    except Exception:
        pass
    try:
        app.session_id = app.client.session_id
    except Exception:
        pass
    try:
        app.room_id = app.client.room_id
    except Exception:
        pass
    try:
        app.is_synchronizer = bool(app.client.is_synchronizer)
    except Exception:
        pass

def _on_stream_open(app):
    app.stream_open = True
    app.stream_status = 'Stream: open'
    add_log(app, 'stream open')

def _on_stream_close(app):
    app.stream_open = False
    app.stream_status = 'Stream: closed'
    add_log(app, 'stream closed')

def _on_stream_error(app, _event=None):
    app.stream_open = False
    app.stream_status = 'Stream: error'
    add_log(app, 'stream error')

def _make_client(app):
    return MatchClient(
        on_mp=lambda mp: apply_mp(app, mp),
        on_signal=lambda signals: apply_game_state(app, signals),
        on_stream_open=lambda: _on_stream_open(app),
        on_stream_close=lambda: _on_stream_close(app),
        on_stream_error=lambda _ev=None: _on_stream_error(app, _ev))

def _state_of(entry):
    if isinstance(entry, dict) and isinstance(entry.get('state'), dict):
        return entry['state']
    if isinstance(entry, dict) and isinstance(entry.get('game_state'), dict):
        return entry['game_state']
    if isinstance(entry, dict):
        return entry
    return {}

def _client_id_of(entry, fallback_id):
    if not isinstance(entry, dict):
        return fallback_id
    cid = entry.get('clientId')
    if cid is None:
        cid = entry.get('client_id')
    if cid is None:
        cid = fallback_id
    return cid

def _game_state_payload(app):
    return {
        'puzzle': _board_to_str(app.puzzle),
        'board': _board_to_str(app.board),
        'notes': _notes_to_str(app.notes),
        'mistakes': int(app.mistakes),
        'filled': int(_filled_count(app.board)),
        'finished': int(app.finished),
        'resigned': int(app.resigned),
        'elapsed': int(app.elapsed),
        'round': int(app.round),
        'difficulty': str(app.difficulty),
        'seed': int(app.seed),
        'name': str(app.name or 'player'),
        'color': str(app.my_color),
        'selected': int(app.selected),
    }

def _is_game_over(app):
    return (app.finished == 1 or app.resigned == 1 or app.mistakes >= 3
            or app.opp_finished == 1 or app.opp_resigned == 1
            or app.opp_mistakes >= 3)

def _check_end(app):
    if app.finished == 1 and app.mistakes < 3:
        if app.opp_finished == 1:
            if int(app.elapsed) <= int(app.opp_elapsed):
                app.winner_id = 'you'
                app.end_reason = 'solved'
                app.status = 'You win! Both finished, you were faster.'
            else:
                app.winner_id = 'opp'
                app.end_reason = 'solved'
                app.status = 'Opponent wins! Both finished, opponent was faster.'
        else:
            app.winner_id = 'you'
            app.end_reason = 'solved'
            app.status = 'You win! Puzzle solved.'
        return
    if app.mistakes >= 3:
        if app.opp_mistakes >= 3:
            app.winner_id = None
            app.end_reason = 'both-bust'
            app.status = 'Draw! Both hit 3 mistakes.'
        elif app.opp_finished == 1:
            app.winner_id = 'opp'
            app.end_reason = 'opponent-solved'
            app.status = 'Opponent wins! You hit 3 mistakes.'
        else:
            app.winner_id = 'opp'
            app.end_reason = 'bust'
            app.status = 'Opponent wins! You hit 3 mistakes.'
        return
    if app.resigned == 1:
        app.winner_id = 'opp'
        app.end_reason = 'resigned'
        app.status = 'Opponent wins! You resigned.'
        return
    if app.opp_finished == 1:
        app.winner_id = 'opp'
        app.end_reason = 'opponent-solved'
        app.status = 'Opponent wins! Opponent solved first.'
        return
    if app.opp_resigned == 1:
        app.winner_id = 'you'
        app.end_reason = 'opponent-resigned'
        app.status = 'You win! Opponent resigned.'
        return
    if app.opp_mistakes >= 3:
        app.winner_id = 'you'
        app.end_reason = 'opponent-bust'
        app.status = 'You win! Opponent hit 3 mistakes.'
        return
    app.winner_id = None
    app.end_reason = None
    if app.client is not None:
        app.status = 'Racing! Same puzzle, first to finish wins. 3 mistakes loses.'

def _reset_to_puzzle(app):
    app.board = list(app.puzzle)
    app.notes = _empty_notes()
    app.mistakes = 0
    app.finished = 0
    app.resigned = 0
    app.selected = -1
    app.undo = []
    app.elapsed = 0
    app.timer_steps = 0
    app.winner_id = None
    app.end_reason = None
    app.dirty = True

def _push_undo(app):
    snap_notes = []
    for s in app.notes:
        snap_notes.append(set(s))
    app.undo.append((list(app.board), snap_notes, int(app.mistakes)))
    if len(app.undo) > 50:
        app.undo = app.undo[1:]

# [STRIPPED 75 bytes]
# Multiplayer: apply opponent GAME_STATE_SCHEMA, publish own.
# [STRIPPED 75 bytes]

def _parse_client_left(app, entry):
    cid = entry
    if isinstance(entry, dict):
        cid = _client_id_of(entry, None)
        if cid is None:
            cid = entry.get('clientId') or entry.get('client_id')
    if cid is not None and cid == app.opp_client_id:
        app.opp_present = False
        app.opp_name = '-'
        add_log(app, 'opponent left')

def _parse_game_state_entry(app, entry, fallback_id=None):
    if not isinstance(entry, dict):
        return
    cid = _client_id_of(entry, fallback_id)
    if cid is None:
        return
    if app.client_id is not None and cid == app.client_id:
        return
    state = _state_of(entry)
    if not isinstance(state, dict):
        return
    if 'puzzle' not in state and 'board' not in state:
        return
    puzzle_s = state.get('puzzle')
    board_s = state.get('board')
    notes_s = state.get('notes')
    puzzle = _str_to_board(puzzle_s) if isinstance(puzzle_s, str) else None
    board = _str_to_board(board_s) if isinstance(board_s, str) else None
    if puzzle is None or board is None:
        return
    try:
        opp_mistakes = int(state.get('mistakes', 0))
    except Exception:
        opp_mistakes = 0
    try:
        opp_finished = int(state.get('finished', 0))
    except Exception:
        opp_finished = 0
    try:
        opp_resigned = int(state.get('resigned', 0))
    except Exception:
        opp_resigned = 0
    try:
        opp_elapsed = int(state.get('elapsed', 0))
    except Exception:
        opp_elapsed = 0
    try:
        opp_round = int(state.get('round', 1))
    except Exception:
        opp_round = 1
    try:
        opp_selected = int(state.get('selected', -1))
    except Exception:
        opp_selected = -1
    try:
        opp_seed = int(state.get('seed', 0))
    except Exception:
        opp_seed = 0
    opp_difficulty = state.get('difficulty') or 'medium'
    opp_name = state.get('name') or 'opponent'
    opp_color = state.get('color') or 'rgb(255,120,120)'
    app.opp_client_id = cid
    app.opp_present = True
    app.opp_puzzle = list(puzzle)
    app.opp_board = list(board)
    if isinstance(notes_s, str):
        app.opp_notes = _str_to_notes(notes_s)
    else:
        app.opp_notes = _empty_notes()
    app.opp_mistakes = opp_mistakes
    app.opp_finished = opp_finished
    app.opp_resigned = opp_resigned
    app.opp_elapsed = opp_elapsed
    app.opp_round = opp_round
    app.opp_difficulty = opp_difficulty
    app.opp_name = opp_name
    app.opp_color = opp_color
    app.opp_selected = opp_selected
    app.opp_seed = opp_seed
    if opp_round > app.round:
        app.round = opp_round
        app.difficulty = opp_difficulty
        app.seed = opp_seed
        app.puzzle = list(puzzle)
        sol = _solve_one(puzzle)
        if sol is not None:
            app.solution = sol
        _reset_to_puzzle(app)
        add_log(app, 'New puzzle from opponent, round ' + str(app.round))
        _check_end(app)
        return
    if opp_round == app.round and _board_to_str(puzzle) != _board_to_str(app.puzzle):
        if not app.is_synchronizer:
            givens = 0
            for v in app.puzzle:
                if v != 0:
                    givens = givens + 1
            if _filled_count(app.board) == givens:
                app.puzzle = list(puzzle)
                sol = _solve_one(puzzle)
                if sol is not None:
                    app.solution = sol
                _reset_to_puzzle(app)
                add_log(app, 'Adopted opponent puzzle for round ' + str(app.round))
                _check_end(app)
                return
    if (opp_round == app.round and opp_mistakes == 0
            and opp_finished == 0 and opp_resigned == 0
            and list(board) == list(puzzle)):
        if app.finished == 1 or app.resigned == 1 or app.mistakes >= 3:
            if (list(app.board) != list(app.puzzle) or app.mistakes != 0
                    or app.finished != 0 or app.resigned != 0):
                _reset_to_puzzle(app)
                add_log(app, 'Opponent rematched, board reset.')
                _check_end(app)
                return
    _check_end(app)

def apply_game_state(app, signals):
    if not isinstance(signals, dict):
        return
    candidates = [signals]
    for key in ('mp', 'signals', 'state', 'room', 'data', 'realtime', 'match', 'game_state', 'game'):
        if isinstance(signals.get(key), dict):
            candidates.append(signals[key])
            for sub in ('state', 'room', 'data', 'realtime', 'match', 'game_state'):
                if isinstance(signals[key].get(sub), dict):
                    candidates.append(signals[key][sub])
    for cand in candidates:
        for pk in ('character-state-update', 'character_state_update',
                   'game-state-update', 'game_state_update'):
            v = cand.get(pk)
            if isinstance(v, dict):
                if isinstance(v.get('updates'), list):
                    for e in v['updates']:
                        _parse_game_state_entry(app, e)
                else:
                    _parse_game_state_entry(app, v)
            elif isinstance(v, list):
                for e in v:
                    _parse_game_state_entry(app, e)
        chars = cand.get('characters')
        if isinstance(chars, dict):
            for k in chars:
                _parse_game_state_entry(app, chars[k], fallback_id=k)
        elif isinstance(chars, list):
            for e in chars:
                _parse_game_state_entry(app, e)
        ch = cand.get('character')
        if isinstance(ch, dict):
            _parse_game_state_entry(app, ch)
        elif isinstance(ch, list):
            for e in ch:
                _parse_game_state_entry(app, e)
        gs = cand.get('game_state')
        if isinstance(gs, dict) and 'board' in gs:
            _parse_game_state_entry(app, gs)
        for pk in ('client-left', 'client_left', 'clientLeft'):
            v = cand.get(pk)
            if isinstance(v, dict):
                _parse_client_left(app, v)
            elif isinstance(v, list):
                for e in v:
                    _parse_client_left(app, e)
            elif isinstance(v, str):
                _parse_client_left(app, v)

def apply_mp(app, mp):
    if not isinstance(mp, dict):
        return
    room = mp.get('room')
    if isinstance(room, dict):
        rid = room.get('roomId')
        if rid is None:
            rid = room.get('room_id')
        if rid is not None:
            app.room_id = rid
    if isinstance(mp.get('connection'), dict):
        conn = mp['connection']
        if conn.get('isSynchronizer') is not None:
            app.is_synchronizer = bool(conn['isSynchronizer'])
    if mp.get('synchronizer') is not None:
        sync = mp['synchronizer']
        if isinstance(sync, str):
            app.is_synchronizer = (sync == app.client_id)
        elif isinstance(sync, dict):
            sid = sync.get('clientId') or sync.get('client_id')
            if sid is not None:
                app.is_synchronizer = (sid == app.client_id)
    match = mp.get('match')
    if not isinstance(match, dict):
        if mp.get('match_status') is not None:
            match = {'status': mp.get('match_status')}
        else:
            return
    if match.get('roomId') is not None:
        app.room_id = match['roomId']
    if match.get('room_id') is not None:
        app.room_id = match['room_id']
    status = match.get('status')
    if status == 'queued':
        app.match_status = 'queued'
        pos = match.get('queuePosition')
        if pos is None:
            pos = match.get('queue_position')
        app.queue_position = pos
        app.status = 'Queued (position ' + str(pos) + ') - waiting...'
    elif status in ('matched', 'ready'):
        if app.match_status != 'matched' and app.match_status != 'ready':
            app.status = 'Ready! Room ' + str(app.room_id or '')
        app.match_status = status
    elif status == 'finished':
        app.match_status = 'finished'
        app.status = 'Game over.'

def _handle_disconnect(app):
    app.client = None
    app.client_id = None
    app.stream_open = False
    app.stream_status = 'Stream: closed'
    app.status = 'Disconnected, Join again.'

async def do_publish_game_state(app):
    if app.client is None or app.client_id is None:
        return
    if app.publishing:
        return
    app.publishing = True
    try:
        result = await app.client.publish_game_state(_game_state_payload(app))
        if isinstance(result, dict) and '_status' in result:
            st = result.get('_status')
            if st == 403:
                add_log(app, 'publish 403 disconnected, re-join needed')
                _handle_disconnect(app)
            elif st and st >= 400:
                add_log(app, 'publish ' + str(st) + ': ' + _shorten(str(result), 80))
    except Exception as err:
        add_log(app, 'publish: ' + str(err))
    app.publishing = False
    app.dirty = False

async def do_heartbeat(app):
    if app.client is None or app.client_id is None:
        return
    try:
        result = await app.client.heartbeat()
        if isinstance(result, dict) and result.get('_status') == 403:
            add_log(app, 'heartbeat 403 disconnected, re-join needed')
            _handle_disconnect(app)
    except Exception as err:
        add_log(app, 'heartbeat: ' + str(err))

async def do_join(app):
    if app.joining or app.client is not None:
        return
    app.joining = True
    app.status = 'Joining...'
    name = app.name or 'player'
    try:
        client = _make_client(app)
        data = await client.join_realtime(
            environment_name=ENVIRONMENT_NAME,
            character_name=name,
            game_id=GAME_ID,
            display_name=name,
            skill=1000,
            max_players_per_room=2,
            min_players_per_room=1,
            requires_matchmaking=False,
            disconnection_time_sec=DISCONNECTION_TIME_SEC,
            empty_game_ttl_sec=EMPTY_GAME_TTL_SEC,
            game_state_schema=GAME_STATE_SCHEMA)
        if client.client_id is None:
            add_log(app, 'join failed: ' + _shorten(str(data), 100))
            app.status = 'Join failed, see log.'
            app.client = None
            app.joining = False
            return
        app.client = client
        _sync_from_client(app)
        if getattr(client, 'game_state_schema', None) is not None:
            app.game_state_schema = client.game_state_schema
        if not app.joined_once:
            seed = _seed_for(app.room_id, app.round, app.difficulty)
            puzzle, solution = _generate_puzzle(seed, app.difficulty)
            app.puzzle = puzzle
            app.solution = solution
            app.seed = seed
            _reset_to_puzzle(app)
            app.joined_once = True
        app.last_heartbeat_step = app.step
        if app.match_status == 'queued':
            app.status = 'Queued (position ' + str(app.queue_position) + ') - waiting...'
        else:
            app.status = 'Ready! Room ' + str(app.room_id or '')
        add_log(app, 'joined: ' + _shorten(str(data), 100))
        client.connect_stream()
        await do_publish_game_state(app)
    except Exception as err:
        add_log(app, 'join failed: ' + str(err))
        app.status = 'Join failed, see log.'
        app.client = None
    app.joining = False

async def do_leave(app):
    if app.client is not None:
        try:
            await app.client.leave()
        except Exception as err:
            add_log(app, 'leave: ' + str(err))
    app.client = None
    app.client_id = None
    app.stream_open = False
    app.stream_status = 'Stream: closed'
    app.status = 'Left. Click Join to play again.'

async def do_reconnect(app):
    if app.client is None:
        await do_join(app)
        return
    try:
        app.client.connect_stream()
        await do_publish_game_state(app)
        app.status = 'Reconnecting stream...'
    except Exception as err:
        add_log(app, 'reconnect: ' + str(err))

async def do_new_puzzle(app):
    app.round = int(app.round) + 1
    seed = _seed_for(app.room_id, app.round, app.difficulty)
    puzzle, solution = _generate_puzzle(seed, app.difficulty)
    app.puzzle = puzzle
    app.solution = solution
    app.seed = seed
    _reset_to_puzzle(app)
    app.status = 'New puzzle, round ' + str(app.round) + '. Racing!'
    add_log(app, 'New puzzle, round ' + str(app.round))
    if app.client is not None:
        await do_publish_game_state(app)

async def do_rematch(app):
    _reset_to_puzzle(app)
    app.status = 'Rematch! Same puzzle, racing again.'
    add_log(app, 'Rematch, same puzzle.')
    if app.client is not None:
        await do_publish_game_state(app)

# [STRIPPED 75 bytes]
# Game actions.
# [STRIPPED 75 bytes]

def _place_digit(app, digit):
    if _is_game_over(app):
        return
    if app.selected < 0 or app.selected > 80:
        return
    idx = app.selected
    if app.puzzle[idx] != 0:
        return
    if app.board[idx] != 0:
        return
    if app.notes_mode:
        if digit in app.notes[idx]:
            app.notes[idx].remove(digit)
        else:
            app.notes[idx].add(digit)
        app.dirty = True
        return
    if digit != app.solution[idx]:
        app.mistakes = int(app.mistakes) + 1
        app.dirty = True
        add_log(app, 'Mistake ' + str(app.mistakes) + '/3 in row ' + str(idx // 9 + 1) + ' col ' + str(idx % 9 + 1))
        _check_end(app)
        return
    _push_undo(app)
    app.board[idx] = digit
    app.notes[idx] = set()
    app.dirty = True
    if _board_to_str(app.board) == _board_to_str(app.solution):
        app.finished = 1
    _check_end(app)

def _erase_cell(app):
    if _is_game_over(app):
        return
    if app.selected < 0 or app.selected > 80:
        return
    idx = app.selected
    if app.puzzle[idx] != 0:
        return
    if app.board[idx] == 0 and len(app.notes[idx]) == 0:
        return
    _push_undo(app)
    app.board[idx] = 0
    app.notes[idx] = set()
    app.dirty = True

def _hint(app):
    if _is_game_over(app):
        return
    if app.selected < 0 or app.selected > 80:
        return
    idx = app.selected
    if app.puzzle[idx] != 0:
        return
    if app.board[idx] != 0:
        return
    _push_undo(app)
    app.board[idx] = app.solution[idx]
    app.notes[idx] = set()
    app.dirty = True
    if _board_to_str(app.board) == _board_to_str(app.solution):
        app.finished = 1
    _check_end(app)
    add_log(app, 'Hint filled row ' + str(idx // 9 + 1) + ' col ' + str(idx % 9 + 1))

def _undo(app):
    if len(app.undo) == 0:
        return
    board, notes, mistakes = app.undo.pop()
    app.board = list(board)
    restored = []
    for s in notes:
        restored.append(set(s))
    app.notes = restored
    app.mistakes = int(mistakes)
    if _board_to_str(app.board) != _board_to_str(app.solution):
        app.finished = 0
    app.dirty = True
    _check_end(app)

# [STRIPPED 75 bytes]
# SCS events.
# [STRIPPED 75 bytes]

def onAppStart(app):
    app.background = gradient(rgb(18, 18, 20), rgb(30, 34, 48), start='top')
    app.name = 'player'
    app.focus = 'name'
    app.my_color = 'rgb(90,160,255)'
    app.difficulty = 'medium'
    app.round = 1
    app.seed = 12345
    app.puzzle, app.solution = _generate_puzzle(12345, 'medium')
    app.board = list(app.puzzle)
    app.notes = _empty_notes()
    app.selected = -1
    app.notes_mode = False
    app.mistakes = 0
    app.finished = 0
    app.resigned = 0
    app.elapsed = 0
    app.timer_steps = 0
    app.undo = []
    app.winner_id = None
    app.end_reason = None
    app.opp_client_id = None
    app.opp_present = False
    app.opp_puzzle = list(app.puzzle)
    app.opp_board = list(app.puzzle)
    app.opp_notes = _empty_notes()
    app.opp_mistakes = 0
    app.opp_finished = 0
    app.opp_resigned = 0
    app.opp_elapsed = 0
    app.opp_round = 1
    app.opp_difficulty = 'medium'
    app.opp_name = '-'
    app.opp_color = 'rgb(255,120,120)'
    app.opp_selected = -1
    app.opp_seed = 0
    app.client = None
    app.client_id = None
    app.session_id = None
    app.room_id = None
    app.match_status = None
    app.queue_position = None
    app.is_synchronizer = False
    app.game_state_schema = GAME_STATE_SCHEMA
    app.joined_once = False
    app.status = 'Click Join to race. Same puzzle, first to finish wins.'
    app.log = []
    app.joining = False
    app.publishing = False
    app.dirty = False
    app.stream_open = False
    app.stream_status = 'Stream: closed'
    app.step = 0
    app.last_heartbeat_step = 0
    add_log(app, 'Offline puzzle ready. Click Join to race.')

def onMousePress(app, x, y):
    x = int(x)
    y = int(y)
    if _inside(x, y, NAME_RECT):
        app.focus = 'name'
        return
    app.focus = None
    if _inside(x, y, JOIN_RECT):
        aio.run(do_join(app))
        return
    if _inside(x, y, LEAVE_RECT):
        aio.run(do_leave(app))
        return
    if _inside(x, y, NEW_RECT):
        aio.run(do_new_puzzle(app))
        return
    if _inside(x, y, REMATCH_RECT):
        aio.run(do_rematch(app))
        return
    if _inside(x, y, EASY_RECT):
        if app.difficulty != 'easy':
            app.difficulty = 'easy'
            aio.run(do_new_puzzle(app))
        return
    if _inside(x, y, MED_RECT):
        if app.difficulty != 'medium':
            app.difficulty = 'medium'
            aio.run(do_new_puzzle(app))
        return
    if _inside(x, y, HARD_RECT):
        if app.difficulty != 'hard':
            app.difficulty = 'hard'
            aio.run(do_new_puzzle(app))
        return
    if _inside(x, y, RECONNECT_RECT):
        aio.run(do_reconnect(app))
        return
    if _inside(x, y, NOTES_RECT):
        app.notes_mode = not app.notes_mode
        return
    if _inside(x, y, ERASE_RECT):
        _erase_cell(app)
        if app.client is not None and app.dirty:
            aio.run(do_publish_game_state(app))
        return
    if _inside(x, y, HINT_RECT):
        _hint(app)
        if app.client is not None and app.dirty:
            aio.run(do_publish_game_state(app))
        return
    if _inside(x, y, UNDO_RECT):
        _undo(app)
        if app.client is not None and app.dirty:
            aio.run(do_publish_game_state(app))
        return
    if _inside(x, y, RESIGN_RECT):
        if not _is_game_over(app):
            app.resigned = 1
            app.dirty = True
            _check_end(app)
            if app.client is not None:
                aio.run(do_publish_game_state(app))
        return
    if OWN_BOARD_X <= x < OWN_BOARD_X + OWN_BOARD_W and OWN_BOARD_Y <= y < OWN_BOARD_Y + OWN_BOARD_H:
        col = (x - OWN_BOARD_X) // OWN_CELL
        row = (y - OWN_BOARD_Y) // OWN_CELL
        if 0 <= row < 9 and 0 <= col < 9:
            app.selected = row * 9 + col
            app.dirty = True
            if app.client is not None:
                aio.run(do_publish_game_state(app))
        return
    for i in range(9):
        rx = 20 + i * 52
        if rx <= x < rx + 48 and NUM_PAD_Y <= y < NUM_PAD_Y + 38:
            _place_digit(app, i + 1)
            if app.client is not None and app.dirty:
                aio.run(do_publish_game_state(app))
            return

def onKeyPress(app, key):
    if app.focus == 'name':
        if key == 'backspace':
            app.name = app.name[:-1]
        elif key == 'enter':
            app.focus = None
            aio.run(do_join(app))
        elif key == 'escape':
            app.focus = None
        elif len(key) == 1:
            if len(app.name) < 16:
                app.name = app.name + key
        return
    if key == 'enter':
        aio.run(do_join(app))
        return
    if key in ('up', 'down', 'left', 'right'):
        if app.selected < 0:
            app.selected = 0
        else:
            r = app.selected // 9
            c = app.selected % 9
            if key == 'up':
                r = (r + 8) % 9
            elif key == 'down':
                r = (r + 1) % 9
            elif key == 'left':
                c = (c + 8) % 9
            elif key == 'right':
                c = (c + 1) % 9
            app.selected = r * 9 + c
            app.dirty = True
            if app.client is not None:
                aio.run(do_publish_game_state(app))
        return
    if key in ('1', '2', '3', '4', '5', '6', '7', '8', '9'):
        _place_digit(app, int(key))
        if app.client is not None and app.dirty:
            aio.run(do_publish_game_state(app))
        return
    if key == 'backspace' or key == 'delete':
        _erase_cell(app)
        if app.client is not None and app.dirty:
            aio.run(do_publish_game_state(app))
        return
    if key == 'n':
        app.notes_mode = not app.notes_mode
        return
    if key == 'h':
        _hint(app)
        if app.client is not None and app.dirty:
            aio.run(do_publish_game_state(app))
        return
    if key == 'u':
        _undo(app)
        if app.client is not None and app.dirty:
            aio.run(do_publish_game_state(app))
        return
    if key == 'r':
        aio.run(do_rematch(app))
        return

def onStep(app):
    app.step = app.step + 1
    if not _is_game_over(app):
        app.timer_steps = app.timer_steps + 1
        new_elapsed = app.timer_steps // 30
        if new_elapsed != app.elapsed:
            app.elapsed = new_elapsed
            app.dirty = True
    if app.client is not None and app.client_id is not None:
        if app.step - app.last_heartbeat_step >= HEARTBEAT_STEPS:
            app.last_heartbeat_step = app.step
            aio.run(do_heartbeat(app))
        if app.dirty:
            aio.run(do_publish_game_state(app))

# [STRIPPED 75 bytes]
# View.
# [STRIPPED 75 bytes]

def _draw_button(rect, label, enabled):
    x = rect[0]
    y = rect[1]
    w = rect[2]
    h = rect[3]
    if enabled:
        fill = rgb(42, 92, 170)
        border = rgb(90, 140, 220)
    else:
        fill = rgb(45, 45, 52)
        border = rgb(90, 90, 100)
    drawRect(x, y, w, h, fill=fill, border=border, borderWidth=1, roundness=6)
    drawLabel(label, x + w // 2, y + h // 2, size=15, bold=True, fill='white')

def _draw_field(rect, label, value, focused):
    drawLabel(label, rect[0], rect[1] - 8, size=12, fill=rgb(214, 224, 255), align='leftTop')
    if focused:
        fill = rgb(40, 44, 60)
        border = rgb(120, 170, 255)
    else:
        fill = rgb(30, 30, 34)
        border = rgb(68, 68, 78)
    drawRect(rect[0], rect[1], rect[2], rect[3], fill=fill, border=border, borderWidth=1, roundness=6)
    shown = value
    if focused:
        shown = value + '|'
    drawLabel(shown, rect[0] + 8, rect[1] + rect[3] // 2, size=16, fill='white', align='left')

def _draw_own_board(app):
    drawLabel('You: ' + str(app.name) + '  Mistakes ' + str(app.mistakes) + '/3  Filled ' + str(_filled_count(app.board)) + '/81  ' + str(app.elapsed) + 's',
              OWN_BOARD_X, OWN_BOARD_Y - 12, size=13, bold=True, fill='white', align='leftTop')
    for idx in range(81):
        r = idx // 9
        c = idx % 9
        x = OWN_BOARD_X + c * OWN_CELL
        y = OWN_BOARD_Y + r * OWN_CELL
        if app.puzzle[idx] != 0:
            fill = rgb(28, 52, 78)
            border = rgb(70, 130, 180)
        elif idx == app.selected:
            fill = rgb(60, 60, 90)
            border = rgb(255, 210, 90)
        else:
            fill = rgb(38, 38, 46)
            border = rgb(110, 110, 130)
        drawRect(x, y, OWN_CELL, OWN_CELL, fill=fill, border=border, borderWidth=1)
        if app.board[idx] != 0:
            if app.puzzle[idx] != 0:
                col = rgb(180, 220, 255)
            else:
                col = rgb(255, 255, 255)
            drawLabel(str(app.board[idx]), x + OWN_CELL // 2, y + OWN_CELL // 2, size=26, bold=True, fill=col)
        elif len(app.notes[idx]) > 0:
            for d in range(1, 10):
                if d in app.notes[idx]:
                    nx = x + ((d - 1) % 3) * 16 + 9
                    ny = y + ((d - 1) // 3) * 16 + 9
                    drawLabel(str(d), nx, ny, size=11, fill=rgb(180, 200, 255), align='leftTop')
    for i in range(4):
        p = i * 3
        drawLine(OWN_BOARD_X + p * OWN_CELL, OWN_BOARD_Y, OWN_BOARD_X + p * OWN_CELL, OWN_BOARD_Y + OWN_BOARD_H, fill=rgb(255, 255, 255), lineWidth=3)
        drawLine(OWN_BOARD_X, OWN_BOARD_Y + p * OWN_CELL, OWN_BOARD_X + OWN_BOARD_W, OWN_BOARD_Y + p * OWN_CELL, fill=rgb(255, 255, 255), lineWidth=3)

def _draw_opp_board(app):
    drawLabel('Opponent: ' + str(app.opp_name) + '  Mistakes ' + str(app.opp_mistakes) + '/3  Filled ' + str(_filled_count(app.opp_board)) + '/81  ' + str(app.opp_elapsed) + 's',
              OPP_BOARD_X, OPP_BOARD_Y - 12, size=13, bold=True, fill='white', align='leftTop')
    for idx in range(81):
        r = idx // 9
        c = idx % 9
        x = OPP_BOARD_X + c * OPP_CELL
        y = OPP_BOARD_Y + r * OPP_CELL
        if app.opp_puzzle[idx] != 0:
            fill = rgb(60, 40, 40)
            border = rgb(150, 100, 100)
        elif idx == app.opp_selected:
            fill = rgb(70, 60, 40)
            border = rgb(255, 210, 90)
        else:
            fill = rgb(32, 32, 38)
            border = rgb(80, 80, 95)
        drawRect(x, y, OPP_CELL, OPP_CELL, fill=fill, border=border, borderWidth=1)
        if app.opp_board[idx] != 0:
            drawLabel(str(app.opp_board[idx]), x + OPP_CELL // 2, y + OPP_CELL // 2, size=14, bold=True, fill='white')
    for i in range(4):
        p = i * 3
        drawLine(OPP_BOARD_X + p * OPP_CELL, OPP_BOARD_Y, OPP_BOARD_X + p * OPP_CELL, OPP_BOARD_Y + OPP_BOARD_H, fill=rgb(255, 255, 255), lineWidth=2)
        drawLine(OPP_BOARD_X, OPP_BOARD_Y + p * OPP_CELL, OPP_BOARD_X + OPP_BOARD_W, OPP_BOARD_Y + p * OPP_CELL, fill=rgb(255, 255, 255), lineWidth=2)

def redrawAll(app):
    drawLabel('Sodoku Race', APP_WIDTH // 2, 8, size=12, fill=rgb(180, 190, 210))
    joined = app.client is not None
    _draw_field(NAME_RECT, 'Name', app.name, app.focus == 'name')
    _draw_button(JOIN_RECT, 'Join', not joined and not app.joining)
    _draw_button(LEAVE_RECT, 'Leave', joined)
    _draw_button(NEW_RECT, 'New Puzzle', True)
    _draw_button(REMATCH_RECT, 'Rematch', True)
    _draw_button(EASY_RECT, 'Easy', app.difficulty != 'easy')
    _draw_button(MED_RECT, 'Medium', app.difficulty != 'medium')
    _draw_button(HARD_RECT, 'Hard', app.difficulty != 'hard')
    _draw_button(RECONNECT_RECT, 'Reconnect', joined)
    drawRect(20, 58, 1010, 24, fill=rgb(30, 34, 48), border=rgb(47, 58, 90), borderWidth=1, roundness=6)
    drawLabel(app.status, 28, 70, size=13, bold=True, fill=rgb(214, 224, 255), align='left')
    _draw_own_board(app)
    _draw_opp_board(app)
    drawRect(OPP_PANEL_X, OPP_PANEL_Y, OPP_PANEL_W, OPP_PANEL_H, fill=rgb(30, 34, 48), border=rgb(47, 58, 90), borderWidth=1, roundness=8)
    drawLabel('Opponent', OPP_PANEL_X + 14, OPP_PANEL_Y + 14, size=14, bold=True, fill='white', align='leftTop')
    drawLabel(str(app.opp_name), OPP_PANEL_X + 14, OPP_PANEL_Y + 38, size=13, fill=rgb(214, 224, 255), align='leftTop')
    drawLabel('Round ' + str(app.opp_round) + ' - ' + str(app.opp_difficulty), OPP_PANEL_X + 14, OPP_PANEL_Y + 62, size=13, fill=rgb(214, 224, 255), align='leftTop')
    drawLabel('Mistakes ' + str(app.opp_mistakes) + '/3', OPP_PANEL_X + 14, OPP_PANEL_Y + 86, size=13, fill=rgb(214, 224, 255), align='leftTop')
    drawLabel('Filled ' + str(_filled_count(app.opp_board)) + '/81', OPP_PANEL_X + 14, OPP_PANEL_Y + 110, size=13, fill=rgb(214, 224, 255), align='leftTop')
    drawLabel(str(app.opp_elapsed) + 's elapsed', OPP_PANEL_X + 14, OPP_PANEL_Y + 134, size=13, fill=rgb(214, 224, 255), align='leftTop')
    if app.opp_present:
        drawLabel('Opponent in room', OPP_PANEL_X + 14, OPP_PANEL_Y + 158, size=13, fill=rgb(160, 255, 180), align='leftTop')
    else:
        drawLabel('No opponent yet', OPP_PANEL_X + 14, OPP_PANEL_Y + 158, size=13, fill=rgb(255, 200, 150), align='leftTop')
    drawLabel('Room ' + str(app.room_id or '-'), OPP_PANEL_X + 14, OPP_PANEL_Y + 182, size=12, fill=rgb(180, 190, 210), align='leftTop')
    drawLabel(app.stream_status, OPP_PANEL_X + 14, OPP_PANEL_Y + 206, size=12, fill=rgb(180, 190, 210), align='leftTop')
    if app.notes_mode:
        notes_label = 'Notes: ON'
    else:
        notes_label = 'Notes: OFF (N)'
    drawLabel(notes_label, 20, 606, size=12, fill=rgb(214, 224, 255), align='leftTop')
    for i in range(9):
        rx = 20 + i * 52
        drawRect(rx, NUM_PAD_Y, 48, 38, fill=rgb(38, 38, 46), border=rgb(110, 110, 130), borderWidth=1, roundness=6)
        drawLabel(str(i + 1), rx + 24, NUM_PAD_Y + 19, size=18, bold=True, fill='white')
    _draw_button(NOTES_RECT, 'Notes', True)
    _draw_button(ERASE_RECT, 'Erase', True)
    _draw_button(HINT_RECT, 'Hint', True)
    _draw_button(UNDO_RECT, 'Undo', len(app.undo) > 0)
    _draw_button(RESIGN_RECT, 'Resign', not _is_game_over(app))
    drawRect(LOG_X, LOG_Y, LOG_W, LOG_H, fill=rgb(10, 10, 10), border=rgb(68, 68, 78), borderWidth=1, roundness=6)
    drawLabel('Log - GAME_STATE_SCHEMA: [STRIPPED 102 bytes]',
              LOG_X + 10, LOG_Y + 10, size=11, fill=rgb(214, 224, 255), align='leftTop')
    for i in range(len(app.log)):
        drawLabel(app.log[i], LOG_X + 10, LOG_Y + 32 + i * 28, size=12, fill=rgb(214, 255, 214), align='leftTop')
    drawLabel('Click a cell, then 1-9 or the pad. N Notes, H Hint, U Undo, Backspace Erase, Arrows move, R Rematch.',
              20, 678, size=12, fill=rgb(180, 190, 210), align='leftTop')

_STARTED = False

def main():
    global _STARTED
    if _STARTED:
        return
    _STARTED = True
    runApp(width=APP_WIDTH, height=APP_HEIGHT)

main()
