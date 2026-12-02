#include "engine.h"
#include <cmath>
#include <algorithm>
#include <iostream>

Engine::Engine() {
    init();
}

float Engine::evaluation_base(Position& position) {
    // TODO: better eval
    int turn = position.turn;
    int our_material = position.material(turn) + position.material((turn + 2) % 4);
    int their_material = position.material((turn + 1) % 4) + position.material((turn + 3) % 4);
    return (our_material - their_material) * 1.0;
}

float Engine::evaluation_v1(Position& position) {
    // Mobility + material
    int turn = position.turn;
    int our_material = position.material(turn) + position.material((turn + 2) % 4);
    int their_material = position.material((turn + 1) % 4) + position.material((turn + 3) % 4);

    int legal_move_score = 0;
    for (int i = 0; i < 4; i++) {
        position.turn = (turn + i) % 4;
        MoveList legal_moves;
        get_legal_moves(position, &legal_moves);
        if (position.turn == turn || position.turn == ((turn + 2) % 4)) {
            legal_move_score += legal_moves.size;
        }
        else {
            legal_move_score -= legal_moves.size;
        }
    }
    position.turn = turn; 

    float w_material = 0.005; 
    float w_legal_moves = 1.0;

    return w_material * (our_material - their_material) + w_legal_moves * legal_move_score;
}

float Engine::evaluation_v2(Position& position) {
    // v1 + king safety/castle + pawn structure + stronger mobility (open diagonals/files get higher weight)

    int turn = position.turn;
    int our_material = position.material(turn) + position.material((turn + 2) % 4);
    int their_material = position.material((turn + 1) % 4) + position.material((turn + 3) % 4);

    int strong_diag_threshold = 9; 
    int strong_line_threshold = 9;

    int legal_move_score = 0;
    for (int i = 0; i < 4; i++) {
        position.turn = (turn + i) % 4;
        MoveList legal_moves;
        get_legal_moves(position, &legal_moves);
        int w = (position.turn == turn || position.turn == ((turn + 2) % 4)) ? 1 : -1;
        for (int m = 0; m < legal_moves.size; m++) {
            int piece_type =  get_piece_type(position.state->board[legal_moves.moves[m].from()]);
            int row_from = legal_moves.moves[m].from() / 14, col_from = legal_moves.moves[m].from() % 14;
            int row_to = legal_moves.moves[m].to() / 14, col_to = legal_moves.moves[m].to() % 14; 

            if (((std::abs(row_from - row_to) > strong_line_threshold || std::abs(col_from - col_to) > strong_line_threshold) && (piece_type == ROOK || piece_type == QUEEN)) &&
                ((std::abs(row_from - row_to) > strong_diag_threshold || std::abs(col_from - col_to) > strong_diag_threshold) && (piece_type == BISHOP || piece_type == QUEEN))) {
                legal_move_score += (w * 2);
            } else {
                legal_move_score += w;
            }
        }
    }
    position.turn = turn; 

    // Castle
    int castle_score = 0;
    if (position.state->castle_rights & castle_by_color[turn][0]) castle_score++;
    if (position.state->castle_rights & castle_by_color[turn][1]) castle_score++;
    if (position.state->castle_rights & castle_by_color[(turn + 2) % 4][0]) castle_score++;
    if (position.state->castle_rights & castle_by_color[(turn + 2) % 4][1]) castle_score++;

    // Pawn Structure - Isolated pawns, double pawns
    int pawn_count[14] = {0};
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r, c) && get_piece_type(position.state->board[r * 14 + c]) == PAWN) {
                if (turn == RED || turn == YELLOW) pawn_count[c]++; else pawn_count[r]++;
            }
        }
    }
    
    int pawn_penalty = 0;
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r,c) && get_piece_type(position.state->board[r * 14 + c]) == PAWN && 
                (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                if (turn == RED || turn == YELLOW) {
                    if (pawn_count[c - 1] == 0 && pawn_count[c + 1] == 0) pawn_penalty++;
                    if (pawn_count[c] > 1) pawn_penalty++;
                } else {
                    if (pawn_count[r - 1] == 0 && pawn_count[r + 1] == 0) pawn_penalty++;
                    if (pawn_count[r] > 1) pawn_penalty++;
                }
            }
        }
    }


    // King Safety - Virtual Mobility
    int king_safety = 0;
    position.state->board[position.king_square(turn)]--; // king -> queen
    position.state->board[position.king_square((turn + 2) % 4)]--;

    int k1 = position.king_square(turn), k2 = position.king_square((turn + 2) % 4);

    MoveList moves;
    position.turn = turn;
    get_legal_moves(position, &moves);
    for (int m = 0; m < moves.size; m++) {
        if (moves.moves[m].from() == k1) king_safety++;
    }

    position.turn = (turn + 2) % 4;
    get_legal_moves(position, &moves);
    for (int m = 0; m < moves.size; m++) {
        if (moves.moves[m].from() == k2) king_safety++;
    }

    position.state->board[position.king_square(turn)]++;
    position.state->board[position.king_square((turn + 2) % 4)]++;
    position.turn = turn;

    float w_material = 0.005;
    float  w_legal_moves = 1.0;
    float w_castle = 2.5;
    float w_pawn = 0.75;
    float w_king = 2.0; 

    int res = w_material * (our_material - their_material) + w_legal_moves * legal_move_score + 
              w_castle * castle_score - w_pawn * pawn_penalty - w_king * king_safety;

    return res;
}

