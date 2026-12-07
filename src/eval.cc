#include "eval.h"
#include "movegen.h"
#include "position.h"

int eval_material(Position &position) {
    int turn = position.turn;
    int our_material = position.material(turn) + position.material((turn + 2) % 4);
    int their_material = position.material((turn + 1) % 4) + position.material((turn + 3) % 4);
    return (our_material - their_material);
}

int eval_mobility(Position &position) {
    int turn = position.turn;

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

    return legal_move_score;
}

int eval_mobility_v2(Position &position, MoveList &legal_moves) {
    int turn = position.turn;

    int strong_diag_threshold = 9;
    int strong_line_threshold = 9;

    // current player eval last so legal moves holds legal moves for the current player
    // legal moves are later used for other heuristics like center control
    int legal_move_score = 0;
    for (int i = 3; i >= 0; i--) {
        position.turn = (turn + i) % 4;
        get_legal_moves(position, &legal_moves);
        int w = (position.turn == turn || position.turn == ((turn + 2) % 4)) ? 1 : -1;
        for (int m = 0; m < legal_moves.size; m++) {
            int piece_type =  get_piece_type(position.state->board[legal_moves.moves[m].from()]);
            int row_from = square_index_to_row(legal_moves.moves[m].from()), col_from = square_index_to_col(legal_moves.moves[m].from());
            int row_to = square_index_to_row(legal_moves.moves[m].to()), col_to = square_index_to_col(legal_moves.moves[m].to());

            if (((std::abs(row_from - row_to) > strong_line_threshold || std::abs(col_from - col_to) > strong_line_threshold) && (piece_type == ROOK || piece_type == QUEEN)) ||
                ((std::abs(row_from - row_to) > strong_diag_threshold || std::abs(col_from - col_to) > strong_diag_threshold) && (piece_type == BISHOP || piece_type == QUEEN))) {
                legal_move_score += (w * 2);
            } else {
                legal_move_score += w;
            }
        }
    }
    position.turn = turn;

    return legal_move_score;
}

int eval_castle(Position &position) {
    int turn = position.turn;

    int castle_score = 0;
    if (position.state->castle_rights & castle_by_color[turn][0]) castle_score++;
    if (position.state->castle_rights & castle_by_color[turn][1]) castle_score++;
    if (position.state->castle_rights & castle_by_color[(turn + 2) % 4][0]) castle_score++;
    if (position.state->castle_rights & castle_by_color[(turn + 2) % 4][1]) castle_score++;

    return castle_score;
}

int count_pawns(Position &position) {
    // counts all pawns on the board from both teams in total
    int total_pawns = 0;
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (position.valid_square(r, c) && get_piece_type(position.state->board[get_square_index(r, c)]) == PAWN) {
                total_pawns++;
            }
        }
    }

    return total_pawns;
}

int eval_pawn_penalty(Position &position) {
    // Pawn Structure - Isolated pawns, double pawns
    int turn = position.turn;

    int pawn_count[14] = {0};
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (position.valid_square(r, c) && get_piece_type(position.state->board[get_square_index(r, c)]) == PAWN) {
                if (turn == RED || turn == YELLOW) pawn_count[c]++; else pawn_count[r]++;
            }
        }
    }

    int pawn_penalty = 0;
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (position.valid_square(r,c) && get_piece_type(position.state->board[get_square_index(r, c)]) == PAWN &&
                (get_color(position.state->board[get_square_index(r, c)]) == turn || get_color(position.state->board[get_square_index(r, c)]) == ((turn + 2) % 4))) {
                if (turn == RED || turn == YELLOW) {
                    // FIXME: oob reads of pawn count
                    if (pawn_count[c - 1] == 0 && pawn_count[c + 1] == 0) pawn_penalty++;
                    if (pawn_count[c] > 1) pawn_penalty++;
                } else {
                    if (pawn_count[r - 1] == 0 && pawn_count[r + 1] == 0) pawn_penalty++;
                    if (pawn_count[r] > 1) pawn_penalty++;
                }
            }
        }
    }

    return pawn_penalty;
}

