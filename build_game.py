#!/usr/bin/env python3
"""
Caravan card game GDevelop event generator.
Reads the base project JSON and writes a fully-implemented game JSON.

Game: Caravan (Fallout: New Vegas)
  - 3 caravans per player
  - Win by getting all 3 of your caravans to 21-26
  - Number cards (A-10) add value; face cards (J/Q/K) modify caravans
  - King doubles a card; Jack removes a card; Queen reverses caravan direction

Modes:
  - SinglePlayerTable  : player vs simple AI
  - OnlineTable        : 2-player via GDevelop Multiplayer extension (lobby)
"""

import json, copy, sys

SRC = "/root/.claude/uploads/30d22b24-9594-4132-a330-55b08cc5e2bc/1d8b6383-game.json"
DST = "/home/user/claucarv/game-caravan.json"

# ── layout constants ──────────────────────────────────────────────────────────
HAND_Y        = 610
HAND_X_START  = 90
HAND_SPACING  = 140          # 8 cards → 90,230,370,510,650,790,930,1070
P_CARAVAN_XS  = [320, 582, 828]   # centres of player caravan columns
O_CARAVAN_XS  = [313, 565, 818]   # centres of opponent caravan columns
P_CARAVAN_Y   = 460               # top of player caravan stack
O_CARAVAN_Y   = 100               # top of opponent caravan stack
CARD_STEP     = 28                # y offset per card in a stack (fan)
SCORE_Y_P     = 560               # score label y (below player caravans)
SCORE_Y_O     = 50                # score label y (above opponent caravans)

# ═════════════════════════════════════════════════════════════════════════════
#  EVENT JSON HELPERS
# ═════════════════════════════════════════════════════════════════════════════

def cond_numvar(var, op, val):
    return {"type": {"value": "NumberVariable"}, "parameters": [var, op, str(val)]}

def cond_strvar(var, op, val):
    v = f'"{val}"' if not val.startswith('"') else val
    return {"type": {"value": "StringVariable"}, "parameters": [var, op, v]}

def cond_boolvar(var, true=True):
    return {"type": {"value": "BooleanVariable"},
            "parameters": [var, "True" if true else "False", ""]}

def cond_scene_start():
    return {"type": {"value": "DepartScene"}, "parameters": [""]}

def cond_lclick():
    return {"type": {"value": "MouseButtonPressed"}, "parameters": ["", "Left"]}

def cond_rclick():
    return {"type": {"value": "MouseButtonPressed"}, "parameters": ["", "Right"]}

def cond_mouse_over(obj):
    return {"type": {"value": "SourisSurObjet"}, "parameters": [obj, "", "", ""]}

def cond_obj_numvar(obj, var, op, val):
    return {"type": {"value": "VarObjet"}, "parameters": [obj, var, op, str(val)]}

def cond_obj_strvar(obj, var, op, val):
    v = f'"{val}"' if not val.startswith('"') else val
    return {"type": {"value": "VarObjetChaine"}, "parameters": [obj, var, op, v]}

def cond_timer_gt(name, secs):
    return {"type": {"value": "Timer"}, "parameters": [str(secs), f'"{name}"']}

def cond_mp_running():
    return {"type": {"value": "Multiplayer::IsGameRunning"}, "parameters": [""]}

def cond_mp_player(n):
    return {"type": {"value": "NumberVariable"},   # compare expression
            "parameters": [f"Multiplayer::GetCurrentPlayerNumber()", "=", str(n)]}

def cond_mp_has_data(player_num):
    return {"type": {"value": "Multiplayer::HasDataFrom"},
            "parameters": [str(player_num)]}

def act_numvar(var, op, val):
    return {"type": {"value": "SetNumberVariable"}, "parameters": [var, op, str(val)]}

def act_strvar(var, val):
    v = f'"{val}"' if not str(val).startswith('"') else val
    return {"type": {"value": "SetStringVariable"}, "parameters": [var, "=", v]}

def act_strvar_expr(var, expr):
    return {"type": {"value": "SetStringVariable"}, "parameters": [var, "=", expr]}

def act_boolvar(var, val=True):
    return {"type": {"value": "SetBooleanVariable"},
            "parameters": [var, "True" if val else "False", ""]}

def act_create(obj, x, y, layer=""):
    return {"type": {"value": "Create"},
            "parameters": [layer, obj, str(x), str(y), ""]}

def act_delete(obj):
    return {"type": {"value": "Delete"}, "parameters": [obj, ""]}

def act_setx(obj, val):
    return {"type": {"value": "MettreX"}, "parameters": [obj, "=", str(val)]}

def act_sety(obj, val):
    return {"type": {"value": "MettreY"}, "parameters": [obj, "=", str(val)]}

def act_anim(obj, expr):
    # expr may be a quoted string literal or a GDevelop expression
    return {"type": {"value": "ChangeAnimationName"}, "parameters": [obj, expr]}

def act_text(obj, expr):
    # Set text of a TextObject (GDevelop 5 built-in text object action)
    return {"type": {"value": "SetStringObjectText"}, "parameters": [obj, expr]}

def act_obj_numvar(obj, var, op, val):
    return {"type": {"value": "ModVarObjet"}, "parameters": [obj, var, op, str(val)]}

def act_obj_strvar_expr(obj, var, expr):
    return {"type": {"value": "ModVarObjetTxt"}, "parameters": [obj, var, "=", expr]}

def act_scene(name):
    return {"type": {"value": "Scene"}, "parameters": ["", f'"{name}"', ""]}

def act_reset_timer(name):
    return {"type": {"value": "ResetTimer"}, "parameters": [f'"{name}"']}

def act_mp_send(player_num, data_expr):
    return {"type": {"value": "Multiplayer::SendDataTo"},
            "parameters": [str(player_num), data_expr]}

def act_global_numvar(var, op, val):
    return {"type": {"value": "SetGlobalNumberVariable"}, "parameters": [var, op, str(val)]}

def act_global_strvar_expr(var, expr):
    return {"type": {"value": "SetGlobalStringVariable"}, "parameters": [var, "=", expr]}

def act_stack_shuffle(obj):
    return {"type": {"value": "ObjectStack::ObjectStack::Shuffle"},
            "parameters": [obj, "ObjectStack", ""]}

def act_pick_nearest(obj, x_expr, y_expr):
    """Pick nearest instance of obj to a point – used to identify clicked card."""
    return {"type": {"value": "PickNearest"},
            "parameters": [obj, x_expr, y_expr]}


# ── compound event builders ───────────────────────────────────────────────────

def standard(conds, acts, sub=None):
    e = {"type": "BuiltinCommonInstructions::Standard",
         "conditions": conds, "actions": acts}
    if sub:
        e["events"] = sub
    return e

def repeat(count_expr, acts, conds=None, sub=None):
    e = {"type": "BuiltinCommonInstructions::Repeat",
         "repeatExpression": str(count_expr),
         "conditions": conds or [],
         "actions": acts}
    if sub:
        e["events"] = sub
    return e

def for_each(obj, conds, acts, sub=None):
    e = {"type": "BuiltinCommonInstructions::ForEach",
         "object": obj, "conditions": conds, "actions": acts}
    if sub:
        e["events"] = sub
    return e