float Engine::evaluation_v3(Position& position) {
    // v2 + 
    // add more specific rewards for different pieces (rook, knight)
    // center control 


    int turn = position.turn;
    int our_material = position.material(turn) + position.material((turn + 2) % 4);
    int their_material = position.material((turn + 1) % 4) + position.material((turn + 3) % 4);

    int strong_diag_threshold = 9; 
    int strong_line_threshold = 9;

    int legal_move_score = 0;
    for (int i = 0; i < 4; i++) {
        position.turn = (turn + i) % 4;
        MoveList legal_moves;
        get_legal_moves(position, &legal_moves);
        int w = (position.turn == turn || position.turn == ((turn + 2) % 4)) ? 1 : -1;
        for (int m = 0; m < legal_moves.size; m++) {
            int piece_type =  get_piece_type(position.state->board[legal_moves.moves[m].from()]);
            int row_from = legal_moves.moves[m].from() / 14, col_from = legal_moves.moves[m].from() % 14;
            int row_to = legal_moves.moves[m].to() / 14, col_to = legal_moves.moves[m].to() % 14; 

            if (((std::abs(row_from - row_to) > strong_line_threshold || std::abs(col_from - col_to) > strong_line_threshold) && (piece_type == ROOK || piece_type == QUEEN)) &&
                ((std::abs(row_from - row_to) > strong_diag_threshold || std::abs(col_from - col_to) > strong_diag_threshold) && (piece_type == BISHOP || piece_type == QUEEN))) {
                legal_move_score += (w * 2);
            } else {
                legal_move_score += w;
            }
        }
    }
    position.turn = turn; 

    // Castle
    int castle_score = 0;
    if (position.state->castle_rights & castle_by_color[turn][0]) castle_score++;
    if (position.state->castle_rights & castle_by_color[turn][1]) castle_score++;
    if (position.state->castle_rights & castle_by_color[(turn + 2) % 4][0]) castle_score++;
    if (position.state->castle_rights & castle_by_color[(turn + 2) % 4][1]) castle_score++;

    // Pawn Structure - Isolated pawns, double pawns
    int pawn_count[14] = {0};
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r, c) && get_piece_type(position.state->board[r * 14 + c]) == PAWN) {
                if (turn == RED || turn == YELLOW) pawn_count[c]++; else pawn_count[r]++;
            }
        }
    }
    
    int pawn_penalty = 0;
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r,c) && get_piece_type(position.state->board[r * 14 + c]) == PAWN && 
                (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                if (turn == RED || turn == YELLOW) {
                    if (pawn_count[c - 1] == 0 && pawn_count[c + 1] == 0) pawn_penalty++;
                    if (pawn_count[c] > 1) pawn_penalty++;
                } else {
                    if (pawn_count[r - 1] == 0 && pawn_count[r + 1] == 0) pawn_penalty++;
                    if (pawn_count[r] > 1) pawn_penalty++;
                }
            }
        }
    }


    // King Safety - Virtual Mobility
    int king_safety = 0;
    position.state->board[position.king_square(turn)]--; // king -> queen
    position.state->board[position.king_square((turn + 2) % 4)]--;

    int k1 = position.king_square(turn), k2 = position.king_square((turn + 2) % 4);

    MoveList moves;
    position.turn = (turn + 2) % 4;
    get_legal_moves(position, &moves);
    for (int m = 0; m < moves.size; m++) {
        if (moves.moves[m].from() == k2) king_safety++;
    }

    position.turn = turn;
    get_legal_moves(position, &moves);
    for (int m = 0; m < moves.size; m++) {
        if (moves.moves[m].from() == k1) king_safety++;
    }

    position.state->board[position.king_square(turn)]++;
    position.state->board[position.king_square((turn + 2) % 4)]++;

    // Knight material score adjustment - small penalty on material if no pawns left, slight bonus for knights defended by a pawn

    int total_pawns = 0;
    for (int count: pawn_count) {
        total_pawns += count;
    }

    float knight_material_adj = 0.0;
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r,c) && get_piece_type(position.state->board[r * 14 + c]) == KNIGHT && 
                (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                if (total_pawns == 0) {
                    knight_material_adj -= 100.0;
                } else {
                    // knight defended by a pawn
                    int dir_r[4] = {-1, 1, -1, 1};
                    int dir_c[4] = {-1, 1, 1, -1};
                    for (int i = 0; i < 4; i++) {
                        if (valid_square(r + dir_r[i], c + dir_c[i]) && get_piece_type(position.state->board[r * 14 + c]) == PAWN && 
                            (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                                knight_material_adj += 100.0;
                            }
                    }
                }
            }
        }
    }

    // Bishop -> color weakness/bishop pair doesn't seem to be significant enough to include here
    //  Bad bishop is pretty much accounted for in the mobility score

    // Rook material score adjustment - small bonus as pawns disappear
    float rook_material_adj = 0.0;
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r,c) && get_piece_type(position.state->board[r * 14 + c]) == ROOK && 
                (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                    rook_material_adj += ((16 - total_pawns) / 16) * (150.0);
                }
        }
    }


    // Center control - bonus for pieces occupying the center and for pieces defending the center

    float center_score = 0.0;
    int center_lim[2] = {5,8};
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r,c) && r >= center_lim[0] && r <= center_lim[1] && c >= center_lim[0] && c <= center_lim[1] && 
                position.state->board[r * 14 + c] != 0 && (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                    center_score++;
            }
        }
    }

    for (int m = 0; m < moves.size; m++) {
        int to_square = moves.moves[m].to();
        int to_row = to_square / 14;
        int to_col = to_square % 14;
        if (to_row >= center_lim[0] && to_row <= center_lim[1] && to_col >= center_lim[0] && to_col <= center_lim[1]) {
            center_score++;
        }
    }


    float w_material = 0.005;
    float  w_legal_moves = 1.0;
    float w_castle = 2.5;
    float w_pawn = 0.75;
    float w_king = 2.0; 
    float w_center = 0.75;

    int res = w_material * (our_material - their_material) + w_legal_moves * legal_move_score + 
              w_castle * castle_score - w_pawn * pawn_penalty - w_king * king_safety +
              w_material * (knight_material_adj + rook_material_adj) + w_center * center_score;

    return res;

}

