#ifndef position_hh
#define position_hh

#include <vector>
#include <string>
#include <sstream>
#include <cmath>

#include "types.h"
#include "movegen.h"
#include "move.h"


struct PositionState {
    // 14x14 board is centered in the middle of the 16x16 board, with SQUARE_OOB around the edges
    // corner cutouts are also SQUARE_OOB
    // 16x16 allows efficient division and modulo
    Square board[256];

    uint32_t castle_rights;
    int king_squares[4];
    int material[4];
    int fifty_move_count;
    int en_passant_square;
    int en_passant_pawn_square;

    bool valid_square(int square_index);
    bool valid_square(int row, int column);
};


class Position {
public:
    std::vector<PositionState> stack;
    PositionState* state;
    int half_moves;
    int turn;

    void set_fen(std::string fen);

    Position(std::string fen = "");

    bool valid_square(int square_index) {
        return state->valid_square(square_index);
    }

    bool valid_square(int row, int col) {
        return state->valid_square(row, col);
    }

    int piece_on(int square) {
        return state->board[square];
    }

    int king_square(int color) {
        return state->king_squares[color];
    }

    int material(int color) {
        return state->material[color];
    }

    bool attacked_by(int square, int team);
    bool in_check(int color);
    bool in_check();

    void make_move(Move move);
    void pop();
};

#endif