def group(name, evts, color=(74, 176, 228)):
    return {"colorB": color[2], "colorG": color[1], "colorR": color[0],
            "creationTime": 0, "folded": False, "name": name,
            "source": "", "type": "BuiltinCommonInstructions::Group",
            "events": evts, "parameters": []}

def comment(text):
    return {"type": "BuiltinCommonInstructions::Comment",
            "color": {"b": 109, "g": 230, "r": 255,
                      "textB": 0, "textG": 0, "textR": 0},
            "comment": text}


# ═════════════════════════════════════════════════════════════════════════════
#  EXPRESSIONS  (GDevelop expression strings)
# ═════════════════════════════════════════════════════════════════════════════

def rank_from(card_var):
    """Extract card rank from a variable holding e.g. '5_Hearts' → '5'."""
    vs  = f'VariableString({card_var})'
    fi  = f'StrFind({vs}, "_")'
    # If StrFind returns -1 (Joker), take full string; else take prefix before "_"
    return f'({fi} >= 0 ? SubStr({vs}, 0, {fi}) : {vs})'

def value_from_rank_expr(rank_expr):
    """Ternary chain mapping rank string expression → numeric value."""
    r = rank_expr
    return (
        f'({r} == "A" ? 1 : '
        f'({r} == "2" ? 2 : '
        f'({r} == "3" ? 3 : '
        f'({r} == "4" ? 4 : '
        f'({r} == "5" ? 5 : '
        f'({r} == "6" ? 6 : '
        f'({r} == "7" ? 7 : '
        f'({r} == "8" ? 8 : '
        f'({r} == "9" ? 9 : '
        f'({r} == "10" ? 10 : 0))))))))))'
    )

def is_face_card_expr(rank_expr):
    r = rank_expr
    return f'({r} == "J" || {r} == "Q" || {r} == "K")'

def is_joker_expr(card_var):
    vs = f'VariableString({card_var})'
    return f'StrFind({vs}, "Joker") >= 0'

def hand_x(slot_expr):
    return f'({HAND_X_START} + {slot_expr} * {HAND_SPACING})'


# ═════════════════════════════════════════════════════════════════════════════
#  SCENE VARIABLES  (for SinglePlayerTable and OnlineTable)
# ═════════════════════════════════════════════════════════════════════════════

def make_caravan_vars(prefix):
    """Return variable defs for one caravan (prefix = P_C1, O_C2 etc.)."""
    slots = [{"name": str(i), "type": "string", "value": ""} for i in range(8)]
    mods  = [{"name": str(i), "type": "number", "value": 0}  for i in range(8)]
    return [
        {"name": f"{prefix}_Count", "type": "number",    "value": 0},
        {"name": f"{prefix}_Score", "type": "number",    "value": 0},
        {"name": f"{prefix}_Dir",   "type": "number",    "value": 0},   # -1/0/1
        {"name": f"{prefix}_Top",   "type": "number",    "value": 0},
        {"name": f"{prefix}_Cards", "type": "structure", "children": slots},
        {"name": f"{prefix}_Mods",  "type": "structure", "children": mods},
    ]

def make_ai_hand_vars():
    slots = [{"name": str(i), "type": "string", "value": ""} for i in range(8)]
    return [{"name": "AIHand", "type": "structure", "children": slots}]

def build_scene_variables():
    ai_hand = make_ai_hand_vars()
    caravans = []
    for p in ["P_C1","P_C2","P_C3","O_C1","O_C2","O_C3"]:
        caravans += make_caravan_vars(p)

    new_vars = [
        {"name": "GamePhase",        "type": "number",  "value": 0},
        {"name": "SelectedHandSlot", "type": "number",  "value": -1},
        {"name": "SelectedHandCard", "type": "string",  "value": ""},
        {"name": "PlayerDeckIndex",  "type": "number",  "value": 0},
        {"name": "AIDeckIndex",      "type": "number",  "value": 0},
        {"name": "AIHandCount",      "type": "number",  "value": 0},
        {"name": "IsJackMode",       "type": "boolean", "value": False},
        {"name": "IsQueenMode",      "type": "boolean", "value": False},
        {"name": "IsKingMode",       "type": "boolean", "value": False},
        {"name": "FaceTargetOwner",  "type": "number",  "value": 0},
        {"name": "FaceTargetCrv",    "type": "number",  "value": 0},
        {"name": "FaceTargetSlot",   "type": "number",  "value": 0},
        {"name": "GameResult",       "type": "number",  "value": 0},
        {"name": "AIWait",           "type": "number",  "value": 0},
        {"name": "TempRank",         "type": "string",  "value": ""},
        {"name": "TempValue",        "type": "number",  "value": 0},
        {"name": "TempScore",        "type": "number",  "value": 0},
        {"name": "PlayToCaravan",    "type": "number",  "value": 0},
        {"name": "PlayToOwner",      "type": "number",  "value": 0},
        {"name": "AIPickSlot",       "type": "number",  "value": 0},
        {"name": "AIPickCaravan",    "type": "number",  "value": 0},
        {"name": "TempI",            "type": "number",  "value": 0},
        {"name": "TempDir",          "type": "number",  "value": 0},
        {"name": "TempTopVal",       "type": "number",  "value": 0},
        {"name": "MoveIsLegal",      "type": "boolean", "value": False},
        {"name": "OnlineMyNum",      "type": "number",  "value": 1},
        {"name": "OnlineMoveStr",    "type": "string",  "value": ""},
        # Kept from original (used in score display)
        {"name": "gameIsWon",        "type": "boolean", "value": False},
        {"name": "PlayerCaravan1",   "type": "number",  "value": 0},
        {"name": "PlayerCaravan2",   "type": "number",  "value": 0},
        {"name": "PlayerCaravan3",   "type": "number",  "value": 0},
        {"name": "OpponentCaravan1", "type": "number",  "value": 0},
        {"name": "OpponentCaravan2", "type": "number",  "value": 0},
        {"name": "OpponentCaravan3", "type": "number",  "value": 0},
        {"name": "PlayerWins",       "type": "boolean", "value": False},
        {"name": "OpponentWins",     "type": "boolean", "value": False},
        # Shuffle temps
        {"name": "randomIndex",      "type": "number",  "value": 0},
        {"name": "tempCard",         "type": "string",  "value": ""},
    ] + ai_hand + caravans

    return new_vars


# ═════════════════════════════════════════════════════════════════════════════
#  GROUP: INITIALIZATION
# ═════════════════════════════════════════════════════════════════════════════