float Engine::evaluation_v4(Position& position) {
    //v3 + game phase dependent scoring (gating by material)
    // add bonus for king closer to the center, encouraging the king to get more involved in the endgame

    float w_material = 0.005;
    float  w_legal_moves = 1.0;
    float w_castle = 2.5;
    float w_pawn = 0.75;
    float w_king = 2.0; 
    float w_center = 0.75;
    float w_king_center = 0.0;

    int material_threshold = 6000; 
    int curr_material = 0;
    for (int i = 0; i < 4; i++) {
        curr_material += position.material(i);
    }
    if (curr_material < material_threshold) {
        // update weights for the endgame
        w_material = 0.05;
        w_legal_moves = 0.5;
        w_castle = 0.0;
        w_pawn = 0.5;
        w_king = 2.0;
        w_center = 0.75;
        w_king_center = 0.25;
    }


    int turn = position.turn;
    int our_material = position.material(turn) + position.material((turn + 2) % 4);
    int their_material = position.material((turn + 1) % 4) + position.material((turn + 3) % 4);

    int strong_diag_threshold = 9; 
    int strong_line_threshold = 9;

    int legal_move_score = 0;
    for (int i = 0; i < 4; i++) {
        position.turn = (turn + i) % 4;
        MoveList legal_moves;
        get_legal_moves(position, &legal_moves);
        int w = (position.turn == turn || position.turn == ((turn + 2) % 4)) ? 1 : -1;
        for (int m = 0; m < legal_moves.size; m++) {
            int piece_type =  get_piece_type(position.state->board[legal_moves.moves[m].from()]);
            int row_from = legal_moves.moves[m].from() / 14, col_from = legal_moves.moves[m].from() % 14;
            int row_to = legal_moves.moves[m].to() / 14, col_to = legal_moves.moves[m].to() % 14; 

            if (((std::abs(row_from - row_to) > strong_line_threshold || std::abs(col_from - col_to) > strong_line_threshold) && (piece_type == ROOK || piece_type == QUEEN)) &&
                ((std::abs(row_from - row_to) > strong_diag_threshold || std::abs(col_from - col_to) > strong_diag_threshold) && (piece_type == BISHOP || piece_type == QUEEN))) {
                legal_move_score += (w * 2);
            } else {
                legal_move_score += w;
            }
        }
    }
    position.turn = turn; 

    // Castle
    int castle_score = 0;
    if (position.state->castle_rights & castle_by_color[turn][0]) castle_score++;
    if (position.state->castle_rights & castle_by_color[turn][1]) castle_score++;
    if (position.state->castle_rights & castle_by_color[(turn + 2) % 4][0]) castle_score++;
    if (position.state->castle_rights & castle_by_color[(turn + 2) % 4][1]) castle_score++;

    // Pawn Structure - Isolated pawns, double pawns
    int pawn_count[14] = {0};
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r, c) && get_piece_type(position.state->board[r * 14 + c]) == PAWN) {
                if (turn == RED || turn == YELLOW) pawn_count[c]++; else pawn_count[r]++;
            }
        }
    }
    
    int pawn_penalty = 0;
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r,c) && get_piece_type(position.state->board[r * 14 + c]) == PAWN && 
                (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                if (turn == RED || turn == YELLOW) {
                    if (pawn_count[c - 1] == 0 && pawn_count[c + 1] == 0) pawn_penalty++;
                    if (pawn_count[c] > 1) pawn_penalty++;
                } else {
                    if (pawn_count[r - 1] == 0 && pawn_count[r + 1] == 0) pawn_penalty++;
                    if (pawn_count[r] > 1) pawn_penalty++;
                }
            }
        }
    }


    // King Safety - Virtual Mobility
    int king_safety = 0;
    position.state->board[position.king_square(turn)]--; // king -> queen
    position.state->board[position.king_square((turn + 2) % 4)]--;

    int k1 = position.king_square(turn), k2 = position.king_square((turn + 2) % 4);

    MoveList moves;
    position.turn = (turn + 2) % 4;
    get_legal_moves(position, &moves);
    for (int m = 0; m < moves.size; m++) {
        if (moves.moves[m].from() == k2) king_safety++;
    }

    position.turn = turn;
    get_legal_moves(position, &moves);
    for (int m = 0; m < moves.size; m++) {
        if (moves.moves[m].from() == k1) king_safety++;
    }

    position.state->board[position.king_square(turn)]++;
    position.state->board[position.king_square((turn + 2) % 4)]++;

    // Knight material score adjustment - small penalty on material if no pawns left, slight bonus for knights defended by a pawn

    int total_pawns = 0;
    for (int count: pawn_count) {
        total_pawns += count;
    }

    float knight_material_adj = 0.0;
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r,c) && get_piece_type(position.state->board[r * 14 + c]) == KNIGHT && 
                (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                if (total_pawns == 0) {
                    knight_material_adj -= 100.0;
                } else {
                    // knight defended by a pawn
                    int dir_r[4] = {-1, 1, -1, 1};
                    int dir_c[4] = {-1, 1, 1, -1};
                    for (int i = 0; i < 4; i++) {
                        if (valid_square(r + dir_r[i], c + dir_c[i]) && get_piece_type(position.state->board[r * 14 + c]) == PAWN && 
                            (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                                knight_material_adj += 100.0;
                            }
                    }
                }
            }
        }
    }

    // Bishop -> color weakness/bishop pair doesn't seem to be significant enough to include here
    //  Bad bishop is pretty much accounted for in the mobility score

    // Rook material score adjustment - small bonus as pawns disappear
    float rook_material_adj = 0.0;
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r,c) && get_piece_type(position.state->board[r * 14 + c]) == ROOK && 
                (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                    rook_material_adj += ((16 - total_pawns) / 16) * (150.0);
                }
        }
    }


    // Center control - bonus for pieces occupying the center and for pieces defending the center

    float center_score = 0.0;
    int center_lim[2] = {5,8};
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (valid_square(r,c) && r >= center_lim[0] && r <= center_lim[1] && c >= center_lim[0] && c <= center_lim[1] && 
                position.state->board[r * 14 + c] != 0 && (get_color(position.state->board[r * 14 + c]) == turn || get_color(position.state->board[r * 14 + c]) == ((turn + 2) % 4))) {
                    center_score++;
            }
        }
    }

    for (int m = 0; m < moves.size; m++) {
        int to_square = moves.moves[m].to();
        int to_row = to_square / 14;
        int to_col = to_square % 14;
        if (to_row >= center_lim[0] && to_row <= center_lim[1] && to_col >= center_lim[0] && to_col <= center_lim[1]) {
            center_score++;
        }
    }

    // King center distance penalty - encourage king to get active during the endgame due to king safety being less important
    float king_center_dist = 0.0;
    center_lim[0] = 6;
    center_lim[1] = 7;
    for (int r = 6; r < 8; r++) {
        for (int c = 6; c < 8; c++) {
            int k_r = k1 / 14, k_c = k1 % 14;
            king_center_dist += (std::abs(r - k_r) + std::abs(c - k_c));
            k_r = k2 / 14, k_c = k2 % 14;
            king_center_dist += (std::abs(r - k_r) + std::abs(c - k_c));
        }
    }
    king_center_dist /= 4.0;


    float res = w_material * (our_material - their_material) + w_legal_moves * legal_move_score + 
                w_castle * castle_score - w_pawn * pawn_penalty - w_king * king_safety +
                w_material * (knight_material_adj + rook_material_adj) + w_center * center_score - w_king_center * king_center_dist;

    return res;

}