float eval_material_adjustments(Position &position) {
    int turn = position.turn;

    // Knight material score adjustment - small penalty on material if no pawns left, slight bonus for knights defended by a pawn
    int total_pawns = count_pawns(position);

    float knight_material_adj = 0.0;
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (position.valid_square(r,c) && get_piece_type(position.state->board[get_square_index(r, c)]) == KNIGHT &&
                (get_color(position.state->board[get_square_index(r, c)]) == turn || get_color(position.state->board[get_square_index(r, c)]) == ((turn + 2) % 4))) {
                if (total_pawns == 0) {
                    knight_material_adj -= 100.0;
                } else {
                    int color = get_color(position.state->board[get_square_index(r, c)]);

                    for (int color_offset = 0; color_offset <= 2; color_offset += 2) {
                        for (int attack_i = 0; attack_i < 2; attack_i++) {
                            int current_color = (color + color_offset) % 4;
                            // go backwards from knight to possible pawn square
                            int index = get_square_index(r, c) - pawn_attack_offsets[current_color][attack_i];

                            if (position.valid_square(index) && get_piece_type(position.piece_on(index)) == PAWN && get_color(position.piece_on(index)) == current_color) {
                                knight_material_adj += 100.0;
                            }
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
            if (position.valid_square(r,c) && get_piece_type(position.state->board[get_square_index(r, c)]) == ROOK &&
                (get_color(position.state->board[get_square_index(r, c)]) == turn || get_color(position.state->board[get_square_index(r, c)]) == ((turn + 2) % 4))) {
                    rook_material_adj += ((32.0 - total_pawns) / 32.0) * (150.0);
                }
        }
    }

    return knight_material_adj + rook_material_adj;
}

float eval_center_control(Position &position, const MoveList &moves) {
    // Center control - bonus for pieces occupying the center and for pieces defending the center
    int turn = position.turn;

    float center_score = 0.0;
    int center_lim[2] = {5,8};
    for (int r = 0; r < 14; r++) {
        for (int c = 0; c < 14; c++) {
            if (position.valid_square(r,c) && r >= center_lim[0] && r <= center_lim[1] && c >= center_lim[0] && c <= center_lim[1] &&
                position.state->board[get_square_index(r, c)] != 0 && (get_color(position.state->board[get_square_index(r, c)]) == turn || get_color(position.state->board[get_square_index(r, c)]) == ((turn + 2) % 4))) {
                    center_score++;
            }
        }
    }

    for (int m = 0; m < moves.size; m++) {
        int to_square = moves.moves[m].to();
        int to_row = square_index_to_row(to_square);
        int to_col = square_index_to_col(to_square);
        if (to_row >= center_lim[0] && to_row <= center_lim[1] && to_col >= center_lim[0] && to_col <= center_lim[1]) {
            center_score++;
        }
    }

    return center_score;
}

int eval_king_safety(Position &position) {
    // King Safety - Virtual Mobility
    int turn = position.turn;

    MoveList moves;

    int king_safety = 0;
    position.state->board[position.king_square(turn)]--; // king -> queen
    position.state->board[position.king_square((turn + 2) % 4)]--;

    int k1 = position.king_square(turn), k2 = position.king_square((turn + 2) % 4);

    position.turn = (turn + 2) % 4;
    moves.size = 0;
    get_legal_moves_for_square(position, &moves, k2);
    king_safety += moves.size;

    position.turn = turn;
    moves.size = 0;
    get_legal_moves_for_square(position, &moves, k1);
    king_safety += moves.size;

    position.state->board[position.king_square(turn)]++;
    position.state->board[position.king_square((turn + 2) % 4)]++;
    position.turn = turn;

    return king_safety;
}

float eval_king_center_dist(Position &position) {
    // King center distance penalty - encourage king to get active during the endgame due to king safety being less important
    int turn = position.turn;
    int k1 = position.king_square(turn), k2 = position.king_square((turn + 2) % 4);

    float king_center_dist = 0.0;
    int center_lim[2] = {6,7};
    center_lim[0] = 6;
    center_lim[1] = 7;
    for (int r = 6; r < 8; r++) {
        for (int c = 6; c < 8; c++) {
            int k_r = square_index_to_row(k1), k_c = square_index_to_col(k1);
            king_center_dist += (std::abs(r - k_r) + std::abs(c - k_c));
            k_r = square_index_to_row(k2), k_c = square_index_to_col(k2);
            king_center_dist += (std::abs(r - k_r) + std::abs(c - k_c));
        }
    }
    king_center_dist /= 4.0;

    return king_center_dist;
}

float evaluation_v0(Position& position) {
    return 1.0 * eval_material(position);
}

float evaluation_v1(Position& position) {
    // Mobility + material
    float w_material = 0.005;
    float w_legal_moves = 1.0;

    return w_material * eval_material(position) + w_legal_moves * eval_mobility(position);
}

float evaluation_v2(Position& position) {
    // v1 + king safety/castle + pawn structure + stronger mobility (open diagonals/files get higher weight)

    float w_material = 0.005;
    float  w_legal_moves = 1.0;
    float w_castle = 2.5;
    float w_pawn = 0.75;
    float w_king = 2.0;

    int material_score = eval_material(position);

    MoveList moves;
    int legal_move_score = eval_mobility_v2(position, moves);
    int castle_score = eval_castle(position);
    int pawn_penalty = eval_pawn_penalty(position);
    int king_safety = eval_king_safety(position);

    float res = w_material * material_score + w_legal_moves * legal_move_score +
              w_castle * castle_score - w_pawn * pawn_penalty - w_king * king_safety;

    return res;
}

float evaluation_v3(Position& position) {
    // v2 +
    // add more specific rewards for different pieces (rook, knight)
    // center control

    int material_score = eval_material(position);

    MoveList moves;
    int legal_move_score = eval_mobility_v2(position, moves);
    int castle_score = eval_castle(position);
    int pawn_penalty = eval_pawn_penalty(position);
    int king_safety = eval_king_safety(position);

    float material_adjustment = eval_material_adjustments(position);
    float center_score = eval_center_control(position, moves);

    float w_material = 0.005;
    float  w_legal_moves = 1.0;
    float w_castle = 2.5;
    float w_pawn = 0.75;
    float w_king = 2.0;
    float w_center = 0.75;

    float res = w_material * material_score + w_legal_moves * legal_move_score +
              w_castle * castle_score - w_pawn * pawn_penalty - w_king * king_safety +
              w_material * material_adjustment + w_center * center_score;

    return res;

}

float evaluation_v4(Position& position) {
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

    int material_score = eval_material(position);

    MoveList moves;
    int legal_move_score = eval_mobility_v2(position, moves);
    int castle_score = eval_castle(position);
    int pawn_penalty = eval_pawn_penalty(position);
    int king_safety = eval_king_safety(position);

    float material_adjustment = eval_material_adjustments(position);
    float center_score = eval_center_control(position, moves);
    float king_center_dist = eval_king_center_dist(position);

    float res = w_material * material_score + w_legal_moves * legal_move_score +
                w_castle * castle_score - w_pawn * pawn_penalty - w_king * king_safety +
                w_material * material_adjustment + w_center * center_score - w_king_center * king_center_dist;

    return res;

}

float evaluation(Position &position) {
    return evaluation_v2(position);
}