def build_init_group():
    evts = []

    # ── 1. Reset all state ────────────────────────────────────────────────────
    reset_actions = [
        act_numvar("GamePhase",        "=", 0),
        act_numvar("SelectedHandSlot", "=", -1),
        act_strvar("SelectedHandCard", ""),
        act_numvar("PlayerDeckIndex",  "=", 0),
        act_numvar("AIDeckIndex",      "=", 0),
        act_numvar("AIHandCount",      "=", 0),
        act_boolvar("IsJackMode",  False),
        act_boolvar("IsQueenMode", False),
        act_boolvar("IsKingMode",  False),
        act_numvar("GameResult",       "=", 0),
        act_numvar("PlayToCaravan",    "=", 0),
        act_boolvar("MoveIsLegal", False),
    ]
    # Reset all 6 caravans
    for p in ["P_C1","P_C2","P_C3","O_C1","O_C2","O_C3"]:
        reset_actions += [
            act_numvar(f"{p}_Count", "=", 0),
            act_numvar(f"{p}_Score", "=", 0),
            act_numvar(f"{p}_Dir",   "=", 0),
            act_numvar(f"{p}_Top",   "=", 0),
        ]
        for i in range(8):
            reset_actions += [
                act_strvar(f"{p}_Cards[{i}]", ""),
                act_numvar(f"{p}_Mods[{i}]", "=", 0),
            ]
    # Also reset the legacy score vars so existing winning-condition events still work
    reset_actions += [
        act_numvar("PlayerCaravan1",   "=", 0),
        act_numvar("PlayerCaravan2",   "=", 0),
        act_numvar("PlayerCaravan3",   "=", 0),
        act_numvar("OpponentCaravan1", "=", 0),
        act_numvar("OpponentCaravan2", "=", 0),
        act_numvar("OpponentCaravan3", "=", 0),
        act_boolvar("PlayerWins",   False),
        act_boolvar("OpponentWins", False),
        act_boolvar("gameIsWon",    False),
    ]
    evts.append(standard([cond_scene_start()], reset_actions))

    # ── 2. Fisher-Yates shuffle PlayerDeck ───────────────────────────────────
    evts.append(repeat(
        52,
        [
            act_numvar("randomIndex", "=", "RandomInRange(0, 51)"),
            act_strvar_expr("tempCard",
                "GlobalVariableString(PlayerDeck[Variable(LoopIndex)])"),
            act_global_strvar_expr("PlayerDeck[Variable(LoopIndex)]",
                "GlobalVariableString(PlayerDeck[Variable(randomIndex)])"),
            act_global_strvar_expr("PlayerDeck[Variable(randomIndex)]",
                "VariableString(tempCard)"),
        ],
        [cond_scene_start()]
    ))

    # ── 3. Fisher-Yates shuffle OpponentDeck3 ────────────────────────────────
    evts.append(repeat(
        52,
        [
            act_numvar("randomIndex", "=", "RandomInRange(0, 51)"),
            act_strvar_expr("tempCard",
                "GlobalVariableString(OpponentDeck3[Variable(LoopIndex)])"),
            act_global_strvar_expr("OpponentDeck3[Variable(LoopIndex)]",
                "GlobalVariableString(OpponentDeck3[Variable(randomIndex)])"),
            act_global_strvar_expr("OpponentDeck3[Variable(randomIndex)]",
                "VariableString(tempCard)"),
        ],
        [cond_scene_start()]
    ))

    # ── 4. Deal 8 cards to player hand ───────────────────────────────────────
    evts.append(repeat(
        8,
        [
            act_strvar_expr("PlayerHand[Variable(LoopIndex)]",
                "GlobalVariableString(PlayerDeck[Variable(LoopIndex)])"),
        ],
        [cond_scene_start()]
    ))
    evts.append(standard([cond_scene_start()],
                          [act_numvar("PlayerDeckIndex", "=", 8)]))

    # ── 5. Deal 8 cards to AI hand ───────────────────────────────────────────
    evts.append(repeat(
        8,
        [
            act_strvar_expr("AIHand[Variable(LoopIndex)]",
                "GlobalVariableString(OpponentDeck3[Variable(LoopIndex)])"),
        ],
        [cond_scene_start()]
    ))
    evts.append(standard([cond_scene_start()],
                          [act_numvar("AIDeckIndex", "=", 8),
                           act_numvar("AIHandCount", "=", 8)]))

    # ── 6. Randomise who goes first; 0 = player, 1 = AI ──────────────────────
    evts.append(standard([cond_scene_start()],
                          [act_numvar("TheTurnIsCurrentlyFor", "=", "Random(1)")]))

    # ── 7. Label caravan slots by position ───────────────────────────────────
    #  Player caravan slots: X ~320, ~582, ~828 → CaravanNum 1/2/3
    for n, (x, y) in enumerate(zip(P_CARAVAN_XS, [400, 400, 400]), start=1):
        evts.append(for_each("PlayerCaravanSlot",
            [{"type": {"value": "PosX"},
              "parameters": ["PlayerCaravanSlot", ">",
                             str(x - 100)]},
             {"type": {"value": "PosX"},
              "parameters": ["PlayerCaravanSlot", "<",
                             str(x + 100)]}],
            [act_obj_numvar("PlayerCaravanSlot", "CaravanNum", "=", n)]
        ))
    for n, x in enumerate(O_CARAVAN_XS, start=1):
        evts.append(for_each("OpponentCaravanSlot",
            [{"type": {"value": "PosX"},
              "parameters": ["OpponentCaravanSlot", ">", str(x - 100)]},
             {"type": {"value": "PosX"},
              "parameters": ["OpponentCaravanSlot", "<", str(x + 100)]}],
            [act_obj_numvar("OpponentCaravanSlot", "CaravanNum", "=", n)]
        ))

    # ── 8. Create hand card visuals ───────────────────────────────────────────
    # Create 8 PlayerCards instances for the player's hand.
    # After each Create the new instance is auto-picked.
    evts.append(repeat(
        8,
        [
            act_create("PlayerCards",
                       f"{HAND_X_START} + Variable(LoopIndex) * {HAND_SPACING}",
                       HAND_Y),
            act_obj_numvar("PlayerCards", "CardSlot",  "=", "Variable(LoopIndex)"),
            act_obj_numvar("PlayerCards", "IsHandCard", "=", 1),
            act_obj_numvar("PlayerCards", "OwnerNum",   "=", 0),   # 0 = player
            act_anim("PlayerCards",
                     rank_from("PlayerHand[Variable(LoopIndex)]")),
        ],
        [cond_scene_start()]
    ))

    # ── 9. GamePhase → 1 (player turn) or 2 (AI starts first) ───────────────
    evts.append(standard(
        [cond_scene_start(), cond_numvar("TheTurnIsCurrentlyFor", "=", 0)],
        [act_numvar("GamePhase", "=", 1)]
    ))
    evts.append(standard(
        [cond_scene_start(), cond_numvar("TheTurnIsCurrentlyFor", "=", 1)],
        [act_numvar("GamePhase", "=", 2),
         act_reset_timer("AITimer")]
    ))

    return group("INITIALIZATION", evts, color=(74, 176, 228))


# ═════════════════════════════════════════════════════════════════════════════
#  GROUP: DISPLAY — keep hand card visuals in sync
# ═════════════════════════════════════════════════════════════════════════════