void Engine::make_move(Position& position, Move move, int ply) {
    total_nodes++;

    int from = move.from(), to = move.to();
    int piece = position.piece_on(from);
    int color = get_color(piece);
    int type = get_piece_type(piece);
    int promoted = move.get_promotion();

    DirtyPieces& dps = accumulators[acc_index + 1].dps;
    dps.sub[0] = NNUE::make_index(from, piece, 0);
    dps.add[0] = NNUE::make_index(to, type == PAWN && promoted ? color * 6 + promoted + 1 : piece, 0);
    dps.type = ADD_SUB;

    int captured = position.piece_on(to);
    int capture_square = to;
    if (type == PAWN && !captured && to == position.state->en_passant_square &&
        valid_square(position.state->en_passant_pawn_square)) {
        capture_square = position.state->en_passant_pawn_square;
        captured = position.piece_on(capture_square);
    }
    if (captured) {
        dps.sub[1] = NNUE::make_index(capture_square, captured, 0);
        dps.type = ADD_SUB_SUB;
    }

    static constexpr int king_home[4] = { 189, 84, 6, 111 };
    if (type == KING && from == king_home[color] &&
        (to == from + 2 * castle_step[color] || to == from - 2 * castle_step[color])) {
        int direction = to == from + 2 * castle_step[color] ? castle_step[color] : -castle_step[color];
        int rook_from = from + (direction == castle_step[color] ? 3 : 4) * direction;
        int rook_to = from + direction;
        int rook = position.piece_on(rook_from);
        dps.sub[1] = NNUE::make_index(rook_from, rook, 0);
        dps.add[1] = NNUE::make_index(rook_to, rook, 0);
        dps.type = ADD_ADD_SUB_SUB;
    }

    position.make_move(move);
    acc_index++;
    for (int turn = 0; turn < 4; turn++) {
        accumulators[acc_index].clean[turn] = false;
    }
}