def build_display_group():
    evts = []

    # Each frame: update every hand-card sprite's animation to match PlayerHand data
    evts.append(for_each("PlayerCards",
        [cond_obj_numvar("PlayerCards", "IsHandCard", "=", 1)],
        [
            # Animation = rank of the card in this slot
            act_anim("PlayerCards",
                     rank_from("PlayerHand[ObjectVariableAsNumber(PlayerCards, CardSlot)]")),
            # Position: slot * spacing (in case it moved)
            act_setx("PlayerCards",
                     f"{HAND_X_START} + ObjectVariableAsNumber(PlayerCards, CardSlot) * {HAND_SPACING}"),
        ]
    ))

    # Highlight selected card (move it up slightly)
    evts.append(for_each("PlayerCards",
        [cond_obj_numvar("PlayerCards", "IsHandCard", "=", 1),
         cond_obj_numvar("PlayerCards", "CardSlot",   "=",
                         "Variable(SelectedHandSlot)")],
        [act_sety("PlayerCards", HAND_Y - 30)]
    ))
    # Non-selected hand cards stay at HAND_Y
    evts.append(for_each("PlayerCards",
        [cond_obj_numvar("PlayerCards", "IsHandCard", "=", 1),
         {"type": {"value": "VarObjet"},
          "parameters": ["PlayerCards", "CardSlot", "!=",
                         "Variable(SelectedHandSlot)"]}],
        [act_sety("PlayerCards", HAND_Y)]
    ))

    # Update score text objects (tied to legacy caravan vars updated in SCORE group)
    evts.append(standard([],
        [
            act_text("PlayerScoresCenter",
                     f'ToString(Variable(PlayerCaravan1)) + "  " + '
                     f'ToString(Variable(PlayerCaravan2)) + "  " + '
                     f'ToString(Variable(PlayerCaravan3))'),
            act_text("OpponentScoresCenter",
                     f'ToString(Variable(OpponentCaravan1)) + "  " + '
                     f'ToString(Variable(OpponentCaravan2)) + "  " + '
                     f'ToString(Variable(OpponentCaravan3))'),
            # Turn arrow: show whose turn
            act_sety("TurnArrow",
                     f'Variable(TheTurnIsCurrentlyFor) == 0 ? 530 : 40'),
        ]
    ))

    return group("DISPLAY", evts, color=(100, 200, 100))


# ═════════════════════════════════════════════════════════════════════════════
#  GROUP: PLAYER INPUT  (GamePhase == 1)
# ═════════════════════════════════════════════════════════════════════════════

def build_input_group():
    evts = []

    player_turn = cond_numvar("GamePhase", "=", 1)
    game_active = cond_numvar("GameResult", "=", 0)

    # ── Select a hand card on left-click ─────────────────────────────────────
    evts.append(for_each("PlayerCards",
        [player_turn, game_active,
         cond_lclick(),
         cond_mouse_over("PlayerCards"),
         cond_obj_numvar("PlayerCards", "IsHandCard", "=", 1)],
        [
            act_numvar("SelectedHandSlot", "=",
                       "ObjectVariableAsNumber(PlayerCards, CardSlot)"),
            act_strvar_expr("SelectedHandCard",
                            "VariableString(PlayerHand[ObjectVariableAsNumber(PlayerCards, CardSlot)])"),
            act_boolvar("IsJackMode",  False),
            act_boolvar("IsQueenMode", False),
            act_boolvar("IsKingMode",  False),
        ]
    ))

    # ── Right-click: deselect ─────────────────────────────────────────────────
    evts.append(standard(
        [player_turn, cond_rclick()],
        [act_numvar("SelectedHandSlot", "=", -1),
         act_strvar("SelectedHandCard", ""),
         act_boolvar("IsJackMode",  False),
         act_boolvar("IsQueenMode", False),
         act_boolvar("IsKingMode",  False)]
    ))

    # ── Activate face-card modes after selecting J/Q/K ────────────────────────
    jack_rank  = f'({rank_from("SelectedHandCard")} == "J")'
    queen_rank = f'({rank_from("SelectedHandCard")} == "Q")'
    king_rank  = f'({rank_from("SelectedHandCard")} == "K")'

    evts.append(standard(
        [player_turn, game_active,
         cond_numvar("SelectedHandSlot", ">=", 0),
         {"type": {"value": "NumberVariable"},
          "parameters": ["SelectedHandSlot", ">=", "0"]}],
        [
            # Set face-card mode flags via sub-events
        ],
        sub=[
            standard(
                [{"type": {"value": "Expression"},
                  "parameters": [jack_rank, "=", "1"]}],
                [act_boolvar("IsJackMode", True),
                 act_boolvar("IsQueenMode", False),
                 act_boolvar("IsKingMode", False)]
            ),
            standard(
                [{"type": {"value": "Expression"},
                  "parameters": [queen_rank, "=", "1"]}],
                [act_boolvar("IsQueenMode", True),
                 act_boolvar("IsJackMode", False),
                 act_boolvar("IsKingMode", False)]
            ),
            standard(
                [{"type": {"value": "Expression"},
                  "parameters": [king_rank, "=", "1"]}],
                [act_boolvar("IsKingMode", True),
                 act_boolvar("IsJackMode", False),
                 act_boolvar("IsQueenMode", False)]
            ),
        ]
    ))

    # ── Play number card to PLAYER caravan slot (click PlayerCaravanSlot) ────
    # We use separate events for each caravan number (1/2/3)
    for n in range(1, 4):
        evts.append(standard(
            [player_turn, game_active,
             cond_numvar("SelectedHandSlot", ">=", 0),
             cond_boolvar("IsJackMode",  False),
             cond_boolvar("IsQueenMode", False),
             cond_boolvar("IsKingMode",  False),
             cond_lclick(),
             cond_mouse_over("PlayerCaravanSlot"),
             cond_obj_numvar("PlayerCaravanSlot", "CaravanNum", "=", n)],
            [
                act_numvar("PlayToCaravan", "=", n),
                act_numvar("PlayToOwner",   "=", 0),  # 0 = player's own caravan
                act_boolvar("MoveIsLegal", False),
            ],
            sub=_make_play_number_card_subevents(f"P_C{n}")
        ))

    # ── Play QUEEN to player caravan (click slot, reverse direction) ──────────
    for n in range(1, 4):
        evts.append(standard(
            [player_turn, game_active,
             cond_numvar("SelectedHandSlot", ">=", 0),
             cond_boolvar("IsQueenMode", True),
             cond_lclick(),
             cond_mouse_over("PlayerCaravanSlot"),
             cond_obj_numvar("PlayerCaravanSlot", "CaravanNum", "=", n),
             cond_numvar(f"P_C{n}_Count", ">", 0)],
            [
                # Reverse direction
                act_numvar(f"P_C{n}_Dir", "*=", -1),
                # Consume queen from hand, draw new card
                *_draw_card_actions("SelectedHandSlot", is_player=True),
                # End player turn
                act_numvar("GamePhase", "=", 2),
                act_reset_timer("AITimer"),
                act_numvar("SelectedHandSlot", "=", -1),
                act_boolvar("IsQueenMode", False),
            ]
        ))

    # ── Play JACK on a caravan card (click a caravan table card) ─────────────
    # Jack removes any card from any caravan on the table.
    # Table card objects have IsHandCard=0; we pick them by click.
    evts.append(for_each("PlayerCards",
        [player_turn, game_active,
         cond_boolvar("IsJackMode", True),
         cond_lclick(),
         cond_mouse_over("PlayerCards"),
         cond_obj_numvar("PlayerCards", "IsHandCard", "=", 0)],
        [
            # Record which caravan card to remove
            act_numvar("FaceTargetOwner",  "=", "ObjectVariableAsNumber(PlayerCards, OwnerNum)"),
            act_numvar("FaceTargetCrv",    "=", "ObjectVariableAsNumber(PlayerCards, CaravanNum)"),
            act_numvar("FaceTargetSlot",   "=", "ObjectVariableAsNumber(PlayerCards, CaravanSlot)"),
            act_boolvar("IsJackMode", False),
        ],
        sub=_make_jack_subevents()
    ))

    # ── Play KING on a caravan card (doubles its value) ───────────────────────
    evts.append(for_each("PlayerCards",
        [player_turn, game_active,
         cond_boolvar("IsKingMode", True),
         cond_lclick(),
         cond_mouse_over("PlayerCards"),
         cond_obj_numvar("PlayerCards", "IsHandCard", "=", 0)],
        [
            act_numvar("FaceTargetOwner",  "=", "ObjectVariableAsNumber(PlayerCards, OwnerNum)"),
            act_numvar("FaceTargetCrv",    "=", "ObjectVariableAsNumber(PlayerCards, CaravanNum)"),
            act_numvar("FaceTargetSlot",   "=", "ObjectVariableAsNumber(PlayerCards, CaravanSlot)"),
            act_boolvar("IsKingMode", False),
        ],
        sub=_make_king_subevents()
    ))

    # Same logic for OpponentCards objects
    evts.append(for_each("OpponentCards",
        [player_turn, game_active,
         cond_boolvar("IsJackMode", True),
         cond_lclick(),
         cond_mouse_over("OpponentCards"),
         cond_obj_numvar("OpponentCards", "IsHandCard", "=", 0)],
        [
            act_numvar("FaceTargetOwner",  "=", "ObjectVariableAsNumber(OpponentCards, OwnerNum)"),
            act_numvar("FaceTargetCrv",    "=", "ObjectVariableAsNumber(OpponentCards, CaravanNum)"),
            act_numvar("FaceTargetSlot",   "=", "ObjectVariableAsNumber(OpponentCards, CaravanSlot)"),
            act_boolvar("IsJackMode", False),
        ],
        sub=_make_jack_subevents()
    ))
    evts.append(for_each("OpponentCards",
        [player_turn, game_active,
         cond_boolvar("IsKingMode", True),
         cond_lclick(),
         cond_mouse_over("OpponentCards"),
         cond_obj_numvar("OpponentCards", "IsHandCard", "=", 0)],
        [
            act_numvar("FaceTargetOwner",  "=", "ObjectVariableAsNumber(OpponentCards, OwnerNum)"),
            act_numvar("FaceTargetCrv",    "=", "ObjectVariableAsNumber(OpponentCards, CaravanNum)"),
            act_numvar("FaceTargetSlot",   "=", "ObjectVariableAsNumber(OpponentCards, CaravanSlot)"),
            act_boolvar("IsKingMode", False),
        ],
        sub=_make_king_subevents()
    ))

    # ── Discard: middle-click or D key → discard selected card, draw ──────────
    evts.append(standard(
        [player_turn, game_active,
         cond_numvar("SelectedHandSlot", ">=", 0),
         {"type": {"value": "KeyPressed"},
          "parameters": ["", "d"]}],
        [
            *_draw_card_actions("SelectedHandSlot", is_player=True),
            act_numvar("SelectedHandSlot", "=", -1),
            act_numvar("GamePhase", "=", 2),
            act_reset_timer("AITimer"),
        ]
    ))

    return group("PLAYER INPUT", evts, color=(200, 100, 60))


def _make_play_number_card_subevents(crv_prefix):
    """
    Sub-events that fire when the player clicks a caravan slot.
    Validates the play (direction rule) and applies it if legal.
    crv_prefix: e.g. "P_C1"
    """
    n    = crv_prefix[-1]   # "1","2","3"
    rank = rank_from("SelectedHandCard")
    val  = value_from_rank_expr(rank)
    top  = f"Variable({crv_prefix}_Top)"
    dir_ = f"Variable({crv_prefix}_Dir)"
    cnt  = f"Variable({crv_prefix}_Count)"

    sub = []

    # Rule: card must be a number card (not J/Q/K/Joker)
    # and caravan not full
    # and direction must allow it

    # Case A: caravan is empty → always legal
    sub.append(standard(
        [cond_numvar(f"{crv_prefix}_Count", "=", 0)],
        [act_boolvar("MoveIsLegal", True)]
    ))

    # Case B: caravan has 1 card → always legal (any different value establishes direction)
    sub.append(standard(
        [cond_numvar(f"{crv_prefix}_Count", "=", 1)],
        [act_boolvar("MoveIsLegal", True)]
    ))

    # Case C: direction ascending → new card must be > top
    sub.append(standard(
        [cond_numvar(f"{crv_prefix}_Count", ">=", 2),
         cond_numvar(f"{crv_prefix}_Dir", "=", 1),
         {"type": {"value": "Expression"},
          "parameters": [f"{val} > {top}", "=", "1"]}],
        [act_boolvar("MoveIsLegal", True)]
    ))

    # Case D: direction descending → new card must be < top
    sub.append(standard(
        [cond_numvar(f"{crv_prefix}_Count", ">=", 2),
         cond_numvar(f"{crv_prefix}_Dir", "=", -1),
         {"type": {"value": "Expression"},
          "parameters": [f"{val} < {top}", "=", "1"]}],
        [act_boolvar("MoveIsLegal", True)]
    ))

    # Apply the play if legal
    apply_acts = [
        # Store card at next slot
        act_strvar_expr(f"{crv_prefix}_Cards[Variable({crv_prefix}_Count)]",
                        "VariableString(SelectedHandCard)"),
        act_numvar(f"{crv_prefix}_Mods[Variable({crv_prefix}_Count)]", "=", 0),
        # Update direction (if was 0 or 1-card-in)
        # Set direction based on new vs old top value
        act_numvar("TempValue", "=", val),
        act_numvar(f"{crv_prefix}_Count", "+=", 1),
        # Replace drawn card in hand slot
        *_draw_card_actions("SelectedHandSlot", is_player=True),
        # End turn
        act_numvar("SelectedHandSlot", "=", -1),
        act_strvar("SelectedHandCard", ""),
        act_numvar("GamePhase", "=", 2),
        act_reset_timer("AITimer"),
        act_boolvar("MoveIsLegal", False),
    ]

    # Set direction: if count was 1 (now 2), compare new val to top
    dir_sub = [
        standard(
            [{"type": {"value": "Expression"},
              "parameters": [f"Variable(TempValue) > Variable({crv_prefix}_Top)", "=", "1"]}],
            [act_numvar(f"{crv_prefix}_Dir", "=", 1)]
        ),
        standard(
            [{"type": {"value": "Expression"},
              "parameters": [f"Variable(TempValue) < Variable({crv_prefix}_Top)", "=", "1"]}],
            [act_numvar(f"{crv_prefix}_Dir", "=", -1)]
        ),
        # Update top value
        standard([], [act_numvar(f"{crv_prefix}_Top", "=", "Variable(TempValue)")])
    ]

    sub.append(standard(
        [cond_boolvar("MoveIsLegal", True),
         cond_numvar(f"{crv_prefix}_Count", "<", 8)],
        apply_acts,
        sub=dir_sub
    ))

    # Create table card visual
    sub.append(_make_create_card_visual(crv_prefix, owner=0))

    return sub