void Engine::unmake_move(Position& position) {
    position.pop();
    acc_index--;
}

float Engine::evaluation(Position& position) {
    return NNUE::evaluate_incremental(accumulators, acc_index, position.turn);
}

float Engine::negamax(Position& position, int remaining_depth, int current_depth, float alpha, float beta) {
    if (stop_search ||
        (node_limit > 0 && total_nodes >= node_limit) ||
        (search_deadline.time_since_epoch().count() > 0 &&
         std::chrono::high_resolution_clock::now() >= search_deadline)) {
        stop_search = true;
        return 0;
    }

    bool in_check = position.in_check(position.turn);

    MoveList moves;
    get_legal_moves(position, &moves);

    if (moves.size == 0) {
        return in_check ? -MATE_SCORE + current_depth : 0;
    }

    float static_eval = evaluation(position);

    if (remaining_depth == 0) {
        return static_eval;
    }

    float best_score = -INF;
    Move best_move = moves.moves[0];

    for (Move move : moves) {
        make_move(position, move, current_depth);
        float score = -negamax(position, remaining_depth - 1, current_depth + 1, -beta, -alpha);
        unmake_move(position);

        if (stop_search) {
            return 0;
        }

        if (score > best_score) {
            best_score = score;
            best_move = move;
        }

        alpha = std::max(alpha, best_score);
        if (alpha >= beta) {
            break;
        }
    }

    if (current_depth == 0) {
        principal_move = best_move;
    }

    return best_score;
}