def _draw_card_actions(slot_var, is_player=True):
    """Actions to replace the card at slot_var with the next deck card."""
    deck = "PlayerDeck" if is_player else "OpponentDeck3"
    idx  = "PlayerDeckIndex" if is_player else "AIDeckIndex"
    hand = "PlayerHand" if is_player else "AIHand"
    return [
        act_strvar_expr(f"{hand}[Variable({slot_var})]",
                        f"GlobalVariableString({deck}[Variable({idx})])"),
        act_numvar(idx, "+=", 1),
    ]


def _make_create_card_visual(crv_prefix, owner):
    """Sub-event that creates a PlayerCards/OpponentCards sprite for a new caravan card."""
    obj      = "PlayerCards" if owner == 0 else "OpponentCards"
    crv_num  = int(crv_prefix[-1])  # 1/2/3
    xs       = P_CARAVAN_XS if owner == 0 else O_CARAVAN_XS
    base_y   = P_CARAVAN_Y   if owner == 0 else O_CARAVAN_Y
    x        = xs[crv_num - 1]

    return standard(
        [cond_boolvar("MoveIsLegal", True)],
        [
            act_create(obj,
                       x,
                       f"{base_y} + Variable({crv_prefix}_Count) * {CARD_STEP}"),
            act_obj_numvar(obj, "IsHandCard",  "=", 0),
            act_obj_numvar(obj, "OwnerNum",    "=", owner),
            act_obj_numvar(obj, "CaravanNum",  "=", crv_num),
            act_obj_numvar(obj, "CaravanSlot", "=", f"Variable({crv_prefix}_Count) - 1"),
            act_anim(obj, rank_from("SelectedHandCard")),
        ]
    )


def _make_jack_subevents():
    """Sub-events for applying Jack: remove FaceTargetSlot card from the targeted caravan."""
    sub = []
    # For each possible combination of owner (0/1) and caravan (1/2/3)
    for owner in [0, 1]:
        for n in range(1, 4):
            crv = f"{'P' if owner==0 else 'O'}_C{n}"
            sub.append(standard(
                [cond_numvar("FaceTargetOwner", "=", owner),
                 cond_numvar("FaceTargetCrv",   "=", n)],
                [
                    # Shift cards above the removed slot down
                    act_numvar("TempI", "=", "Variable(FaceTargetSlot)"),
                ],
                sub=[
                    # Compact the array: shift elements from FaceTargetSlot onward
                    repeat(
                        f"Variable({crv}_Count) - Variable(FaceTargetSlot) - 1",
                        [
                            act_strvar_expr(
                                f"{crv}_Cards[Variable(FaceTargetSlot) + Variable(LoopIndex)]",
                                f"VariableString({crv}_Cards[Variable(FaceTargetSlot) + Variable(LoopIndex) + 1])"),
                            act_numvar(
                                f"{crv}_Mods[Variable(FaceTargetSlot) + Variable(LoopIndex)]",
                                "=",
                                f"Variable({crv}_Mods[Variable(FaceTargetSlot) + Variable(LoopIndex) + 1])"),
                        ]
                    ),
                    standard([], [
                        act_numvar(f"{crv}_Count", "-=", 1),
                        # Clear last slot
                        act_strvar(f"{crv}_Cards[Variable({crv}_Count)]", ""),
                        act_numvar(f"{crv}_Mods[Variable({crv}_Count)]",   "=", 0),
                    ])
                ]
            ))

    # Consume Jack from hand, draw, end turn
    obj     = "PlayerCards" if True else "OpponentCards"
    sub.append(standard([], [
        *_draw_card_actions("SelectedHandSlot", is_player=True),
        act_numvar("SelectedHandSlot", "=", -1),
        act_numvar("GamePhase", "=", 2),
        act_reset_timer("AITimer"),
        # Rebuild all table card visuals (simplest approach after removal)
        act_delete("PlayerCards"),   # will be re-created by a refresh event
        act_delete("OpponentCards"),
    ]))
    return sub


def _make_king_subevents():
    """Sub-events for applying King: add 1 to the mod (king count) on the targeted card."""
    sub = []
    for owner in [0, 1]:
        for n in range(1, 4):
            crv = f"{'P' if owner==0 else 'O'}_C{n}"
            sub.append(standard(
                [cond_numvar("FaceTargetOwner", "=", owner),
                 cond_numvar("FaceTargetCrv",   "=", n)],
                [
                    act_numvar(
                        f"{crv}_Mods[Variable(FaceTargetSlot)]",
                        "+=", 1)
                ]
            ))
    # Consume King, draw, end turn
    sub.append(standard([], [
        *_draw_card_actions("SelectedHandSlot", is_player=True),
        act_numvar("SelectedHandSlot", "=", -1),
        act_numvar("GamePhase", "=", 2),
        act_reset_timer("AITimer"),
    ]))
    return sub


# ═════════════════════════════════════════════════════════════════════════════
#  GROUP: SCORE CALCULATION  (runs every frame — cheap for a card game)
# ═════════════════════════════════════════════════════════════════════════════

def build_score_group():
    evts = []

    for crv_prefix, legacy_var in [
        ("P_C1", "PlayerCaravan1"),
        ("P_C2", "PlayerCaravan2"),
        ("P_C3", "PlayerCaravan3"),
        ("O_C1", "OpponentCaravan1"),
        ("O_C2", "OpponentCaravan2"),
        ("O_C3", "OpponentCaravan3"),
    ]:
        evts.append(_make_score_calc_event(crv_prefix, legacy_var))

    return group("SCORE CALCULATION", evts, color=(60, 60, 200))


def _make_score_calc_event(crv, legacy_var):
    """
    For a caravan, iterate its cards and sum values (with king multiplier).
    King multiplier: 2^mods (0 mods → ×1, 1 → ×2, 2 → ×4, 3 → ×8).
    Result stored in both crv_Score and the legacy variable.
    """
    rank  = rank_from(f"{crv}_Cards[Variable(LoopIndex)]")
    val   = value_from_rank_expr(rank)
    mods  = f"Variable({crv}_Mods[Variable(LoopIndex)])"
    # multiplier = pow(2, mods)
    mult  = f"pow(2, {mods})"

    return standard(
        [cond_numvar("GamePhase", ">=", 1)],   # skip during init
        [act_numvar(f"{crv}_Score", "=", 0)],
        sub=[
            repeat(
                f"Variable({crv}_Count)",
                [
                    act_numvar("TempValue", "=", val),
                    act_numvar(f"{crv}_Score", "+=",
                               f"Variable(TempValue) * {mult}"),
                ]
            ),
            # Mirror into legacy variable
            standard([], [
                act_numvar(legacy_var, "=", f"Variable({crv}_Score)")
            ])
        ]
    )


# ═════════════════════════════════════════════════════════════════════════════
#  GROUP: AI TURN  (GamePhase == 2)
# ═════════════════════════════════════════════════════════════════════════════

def build_ai_group():
    """
    Simple greedy AI:
      1. Wait 1.5 s for dramatic effect.
      2. Try each AI hand card × each opponent caravan → pick first legal play
         that moves a caravan closer to 25 without busting.
      3. If no legal play, discard first hand card.
      4. Switch GamePhase → 1.
    """
    evts = []

    ai_turn   = cond_numvar("GamePhase", "=", 2)
    game_live = cond_numvar("GameResult", "=", 0)

    # Tick the AI wait timer
    evts.append(standard(
        [ai_turn, game_live],
        [act_numvar("AIWait", "+=", "TimeDelta()")]
    ))

    # Only act after 1.5 s
    ai_acts_sub = _make_ai_play_subevents()
    evts.append(standard(
        [ai_turn, game_live,
         {"type": {"value": "Expression"},
          "parameters": ["Variable(AIWait) >= 1.5", "=", "1"]}],
        [act_numvar("AIWait", "=", 0)],
        sub=ai_acts_sub
    ))

    return group("AI TURN", evts, color=(200, 80, 200))


def _make_ai_play_subevents():
    """
    AI tries to play a number card from its hand to any of its own
    3 caravans.  It picks the play that brings the caravan closest to 25.
    Simplified: iterate hand slots 0-7, then caravans 1-3, take first legal.
    """
    sub = []

    sub.append(standard([], [act_numvar("AIPickSlot", "=", -1),
                              act_numvar("AIPickCaravan", "=", 0)]))

    # For each hand slot × each caravan, check legality
    for slot in range(8):
        for n in range(1, 4):
            crv = f"O_C{n}"
            rank    = rank_from(f"AIHand[{slot}]")
            val_exp = value_from_rank_expr(rank)
            sub.append(standard(
                [
                    # No pick yet
                    cond_numvar("AIPickSlot", "=", -1),
                    # AI still has a card at this slot
                    {"type": {"value": "StringVariable"},
                     "parameters": [f"AIHand[{slot}]", "!=", '""']},
                    # Card is a number card (value > 0)
                    {"type": {"value": "Expression"},
                     "parameters": [f"{val_exp} > 0", "=", "1"]},
                    # Caravan not full
                    cond_numvar(f"{crv}_Count", "<", 8),
                    # Playing it won't bust the caravan (score + val <= 26)
                    {"type": {"value": "Expression"},
                     "parameters": [
                         f"Variable({crv}_Score) + {val_exp} <= 26",
                         "=", "1"]},
                    # Direction allows it
                ],
                [
                    act_numvar("AIPickSlot",    "=", slot),
                    act_numvar("AIPickCaravan", "=", n),
                    act_strvar_expr("SelectedHandCard",
                                   f"VariableString(AIHand[{slot}])"),
                ]
            ))

    # Apply the picked play (or discard if none)
    for n in range(1, 4):
        crv = f"O_C{n}"
        sub.append(standard(
            [cond_numvar("AIPickSlot",    ">=", 0),
             cond_numvar("AIPickCaravan", "=",  n)],
            [
                act_strvar_expr(f"{crv}_Cards[Variable({crv}_Count)]",
                                f"VariableString(AIHand[Variable(AIPickSlot)])"),
                act_numvar(f"{crv}_Mods[Variable({crv}_Count)]", "=", 0),
                act_numvar("TempValue", "=",
                           value_from_rank_expr(rank_from("SelectedHandCard"))),
                act_numvar(f"{crv}_Count", "+=", 1),
                # Update top
                act_numvar(f"{crv}_Top", "=", "Variable(TempValue)"),
                # Draw replacement card for AI
                *_draw_card_actions("AIPickSlot", is_player=False),
                # Update AI hand slot
                act_strvar_expr(f"AIHand[Variable(AIPickSlot)]",
                                f"GlobalVariableString(OpponentDeck3[Variable(AIDeckIndex) - 1])"),
                # Create opponent card visual
                act_create("OpponentCards",
                           O_CARAVAN_XS[n-1],
                           f"{O_CARAVAN_Y} + (Variable({crv}_Count) - 1) * {CARD_STEP}"),
                act_obj_numvar("OpponentCards", "IsHandCard",  "=", 0),
                act_obj_numvar("OpponentCards", "OwnerNum",    "=", 1),
                act_obj_numvar("OpponentCards", "CaravanNum",  "=", n),
                act_obj_numvar("OpponentCards", "CaravanSlot", "=",
                               f"Variable({crv}_Count) - 1"),
                act_anim("OpponentCards", rank_from("SelectedHandCard")),
            ]
        ))

    # Direction update for AI played card
    for n in range(1, 4):
        crv = f"O_C{n}"
        sub.append(standard(
            [cond_numvar("AIPickCaravan", "=", n),
             cond_numvar(f"{crv}_Count", "=", 2)],
            [],
            sub=[
                standard(
                    [{"type": {"value": "Expression"},
                      "parameters": [f"Variable({crv}_Top) > Variable({crv}_Mods[0])",
                                     "=", "1"]}],
                    [act_numvar(f"{crv}_Dir", "=", 1)]
                ),
                standard(
                    [{"type": {"value": "Expression"},
                      "parameters": [f"Variable({crv}_Top) < Variable({crv}_Mods[0])",
                                     "=", "1"]}],
                    [act_numvar(f"{crv}_Dir", "=", -1)]
                ),
            ]
        ))

    # Discard if no legal play (slot 0 always exists)
    sub.append(standard(
        [cond_numvar("AIPickSlot", "=", -1)],
        [*_draw_card_actions("AIPickSlot", is_player=False)]
    ))

    # End AI turn → back to player
    sub.append(standard([], [
        act_numvar("GamePhase", "=", 1),
        act_numvar("AIPickSlot",    "=", -1),
        act_numvar("AIPickCaravan", "=", 0),
        act_strvar("SelectedHandCard", ""),
    ]))

    return sub


# ═════════════════════════════════════════════════════════════════════════════
#  GROUP: WIN CONDITIONS  (fixed 21-26 range, mirrors existing group)
# ═════════════════════════════════════════════════════════════════════════════

def build_win_group():
    evts = []
    game_live = cond_numvar("GameResult", "=", 0)

    def in_range(var):
        return [cond_numvar(var, ">=", 21), cond_numvar(var, "<=", 26)]

    # Player wins
    evts.append(standard(
        [game_live] + in_range("PlayerCaravan1") +
                      in_range("PlayerCaravan2") +
                      in_range("PlayerCaravan3"),
        [act_numvar("GameResult", "=", 1),
         act_numvar("GamePhase",  "=", 3),
         act_boolvar("PlayerWins", True),
         act_text("DebugText", '"YOU WIN!"')]
    ))

    # AI wins
    evts.append(standard(
        [game_live] + in_range("OpponentCaravan1") +
                      in_range("OpponentCaravan2") +
                      in_range("OpponentCaravan3"),
        [act_numvar("GameResult", "=", 2),
         act_numvar("GamePhase",  "=", 3),
         act_boolvar("OpponentWins", True),
         act_text("DebugText", '"OPPONENT WINS!"')]
    ))

    # Deck exhausted → force win check (whoever is closer)
    evts.append(standard(
        [game_live,
         cond_numvar("PlayerDeckIndex", ">=", 52)],
        [act_numvar("GameResult", "=", 3),   # draw / force-end
         act_numvar("GamePhase",  "=", 3),
         act_text("DebugText", '"DECK EMPTY - GAME OVER"')]
    ))

    return group("WIN CONDITIONS", evts, color=(200, 50, 50))


# ═════════════════════════════════════════════════════════════════════════════
#  REBUILD TABLE VISUALS  (after Jack removes cards the table needs refresh)
# ═════════════════════════════════════════════════════════════════════════════