Move Engine::get_move(Position& position, SearchInfo info) {
    acc_index = 0;
    NNUE::reset_accumulator(position, accumulators[0]);

    MoveList moves;
    get_legal_moves(position, &moves);

    if (moves.size == 0) {
        std::cout << "info depth 0 score "
                  << (position.in_check(position.turn) ? "mate 0" : "cp 0")
                  << " nodes 0" << std::endl;
        return Move();
    }

    total_nodes = 0;
    stop_search = false;
    node_limit = info.fixed_nodes ? info.nodes : 0;
    search_deadline = time_point();
    if (info.fixed_time) {
        int time_ms = std::max(info.movetime, 1);
        search_deadline = std::chrono::high_resolution_clock::now() + std::chrono::milliseconds(time_ms);
    } else if (info.timed_game) {
        int time_ms = info.time_left / 50 + info.increment;
        time_ms = std::max(time_ms, 1);
        search_deadline = std::chrono::high_resolution_clock::now() + std::chrono::milliseconds(time_ms);
    }
    principal_move = moves.moves[0];
    Move completed_move = principal_move;

    int max_depth = info.fixed_depth ? info.depth : 3;
    if (info.fixed_time || info.fixed_nodes || info.timed_game) {
        max_depth = MAX_DEPTH;
    }
    max_depth = std::max(1, std::min(max_depth, MAX_DEPTH));

    for (int depth = 1; depth <= max_depth; depth++) {
        float score = negamax(position, depth, 0, -INF, INF);
        if (stop_search) {
            break;
        }
        completed_move = principal_move;

        std::cout << "info depth " << depth << " score ";
        constexpr float mate_threshold = static_cast<float>(MATE_SCORE - MAX_DEPTH);
        if (score >= mate_threshold) {
            std::cout << "mate " << (MATE_SCORE - static_cast<int>(std::lround(score)) + 1) / 2;
        } else if (score <= -mate_threshold) {
            std::cout << "mate " << -(MATE_SCORE + static_cast<int>(std::lround(score))) / 2;
        } else {
            std::cout << "cp " << std::lround(score);
        }
        std::cout << " nodes " << total_nodes << std::endl;
    }

    return completed_move;
}

void Engine::init() {
    NNUE::init();
    total_nodes = 0;
}