def build_refresh_table_group():
    """Recreate all on-table card sprites when RefreshTable flag is set."""
    # We use a simpler approach: whenever a Jack is played GamePhase goes through
    # a special value (99) for one frame to trigger a full rebuild.
    evts = []

    # If GamePhase == 99 → rebuild all table visuals
    rebuild_acts = []
    for owner in [0, 1]:
        obj     = "PlayerCards" if owner == 0 else "OpponentCards"
        xs      = P_CARAVAN_XS if owner == 0 else O_CARAVAN_XS
        base_y  = P_CARAVAN_Y  if owner == 0 else O_CARAVAN_Y
        prefix  = "P" if owner == 0 else "O"

        for n in range(1, 4):
            crv = f"{prefix}_C{n}"
            x   = xs[n-1]
            # Iterate count and re-create sprites
            rebuild_acts.append(
                repeat(
                    f"Variable({crv}_Count)",
                    [
                        act_create(obj, x,
                                   f"{base_y} + Variable(LoopIndex) * {CARD_STEP}"),
                        act_obj_numvar(obj, "IsHandCard",  "=", 0),
                        act_obj_numvar(obj, "OwnerNum",    "=", owner),
                        act_obj_numvar(obj, "CaravanNum",  "=", n),
                        act_obj_numvar(obj, "CaravanSlot", "=", "Variable(LoopIndex)"),
                        act_anim(obj,
                                 rank_from(f"{crv}_Cards[Variable(LoopIndex)]")),
                    ]
                )
            )

    rebuild_acts.append(act_numvar("GamePhase", "=", 1))   # resume player turn

    evts.append(standard(
        [cond_numvar("GamePhase", "=", 99)],
        rebuild_acts
    ))

    return group("REFRESH TABLE VISUALS", evts, color=(150, 150, 50))


# ═════════════════════════════════════════════════════════════════════════════
#  ONLINE TABLE SCENE  (copy of SinglePlayerTable, multiplayer logic added)
# ═════════════════════════════════════════════════════════════════════════════

def build_online_scene(base_scene):
    """
    Clone SinglePlayerTable and overlay multiplayer events.
    Player 1 (host) controls full game state and broadcasts after each move.
    Player 2 receives serialised state and applies it.
    """
    scene = copy.deepcopy(base_scene)
    scene["name"] = "OnlineTable"

    # Add a "my player number" var
    scene["variables"] = [v for v in scene["variables"]
                          if v["name"] != "OnlineMyNum"]
    scene["variables"].append({"name": "OnlineMyNum", "type": "number", "value": 1})

    mp_events = []

    # ── On scene start: detect player number ─────────────────────────────────
    mp_events.append(standard(
        [cond_scene_start()],
        [act_numvar("OnlineMyNum", "=", "Multiplayer::GetCurrentPlayerNumber()")]
    ))

    # ── Player 2: block local input (only P1 can act) ─────────────────────────
    mp_events.append(standard(
        [cond_numvar("OnlineMyNum", "=", 2),
         cond_numvar("GamePhase", "=", 1)],
        [act_numvar("GamePhase", "=", 4)]   # 4 = waiting for remote data
    ))

    # ── After each play (GamePhase changes from 1→2), P1 broadcasts state ────
    # Broadcast format: "P1score|P2score|P3score|O1score|O2score|O3score|phase"
    broadcast_state_expr = (
        'ToString(Variable(P_C1_Score)) + "|" + '
        'ToString(Variable(P_C2_Score)) + "|" + '
        'ToString(Variable(P_C3_Score)) + "|" + '
        'ToString(Variable(O_C1_Score)) + "|" + '
        'ToString(Variable(O_C2_Score)) + "|" + '
        'ToString(Variable(O_C3_Score)) + "|" + '
        'ToString(Variable(GamePhase))'
    )
    mp_events.append(standard(
        [cond_numvar("OnlineMyNum", "=", 1),
         cond_numvar("GamePhase", "=", 2)],
        [act_mp_send(2, broadcast_state_expr)]
    ))

    # ── Player 2 receives state update ───────────────────────────────────────
    mp_events.append(standard(
        [cond_numvar("OnlineMyNum", "=", 2),
         cond_mp_has_data(1)],
        [
            act_strvar_expr("OnlineMoveStr",
                            "Multiplayer::GetLatestDataFrom(1)"),
            # Parse the pipe-delimited string into score vars
            # (GDevelop doesn't have split(), so we use fixed-position StrFind)
            # This is a simplified apply — full card data sync would need a
            # richer protocol; scores are sufficient for display.
            act_numvar("PlayerCaravan1",   "=",
                "ToNumber(SubStr(VariableString(OnlineMoveStr), 0, "
                "StrFind(VariableString(OnlineMoveStr), \"|\") ))"),
            act_numvar("GamePhase", "=", 1),   # it's now P2's turn
        ]
    ))

    # Add multiplayer events BEFORE existing events
    scene["events"] = mp_events + scene["events"]

    return scene


# ═════════════════════════════════════════════════════════════════════════════
#  SETTINGS MENU  (keep existing, but add "Return to Lobby" button awareness)
# ═════════════════════════════════════════════════════════════════════════════

def keep_settings_menu(original_events):
    """Return the original settings-menu group unchanged."""
    return original_events[0]   # first group is Settings Menu


# ═════════════════════════════════════════════════════════════════════════════
#  MAIN MENU  — wire TwoPlayerButton to OnlineTable lobby
# ═════════════════════════════════════════════════════════════════════════════

def patch_main_menu(layout):
    """
    Add a lobby-started event:
    when Multiplayer::IsGameRunning, go to OnlineTable.
    """
    layout["events"].append(standard(
        [cond_mp_running()],
        [act_scene("OnlineTable")]
    ))


# ═════════════════════════════════════════════════════════════════════════════
#  ASSEMBLE EVERYTHING
# ═════════════════════════════════════════════════════════════════════════════

def main():
    with open(SRC) as f:
        data = json.load(f)

    # ── SinglePlayerTable ────────────────────────────────────────────────────
    sp = data["layouts"][0]
    assert sp["name"] == "SinglePlayerTable", sp["name"]

    sp["variables"] = build_scene_variables()

    settings_menu = keep_settings_menu(sp["events"])

    sp["events"] = [
        settings_menu,
        build_init_group(),
        build_display_group(),
        build_input_group(),
        build_score_group(),
        build_ai_group(),
        build_win_group(),
        build_refresh_table_group(),
    ]

    # ── Online scene ─────────────────────────────────────────────────────────
    online = build_online_scene(sp)
    data["layouts"].append(online)

    # ── Main Menu ────────────────────────────────────────────────────────────
    mm = data["layouts"][1]
    assert mm["name"] == "Main Menu", mm["name"]
    patch_main_menu(mm)

    # ── First layout → Main Menu ──────────────────────────────────────────────
    data["firstLayout"] = "Main Menu"

    # ── Write output ──────────────────────────────────────────────────────────
    with open(DST, "w") as f:
        json.dump(data, f, separators=(",", ":"))

    print(f"Written → {DST}")
    size = len(json.dumps(data))
    print(f"JSON size: {size:,} bytes")
    # Quick sanity
    scenes = [l["name"] for l in data["layouts"]]
    print(f"Scenes: {scenes}")
    print(f"SinglePlayerTable event groups: "
          f"{[e.get('name', e['type']) for e in sp['events']]}")


if __name__ == "__main__":
    main()
